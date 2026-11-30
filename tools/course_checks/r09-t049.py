#!/usr/bin/env python3
"""Run Prime Factors Pester tests against its maintained reference in isolation."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISE = ROOT / "exercises/practice/prime-factors"
RESULT_MARKER = "@@R09_T049_RESULT@@"


class RunnerError(Exception):
    """Raised when configuration or runner setup is invalid."""


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_paths(exercise):
    config_path = exercise / ".meta/config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    roles = config.get("files")
    if not isinstance(roles, dict):
        raise RunnerError("config.json must contain a files object")
    resolved = {}
    for role in ("solution", "test", "example"):
        values = roles.get(role)
        if not isinstance(values, list) or len(values) != 1 or not isinstance(values[0], str):
            raise RunnerError(f"files.{role} must declare exactly one path")
        relative = Path(values[0])
        if relative.is_absolute() or ".." in relative.parts:
            raise RunnerError(f"files.{role} must stay within the exercise")
        path = (exercise / relative).resolve()
        if not path.is_relative_to(exercise.resolve()):
            raise RunnerError(f"files.{role} resolves outside the exercise")
        if not path.is_file():
            raise RunnerError(f"files.{role} points to missing file: {values[0]}")
        resolved[role] = (values[0], path)
    return resolved


def ps_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def powershell_command(test_rel, full_name_filter):
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "try {",
        "    Import-Module Pester -ErrorAction Stop",
        f"    $parameters = @{{ Path = {ps_quote('./' + test_rel)}; PassThru = $true; Output = 'None' }}",
    ]
    if full_name_filter is not None:
        lines.append(f"    $parameters.FullNameFilter = @({ps_quote(full_name_filter)})")
    lines.extend([
        "    $result = Invoke-Pester @parameters",
        "    $executed = [int]$result.PassedCount + [int]$result.FailedCount",
        "    $summary = @{ status = 'completed'; total = $executed; "
        "discovered = [int]$result.TotalCount; not_run = [int]$result.NotRunCount; "
        "passed = [int]$result.PassedCount; failed = [int]$result.FailedCount; "
        "passed_names = @($result.Passed | ForEach-Object { $_.Name }); "
        "failed_names = @($result.Failed | ForEach-Object { $_.Name }) }",
        f"    Write-Output ({ps_quote(RESULT_MARKER)} + ($summary | ConvertTo-Json -Compress -Depth 5))",
        "    if ($executed -eq 0) { exit 2 }",
        "    if ($result.FailedCount -gt 0) { exit 1 }",
        "    exit 0",
        "} catch {",
        "    [Console]::Error.WriteLine($_.ToString())",
        "    exit 3",
        "}",
    ])
    return "\n".join(lines)


def run(exercise, reference_path=None, full_name_filter=None, simulate_interrupt=False):
    exercise = exercise.resolve()
    paths = resolve_paths(exercise)
    solution_rel, solution_path = paths["solution"]
    test_rel, _ = paths["test"]
    _, example_path = paths["example"]
    # Include the configured solution and tests as learner-owned files. Their
    # hashes are reported so callers can prove each scenario left them intact.
    learner_hashes_before = {
        role: sha256(paths[role][1]) for role in ("solution", "test")
    }
    chosen_reference = Path(reference_path).resolve() if reference_path else example_path
    if not chosen_reference.is_file():
        raise RunnerError(f"reference file does not exist: {chosen_reference}")

    with tempfile.TemporaryDirectory(prefix="r09-t049-") as temporary:
        temporary_exercise = Path(temporary) / "prime-factors"
        shutil.copytree(exercise, temporary_exercise)
        shutil.copyfile(chosen_reference, temporary_exercise / solution_rel)
        if simulate_interrupt:
            raise KeyboardInterrupt
        process = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-Command",
             powershell_command(test_rel, full_name_filter)],
            cwd=temporary_exercise,
            capture_output=True,
            text=True,
            timeout=300,
        )
        marker_line = next(
            (line[len(RESULT_MARKER):] for line in process.stdout.splitlines()
             if line.startswith(RESULT_MARKER)),
            None,
        )
        try:
            child_result = json.loads(marker_line) if marker_line else None
        except json.JSONDecodeError:
            child_result = None
        if child_result is None:
            outcome = "child-error"
        elif child_result["total"] == 0:
            outcome = "zero-tests" if process.returncode == 2 else "child-error"
        elif child_result["failed"] > 0:
            outcome = "failed-tests" if process.returncode != 0 else "child-error"
        elif child_result["passed"] != child_result["total"]:
            outcome = "child-error"
        elif process.returncode != 0:
            outcome = "child-error"
        else:
            outcome = "passed"

    learner_hashes_after = {
        role: sha256(paths[role][1]) for role in ("solution", "test")
    }
    summary = {
        "status": outcome,
        "child_returncode": process.returncode,
        "total": child_result["total"] if child_result else None,
        "discovered": child_result["discovered"] if child_result else None,
        "not_run": child_result["not_run"] if child_result else None,
        "passed": child_result["passed"] if child_result else None,
        "failed": child_result["failed"] if child_result else None,
        "passed_names": child_result["passed_names"] if child_result else [],
        "failed_names": child_result["failed_names"] if child_result else [],
        "stdout": process.stdout,
        "stderr": process.stderr,
        "learner_hashes_before": learner_hashes_before,
        "learner_hashes_after": learner_hashes_after,
    }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exercise-dir", type=Path, default=DEFAULT_EXERCISE)
    parser.add_argument("--reference-path", type=Path,
                        help="override the configured reference (used to validate failures)")
    parser.add_argument("--full-name-filter", help="Pester full-name filter; may select zero tests")
    parser.add_argument("--simulate-interrupt", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        summary = run(args.exercise_dir, args.reference_path,
                      args.full_name_filter, args.simulate_interrupt)
    except KeyboardInterrupt:
        summary = {"status": "interrupted", "child_returncode": None,
                   "total": None, "discovered": None, "not_run": None,
                   "passed": None, "failed": None}
        print(f"{RESULT_MARKER}{json.dumps(summary, separators=(',', ':'))}", flush=True)
        return 130
    except (OSError, ValueError, RunnerError, subprocess.TimeoutExpired) as error:
        summary = {"status": "runner-error", "error": str(error),
                   "child_returncode": None, "total": None, "discovered": None,
                   "not_run": None, "passed": None, "failed": None}
        print(f"{RESULT_MARKER}{json.dumps(summary, separators=(',', ':'))}", flush=True)
        print(f"Runner error: {error}", file=sys.stderr)
        return 3
    print(f"{RESULT_MARKER}{json.dumps(summary, separators=(',', ':'))}", flush=True)
    print(f"Prime Factors: {summary['total']} executed cases, {summary['passed']} passed, "
          f"{summary['failed']} failed ({summary['status']}).")
    if summary["status"] == "passed":
        return 0
    if summary["status"] == "zero-tests":
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
