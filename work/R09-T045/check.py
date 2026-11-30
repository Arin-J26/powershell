#!/usr/bin/env python3
"""Verify Darts reference implementation, untouched learner stub, and operation counts."""

from __future__ import annotations

import hashlib
import json
import math
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


REQUIRED_PASSED_CASES = ("Missed target", "On the outer circle")
REQUIRED_DESCRIBE_NAME = "Test Invoke-Darts.ps1"

# At least 12 inputs covering inner, middle, outer, miss, and exact boundaries 1, 5, 10.
DIRECT_TEST_INPUTS: list[tuple[float, float]] = [
    (0.0, 0.0),      # inner: exact centre
    (-0.1, -0.1),    # inner: near centre
    (0.7, 0.7),      # inner: just within inner circle
    (0.0, -1.0),     # inner boundary: exact radius 1
    (1.0, 0.0),      # inner boundary: exact radius 1
    (0.6, 0.8),      # inner boundary: exact radius 1 (3-4-5 scaled)
    (0.8, -0.8),     # middle: just outside inner circle
    (0.5, -4.0),     # middle: asymmetric interior
    (-5.0, 0.0),     # middle boundary: exact radius 5
    (3.0, 4.0),      # middle boundary: exact radius 5 (3-4-5)
    (-3.6, -3.6),    # outer: just outside middle circle
    (-7.0, 7.0),     # outer: just within outer circle
    (0.0, 10.0),     # outer boundary: exact radius 10
    (6.0, -8.0),     # outer boundary: exact radius 10 (6-8-10)
    (7.1, -7.1),     # miss: just outside outer circle
    (-9.0, 9.0),     # miss: outside target
]


def sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a subprocess and return the completed process."""
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )


def expected_score_and_branch(x: float, y: float) -> tuple[float, str, int]:
    """Independently compute distance, branch name, and expected score."""
    distance = math.hypot(x, y)
    if distance <= 1.0:
        return distance, "inner", 10
    if distance <= 5.0:
        return distance, "middle", 5
    if distance <= 10.0:
        return distance, "outer", 1
    return distance, "miss", 0


def model_operations(branch: str) -> dict[str, int]:
    """Model executed operations in Darts.example.ps1 for a given branch.

    Darts.example.ps1 computes:
        [Math]::Sqrt([Math]::pow($X, 2) + [Math]::pow($Y, 2))
    which executes 2 pow calls, 1 addition, and 1 sqrt (4 distance ops),
    followed by a switch statement with sequential -le checks and early return:
        inner  (<= 1) : 1 comparison  -> 5 total ops
        middle (<= 5) : 2 comparisons -> 6 total ops
        outer  (<= 10): 3 comparisons -> 7 total ops
        miss   (default): 3 comparisons -> 7 total ops
    """
    comparisons_by_branch = {
        "inner": 1,
        "middle": 2,
        "outer": 3,
        "miss": 3,
    }
    if branch not in comparisons_by_branch:
        raise ValueError(f"Unknown branch: {branch}")

    pow_ops = 2
    add_ops = 1
    sqrt_ops = 1
    distance_ops = pow_ops + add_ops + sqrt_ops
    comparisons = comparisons_by_branch[branch]
    return {
        "pow": pow_ops,
        "add": add_ops,
        "sqrt": sqrt_ops,
        "distance_ops": distance_ops,
        "comparisons": comparisons,
        "total_ops": distance_ops + comparisons,
    }


def extract_marked_json(stdout: str, marker: str) -> Any:
    """Extract JSON text printed immediately after a marker line."""
    lines = stdout.splitlines()
    for idx, line in enumerate(lines):
        if line.strip() == marker:
            payload = "\n".join(lines[idx + 1 :]).strip()
            if not payload:
                raise RuntimeError(f"No JSON payload found after marker {marker}")
            return json.loads(payload)
    raise RuntimeError(f"Marker {marker} not found in output:\n{stdout}")


def run_pester_in_copy(work_dir: Path, test_rel_path: str) -> dict[str, Any]:
    """Run Invoke-Pester in a copied exercise directory and return parsed counts and tests."""
    marker = "__PESTER_JSON__"
    ps_test_path = f"./{test_rel_path}".replace("'", "''")
    ps_command = (
        "$ErrorActionPreference = 'Stop'; "
        f"$r = Invoke-Pester -Path '{ps_test_path}' -PassThru -Output None; "
        "$tests = @($r.Tests | ForEach-Object { "
        "[PSCustomObject]@{ "
        "name = [string]$_.Name; "
        "expanded_name = [string]$_.ExpandedName; "
        "expanded_path = [string]($_.Path -join '.'); "
        "block_name = [string]$_.Block.Name; "
        "result = [string]$_.Result "
        "} }); "
        "$summary = [PSCustomObject]@{ "
        "passed_count = [int]$r.PassedCount; "
        "failed_count = [int]$r.FailedCount; "
        "skipped_count = [int]$r.SkippedCount; "
        "total_count = [int]$r.TotalCount; "
        "result = [string]$r.Result; "
        "tests = $tests "
        "}; "
        f"Write-Output '{marker}'; "
        "$summary | ConvertTo-Json -Depth 5 -Compress"
    )
    proc = run_cmd(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", ps_command],
        cwd=work_dir,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"pwsh Invoke-Pester failed with exit code {proc.returncode}:\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
    data = extract_marked_json(proc.stdout, marker)
    if isinstance(data.get("tests"), dict):
        data["tests"] = [data["tests"]]
    return data


def run_direct_inputs_in_copy(
    work_dir: Path,
    solution_rel_path: str,
    inputs: list[tuple[float, float]],
) -> list[int]:
    """Dot-source the copied reference solution and invoke Invoke-Darts on each input."""
    marker = "__DIRECT_JSON__"
    ps_solution_path = f"./{solution_rel_path}".replace("'", "''")
    cases_json = json.dumps([{"x": x, "y": y} for x, y in inputs])
    ps_command = (
        "$ErrorActionPreference = 'Stop'; "
        f". '{ps_solution_path}'; "
        f"$cases = '{cases_json}' | ConvertFrom-Json; "
        "$scores = @($cases | ForEach-Object { "
        "[int](Invoke-Darts -X ([double]$_.x) -Y ([double]$_.y)) "
        "}); "
        f"Write-Output '{marker}'; "
        "$scores | ConvertTo-Json -Compress"
    )
    proc = run_cmd(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", ps_command],
        cwd=work_dir,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Direct Invoke-Darts execution failed with exit code {proc.returncode}:\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
    scores = extract_marked_json(proc.stdout, marker)
    if isinstance(scores, int):
        scores = [scores]
    if not isinstance(scores, list) or len(scores) != len(inputs):
        raise RuntimeError(
            f"Expected {len(inputs)} scores from Invoke-Darts, got: {scores!r}"
        )
    return [int(score) for score in scores]


def get_tool_versions(repo_root: Path) -> dict[str, str]:
    """Query python, git, pwsh, and Pester versions via subprocesses."""
    git_proc = run_cmd(["git", "--version"], cwd=repo_root)
    if git_proc.returncode != 0:
        raise RuntimeError(f"git --version failed: {git_proc.stderr}")

    pwsh_cmd = (
        "$ErrorActionPreference = 'Stop'; "
        "$pester = Get-Module -ListAvailable Pester | "
        "Sort-Object Version -Descending | Select-Object -First 1; "
        "if (-not $pester) { throw 'Pester module not found' }; "
        "[PSCustomObject]@{ "
        "pwsh = $PSVersionTable.PSVersion.ToString(); "
        "pester = $pester.Version.ToString() "
        "} | ConvertTo-Json -Compress"
    )
    pwsh_proc = run_cmd(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", pwsh_cmd],
        cwd=repo_root,
    )
    if pwsh_proc.returncode != 0:
        raise RuntimeError(
            f"pwsh version query failed with exit code {pwsh_proc.returncode}:\n"
            f"stdout: {pwsh_proc.stdout}\nstderr: {pwsh_proc.stderr}"
        )
    pwsh_info = json.loads(pwsh_proc.stdout.strip())
    return {
        "python": platform.python_version(),
        "git": git_proc.stdout.strip(),
        "pwsh": str(pwsh_info["pwsh"]),
        "pester": str(pwsh_info["pester"]),
    }


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    exercise_dir = repo_root / "exercises" / "practice" / "darts"
    config_path = exercise_dir / ".meta" / "config.json"
    results_path = Path(__file__).resolve().parent / "results.json"

    if not config_path.is_file():
        print(f"FAIL: missing config file: {config_path}", file=sys.stderr)
        return 1

    config = json.loads(config_path.read_text(encoding="utf-8"))
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

    real_solution_path = exercise_dir / solution_rel
    real_test_path = exercise_dir / test_rel
    real_example_path = exercise_dir / example_rel

    for p in (real_solution_path, real_test_path, real_example_path):
        if not p.is_file():
            print(f"FAIL: resolved exercise file missing: {p}", file=sys.stderr)
            return 1

    stub_hash_before = sha256_file(real_solution_path)
    executed_pester = 0
    executed_direct = 0

    try:
        tool_versions = get_tool_versions(repo_root)

        # 1. Run Pester and direct input verification against the reference in a temp copy.
        with tempfile.TemporaryDirectory(prefix="darts_ref_") as ref_tmp:
            ref_copy = Path(ref_tmp) / "darts"
            shutil.copytree(exercise_dir, ref_copy)
            shutil.copy2(ref_copy / example_rel, ref_copy / solution_rel)

            ref_pester = run_pester_in_copy(ref_copy, test_rel)
            total_count = int(ref_pester["total_count"])
            executed_pester = total_count
            passed_count = int(ref_pester["passed_count"])
            failed_count = int(ref_pester["failed_count"])
            tests = ref_pester.get("tests", [])

            if total_count == 0:
                raise RuntimeError("Pester ran 0 tests against reference (TotalCount == 0).")
            if failed_count > 0:
                failed_names = [t["name"] for t in tests if t.get("result") != "Passed"]
                raise RuntimeError(
                    f"Reference Pester run had {failed_count} failure(s): {failed_names}"
                )
            if passed_count != total_count:
                raise RuntimeError(
                    f"Expected all {total_count} tests to pass, got PassedCount={passed_count}."
                )

            passed_names = {
                t["name"] for t in tests if t.get("result") == "Passed"
            }
            for required_case in REQUIRED_PASSED_CASES:
                if required_case not in passed_names:
                    raise RuntimeError(
                        f"Required test case {required_case!r} was not among passed tests."
                    )

            if not any(
                REQUIRED_DESCRIBE_NAME in (
                    t.get("expanded_path", ""),
                    t.get("block_name", ""),
                )
                or REQUIRED_DESCRIBE_NAME in t.get("expanded_name", "")
                for t in tests
            ):
                raise RuntimeError(
                    f"Required Describe block {REQUIRED_DESCRIBE_NAME!r} not found in tests."
                )

            # Direct calls on >= 12 inputs; assert correctness BEFORE recording cost model.
            actual_scores = run_direct_inputs_in_copy(
                ref_copy, solution_rel, DIRECT_TEST_INPUTS
            )
            executed_direct = len(actual_scores)
            direct_records: list[dict[str, Any]] = []
            for (x, y), actual in zip(DIRECT_TEST_INPUTS, actual_scores):
                distance, branch, expected = expected_score_and_branch(x, y)
                if actual != expected:
                    raise RuntimeError(
                        f"Correctness mismatch at ({x}, {y}): "
                        f"expected {expected}, got {actual}"
                    )
                ops = model_operations(branch)
                direct_records.append(
                    {
                        "x": x,
                        "y": y,
                        "distance": distance,
                        "branch": branch,
                        "expected": expected,
                        "actual": actual,
                        "match": True,
                        "operation_counts": ops,
                    }
                )

        # 2. Run Pester against the untouched learner stub in a second temp copy.
        with tempfile.TemporaryDirectory(prefix="darts_stub_") as stub_tmp:
            stub_copy = Path(stub_tmp) / "darts"
            shutil.copytree(exercise_dir, stub_copy)

            stub_pester = run_pester_in_copy(stub_copy, test_rel)
            stub_total = int(stub_pester["total_count"])
            stub_passed = int(stub_pester["passed_count"])
            stub_failed = int(stub_pester["failed_count"])

            if stub_total == 0:
                raise RuntimeError("Stub Pester run reported TotalCount == 0.")
            if stub_failed == 0 or stub_passed > 0:
                raise RuntimeError(
                    f"Expected untouched learner stub to fail all tests, "
                    f"got PassedCount={stub_passed}, FailedCount={stub_failed}."
                )

        # 3. Verify the real learner stub file was never modified.
        stub_hash_after = sha256_file(real_solution_path)
        if stub_hash_after != stub_hash_before:
            raise RuntimeError(
                "Real learner stub file hash changed during verification!"
            )

        branch_model = {
            branch: {
                "condition": cond,
                "score": score,
                **model_operations(branch),
            }
            for branch, cond, score in (
                ("inner", "distance <= 1", 10),
                ("middle", "1 < distance <= 5", 5),
                ("outer", "5 < distance <= 10", 1),
                ("miss", "distance > 10 (default)", 0),
            )
        }

        results_payload = {
            "exercise": "darts",
            "resolved_paths": {
                "solution": solution_rel,
                "test": test_rel,
                "example": example_rel,
            },
            "tool_versions": tool_versions,
            "pester_reference": {
                "total_count": total_count,
                "passed_count": passed_count,
                "failed_count": failed_count,
                "skipped_count": int(ref_pester["skipped_count"]),
                "tests": tests,
            },
            "pester_stub": {
                "total_count": stub_total,
                "passed_count": stub_passed,
                "failed_count": stub_failed,
                "skipped_count": int(stub_pester["skipped_count"]),
                "stub_unsolved": True,
            },
            "stub_hash_sha256_before": stub_hash_before,
            "stub_hash_sha256_after": stub_hash_after,
            "stub_unchanged": True,
            "direct_checks_count": len(direct_records),
            "direct_checks": direct_records,
            "operation_model": {
                "complexity": "O(1)",
                "worst_case_total_ops": max(
                    info["total_ops"] for info in branch_model.values()
                ),
                "branches": branch_model,
            },
            "status": "PASS",
        }
        results_path.write_text(
            json.dumps(results_payload, indent=2) + "\n", encoding="utf-8"
        )

    except Exception as exc:
        print(
            f"Executed Pester test cases: {executed_pester} | "
            f"Executed direct cases: {executed_direct} | FAIL: {exc}",
            file=sys.stderr,
        )
        return 1

    print(
        f"Executed Pester test cases: {total_count} "
        f"(Passed: {passed_count}, Failed: {failed_count}) | "
        f"Executed direct cases: {len(direct_records)} | "
        f"Stub unsolved: Failed {stub_failed}/{stub_total} | PASS"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
