<#
  Pure helpers for marketplace.json pinned-version labels ("Pinned to vX.Y.Z").
  No network, no files. ASCII only. Works in Windows PowerShell 5.1 and pwsh 7.

  Get-PinnedVersionLabel      : extracts a "Pinned to ..." clause from a description.
  Compare-PinnedVersionLabel  : checks a label version against upstream plugin.json
                                version and/or upstream git tag commit SHA.
#>
function Get-PinnedVersionLabel {
    param([string]$Description)
    if ([string]::IsNullOrWhiteSpace($Description)) {
        return [pscustomobject]@{ Found = $false; Valid = $true; Raw = ''; Version = '' }
    }
    $m = [regex]::Match($Description, '(?i)\bPinned\s+to(?:\s+([^\s,;()]+))?')
    if (-not $m.Success) {
        return [pscustomobject]@{ Found = $false; Valid = $true; Raw = ''; Version = '' }
    }
    $raw = if ($m.Groups[1].Success) { $m.Groups[1].Value.TrimEnd('.') } else { '' }
    $vm = [regex]::Match($raw, '^v([0-9]+(?:\.[0-9]+)*(?:-[0-9A-Za-z.-]+)?)$')
    if (-not $vm.Success) {
        return [pscustomobject]@{ Found = $true; Valid = $false; Raw = $raw; Version = '' }
    }
    return [pscustomobject]@{ Found = $true; Valid = $true; Raw = $raw; Version = $vm.Groups[1].Value }
}

function Compare-PinnedVersionLabel {
    param(
        [string]$LabelVersion,
        [string]$PinnedSha,
        [string]$ManifestVersion = '',
        [string]$TagSha = ''
    )
    $want = ([string]$LabelVersion).Trim() -replace '^[vV]', ''
    $man = ([string]$ManifestVersion).Trim() -replace '^[vV]', ''
    $pin = ([string]$PinnedSha).Trim().ToLowerInvariant()
    $tag = ([string]$TagSha).Trim().ToLowerInvariant()
    $shortPin = if ($pin.Length -ge 7) { $pin.Substring(0, 7) } else { $pin }
    $shortTag = if ($tag.Length -ge 7) { $tag.Substring(0, 7) } else { $tag }

    if ($man) {
        if ($man -ne $want) {
            return [pscustomobject]@{
                Status  = 'mismatch'
                Message = "label says v$want, upstream plugin.json at $shortPin says v$man"
            }
        }
        if ($tag -and ($tag -ne $pin)) {
            return [pscustomobject]@{
                Status  = 'mismatch'
                Message = "label says v$want (plugin.json matches), but upstream tag v$want points to $shortTag, not $shortPin"
            }
        }
        if ($tag) {
            return [pscustomobject]@{
                Status  = 'match'
                Message = "v$want matches upstream plugin.json and tag"
            }
        }
        return [pscustomobject]@{
            Status  = 'match'
            Message = "v$want matches upstream plugin.json"
        }
    }

    if ($tag) {
        if ($tag -eq $pin) {
            return [pscustomobject]@{
                Status  = 'match'
                Message = "v$want matches upstream tag"
            }
        }
        return [pscustomobject]@{
            Status  = 'mismatch'
            Message = "label says v$want, but upstream tag v$want points to $shortTag, not $shortPin"
        }
    }

    return [pscustomobject]@{
        Status  = 'unverified'
        Message = "could not confirm v$want at $shortPin (no upstream plugin.json version or matching tag)"
    }
}
