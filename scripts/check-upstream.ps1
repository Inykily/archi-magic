<#
.SYNOPSIS
  Weekly upkeep report for archi-magic. Prints a Markdown report:
    - drift checks (check-skills.ps1)
    - upstream staleness and pinned-version label match for every pinned marketplace dependency
    - the latest pyRevit release (setup installs "latest", so this is an FYI)
  Exit 0 always for the report itself; the caller decides what to do with it.
  A check that could not run is reported as UNVERIFIED, never as "up to date".

.EXAMPLE
  pwsh -File scripts/check-upstream.ps1 > report.md
#>
param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot),
    # Optional: write the attention count (one integer) to this file, for the weekly workflow.
    [string]$AttentionFile = ''
)
$ErrorActionPreference = 'Continue'
Set-Location $Root
. (Join-Path $PSScriptRoot 'lib/pinned-version.ps1')
$lines = New-Object System.Collections.Generic.List[string]
$attention = 0

$lines.Add('## Drift checks')
$psExe = (Get-Process -Id $PID).Path   # the running PowerShell (pwsh on CI, powershell.exe on Windows)
$drift = (& $psExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'scripts/check-skills.ps1') 2>&1 | Out-String).Trim()
if ($LASTEXITCODE -eq 0) { $lines.Add('- PASS: skill folders, names, README rows and house rules are in sync.') }
else { $attention++; $lines.Add('- **FAIL**:'); $lines.Add('```'); $lines.Add($drift); $lines.Add('```') }
$lines.Add('- Reminder: open `am-welcome` once and check that its example questions still match what the skills do.')

$lines.Add('')
$lines.Add('## Pinned dependencies')
$lines.Add('| Plugin | Pinned | Label | Upstream now | Status |')
$lines.Add('|---|---|---|---|---|')
$market = Get-Content (Join-Path $Root '.claude-plugin/marketplace.json') -Raw | ConvertFrom-Json
foreach ($p in $market.plugins) {
    $s = $p.source
    if ($s -is [string]) { continue }   # local plugins (./ and ./mods/...) ship with this repo
    $m = [regex]::Match([string]$s.url, 'github\.com/([^/]+/[^/.]+)')
    if (-not $m.Success -or -not $s.sha) { $attention++; $lines.Add("| $($p.name) | ? | ? | ? | UNVERIFIED: no GitHub url or sha |"); continue }
    $repo = $m.Groups[1].Value
    $pinned = [string]$s.sha
    $shortPin = if ($pinned.Length -ge 7) { $pinned.Substring(0, 7) } else { $pinned }

    # Check "Pinned to vX" label in description against upstream plugin.json (and git tag for whole-repo pins).
    $desc = if ($p.PSObject.Properties.Name -contains 'description') { [string]$p.description } else { '' }
    $lbl = Get-PinnedVersionLabel -Description $desc
    $labelCol = '-'
    if ($lbl.Found -and -not $lbl.Valid) {
        $attention++
        $labelCol = "**INVALID** ($($lbl.Raw))"
    }
    elseif ($lbl.Found) {
        $manifestVer = ''
        $manifestPath = if ($s.path) { "$(([string]$s.path).Trim('/'))/.claude-plugin/plugin.json" } else { '.claude-plugin/plugin.json' }
        $manifestRaw = gh api "repos/$repo/contents/${manifestPath}?ref=$pinned" -H 'Accept: application/vnd.github.raw' 2>$null
        if ($LASTEXITCODE -eq 0 -and $manifestRaw) {
            try {
                $manifestObj = ((@($manifestRaw) -join "`n").Trim()) | ConvertFrom-Json
                if ($manifestObj -and ($manifestObj.PSObject.Properties.Name -contains 'version') -and $manifestObj.version) {
                    $manifestVer = [string]$manifestObj.version
                }
            } catch { }
        }
        $tagSha = ''
        if (-not $s.path) {
            foreach ($tagRef in @("v$($lbl.Version)", $lbl.Version)) {
                $tagOut = gh api "repos/$repo/commits/$tagRef" --jq '.sha' 2>$null
                if ($LASTEXITCODE -eq 0 -and $tagOut) {
                    $cand = (@($tagOut) -join '').Trim()
                    if ($cand -match '^[0-9a-fA-F]{40}$') { $tagSha = $cand; break }
                }
            }
        }
        $cmp = Compare-PinnedVersionLabel -LabelVersion $lbl.Version -PinnedSha $pinned -ManifestVersion $manifestVer -TagSha $tagSha
        if ($cmp.Status -eq 'match') { $labelCol = "v$($lbl.Version) (ok)" }
        elseif ($cmp.Status -eq 'mismatch') { $attention++; $labelCol = "**MISMATCH**: $($cmp.Message)" }
        else { $attention++; $labelCol = "UNVERIFIED: $($cmp.Message)" }
    }

    # Pass query parameters with -F/-f, not an "&" in the endpoint: when gh resolves
    # to a .cmd shim, cmd.exe treats an unquoted "&" as a command separator and the
    # path filter is lost (the call then fails or queries the wrong thing).
    if ($s.path) { $json = gh api "repos/$repo/commits" -F per_page=1 -f "path=$($s.path)" 2>$null }
    else { $json = gh api "repos/$repo/commits" -F per_page=1 2>$null }
    if ($LASTEXITCODE -ne 0 -or -not $json) { $attention++; $lines.Add("| $($p.name) | $shortPin | $labelCol | ? | UNVERIFIED: GitHub API call failed |"); continue }
    $latest = ((@($json) -join "`n") | ConvertFrom-Json)[0].sha
    $shortLatest = if ($latest.Length -ge 7) { $latest.Substring(0, 7) } else { $latest }
    if ($latest -eq $pinned) { $lines.Add("| $($p.name) | $shortPin | $labelCol | $shortLatest | up to date |") }
    else {
        # $latest is the newest commit that touched the plugin's path. If it is BEHIND the pin
        # (or identical), the pin already contains every change to that path: up to date.
        $cRaw = gh api "repos/$repo/compare/$pinned...$latest" 2>$null
        $c = if ($LASTEXITCODE -eq 0 -and $cRaw) { (@($cRaw) -join "`n") | ConvertFrom-Json } else { $null }
        if (-not $c) { $attention++; $lines.Add("| $($p.name) | $shortPin | $labelCol | $shortLatest | UNVERIFIED: compare failed |") }
        elseif ($c.status -in 'behind', 'identical') { $lines.Add("| $($p.name) | $shortPin | $labelCol | $shortLatest | up to date (last change to this plugin is already in the pin) |") }
        else {
            $attention++
            $lines.Add("| $($p.name) | $shortPin | $labelCol | $shortLatest | **newer upstream** ($($c.status), $($c.ahead_by) commit(s) ahead). Review its changes (hooks, scripts) before bumping the sha. |")
        }
    }
}

$lines.Add('')
$lines.Add('## pyRevit')
$r = gh api repos/pyrevitlabs/pyRevit/releases/latest 2>$null | ConvertFrom-Json
$rel = if ($r) { "$($r.tag_name) ($($r.published_at))" } else { $null }
if ($rel) { $lines.Add("- Latest release: $rel. ``am-pyrevit7-setup`` installs the latest release with a signer check; test a new major version before users meet it.") }
else { $attention++; $lines.Add('- UNVERIFIED: could not read the latest pyRevit release.') }

if ($AttentionFile) { Set-Content -LiteralPath $AttentionFile -Value ([string]$attention) -Encoding ascii }
$header = if ($attention -gt 0) { "**$attention item(s) need attention.**" } else { 'Nothing needs attention this week.' }
Write-Output ("# Weekly archi-magic check`n`n" + $header + "`n`n" + ($lines -join "`n"))
