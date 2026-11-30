# Prime Factors isolated check

Run the focused Prime Factors check from the repository root:

```sh
python3 tools/course_checks/r09-t049.py
```

The runner reads the solution, test, and reference paths from
`exercises/practice/prime-factors/.meta/config.json`. It copies that exercise,
including dotfiles, to a temporary directory, replaces the solution only in
the copy with the configured reference, and runs Pester there. The learner
solution and test files in the working tree are never replaced.

Requirements: Python 3.11 or later, PowerShell 7 (`pwsh`), and Pester installed
in that PowerShell environment. The runner reports the executed case count and exits
nonzero if Pester reports a failed assertion, a zero-test run, or a child/setup
failure. The temporary copy is removed when the run finishes.

The task verification script exercises the runner with the real reference, a
deliberately failing reference, an empty Pester test selection, and an
interrupted run. It records tool versions, counts, outcomes, and before/after
SHA-256 hashes for the learner solution and test files in
`work/R09-T049/results.json`.
