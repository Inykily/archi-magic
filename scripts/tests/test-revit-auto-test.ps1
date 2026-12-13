# Regression test for scripts/revit-auto-test.ps1: journal dialog reader,
# argument quoting, Revit year from path, and the run watchdog (stub CLI).
# Runs the functions under Set-StrictMode -Version Latest with a fake
# journal folder. No Revit is started. Windows PowerShell 5.1.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File scripts\tests\test-revit-auto-test.ps1
$ErrorActionPreference = 'Stop'
$script:Fail = 0; $script:Checks = 0
function Check([bool]$ok, [string]$what) {
    $script:Checks++
    if ($ok) { Write-Host "  ok   $what" } else { Write-Host "  FAIL $what"; $script:Fail++ }
}
$helper = Join-Path $PSScriptRoot '..\revit-auto-test.ps1'
$tokens = $null; $errs = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path $helper), [ref]$tokens, [ref]$errs)
Check ($errs.Count -eq 0) 'helper parses'
foreach ($name in 'Get-JournalDialogs', 'Write-JournalDialogs', 'ConvertTo-ArgString', 'Get-RevitYearFromPath', 'Invoke-CliWatched', 'Test-RevitProcess', 'Get-AgentSessions') {
    $fn = $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name }, $true) | Select-Object -First 1
    Check ($null -ne $fn) "function $name found"
    if ($fn) { . ([scriptblock]::Create($fn.Extent.Text)) }
}
$base = Join-Path $env:TEMP ('am-journal-test-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
$oldLocal = $env:LOCALAPPDATA
try {
    $env:LOCALAPPDATA = $base
    $jdir = Join-Path $base 'Autodesk\Revit\Autodesk Revit 2026\Journals'
    New-Item -ItemType Directory -Path $jdir -Force | Out-Null
    $since = (Get-Date).AddMinutes(-5)
    Set-StrictMode -Version Latest

    Write-Host 'Case: no journal folder content'
    $told = @{}
    $threw = $false
    try { Write-JournalDialogs '2026' $since $told 6>$null } catch { $threw = $true; Write-Host "    $($_.Exception.Message)" }
    Check (-not $threw) 'no journal: no error under strict mode'

    Write-Host 'Case: journal with no dialog'
    $j = Join-Path $jdir 'journal.0001.txt'
    Set-Content -LiteralPath $j -Encoding ASCII -Value @("' Revit start", "Jrn.Directive ""Version"" , ""2026""")
    $threw = $false
    try { $r = @(Get-JournalDialogs '2026' $since); Write-JournalDialogs '2026' $since $told 6>$null } catch { $threw = $true; Write-Host "    $($_.Exception.Message)" }
    Check (-not $threw) 'journal without dialog: no error under strict mode'
    Check ($r.Count -eq 0) 'journal without dialog: zero dialogs'

    Write-Host 'Case: journal with one dialog'
    Add-Content -LiteralPath $j -Encoding ASCII -Value @("' 0:< TaskDialog ""The publisher of this add-in could not be verified""", "'   Id: TaskDialog_Security_Unsigned_File_Loading")
    $r = @(Get-JournalDialogs '2026' $since)
    Check ($r.Count -eq 1) 'one dialog found'
    if ($r.Count -eq 1) {
        Check ($r[0].Id -eq 'TaskDialog_Security_Unsigned_File_Loading') 'dialog id read'
        Check ($r[0].Title -like 'The publisher*') 'dialog title read'
    }
    Write-JournalDialogs '2026' $since $told 6>$null
    Write-JournalDialogs '2026' $since $told 6>$null
    Check ($told.Count -eq 1 -and $told.ContainsKey('TaskDialog_Security_Unsigned_File_Loading')) 'dialog reported once'
}
finally {
    Set-StrictMode -Off
    $env:LOCALAPPDATA = $oldLocal
    Remove-Item -LiteralPath $base -Recurse -Force -ErrorAction SilentlyContinue
}
Set-StrictMode -Version Latest
Write-Host 'Case: argument quoting'
Check ((ConvertTo-ArgString @('agent', 'run', '--mode=modify')) -eq 'agent run --mode=modify') 'plain arguments stay plain'
Check ((ConvertTo-ArgString @('a b')) -eq '"a b"') 'space: quoted'
Check ((ConvertTo-ArgString @('say "hi"')) -eq '"say \"hi\""') 'inner quotes: escaped'
Check ((ConvertTo-ArgString @('')) -eq '""') 'empty argument: ""'
Check ((ConvertTo-ArgString @('C:\my dir\')) -eq '"C:\my dir\\"') 'trailing backslash doubled inside quotes'
Check ((ConvertTo-ArgString @('C:\dir\file.py')) -eq 'C:\dir\file.py') 'backslashes without space: plain'
Check ((ConvertTo-ArgString @('a\"b c')) -eq '"a\\\"b c"') 'backslash before quote: doubled plus escaped quote'
Check ((ConvertTo-ArgString @()) -eq '') 'no arguments: empty string'
Check ((ConvertTo-ArgString @('x', '', 'y z')) -eq 'x "" "y z"') 'mixed list'

Write-Host 'Case: Revit year from path'
Check ((Get-RevitYearFromPath 'C:\Program Files\Autodesk\Revit 2026\Revit.exe') -eq '2026') 'year 2026'
Check ((Get-RevitYearFromPath 'D:\apps\revit 2027\revit.exe') -eq '2027') 'lower case path'
Check ($null -eq (Get-RevitYearFromPath 'C:\Tools\notepad.exe')) 'no year: null'
Check ($null -eq (Get-RevitYearFromPath '')) 'empty path: null'
Check ($null -eq (Get-RevitYearFromPath $null)) 'null path: null'

Write-Host 'Case: watchdog with stub CLI'
$stubDir = Join-Path $env:TEMP ('am-stub-test-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $stubDir -Force | Out-Null
try {
    $fast = Join-Path $stubDir 'fast.cmd'
    Set-Content -LiteralPath $fast -Encoding ASCII -Value @('@echo off', 'echo hello %1', 'echo oops 1>&2', 'exit /b 7')
    $slow = Join-Path $stubDir 'slow.cmd'
    Set-Content -LiteralPath $slow -Encoding ASCII -Value @('@echo off', 'ping -n 30 127.0.0.1 >nul')

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $r = Invoke-CliWatched $fast @('world') 20 $null
    Check ($r.ExitCode -eq 7) 'fast stub: exit code returned'
    Check ($r.Stdout -match 'hello world') 'fast stub: stdout returned'
    Check ($r.Stderr -match 'oops') 'fast stub: stderr returned'
    Check (-not $r.TimedOut) 'fast stub: not timed out'
    Check ($sw.Elapsed.TotalSeconds -lt 10) 'fast stub: returns quickly'

    $script:polls = 0
    $sw.Restart()
    $r = Invoke-CliWatched $slow @() 3 { $script:polls++ }
    $sec = $sw.Elapsed.TotalSeconds
    Check ($r.TimedOut) 'slow stub: TIMEOUT'
    Check ($sec -lt 20) "slow stub: ends in under 20 s ($([math]::Round($sec, 1)) s)"
    Check ($script:polls -ge 1) 'slow stub: poll callback ran'
    $alive = @(Get-Process -Id $r.ProcId -ErrorAction SilentlyContinue)
    Check ($alive.Count -eq 0) 'slow stub: stub process is gone'
    $pingAlive = @(Get-CimInstance Win32_Process -Filter "Name='PING.EXE'" -ErrorAction SilentlyContinue | Where-Object { $_.ParentProcessId -eq $r.ProcId })
    Check ($pingAlive.Count -eq 0) 'slow stub: its child process is gone'
}
finally {
    Set-StrictMode -Off
    Remove-Item -LiteralPath $stubDir -Recurse -Force -ErrorAction SilentlyContinue
}

# "agent status --json" keeps an entry while its pid is alive. Windows reuses pids, so after a Revit closes another
# program can hold the same pid. Seen live: the entry of a closed Revit blocked -Start with "A Revit with the agent
# host already runs". Get-AgentSessions must keep only entries whose pid is a running Revit.exe.
Write-Host 'Case: stale agent sessions (dead pid, pid reused by another program)'
$stubDir = Join-Path $env:TEMP ('am-stub-test-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $stubDir -Force | Out-Null
$savedExe = $null
if (Test-Path variable:script:Exe) { $savedExe = $script:Exe }
try {
    $dead = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', 'exit 0' -WindowStyle Hidden -PassThru
    $dead.WaitForExit()
    $deadPid = $dead.Id
    $reusedPid = $PID   # this test's own powershell.exe: alive, but not Revit
    $status = Join-Path $stubDir 'status.cmd'
    $json = '[{"pid": ' + $reusedPid + ', "revit_version": "2026"}, {"pid": ' + $deadPid + ', "revit_version": "2026"}, {"revit_version": "2026"}]'
    Set-Content -LiteralPath $status -Encoding ASCII -Value @('@echo off', ('echo ' + $json))
    $script:Exe = $status
    Set-StrictMode -Version Latest

    $r = Get-AgentSessions
    Check ($r.Count -eq 0) "stale entries: none kept (pid reused by powershell, dead pid, no pid) (kept $($r.Count))"

    # The same list when the reused pid IS a running Revit: that one entry is kept. Test-RevitProcess is replaced
    # here, because no Revit runs in this test.
    function Test-RevitProcess([int]$ProcessId) { return ($ProcessId -eq $PID) }
    $r = Get-AgentSessions
    Check ($r.Count -eq 1 -and [int]$r[0].pid -eq $reusedPid) 'a live Revit entry is kept, the others are dropped'

    Set-Content -LiteralPath $status -Encoding ASCII -Value @('@echo off', 'echo []')
    $r = Get-AgentSessions
    Check ($r.Count -eq 0) 'empty list: zero sessions, no error under strict mode'

    $src = Get-Content -LiteralPath $helper -Raw
    Check ($src -match '\$running = Get-AgentSessions') 'static: -Start checks running Revits through Get-AgentSessions (so the filter applies)'
}
finally {
    Set-StrictMode -Off
    $script:Exe = $savedExe
    Remove-Item -LiteralPath $stubDir -Recurse -Force -ErrorAction SilentlyContinue
}
Write-Host "$($script:Checks) checks, $($script:Fail) failed"
if ($script:Fail -gt 0) { exit 1 }
