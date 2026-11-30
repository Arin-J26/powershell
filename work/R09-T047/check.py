#!/usr/bin/env python3
"""R09-T047 check: nth-prime PowerShell hint (explicit `return` vs leaked pipeline output).

Place at: work/R09-T047/check.py   Run from repo root: python3 work/R09-T047/check.py
Exits non-zero if any assertion fails.

It verifies:
  * the reference passes the enabled tests in a temp copy, learner stub stays unsolved
  * exercises/practice/nth-prime/.docs/hints.md exists, links the language reference,
    contains no solution listing, and its ```powershell blocks run and print exactly
    the documented output
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]                      # repo root (work/R09-T047/ -> root)
EX = ROOT / "exercises/practice/nth-prime"
CONFIG = EX / ".meta/config.json"
HINTS = EX / ".docs/hints.md"
TIMEOUT = 3600                              # big-prime test (n=10001) is slow in PowerShell

# Executable ```powershell blocks expected in hints.md, with the stdout lines each must print.
EXPECTED_BLOCKS = [
    ["Int32", "False"],     # explicit return -> one scalar
    ["0,1,3", "True"],      # leaked .Add() output -> array
]
REFERENCE_LINK = ("learn.microsoft.com/en-us/powershell/module/"
                  "microsoft.powershell.core/about/about_return")
# Text that would indicate a solution listing leaked into the hint.
FORBIDDEN = ["$primes", "% $j", "-lt $Number", "isPrime", "[Int64]$Number"]

failures = []


def check(cond, msg):
    print(("PASS  " if cond else "FAIL  ") + msg)
    if not cond:
        failures.append(msg)


def pwsh(command, cwd):
    return subprocess.run(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
        cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT,
    )


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_pester(exercise_dir, test_file):
    cmd = (
        "Import-Module Pester; "
        f"$r = Invoke-Pester -Path './{test_file}' -PassThru -Output Detailed; "
        "'@@RESULT@@' + (@{Total=$r.TotalCount; Passed=$r.PassedCount; Failed=$r.FailedCount; "
        "PassedNames=@($r.Passed | ForEach-Object { $_.Name })} | ConvertTo-Json -Compress)"
    )
    p = pwsh(cmd, exercise_dir)
    line = next((l for l in p.stdout.splitlines() if l.startswith("@@RESULT@@")), None)
    result = json.loads(line[len("@@RESULT@@"):]) if line else None
    return p, result


def main():
    cfg = json.loads(CONFIG.read_text())
    solution_rel = cfg["files"]["solution"][0]
    test_rel = cfg["files"]["test"][0]
    example_rel = cfg["files"]["example"][0]
    solution_path = EX / solution_rel
    before = sha(solution_path)

    evidence = {"task": "R09-T047", "time": datetime.now(timezone.utc).isoformat(),
                "paths": {"solution": solution_rel, "test": test_rel, "example": example_rel,
                          "hints": str(HINTS.relative_to(ROOT))}}

    # --- tool versions
    v = pwsh("$PSVersionTable.PSVersion.ToString(); "
             "(Get-Module Pester -ListAvailable | Sort-Object Version -Descending | "
             "Select-Object -First 1).Version.ToString()", ROOT)
    check(v.returncode == 0, "pwsh runs and Pester is installed")
    ver = v.stdout.split()
    evidence["tool_versions"] = {"pwsh": ver[0] if ver else None,
                                 "pester": ver[1] if len(ver) > 1 else None,
                                 "python": sys.version.split()[0]}

    with tempfile.TemporaryDirectory() as tmp:
        # --- 1. reference substituted ONLY in a temp copy (dotfiles included)
        ref_dir = Path(tmp) / "ref"
        shutil.copytree(EX, ref_dir)
        shutil.copyfile(ref_dir / example_rel, ref_dir / solution_rel)
        p, res = run_pester(ref_dir, test_rel)
        check(p.returncode == 0, f"reference run child exit code 0 (got {p.returncode})")
        check(res is not None, "reference run produced a result object")
        if res:
            check(res["Total"] > 0, f"executed test count > 0 (executed {res['Total']})")
            check(res["Failed"] == 0, f"FailedCount == 0 (got {res['Failed']})")
            for name in ("first prime", "second prime"):
                check(name in res["PassedNames"], f"named case passed against reference: {name!r}")
            print(f"INFO  reference: executed={res['Total']} passed={res['Passed']} failed={res['Failed']}")
        evidence["reference_run"] = res

        # --- 2. learner stub must still be unsolved (tests fail on untouched copy)
        stub_dir = Path(tmp) / "stub"
        shutil.copytree(EX, stub_dir)
        _, sres = run_pester(stub_dir, test_rel)
        check(sres is not None and sres["Total"] > 0 and sres["Failed"] > 0,
              "learner stub still unsolved (tests fail on untouched stub)")
        evidence["stub_run"] = sres

        # --- 3. hints.md: exists, links reference, no solution listing, examples execute
        check(HINTS.is_file(), f"{HINTS.relative_to(ROOT)} exists")
        if HINTS.is_file():
            text = HINTS.read_text()
            check(REFERENCE_LINK in text, "hints.md links the about_return language reference")
            check("return $" in text or "return" in text, "hints.md mentions the return construct")
            for bad in FORBIDDEN:
                check(bad not in text, f"hints.md has no solution fragment {bad!r}")

            blocks = re.findall(r"```powershell\n(.*?)```", text, flags=re.DOTALL)
            check(len(blocks) == len(EXPECTED_BLOCKS),
                  f"hints.md has {len(EXPECTED_BLOCKS)} executable powershell blocks (found {len(blocks)})")
            evidence["micro_examples"] = []
            for i, (code, expected) in enumerate(zip(blocks, EXPECTED_BLOCKS), 1):
                bp = pwsh(code, tmp)
                check(bp.returncode == 0,
                      f"block {i} child exit code 0 (got {bp.returncode}) {bp.stderr.strip()[:200]}")
                actual = [l.strip() for l in bp.stdout.strip().splitlines()]
                check(actual == expected, f"block {i}: expected {expected}, actual {actual}")
                # the documented output must also appear in the hint text itself
                for line in expected:
                    check(line in text, f"block {i}: documented output {line!r} appears in hints.md")
                evidence["micro_examples"].append(
                    {"block": i, "input": code, "expected": expected, "actual": actual})

    # --- 4. learner solution file untouched
    check(sha(solution_path) == before, "learner solution file unchanged")

    evidence["failures"] = failures
    (HERE / "evidence.json").write_text(json.dumps(evidence, indent=2))
    print(f"\nEvidence written to {HERE / 'evidence.json'}")
    if failures:
        print(f"\n{len(failures)} check(s) FAILED")
        sys.exit(1)
    print("\nAll checks passed")


if __name__ == "__main__":
    main()
