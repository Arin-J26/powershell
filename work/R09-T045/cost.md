# Cost Analysis: Darts (`Invoke-Darts`)

## Input Size and Fixed-Size Domain

`Invoke-Darts` in `exercises/practice/darts/.meta/Darts.example.ps1` takes a single throw as one coordinate pair `([Double]$X, [Double]$Y)` and returns a single integer score (`10`, `5`, `1`, or `0`). Because every invocation processes exactly one `(x, y)` point on a fixed concentric target, the input domain has fixed size. Rather than inventing an artificial large-input benchmark or wrapping the function in an external loop, we count the exact operations executed per throw.

## Operation Breakdown per Branch

The reference implementation first evaluates the Euclidean distance from `(0, 0)` once:

```powershell
switch ([Math]::Sqrt([Math]::pow($X, 2) + [Math]::pow($Y, 2))) {
    {$_ -le 1}  {return 10}
    {$_ -le 5}  {return 5}
    {$_ -le 10} {return 1}
    default     {return 0}
}
```

The distance expression always performs **4 operations**: `2` `[Math]::pow(..., 2)` calls, `1` addition (`+`), and `1` `[Math]::Sqrt(...)` call. The `switch` then tests `-le` clauses in order and exits immediately via `return` on the first match (or falls through to `default` without an extra comparison):

| Branch | Condition | Score | Distance Work | Comparisons (`-le`) | Total Operations |
| --- | --- | ---: | --- | ---: | ---: |
| `inner` | `distance <= 1` | 10 | 4 (`2 pow + 1 add + 1 sqrt`) | 1 (`<= 1`) | 5 |
| `middle` | `1 < distance <= 5` | 5 | 4 (`2 pow + 1 add + 1 sqrt`) | 2 (`<= 1`, `<= 5`) | 6 |
| `outer` | `5 < distance <= 10` | 1 | 4 (`2 pow + 1 add + 1 sqrt`) | 3 (`<= 1`, `<= 5`, `<= 10`) | 7 |
| `miss` | `distance > 10` (`default`) | 0 | 4 (`2 pow + 1 add + 1 sqrt`) | 3 (`<= 1`, `<= 5`, `<= 10`) | 7 |

## Complexity and Fixed Worst-Case Bound

The algorithm runs in constant time, **`O(1)`**, independent of coordinate magnitude. Across all branches, the best case is **5 operations** (`inner`) and the fixed worst-case bound is **7 operations** (`4` distance arithmetic/math operations plus `3` scalar `-le` comparisons, reached on `outer` and `miss`).

## Algorithm Cost vs. Runtime Startup Time

The operation counts above measure only the `Invoke-Darts` algorithm itself; PowerShell (`pwsh`) process startup, script parsing/compilation, and Pester framework initialization time are separate fixed host overheads outside the algorithm's cost.

## Correctness Verification

Correctness was verified before recording the operation model using [check.py](./check.py), with full outputs saved in [results.json](./results.json):

- **Pester suite against the reference (in a temporary copy):** `13/13` test cases passed (`0` failed), including `"Test Invoke-Darts.ps1"`, `"Missed target"`, and `"On the outer circle"`.
- **Direct reference calls:** `16/16` `(x, y)` inputs covering `inner`, `middle`, `outer`, `miss`, and exact boundary points at radii `1`, `5`, and `10` matched independently computed Python expectations (`math.hypot(x, y)`).
- **Learner stub:** `exercises/practice/darts/Darts.ps1` remains untouched (SHA-256 unchanged) and still fails `13/13` Pester cases in an isolated copy.

## Speedup Statement

No speedup is claimed; this analysis documents the exact operation count and fixed `O(1)` bound of the existing reference implementation without comparative timing or optimization claims.
