# Hint: Killer Sudoku Helper

## The task in one sentence

Given a cage sum, a cage size and a list of excluded digits, return every set of
**different** digits from 1 to 9 that has that size and adds up to that sum,
with each combination written smallest digit first and the list sorted.

## Worked example: sum 10, size 2, nothing excluded

1. The candidate digits are 1 to 9, since nothing is excluded.
2. Pairs of different digits that add up to 10: 1+9, 2+8, 3+7 and 4+6.
   5+5 is not allowed, because a digit may only occur once in a cage.
3. Written smallest first and sorted, the answer is
   `[1,9]`, `[2,8]`, `[3,7]`, `[4,6]`.

Now exclude the digits 1 and 4. The pairs 1+9 and 4+6 each contain an excluded
digit, so they are dropped. The answer becomes `[2,8]` and `[3,7]`.

A second example: sum 7, size 3 has exactly one answer, `[1,2,4]`. Other
triples that add up to 7, such as 1+1+5, 1+3+3 or 2+2+3, repeat a digit and
are not valid.

## Two ways to build the answer

**Backtracking.** Choose digits in increasing order. After each choice, the
remaining target gets smaller. Stop a branch when the next digit is bigger than
what is left, and record a combination when you have used `Size` digits and the
target is exactly 0. The main design question is how you pass "the digits still
available" to the next step.

**Bitmask enumeration.** There are only 9 digits, so every set of digits fits in
a 9-bit number. That gives 511 non-empty sets. Look at each one and keep it if
it has the right number of digits, the right sum and no excluded digit. The
design question here is the order you visit the sets in, because it decides
whether the output comes out sorted without a separate sort.

## Trade-off

| | Backtracking | Bitmask enumeration |
|---|---|---|
| Work done | Depends on the sum and size, because impossible branches are cut early | Always looks at all 511 sets, whatever the input |
| Extra memory | The call stack and the list of remaining digits | One number per set, nothing else |
| Easiest to get right | Harder: the "remaining digits" bookkeeping is where bugs hide | Easier: each set is checked on its own |
| If the digit range grew | Still fine, because pruning keeps it small | Doubles with every extra digit, so it stops being practical |

With only the digits 1 to 9, both are instantly fast, so pick the one you
understand best. Backtracking teaches pruning and transfers to bigger puzzles.
Bitmask enumeration has fewer moving parts and is easier to check by hand.

## PowerShell traps to watch for

- **Single results.** The tests expect one combination as `@( @(1, 2, 4) )`,
  which PowerShell flattens to a plain list of three numbers, and several
  combinations as a list of lists. If your output has the wrong shape, a test
  fails even though the numbers are right.
- **Ranges can count down.** A range such as `($i + 1)..($n - 1)` goes
  backwards when `$i` is the last index (for example `3..2`). Slicing "the rest
  of the array" at the end of an array can quietly return the wrong elements,
  so check the last index separately.
- **Try cages made of big digits.** Sum 24, size 3 must give only `[7,8,9]`,
  and sum 30, size 4 only `[6,7,8,9]`. These are good extra checks, because a
  solution that quietly reuses the largest digit can pass the basic examples
  and still return extra combinations here.
