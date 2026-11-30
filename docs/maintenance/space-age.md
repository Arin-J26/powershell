# Space Age exercise files

This note maps the maintained files for `exercises/practice/space-age` and
describes the repeatable check in `work/R09-T048/check.py`.

## Maintained files

| Role | Path | Purpose |
| --- | --- | --- |
| Learner solution | `SpaceAge.ps1` | Unfinished solution edited by the learner. Keep this stub unresolved. |
| Tests | `SpaceAge.tests.ps1` | Pester test cases, loaded by the exercise runner. |
| Reference example | `.meta/SpaceAge.example.ps1` | Maintainer implementation used only in the checker's temporary reference copy. |
| Exercise configuration | `.meta/config.json` | Declares solution, test, and example paths for exercise tooling. |
| Test descriptions | `.meta/tests.toml` | Generated descriptions for enabled test cases. |
| Learner instructions | `.docs/instructions.md` | Exercise prompt and orbital period data. |

The configuration is the authoritative role-to-path map for the three
solution, test, and example files. The checker resolves those paths relative
to the exercise directory, rejects paths that escape it, and confirms every
declared file exists. Metadata, tests, and instructions are inspected as
separate supporting files; they are not added to the `files` roles.

## Check

From the repository root, run:

```sh
python3 work/R09-T048/check.py
```

The check uses Python's standard library and PowerShell 7 with Pester already
installed. It copies the exercise into temporary directories, runs Pester once
with the reference substituted for the solution and once with the original
learner stub, and confirms that the reference passes while the stub remains
unsolved. It also checks the enabled test descriptions, path map, test process
exit codes, and that the source learner solution remains unchanged. Temporary
copies are removed automatically. No generated test or configuration files
are edited by the check.
