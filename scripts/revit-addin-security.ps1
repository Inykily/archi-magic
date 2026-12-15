<#
.SYNOPSIS
  READ-ONLY. Finds the Revit add-in that blocks Revit start with the
  "Security - Unsigned Add-In" or "Security - Signed Add-In" dialog.

.DESCRIPTION
  Revit has no switch that turns this dialog off. This script reads the newest
  Revit journal, the .addin manifests, the Always Load values in the registry
  and the Trusted Publishers store. Then it names each add-in that asks, and
  says how to fix it. It never writes the registry, never moves or renames a
  .addin file and never touches a certificate. The rules are in
  scripts\lib\revit-addin-trust.ps1.

.PARAMETER RevitYear
  One or more Revit years, for example 2026. Default: every "Revit 20xx" folder
  under -RevitInstallRoot.

.PARAMETER Json
  Print the result as JSON, not as text.

.PARAMETER RevitInstallRoot
  The folder that holds the "Revit 20xx" folders. Default: %ProgramFiles%\Autodesk. Used only to find the years.

.PARAMETER MaxJournalLines
  How many journal lines to read. Default 20000. Revit loads its add-ins at the start.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\revit-addin-security.ps1 -RevitYear 2026

.NOTES
  Exit codes: 0 no add-in should ask. 1 at least one add-in asks (or will ask).
  2 could not check (no Revit year found, or no journal and no .addin file).
#>
[CmdletBinding()]
param(
    [string[]]$RevitYear,
    [switch]$Json,
    [int]$MaxJournalLines = 20000,
    [string]$RevitInstallRoot = ''
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'lib\revit-addin-trust.ps1')

$RevitYear = @($RevitYear | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if ($RevitYear.Count -eq 0) {
    if (-not $RevitInstallRoot) { $RevitInstallRoot = Join-Path $(if ($env:ProgramFiles) { $env:ProgramFiles } else { 'C:\Program Files' }) 'Autodesk' }
    $RevitYear = @(Get-ChildItem -LiteralPath $RevitInstallRoot -Directory -Filter 'Revit 20*' -ErrorAction SilentlyContinue |
        ForEach-Object { ConvertTo-RevitYear $_.Name } | Where-Object { $_ } | Sort-Object -Unique)
}
if ($RevitYear.Count -eq 0) {
    Write-Host 'No installed Revit year found. Use -RevitYear 2026 (or another year).'
    exit 2
}

$results = @()
foreach ($y in $RevitYear) { $results += Get-RevitAddinSecurity -Year $y -MaxJournalLines $MaxJournalLines }

if ($Json) {
    $results | ForEach-Object {
        [pscustomobject]@{
            Year = $_.Year; WillPrompt = $_.WillPrompt; Checked = $_.Checked
            Journal = $_.Journal.Name; JournalDialogs = $_.Journal.DialogCount
            Blockers = $_.Blockers; Notes = $_.Notes
        }
    } | ConvertTo-Json -Depth 6
} else {
    foreach ($r in $results) { Write-RevitAddinSecurity $r; Write-Host '' }
}

if (@($results | Where-Object { $_.WillPrompt }).Count -gt 0) { exit 1 }
if (@($results | Where-Object { $_.Checked }).Count -eq 0) { exit 2 }
exit 0
