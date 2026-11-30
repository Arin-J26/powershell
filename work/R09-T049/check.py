#!/usr/bin/env python3
"""Verify the R09-T049 isolated Prime Factors Pester runner."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXERCISE = ROOT / "exercises/practice/prime-factors"
RUNNER = ROOT / "tools/course_checks/r09-t049.py"
RESULTS = HERE / "results.json"
EXPECTED_DESCRIPTIONS = {
    "no factors", "prime number", "another prime number", "square of a prime",
    "product of first prime", "cube of a prime", "product of second prime",
    "product of third prime", "product of first and second prime",
    "product of primes and non-primes", "product of primes",
    "factors include a large prime",
}
EXPECTED_TOTAL = len(EXPECTED_DESCRIPTIONS)
NAMED_CASES = ["Test Invoke-PrimeFactors.ps1", "no factors", "prime number"]
MARKER = "@@R09_T049_RESULT@@"
failures = []


def record(condition, message):
    print(("PASS  " if condition else "FAIL  ") + message)
    if not condition:
        failures.append(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def learner_paths():
    config = json.loads((EXERCISE / ".meta/config.json").read_text(encoding="utf-8"))
    return {role: EXERCISE / values[0] for role, values in config["files"].items()
            if role in ("solution", "test")}


def run_scenario(name, arguments, expected_status, expected_code,
                 expected_pester_code, scratch, scenario_input=None):
    hashes_before = {role: sha(path) for role, path in learner_paths().items()}
    before_temp = set(scratch.iterdir())
    environment = os.environ.copy()
    environment["TMPDIR"] = str(scratch)
    command = [sys.executable, str(RUNNER), *arguments]
    try:
        child = subprocess.run(command, cwd=ROOT, env=environment, capture_output=True,
                               text=True, timeout=360)
    except subprocess.TimeoutExpired as error:
        hashes_after = {role: sha(path) for role, path in learner_paths().items()}
        record(False, f"{name}: runner timed out")
        entries_after = set(scratch.iterdir())
        record(hashes_before == hashes_after,
               f"{name}: learner solution and test hashes unchanged after timeout")
        record(entries_after == before_temp,
               f"{name}: temporary directories cleaned up after timeout")
        return {"name": name, "input": scenario_input or {},
                "command": command, "status": "timeout",
                "expected_status": expected_status, "expected_exit_code": expected_code,
                "expected_pester_exit_code": expected_pester_code,
                "actual_exit_code": None, "stdout": error.stdout, "stderr": error.stderr,
                "hashes_before": hashes_before, "hashes_after": hashes_after,
                "temporary_entries_before": sorted(str(x.name) for x in before_temp),
                "temporary_entries_after": sorted(str(x.name) for x in entries_after)}

    marker = next((line[len(MARKER):] for line in child.stdout.splitlines()
                   if line.startswith(MARKER)), None)
    try:
        result = json.loads(marker) if marker else None
    except json.JSONDecodeError:
        result = None
    hashes_after = {role: sha(path) for role, path in learner_paths().items()}
    entries_after = set(scratch.iterdir())
    actual_status = result.get("status") if result else None
    record(actual_status == expected_status,
           f"{name}: expected status {expected_status}, got {actual_status}")
    record(child.returncode == expected_code,
           f"{name}: expected runner exit {expected_code}, got {child.returncode}")
    actual_pester_code = result.get("child_returncode") if result else None
    record(actual_pester_code == expected_pester_code,
           f"{name}: expected Pester child exit {expected_pester_code}, got {actual_pester_code}")
    record(hashes_before == hashes_after,
           f"{name}: learner solution and test hashes unchanged")
    record(entries_after == before_temp,
           f"{name}: temporary directories cleaned up")
    return {
        "name": name,
        "input": scenario_input or {},
        "command": command,
        "expected_status": expected_status,
        "actual_status": actual_status,
        "expected_exit_code": expected_code,
        "actual_exit_code": child.returncode,
        "expected_pester_exit_code": expected_pester_code,
        "actual_pester_exit_code": actual_pester_code,
        "total": result.get("total") if result else None,
        "discovered": result.get("discovered") if result else None,
        "not_run": result.get("not_run") if result else None,
        "passed": result.get("passed") if result else None,
        "failed": result.get("failed") if result else None,
        "passed_names": result.get("passed_names", []) if result else [],
        "failed_names": result.get("failed_names", []) if result else [],
        "stdout": child.stdout,
        "stderr": child.stderr,
        "hashes_before": hashes_before,
        "hashes_after": hashes_after,
        "temporary_entries_before": sorted(str(x.name) for x in before_temp),
        "temporary_entries_after": sorted(str(x.name) for x in entries_after),
    }


def main():
    result_document = {
        "task": "R09-T049",
        "time": datetime.now(timezone.utc).isoformat(),
        "tools": {},
        "expectations": {"reference_total": EXPECTED_TOTAL,
                         "named_cases": NAMED_CASES},
        "runs": [],
        "failures": failures,
    }
    try:
        psv = subprocess.run(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command",
         "Import-Module Pester -ErrorAction Stop; "
         "@{ PowerShell = $PSVersionTable.PSVersion.ToString(); "
         "Pester = (Get-Module Pester -ListAvailable | Sort-Object Version -Descending | "
         "Select-Object -First 1).Version.ToString() } | ConvertTo-Json -Compress"],
        capture_output=True, text=True, timeout=30,
        )
        result_document["tools"]["pwsh_pester_exit_code"] = psv.returncode
        if psv.returncode == 0:
            try:
                result_document["tools"].update(json.loads(psv.stdout.strip().splitlines()[-1]))
            except (json.JSONDecodeError, IndexError):
                record(False, "PowerShell/Pester version query returned JSON")
        else:
            record(False, f"PowerShell/Pester version query failed: {psv.stderr.strip()}")
    except (OSError, subprocess.TimeoutExpired) as error:
        result_document["tools"]["version_query_error"] = str(error)
        record(False, f"PowerShell/Pester version query failed: {error}")
    result_document["tools"]["python"] = sys.version.split()[0]

    try:
        import tomllib
        toml = tomllib.loads((EXERCISE / ".meta/tests.toml").read_text(encoding="utf-8"))
        descriptions = {entry.get("description") for entry in toml.values()}
        record(descriptions == EXPECTED_DESCRIPTIONS,
               "tests.toml contains the expected 12 generated case descriptions")
    except (OSError, ValueError) as error:
        record(False, f"tests.toml could not be checked: {error}")

    test_source = (EXERCISE / "PrimeFactors.tests.ps1").read_text(encoding="utf-8")
    for name in NAMED_CASES:
        record(name in test_source, f"named enabled case is present: {name}")

    with tempfile.TemporaryDirectory(prefix="r09-t049-check-") as temp:
        scratch = Path(temp) / "runner-temp"
        scratch.mkdir()
        failing_reference = Path(temp) / "FailingPrimeFactors.ps1"
        failing_reference.write_text(
            'Function Invoke-PrimeFactors() { throw "deliberate reference failure" }\n',
            encoding="utf-8",
        )
        result_document["runs"].append(run_scenario(
            "real-reference", [], "passed", 0, 0, scratch,
            {"reference": "configured .meta/PrimeFactors.example.ps1"}))
        real_run = result_document["runs"][-1]
        record(real_run.get("total") == EXPECTED_TOTAL and
               real_run.get("passed") == EXPECTED_TOTAL and real_run.get("failed") == 0,
               f"real reference passed all {EXPECTED_TOTAL} enabled cases")
        passed_names = set(real_run.get("passed_names", []))
        record({"no factors", "prime number"}.issubset(passed_names),
               "named Pester cases passed: no factors and prime number")
        result_document["runs"].append(run_scenario(
            "deliberately-failing-reference",
            ["--reference-path", str(failing_reference)], "failed-tests", 1, 1, scratch,
            {"reference_source": failing_reference.read_text(encoding="utf-8")}))
        failing_run = result_document["runs"][-1]
        record(failing_run.get("total") == EXPECTED_TOTAL and
               failing_run.get("failed", 0) > 0,
               "failing reference reports executed cases and assertion failures")
        result_document["runs"].append(run_scenario(
            "empty-test-selection", ["--full-name-filter", "R09_T049_NO_MATCH"],
            "zero-tests", 2, 2, scratch,
            {"full_name_filter": "R09_T049_NO_MATCH"}))
        empty_run = result_document["runs"][-1]
        record(empty_run.get("total") == 0 and empty_run.get("discovered") == EXPECTED_TOTAL,
               "empty test selection is detected as a zero-test run")
        result_document["runs"].append(run_scenario(
            "interrupted-run", ["--simulate-interrupt"], "interrupted", 130, None, scratch,
            {"interrupt_point": "after temporary copy, before Pester invocation"}))

    # The evidence must capture checks added after the initial metadata.
    result_document["failures"] = failures
    RESULTS.write_text(json.dumps(result_document, indent=2) + "\n", encoding="utf-8")
    print(f"\nEvidence written to {RESULTS}")
    if failures:
        print(f"\n{len(failures)} check(s) failed")
        return 1
    print("\nAll checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
