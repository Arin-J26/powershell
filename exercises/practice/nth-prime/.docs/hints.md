# Hints

## PowerShell

### Return exactly one value

A PowerShell function returns **everything it writes to the output stream**, not only the value after `return`.
The tests compare the result with `Should -Be`, so `Get-NthPrime -Number 6` has to hand back one number (`13`), not an array.

Here a function collects values in an array with `+=` and returns the last one.
`+=` is an assignment, so it writes nothing to the output stream:

```powershell
function Get-Last {
    $list = @()
    $list += 2
    $list += 3
    return $list[-1]
}

$result = Get-Last
$result.GetType().Name
$result -is [array]
```

Output:

```text
Int32
False
```

Be careful with collections whose methods return a value.
`[System.Collections.ArrayList]::Add()` returns the index it inserted at, and that index lands in the output stream on every call:

```powershell
function Get-LastLeaky {
    $list = [System.Collections.ArrayList]::new()
    $list.Add(2)
    $list.Add(3)
    return $list[-1]
}

$result = Get-LastLeaky
$result -join ','
$result -is [array]
```

Output:

```text
0,1,3
True
```

The function returned `0`, `1` and `3` as an array, so a test such as `$got | Should -Be 13` would fail even though the last value was right.
If you use a method like this, discard its output with `[void]$list.Add(2)` or `$null = $list.Add(2)`.

See [about_Return](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_return) for how PowerShell decides what a function returns.
