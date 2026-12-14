<#
.SYNOPSIS
  Connect archi-magic to another AI tool: skills, instructions and the pyRevit MCP server.

.DESCRIPTION
  Does three things for one tool. It needs no admin rights.
    a) Skills: makes one directory junction for each skill in the skills folder of the tool.
       Each junction points at a skill folder of this repository. A folder with the same
       name that already exists is never changed: the script skips it and says so.
    b) Instructions: adds a managed block between the markers
       <!-- archi-magic:begin --> and <!-- archi-magic:end --> to AGENTS.md (GEMINI.md for gemini).
       Antigravity (CLI and IDE) reads AGENTS.md.
       The block holds the absolute path of providers\shared\ARCHI-MAGIC.md.
       Running the script again replaces only the text between the markers.
       Text outside the markers is never changed.
    c) MCP: runs "pyrevit mcp install <client>" (with --project for project scope where the
       client supports it). For gemini and antigravity the script prints a JSON snippet and edits nothing.

  -Remove undoes exactly what the script added: the junctions that point into this repository,
  the managed block, and the MCP entry ("pyrevit mcp uninstall <client>").

  Provider notes (what is unconfirmed) are in providers\<tool>\README.md.

.PARAMETER Provider
  codex, cursor, vscode-copilot, opencode, gemini, antigravity or doubao.

.PARAMETER Workspace
  Your project folder. Required for -Scope project.

.PARAMETER Scope
  project (default) or user. User scope writes into your home folder.

.PARAMETER WhatIf
  Print every action and change nothing.

.PARAMETER Remove
  Undo what the script added.

.PARAMETER PyRevit
  Path of pyrevit.exe. Default: %APPDATA%\pyRevit-Master\bin\pyrevit.exe.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-provider.ps1 -Provider cursor -Workspace C:\Work\MyProject -WhatIf

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-provider.ps1 -Provider cursor -Workspace C:\Work\MyProject -Remove
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('codex', 'cursor', 'vscode-copilot', 'opencode', 'gemini', 'antigravity', 'doubao')]
    [string]$Provider,
    [string]$Workspace,
    [ValidateSet('project', 'user')]
    [string]$Scope = 'project',
    [switch]$WhatIf,
    [switch]$Remove,
    [string]$PyRevit
)
$ErrorActionPreference = 'Stop'

$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).ProviderPath
$SharedFile = Join-Path $RepoRoot 'providers\shared\ARCHI-MAGIC.md'
$IndexFile = Join-Path $RepoRoot 'providers\shared\skills-index.md'
if (-not $PyRevit) { $PyRevit = Join-Path $env:APPDATA 'pyRevit-Master\bin\pyrevit.exe' }
$Begin = '<!-- archi-magic:begin -->'
$End = '<!-- archi-magic:end -->'
$NL = "`r`n"
$utf8 = New-Object System.Text.UTF8Encoding $false

function Say([string]$msg) { Write-Host $msg }
function Plan([string]$msg) { Write-Host ('[what-if] ' + $msg) }

# Per tool: skills folder (project, user), instruction file name, user-scope instruction file,
# the client name of "pyrevit mcp", and whether that client has --project.
$home1 = $env:USERPROFILE
$cfg = @{
    'codex'          = @{ SkillsProject = '.agents\skills'; SkillsUser = (Join-Path $home1 '.agents\skills');
                          InstrName = 'AGENTS.md'; InstrUser = (Join-Path $home1 '.codex\AGENTS.md');
                          Client = 'codex'; HasProject = $false }
    'cursor'         = @{ SkillsProject = '.cursor\skills'; SkillsUser = (Join-Path $home1 '.cursor\skills');
                          InstrName = 'AGENTS.md'; InstrUser = $null;
                          Client = 'cursor'; HasProject = $true }
    'vscode-copilot' = @{ SkillsProject = '.github\skills'; SkillsUser = (Join-Path $home1 '.copilot\skills');
                          InstrName = 'AGENTS.md'; InstrUser = $null;
                          Client = 'vscode'; HasProject = $true }
    'opencode'       = @{ SkillsProject = '.opencode\skills'; SkillsUser = (Join-Path $home1 '.config\opencode\skills');
                          InstrName = 'AGENTS.md'; InstrUser = (Join-Path $home1 '.config\opencode\AGENTS.md');
                          Client = 'opencode'; HasProject = $true }
    'gemini'         = @{ SkillsProject = '.gemini\skills'; SkillsUser = (Join-Path $home1 '.gemini\skills');
                          InstrName = 'GEMINI.md'; InstrUser = (Join-Path $home1 '.gemini\GEMINI.md');
                          Client = $null; HasProject = $false }
    'antigravity'    = @{ SkillsProject = '.agents\skills'; SkillsUser = (Join-Path $home1 '.gemini\config\skills');
                          InstrName = 'AGENTS.md'; InstrUser = (Join-Path $home1 '.gemini\AGENTS.md');
                          Client = $null; HasProject = $false }
    'doubao'         = @{ SkillsProject = '.agents\skills'; SkillsUser = (Join-Path $home1 '.agents\skills');
                          InstrName = 'AGENTS.md'; InstrUser = $null;
                          Client = $null; HasProject = $false }
}
$c = $cfg[$Provider]

if ($Scope -eq 'project') {
    if (-not $Workspace) { throw 'Scope project needs -Workspace <your project folder>.' }
    if (-not (Test-Path -LiteralPath $Workspace -PathType Container)) { throw "Workspace folder not found: $Workspace" }
    $Workspace = (Resolve-Path -LiteralPath $Workspace).ProviderPath
    $skillsDir = Join-Path $Workspace $c.SkillsProject
    $instrFile = Join-Path $Workspace $c.InstrName
} else {
    $skillsDir = $c.SkillsUser
    $instrFile = $c.InstrUser
}

# ---- skills ----
function Get-SkillFolders {
    $list = New-Object System.Collections.Generic.List[object]
    $roots = @((Join-Path $RepoRoot 'skills'))
    $plug = Join-Path $RepoRoot 'plugins'
    if (Test-Path -LiteralPath $plug) {
        foreach ($p in Get-ChildItem -LiteralPath $plug -Directory) { $roots += (Join-Path $p.FullName 'skills') }
    }
    foreach ($r in $roots) {
        if (-not (Test-Path -LiteralPath $r)) { continue }
        foreach ($d in Get-ChildItem -LiteralPath $r -Directory) {
            if (Test-Path -LiteralPath (Join-Path $d.FullName 'SKILL.md')) { $list.Add($d) }
        }
    }
    return $list
}

function Get-JunctionTarget([string]$path) {
    $item = Get-Item -LiteralPath $path -Force
    if (-not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { return $null }
    $t = $item.Target
    if ($t -is [array]) { $t = $t[0] }
    return $t
}
function Same-Path([string]$a, [string]$b) {
    if (-not $a -or -not $b) { return $false }
    $x = $a.TrimEnd('\').Replace('\\?\', '')
    $y = $b.TrimEnd('\').Replace('\\?\', '')
    return ($x -ieq $y)
}

function Install-Skills {
    Say "Skills folder: $skillsDir"
    $made = 0; $skipped = 0; $kept = 0
    if (-not (Test-Path -LiteralPath $skillsDir)) {
        if ($WhatIf) { Plan "create folder $skillsDir" } else { New-Item -ItemType Directory -Path $skillsDir -Force | Out-Null }
    }
    foreach ($s in Get-SkillFolders) {
        $link = Join-Path $skillsDir $s.Name
        if (Test-Path -LiteralPath $link) {
            $t = Get-JunctionTarget $link
            if ($t -and (Same-Path $t $s.FullName)) { $kept++; continue }
            Say "  skip $($s.Name): a folder with this name already exists (not changed)"
            $skipped++; continue
        }
        if ($WhatIf) { Plan "junction $link -> $($s.FullName)" }
        else { New-Item -ItemType Junction -Path $link -Value $s.FullName | Out-Null }
        $made++
    }
    Say "  junctions made: $made, already linked: $kept, skipped: $skipped"
}

function Remove-Skills {
    Say "Skills folder: $skillsDir"
    $gone = 0
    if (-not (Test-Path -LiteralPath $skillsDir)) { Say '  nothing to remove'; return }
    foreach ($s in Get-SkillFolders) {
        $link = Join-Path $skillsDir $s.Name
        if (-not (Test-Path -LiteralPath $link)) { continue }
        $t = Get-JunctionTarget $link
        if ($t -and (Same-Path $t $s.FullName)) {
            if ($WhatIf) { Plan "remove junction $link" }
            else { [IO.Directory]::Delete($link) }   # non-recursive: removes the junction only
            $gone++
        }
    }
    Say "  junctions removed: $gone"
}

# ---- instructions block ----
function New-Block {
    $lines = @(
        $Begin,
        '## archi-magic',
        '',
        'This project uses archi-magic skills for Revit and Rhino work.',
        "At the start of each session, read this file first: $SharedFile",
        "The list of skills is in: $IndexFile",
        $End
    )
    return ($lines -join $NL)
}

function Install-Instructions {
    if (-not $instrFile) {
        Say "Instructions: $Provider has no instruction file in user scope. Add the text of providers\$Provider\README.md by hand."
        return
    }
    Say "Instructions file: $instrFile"
    $block = New-Block
    $exists = Test-Path -LiteralPath $instrFile
    $text = ''
    if ($exists) { $text = [IO.File]::ReadAllText($instrFile, $utf8) }
    $pattern = [regex]::Escape($Begin) + '[\s\S]*?' + [regex]::Escape($End)
    if ([regex]::IsMatch($text, $pattern)) {
        $new = [regex]::Replace($text, $pattern, { param($m) $block }, 1)
        if ($new -ceq $text) { Say '  managed block already current'; return }
        if ($WhatIf) { Plan "update managed block in $instrFile"; return }
        [IO.File]::WriteAllText($instrFile, $new, $utf8)
        Say '  managed block updated'
        return
    }
    if ($text.Length -eq 0) { $new = $block + $NL }
    else {
        $sep = ''
        if (-not $text.EndsWith("`n")) { $sep = $NL }
        $new = $text + $sep + $NL + $block + $NL
    }
    if ($WhatIf) { Plan "add managed block to $instrFile"; return }
    $dir = Split-Path -Parent $instrFile
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    [IO.File]::WriteAllText($instrFile, $new, $utf8)
    Say '  managed block added'
}

function Remove-Instructions {
    if (-not $instrFile) { Say '  no instruction file for this scope'; return }
    Say "Instructions file: $instrFile"
    if (-not (Test-Path -LiteralPath $instrFile)) { Say '  nothing to remove'; return }
    $text = [IO.File]::ReadAllText($instrFile, $utf8)
    # The block, the newline after it, and the one blank-line break that the installer put before it.
    $pattern = '(\r?\n)?' + [regex]::Escape($Begin) + '[\s\S]*?' + [regex]::Escape($End) + '(\r?\n)?'
    $m = [regex]::Match($text, $pattern)
    if (-not $m.Success) { Say '  no managed block found'; return }
    $new = $text.Remove($m.Index, $m.Length)
    if ($new.Trim().Length -eq 0) {
        if ($WhatIf) { Plan "delete $instrFile (only the managed block was in it)" }
        else { Remove-Item -LiteralPath $instrFile -Force }
        Say '  managed block removed (file deleted, it held nothing else)'
        return
    }
    if ($WhatIf) { Plan "remove managed block from $instrFile"; return }
    [IO.File]::WriteAllText($instrFile, $new, $utf8)
    Say '  managed block removed'
}

# ---- MCP ----
function Invoke-PyRevitMcp([string]$verb) {
    $clientName = $c.Client
    if (-not $clientName) {
        if ($Provider -eq 'doubao') {
            if ($verb -eq 'install') {
                Say 'MCP: "pyrevit mcp install" has no doubao client. Add a custom connector in the Doubao app by hand.'
                Say '     Steps and fields: providers\doubao\README.md, section "MCP (pyRevit)".'
                Say '     Server name: pyrevit   Transport: STDIO   Arguments: mcp   Environment: none'
                Say ('     Command: ' + $PyRevit)
                Say '     The connector works only in local-computer mode. This script edits no config file.'
            } else {
                Say 'MCP: the doubao connector was added by hand. Remove the pyrevit connector in the app (Plugins, Manage) by hand.'
            }
            return
        }
        $exe = $PyRevit.Replace('\', '\\')
        if ($Provider -eq 'antigravity') {
            if ($Scope -eq 'project') { $mcpFile = '.agents\mcp_config.json' } else { $mcpFile = '~\.gemini\config\mcp_config.json' }
            if ($verb -eq 'install') {
                Say 'MCP: "pyrevit mcp install" has no antigravity client. Add this to the MCP config file by hand'
                Say "     ($mcpFile). The script does not edit that file."
                Say ('  { "mcpServers": { "pyrevit": { "command": "' + $exe + '", "args": ["mcp"], "timeoutSeconds": 3600 } } }')
            } else {
                Say "MCP: the antigravity entry was added by hand. Remove the pyrevit key from $mcpFile by hand."
            }
            return
        }
        if ($verb -eq 'install') {
            Say 'MCP: gemini has no "pyrevit mcp install" client. Add this to settings.json by hand'
            Say '     (project: .gemini\settings.json, user: ~\.gemini\settings.json). The script does not edit that file.'
            Say ('  { "mcpServers": { "pyrevit": { "command": "' + $exe + '", "args": ["mcp"], "timeout": 600000, "trust": false } } }')
        } else {
            Say 'MCP: gemini entry was added by hand. Remove the "pyrevit" key from settings.json by hand.'
        }
        return
    }
    $mcpArgs = @('mcp', $verb, $clientName)
    if ($Scope -eq 'project') {
        if (-not $c.HasProject) {
            Say "MCP: $clientName has no --project mode in pyrevit mcp. Skipped. Use -Scope user to register it for your user."
            return
        }
        $mcpArgs += '--project'
    }
    $shown = ($mcpArgs -join ' ')
    if ($WhatIf) { Plan "run: $PyRevit $shown (folder: $(if ($Scope -eq 'project') { $Workspace } else { 'current' }))"; return }
    if (-not (Test-Path -LiteralPath $PyRevit)) {
        Say "MCP: pyrevit.exe not found at $PyRevit. Skipped. Install pyRevit 7 (skill am-pyrevit7-setup) or pass -PyRevit <exe>."
        return
    }
    Say "MCP: pyrevit $shown"
    if ($Scope -eq 'project') { Push-Location -LiteralPath $Workspace }
    try {
        & $PyRevit @mcpArgs | ForEach-Object { Say ('  ' + $_) }
        if ($LASTEXITCODE -ne 0) { Say "  warning: pyrevit exit code $LASTEXITCODE" }
    } finally {
        if ($Scope -eq 'project') { Pop-Location }
    }
}

# ---- run ----
Say "Provider: $Provider   Scope: $Scope   Remove: $($Remove.IsPresent)   WhatIf: $($WhatIf.IsPresent)"
if ($Remove) {
    Remove-Skills
    Remove-Instructions
    Invoke-PyRevitMcp 'uninstall'
} else {
    if (-not (Test-Path -LiteralPath $SharedFile)) { throw "Shared file not found: $SharedFile" }
    Install-Skills
    Install-Instructions
    Invoke-PyRevitMcp 'install'
}
Say 'Done.'
