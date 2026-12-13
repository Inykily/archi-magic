# Regression test for scripts/revit-auto-test.ps1 journal dialog reader.
# Runs the two journal functions under Set-StrictMode -Version Latest with a fake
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
foreach ($name in 'Get-JournalDialogs', 'Write-JournalDialogs') {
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
Write-Host "$($script:Checks) checks, $($script:Fail) failed"
if ($script:Fail -gt 0) { exit 1 }
