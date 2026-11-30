#!/usr/bin/env python3
"""Validate the Space Age exercise file map and its enabled Pester cases.

Run from the repository root with:
    python3 work/R09-T048/check.py

The reference is substituted only in a temporary copy. The checked-in learner
solution must remain an unresolved stub.
"""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXERCISE = ROOT / "exercises/practice/space-age"
CONFIG = EXERCISE / ".meta/config.json"
TESTS_TOML = EXERCISE / ".meta/tests.toml"
TIMEOUT = 120

EXPECTED_CASES = {
    "age on Earth",
    "age on Mercury",
    "age on Venus",
    "age on Mars",
    "age on Jupiter",
    "age on Saturn",
    "age on Uranus",
    "age on Neptune",
    "invalid planet causes error",
}
EXPECTED_PESTER_COUNT = 10  # Includes the default-to-Earth test absent from tests.toml.
FAILURES = []


def check(condition, message):
    print(("PASS  " if condition else "FAIL  ") + message)
    if not condition:
        FAILURES.append(message)


def run_pester(exercise_dir, test_path):
    command = (
        "Import-Module Pester -ErrorAction Stop; "
        f"$result = Invoke-Pester -Path './{test_path}' -PassThru -Output None; "
        "'@@RESULT@@' + (@{Total=$result.TotalCount; Passed=$result.PassedCount; "
        "Failed=$result.FailedCount; PassedNames=@($result.Passed | "
        "ForEach-Object { $_.Name })} | ConvertTo-Json -Compress)"
    )
    try:
        process = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
            cwd=exercise_dir,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as error:
        return None, None, str(error)
    marker = next(
        (line[len("@@RESULT@@"):] for line in process.stdout.splitlines()
         if line.startswith("@@RESULT@@")),
        None,
    )
    try:
        result = json.loads(marker) if marker else None
    except json.JSONDecodeError:
        result = None
    return process, result, None


def declared_paths(config, exercise_dir=EXERCISE):
    roles = config.get("files")
    if not isinstance(roles, dict):
        raise ValueError("config.json must contain a 'files' object")
    for role in ("solution", "test", "example"):
        values = roles.get(role)
        if not isinstance(values, list) or len(values) != 1 or not isinstance(values[0], str):
            raise ValueError(f"files.{role} must contain exactly one relative path")
        relative = Path(values[0])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"files.{role} must stay inside the exercise directory")
        resolved = (exercise_dir / relative).resolve()
        if not resolved.is_relative_to(exercise_dir.resolve()):
            raise ValueError(f"files.{role} resolves outside the exercise directory")
        if not resolved.is_file():
            raise ValueError(f"files.{role} points to missing file: {values[0]}")
        yield role, values[0]


def check_invalid_path_fixtures(temporary):
    """Confirm malformed path maps are rejected for the expected role/reason."""
    base = json.loads(CONFIG.read_text(encoding="utf-8"))
    fixtures = [
        ("missing-reference", "example", "missing file"),
        ("missing-test", "test", "missing file"),
        ("outside-exercise", "test", "stay inside the exercise directory"),
    ]
    for name, role, reason in fixtures:
        root = temporary / name
        root.mkdir()
        config = json.loads(json.dumps(base))
        if name == "outside-exercise":
            for other_role in ("solution", "example"):
                relative = Path(config["files"][other_role][0])
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture\n", encoding="utf-8")
            config["files"][role] = ["../outside.tests.ps1"]
        else:
            # Supply every unrelated declared file so the intended bad path is
            # the first failure reported by the validator.
            for other_role in ("solution", "test", "example"):
                if other_role == role:
                    continue
                relative = Path(config["files"][other_role][0])
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture\n", encoding="utf-8")
            config["files"][role] = [f"missing-{role}.ps1"]
        try:
            list(declared_paths(config, root))
        except ValueError as error:
            message = str(error)
            check(f"files.{role}" in message and reason in message,
                  f"{name} fixture rejected for files.{role}: {message}")
        else:
            check(False, f"{name} fixture rejected for files.{role}")


def main():
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        paths = dict(declared_paths(config))
    except (OSError, json.JSONDecodeError, ValueError) as error:
        check(False, f"configuration file map is valid: {error}")
        return 1
    check(True, "solution, test, and example paths are declared and exist")

    required_supporting = [
        EXERCISE / ".meta/tests.toml",
        EXERCISE / ".docs/instructions.md",
        EXERCISE / paths["solution"],
    ]
    for path in required_supporting:
        check(path.is_file(), f"required exercise file exists: {path.relative_to(ROOT)}")
    if any(not path.is_file() for path in required_supporting):
        return 1

    try:
        descriptions = tomllib.loads(TESTS_TOML.read_text(encoding="utf-8"))
        actual_cases = {entry.get("description") for entry in descriptions.values()}
        check(actual_cases == EXPECTED_CASES,
              "tests.toml describes all nine enabled cases and no unexpected cases")
    except (OSError, tomllib.TOMLDecodeError) as error:
        check(False, f"tests.toml parses: {error}")
        return 1

    solution = EXERCISE / paths["solution"]
    original_hash = hashlib.sha256(solution.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix="space-age-check-") as temporary:
        temporary = Path(temporary)
        check_invalid_path_fixtures(temporary)
        reference_dir = temporary / "reference"
        shutil.copytree(EXERCISE, reference_dir)
        shutil.copyfile(reference_dir / paths["example"], reference_dir / paths["solution"])
        process, result, error = run_pester(reference_dir, paths["test"])
        check(error is None, f"reference test process launched ({error or 'ok'})")
        if process:
            check(process.returncode == 0, f"reference test process exited 0 (got {process.returncode})")
            check(result is not None, "reference test process returned a result")
            if result:
                check(result["Total"] == EXPECTED_PESTER_COUNT,
                      f"reference ran all {EXPECTED_PESTER_COUNT} Pester cases (ran {result['Total']})")
                check(result["Passed"] == EXPECTED_PESTER_COUNT,
                      f"reference passed all Pester cases (passed {result['Passed']})")
                check(result["Failed"] == 0, f"reference has no failed cases (got {result['Failed']})")

        stub_dir = temporary / "stub"
        shutil.copytree(EXERCISE, stub_dir)
        process, result, error = run_pester(stub_dir, paths["test"])
        check(error is None, f"learner stub test process launched ({error or 'ok'})")
        if process:
            check(result is not None and result["Total"] > 0 and result["Failed"] > 0,
                  "learner stub remains unsolved (at least one test fails)")

    check(hashlib.sha256(solution.read_bytes()).hexdigest() == original_hash,
          "checked-in learner solution is unchanged")
    print(f"\nEvidence: reference and stub runs completed in a temporary directory.")
    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed.")
        return 1
    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
