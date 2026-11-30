# R09-T046: Killer Sudoku Helper, reference vs. alternative

Exercise: `exercises/practice/killer-sudoku-helper`
Reference: `.meta/KillerSudokuHelper.example.ps1`
Alternative: `work/R09-T046/alternative/KillerSudokuHelper.alternative.ps1`

## Reference technique: recursive backtracking

- **Representation:** arrays of integers. `Get-Combination` carries the
  remaining target, the digits still available (`Range`) and the digits chosen
  so far (`Result`).
- **Control flow:** the candidate digits start as 1 to 9, minus the excluded
  digits and any digit larger than the sum. For each candidate that is not
  larger than the remaining target, the function subtracts it, appends it to
  `Result`, and recurses on the digits after it. When `Result` holds `Size`
  digits and the target is 0, that combination is returned.

## Alternative technique: bitmask enumeration

- **Representation:** every set of digits is one 9-bit integer. Digit `d` is
  stored in bit `9 - d`, so digit 1 is the highest bit.
- **Control flow:** one flat loop over all 511 non-empty masks, counting down
  from 511 to 1. Counting down in this bit order gives the combinations in
  sorted order, so no sort step is needed. A mask is kept when it contains no
  excluded digit, has exactly `Size` digits and its digits add up to `Sum`.
- **Why it is genuinely different:** the reference builds each answer step by
  step with recursion and array slicing. The alternative has no recursion, no
  slicing and no partial results. It treats each digit set as a single number
  and tests it independently.

## Evidence that they agree on the tests

| Check | Result |
|-------|--------|
| Pester, reference | 13 executed, 13 passed, 0 failed |
| Pester, alternative | 13 executed, 13 passed, 0 failed |
| Same passed test names in both runs | yes |
| Named cases "Trivial 1-digit cages -> 1" and "-> 2" | passed in both runs |
| Learner stub | 13 executed, 0 passed, 13 failed (still unsolved) |
| Learner stub SHA-256 | unchanged before and after |

## Direct comparison on 20 inputs

`check.py` called both implementations on 20 `(sum, size, excluded)` inputs and
compared them with an independent answer computed in Python with
`itertools.combinations`.

- The **alternative matched the independent answer on all 20 inputs**, in the
  same order.
- The **reference matched on 18 of 20**.

### Where the reference differs

| Input | Reference returned | Independent answer |
|-------|--------------------|--------------------|
| sum 24, size 3 | `[6,9,9]`, `[7,8,9]` | `[7,8,9]` |
| sum 30, size 4 | `[3,9,9,9]`, `[4,8,9,9]`, `[5,7,9,9]`, `[6,7,8,9]` | `[6,7,8,9]` |

In these extra results the digit 9 appears more than once, which breaks the
rule that a digit may occur once in a cage. The 13 enabled Pester tests do not
include these inputs, so they still pass. I did not change the exercise files.

**Probable cause (not confirmed by debugging):** the reference takes the rest
of the digit list with `$Range[($i + 1)..($Range.Count - 1)]`. When `$i` is the
last index, that range counts downwards and hands back the last digit again,
which would let 9 be chosen twice. This is consistent with the pattern above,
but I only observed the output and did not trace the code.

## When each one is clearer

- **Alternative is clearer** when you want to check a result by hand: each digit
  set is judged on its own, there is no recursion state, and there is no array
  slicing where an off-by-one can hide.
- **Reference is clearer** because it reads like the problem ("choose a digit,
  reduce the target, continue"), and it scales better. Pruning keeps the search
  small if the digit range were larger, while the bitmask loop doubles with
  every extra digit.

## Extra memory and work

- **Alternative:** constant extra memory (one integer mask and a list of at most
  9 digits at a time, plus the result). It always visits all 511 masks. It tests
  9 digit positions per scanned mask: 4599 digit tests with nothing excluded,
  2295 with one digit excluded and 1143 with two digits excluded (from
  `results.json`).
- **Reference:** modelled at 2 recursive calls for sum 1, size 1 up to 512 for
  sum 45, size 9. For example 42 calls for sum 10, size 2 and 146 for sum 17,
  size 2. Each call also builds new arrays (`Result` plus the new digit, and
  the sliced `Range`), and the call depth is at most `Size + 1`.
- Recursive calls and bitmask tests are different units, so they are not
  compared as speed.

## Limits of this comparison

- The work counts come from a model in `check.py`, not from timing. The model
  describes the intended algorithm, not the reference's behaviour on the two
  inputs above.
- No wall-clock timing was done and **no speedup is claimed**.
- Tool versions are in `results.json`: PowerShell 7.7.0-rc.1, Pester 6.2.0,
  Python 3.14.7 and git 2.54.0.

## Reproduce

```
python3 work/R09-T046/check.py
```
