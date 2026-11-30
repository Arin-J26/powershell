#!/usr/bin/env python3
"""R09-T046 check: reference vs. alternative Killer Sudoku Helper.

Run from the repository root:   python3 work/R09-T046/check.py

What it does
  1. Reads exercises/practice/killer-sudoku-helper/.meta/config.json to find
     the solution, test and example files.
  2. REFERENCE RUN: copies the exercise (dotfiles included) to a temp dir,
     puts the reference solution in the copy, runs Invoke-Pester -PassThru.
  3. ALTERNATIVE RUN: same, with work/R09-T046/alternative/
     KillerSudokuHelper.alternative.ps1 as the solution.
  4. STUB RUN: runs the untouched learner stub and checks it still fails.
  5. DIRECT COMPARISON: calls both implementations on many (sum, size,
     exclude) inputs and compares them with each other and with an
     independent expected result computed in Python (itertools).
  6. Counts work with a model (not timing) and saves results.json.
The script exits non-zero if any assertion fails.
"""
import hashlib
import itertools
import json
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent          # <repo>/work/R09-T046
REPO = HERE.parents[1]                          # <repo>
EXERCISE = REPO / "exercises" / "practice" / "killer-sudoku-helper"
ALT_FILE = HERE / "alternative" / "KillerSudokuHelper.alternative.ps1"
RESULTS_FILE = HERE / "results.json"

REQUIRED_NAMES = ["Trivial 1-digit cages -> 1", "Trivial 1-digit cages -> 2"]

# (sum, size, excluded digits)
CASES = [
    (1, 1, []), (2, 1, []),                      # the two trivial 1-digit cages
    (3, 2, []), (4, 2, []), (2, 2, []),          # smallest sums for size 2
    (5, 2, [1]), (10, 2, []), (17, 2, []),       # several / one / exclusion
    (17, 2, [8]), (7, 3, []), (6, 3, []),        # empty result, unique result
    (15, 3, []), (24, 3, []), (12, 3, [1, 2]),   # larger sums
    (10, 4, []), (30, 4, []), (20, 4, [1, 2]),   # size 4
    (45, 9, []), (45, 9, [1]), (9, 2, []),       # full cage / impossible / sum 9
]


def fail(message):
    print(f"FAIL: {message}")
    sys.exit(1)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_pwsh(script, cwd=None):
    return subprocess.run(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, timeout=600, cwd=cwd,
    )


def json_lines(proc, prefix, what):
    if proc.returncode != 0:
        fail(f"{what}: pwsh exited with code {proc.returncode}\n"
             f"{proc.stdout}\n{proc.stderr}")
    found = [json.loads(line[len(prefix):])
             for line in proc.stdout.splitlines() if line.startswith(prefix)]
    if not found:
        fail(f"{what}: no {prefix} line in output\n{proc.stdout}\n{proc.stderr}")
    return found


PESTER_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Import-Module Pester
$r = Invoke-Pester -Path '__TEST__' -PassThru
$items = if ($r.Tests) { $r.Tests } else { $r.TestResult }
$tests = @($items | ForEach-Object {
    [pscustomobject]@{
        Name   = $(if ($_.ExpandedName) { $_.ExpandedName } else { $_.Name })
        Result = "$($_.Result)"
    }
})
$out = [pscustomobject]@{
    Passed = $r.PassedCount; Failed = $r.FailedCount
    Total = $r.TotalCount; Tests = $tests
}
Write-Output ('RESULT_JSON:' + ($out | ConvertTo-Json -Compress -Depth 4))
"""

# One output line per case, JSON built by hand so PowerShell cannot flatten it.
DIRECT_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
. '__IMPL__'
$cases = '__CASES__' | ConvertFrom-Json
foreach ($c in $cases) {
    $combos = @(Invoke-KillerSudokuHelper -Sum ([int]$c.sum) -Size ([int]$c.size) -Exclude ([int[]]@($c.exclude)))
    $parts = [System.Collections.Generic.List[string]]::new()
    foreach ($item in $combos) {
        if ($null -eq $item) { continue }
        if ($item -is [System.Array]) { $parts.Add('[' + ($item -join ',') + ']') }
        else { $parts.Add("$item") }
    }
    Write-Output ('CASE_JSON:' + '[' + ($parts -join ',') + ']')
}
"""

VERSION_SCRIPT = r"""
$m = Get-Module Pester -ListAvailable | Sort-Object Version -Descending |
     Select-Object -First 1
Write-Output ('VERSION_JSON:' + (ConvertTo-Json -Compress @{
    powershell = $PSVersionTable.PSVersion.ToString(); pester = "$($m.Version)" }))
"""


def pester_run(test_path, label):
    # The tests do `. "./KillerSudokuHelper.ps1"`, a path relative to the
    # current folder, so Pester must run from inside the exercise copy.
    proc = run_pwsh(PESTER_SCRIPT.replace("__TEST__", str(test_path)),
                    cwd=test_path.parent)
    res = json_lines(proc, "RESULT_JSON:", label)[0]
    print(f"{label}: executed={res['Total']} passed={res['Passed']} "
          f"failed={res['Failed']}")
    return res


def direct_run(impl_path, label):
    cases_json = json.dumps([{"sum": s, "size": n, "exclude": e}
                             for s, n, e in CASES])
    script = (DIRECT_SCRIPT.replace("__IMPL__", str(impl_path))
              .replace("__CASES__", cases_json))
    rows = json_lines(run_pwsh(script), "CASE_JSON:", f"direct calls ({label})")
    if len(rows) != len(CASES):
        fail(f"direct calls ({label}): got {len(rows)} results for "
             f"{len(CASES)} inputs")
    return [normalise(r, label) for r in rows]


def normalise(raw, label):
    """PowerShell returns ONE combination as flat numbers and several as
    separate arrays. Turn both into a list of combinations."""
    if not raw:
        return []
    if all(isinstance(x, int) for x in raw):
        return [raw]
    if all(isinstance(x, list) for x in raw):
        return raw
    fail(f"{label}: unexpected output shape {raw}")


def expected(total, size, exclude):
    digits = [d for d in range(1, 10) if d not in exclude]
    return [list(c) for c in itertools.combinations(digits, size)
            if sum(c) == total]


def reference_calls(target, size, digits, picked):
    """Model of the reference: recursive calls made for one cage."""
    calls = 1
    if picked == size and target == 0:
        return calls
    for i, num in enumerate(digits):
        if num <= target:
            calls += reference_calls(target - num, size, digits[i + 1:],
                                     picked + 1)
    return calls


def work_model(total, size, exclude):
    digits = [d for d in range(1, 10) if d <= total and d not in exclude]
    free = 9 - len({d for d in exclude if 1 <= d <= 9})
    masks_checked = 511
    masks_scanned = (2 ** free) - 1          # masks avoiding excluded digits
    return {
        "reference_recursive_calls": reference_calls(total, size, digits, 0),
        "alternative_masks_visited": masks_checked,
        "alternative_masks_scanned": masks_scanned,
        "alternative_digit_tests": masks_scanned * 9,
    }


def main():
    if not EXERCISE.is_dir():
        fail(f"exercise folder not found: {EXERCISE} (run from inside the repo)")
    if not ALT_FILE.is_file():
        fail(f"alternative implementation not found: {ALT_FILE}")
    if shutil.which("pwsh") is None:
        fail("pwsh (PowerShell) is not installed or not on PATH")

    config = json.loads((EXERCISE / ".meta" / "config.json").read_text())
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]
    print(f"solution={solution_rel} test={test_rel} example={example_rel}")

    stub_path = EXERCISE / solution_rel
    stub_hash_before = sha256(stub_path)
    results = {}

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        # Reference run
        ref_dir = tmp / "reference"
        shutil.copytree(EXERCISE, ref_dir)
        shutil.copyfile(ref_dir / example_rel, ref_dir / solution_rel)
        ref = pester_run(ref_dir / test_rel, "reference run")

        # Alternative run
        alt_dir = tmp / "alternative"
        shutil.copytree(EXERCISE, alt_dir)
        shutil.copyfile(ALT_FILE, alt_dir / solution_rel)
        alt = pester_run(alt_dir / test_rel, "alternative run")

        # Stub run
        stub_dir = tmp / "stub"
        shutil.copytree(EXERCISE, stub_dir)
        stub = pester_run(stub_dir / test_rel, "stub run")

        # Assertions on the Pester runs
        for label, res in (("reference", ref), ("alternative", alt)):
            if res["Total"] == 0:
                fail(f"{label}: TotalCount == 0, no tests ran")
            if res["Failed"] > 0:
                fail(f"{label}: FailedCount = {res['Failed']}")
        if ref["Total"] != alt["Total"]:
            fail(f"different test counts: reference {ref['Total']} vs "
                 f"alternative {alt['Total']}")
        ref_passed = sorted(t["Name"] for t in ref["Tests"]
                            if t["Result"] == "Passed")
        alt_passed = sorted(t["Name"] for t in alt["Tests"]
                            if t["Result"] == "Passed")
        if ref_passed != alt_passed:
            fail("the two runs did not pass the same set of test names")
        for wanted in REQUIRED_NAMES:
            for label, names in (("reference", ref_passed),
                                 ("alternative", alt_passed)):
                if not any(wanted.lower() in n.lower() for n in names):
                    fail(f"named case {wanted!r} not passed in {label} run. "
                         f"Passed names were: {names}")
        if stub["Total"] == 0 or stub["Failed"] == 0:
            fail("learner stub is not failing: it should still be unsolved")

        # Direct comparison
        ref_out = direct_run(ref_dir / example_rel, "reference")
        alt_out = direct_run(ALT_FILE, "alternative")
        versions = json_lines(run_pwsh(VERSION_SCRIPT), "VERSION_JSON:",
                              "version query")[0]

    rows = []
    alt_wrong, ref_wrong, disagree = [], [], []
    for (total, size, excl), r_out, a_out in zip(CASES, ref_out, alt_out):
        exp = expected(total, size, excl)
        row = {"sum": total, "size": size, "exclude": excl, "expected": exp,
               "reference": r_out, "alternative": a_out,
               "work": work_model(total, size, excl)}
        rows.append(row)
        if a_out != exp:
            alt_wrong.append(row)
        if r_out != exp:
            ref_wrong.append(row)
        if r_out != a_out:
            disagree.append(row)

    if alt_wrong:
        fail("alternative differs from the expected result on: "
             + json.dumps([(r["sum"], r["size"], r["exclude"],
                            r["alternative"], r["expected"])
                           for r in alt_wrong]))
    print(f"direct comparison: {len(CASES)} inputs, alternative matches the "
          f"independent expected result on all of them")
    if ref_wrong:
        print("WARNING: the reference differs from the independent expected "
              "result on these inputs (outside the Pester tests):")
        for r in ref_wrong:
            print(f"  sum={r['sum']} size={r['size']} exclude={r['exclude']} "
                  f"reference={r['reference']} expected={r['expected']}")

    if sha256(stub_path) != stub_hash_before:
        fail("learner stub changed while the check ran")

    git_version = subprocess.run(["git", "--version"], capture_output=True,
                                 text=True).stdout.strip()
    results.update({
        "reference_run": {k: ref[k] for k in ("Passed", "Failed", "Total")},
        "alternative_run": {k: alt[k] for k in ("Passed", "Failed", "Total")},
        "stub_run": {k: stub[k] for k in ("Passed", "Failed", "Total")},
        "stub_sha256_unchanged": True,
        "named_cases": REQUIRED_NAMES,
        "direct_inputs": len(CASES),
        "reference_differs_from_expected": [
            {k: r[k] for k in ("sum", "size", "exclude", "reference",
                               "expected")} for r in ref_wrong],
        "reference_vs_alternative_disagreements": len(disagree),
        "cases": rows,
        "work_model_note": "counts from a model, not wall-clock timing; "
                           "no speedup is claimed",
        "tool_versions": {"python": platform.python_version(),
                          "git": git_version, **versions},
    })
    RESULTS_FILE.write_text(json.dumps(results, indent=2))
    print(f"saved {RESULTS_FILE}")
    print(f"PASS: reference executed {ref['Total']} tests, alternative "
          f"executed {alt['Total']} tests, all passed")


if __name__ == "__main__":
    main()
