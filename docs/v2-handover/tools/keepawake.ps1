param([int]$ProbeSeconds = 0)
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class AwakeGuard {
    [DllImport("kernel32.dll", SetLastError=true)]
    public static extern uint SetThreadExecutionState(uint flags);
}
"@
$awakeTimer = [Diagnostics.Stopwatch]::StartNew()
try {
    do {
        $awakeResult = [AwakeGuard]::SetThreadExecutionState([uint32]2147483649)
        if ($awakeResult -eq 0) { throw 'SetThreadExecutionState failed.' }
        if ($ProbeSeconds -gt 0 -and $awakeTimer.Elapsed.TotalSeconds -ge $ProbeSeconds) { break }
        Start-Sleep -Seconds $(if ($ProbeSeconds -gt 0) { 1 } else { 30 })
    } while ($true)
} finally {
    [void][AwakeGuard]::SetThreadExecutionState([uint32]2147483648)
}
Write-Output 'Keep-awake ended; execution state restored.'
