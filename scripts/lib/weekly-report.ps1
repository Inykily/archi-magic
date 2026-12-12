<#
  Pure helpers for .github/workflows/weekly-check.yml (issue #252). No network, no files.
  ASCII only. Works in Windows PowerShell 5.1 and in pwsh on Linux.

  Get-WeeklyReportKey     : the part of a report that counts as "changed": the pinned-plugin
                            table rows and the pyRevit release tag. Dates are left out.
  Get-WeeklyReportAction  : returns 'comment' or 'summary'.
                              attention > 0                      -> comment
                              no last report (no baseline)       -> summary
                              table or pyRevit line changed      -> comment
                              otherwise                          -> summary
#>
function Get-WeeklyReportKey {
    param([string]$Text)
    if ([string]::IsNullOrWhiteSpace($Text)) { return '' }
    $out = New-Object System.Collections.Generic.List[string]
    foreach ($raw in ($Text -split "`r?`n")) {
        $l = $raw.Trim()
        if ($l.StartsWith('|')) {
            $out.Add(($l -replace '\s+', ' '))
        }
        elseif ($l -match '^- Latest release:\s*(\S+)') {
            $out.Add('pyrevit: ' + $Matches[1])   # tag only; the publish date in brackets is dropped
        }
        elseif ($l -match '^- UNVERIFIED: could not read the latest pyRevit release') {
            $out.Add('pyrevit: unverified')
        }
    }
    return ($out -join "`n")
}

function Get-WeeklyReportAction {
    param([int]$Attention, [string]$NewReport, [string]$LastReport)
    if ($Attention -gt 0) { return 'comment' }
    $last = Get-WeeklyReportKey $LastReport
    if ($last -eq '') { return 'summary' }
    $new = Get-WeeklyReportKey $NewReport
    if ($new -ne $last) { return 'comment' }
    return 'summary'
}
