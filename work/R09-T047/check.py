#!/usr/bin/env python3
"""R09-T047 check: nth-prime reference (PowerShell) - explicit `return` vs leaked pipeline output.

Place at: work/R09-T047/check.py   Run from repo root: python3 work/R09-T047/check.py
Exits non-zero if any assertion fails.
"""
import hashlib
import json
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
TIMEOUT = 3600                              # big-prime test (n=10001) is slow in PowerShell

failures = []


def check(cond, msg):
    print(("PASS  " if cond else "FAIL  ") + msg)
    if not cond:
        failures.append(msg)


def pwsh(command, cwd):
    p = subprocess.run(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
        cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT,
    )
    return p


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


def run_json(snippet, cwd):
    p = pwsh(snippet, cwd)
    check(p.returncode == 0, f"micro-example child exit code 0 (got {p.returncode}) {p.stderr.strip()[:200]}")
    return json.loads(p.stdout.strip().splitlines()[-1])


def main():
    cfg = json.loads(CONFIG.read_text())
    solution_rel = cfg["files"]["solution"][0]
    test_rel = cfg["files"]["test"][0]
    example_rel = cfg["files"]["example"][0]
    example_path = EX / example_rel
    solution_path = EX / solution_rel
    before = sha(solution_path)

    evidence = {"task": "R09-T047", "time": datetime.now(timezone.utc).isoformat(),
                "paths": {"solution": solution_rel, "test": test_rel, "example": example_rel}}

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
        sp, sres = run_pester(stub_dir, test_rel)
        check(sres is not None and sres["Total"] > 0 and sres["Failed"] > 0,
              "learner stub still unsolved (tests fail on untouched stub)")
        evidence["stub_run"] = sres

        # --- 3. micro-examples
        good_snippet = (
            "function Get-Last { $l = @(); $l += 2; $l += 3; return $l[-1] }; "
            "$r = Get-Last; "
            "@{ type = $r.GetType().Name; isArray = ($r -is [array]); value = $r } | ConvertTo-Json -Compress"
        )
        bad_snippet = (
            "function Get-LastLeaky { $l = [System.Collections.ArrayList]::new(); "
            "$l.Add(2); $l.Add(3); return $l[-1] }; "
            "$r = Get-LastLeaky; "
            "@{ type = $r.GetType().Name; isArray = ($r -is [array]); count = @($r).Count; "
            "values = @($r) } | ConvertTo-Json -Compress"
        )
        good_expected = {"type": "Int32", "isArray": False, "value": 3}
        bad_expected = {"type": "Object[]", "isArray": True, "count": 3, "values": [0, 1, 3]}

        good = run_json(good_snippet, tmp)
        bad = run_json(bad_snippet, tmp)
        check(good == good_expected, f"explicit-return example: expected {good_expected}, actual {good}")
        check(bad == bad_expected, f"leaked-output pitfall example: expected {bad_expected}, actual {bad}")
        evidence["micro_examples"] = {
            "explicit_return": {"input": good_snippet, "expected": good_expected, "actual": good},
            "leaked_output_pitfall": {"input": bad_snippet, "expected": bad_expected, "actual": bad},
        }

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
