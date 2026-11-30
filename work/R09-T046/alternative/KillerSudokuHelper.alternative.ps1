function Invoke-KillerSudokuHelper {
    <#
    .SYNOPSIS
    Alternative technique: iterative bitmask enumeration (no recursion).

    .DESCRIPTION
    Every set of distinct digits 1-9 is one 9-bit number. Digit d is stored in
    bit (9 - d), so digit 1 is the highest bit (256) and digit 9 the lowest (1).
    Walking the masks from 511 down to 1 therefore produces the combinations
    in the required sorted order (smallest digits first) without a sort step.
    A mask is kept when it avoids the excluded digits, has exactly Size digits
    and those digits add up to Sum.

    .PARAMETER Sum
    The target sum: total of all numbers in a cage.

    .PARAMETER Size
    The size of the cage: total cells available for the sum.

    .PARAMETER Exclude
    An array of numbers that should be excluded from consideration.

    .EXAMPLE
    Invoke-KillerSudokuHelper -Sum 5 -Size 2 -Exclude @(1)
    Return: @( ,@(2, 3))
    #>
    [CmdletBinding()]
    Param(
        [int]$Sum,
        [int]$Size,
        [int[]]$Exclude
    )

    # Build one mask holding every excluded digit.
    $banned = 0
    foreach ($digit in $Exclude) {
        if ($digit -ge 1 -and $digit -le 9) {
            $banned = $banned -bor (1 -shl (9 - $digit))
        }
    }

    # Capture the loop output in a variable and emit it at the end, exactly like
    # the reference does, so both return the same shape for 0, 1 or many results.
    $combinations = for ($mask = 511; $mask -ge 1; $mask--) {
        if (($mask -band $banned) -ne 0) { continue }

        $digits = [System.Collections.Generic.List[int]]::new()
        $total = 0
        for ($digit = 1; $digit -le 9; $digit++) {
            if (($mask -band (1 -shl (9 - $digit))) -ne 0) {
                $digits.Add($digit)
                $total += $digit
            }
        }

        if ($digits.Count -eq $Size -and $total -eq $Sum) {
            # Emit each combination as one array, like the reference does.
            , ([int[]]$digits.ToArray())
        }
    }
    $combinations
}
