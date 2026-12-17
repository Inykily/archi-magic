<#
.SYNOPSIS
  Answers the Revit add-in security dialog with "Do Not Load" in a TEST Revit
  that scripts\revit-auto-test.ps1 -Start started. Never use it on the user's own Revit.

.DESCRIPTION
  Dot-source this file. It defines Resolve-AddinSecurityPrompt. The launch wait
  loop calls it on every poll, with the process id(s) of the test Revit.

  What it does, in this order:
    1. Looks only at top-level windows of the given process id(s)
       (EnumWindows + GetWindowThreadProcessId). It never touches another
       process or another window. It does not use the foreground window. A
       window that is not visible counts too: Windows hides the pop-up windows
       of a minimized owner window (the test Revit started with -Minimized),
       and Revit still waits for the answer. UI Automation cannot read a hidden
       window. So a hidden dialog of class #32770 with one of these two titles
       is first shown again without activating it (ShowWindow with
       SW_SHOWNOACTIVATE: no focus change, same place), and then read. The
       dialog stays visible after that, for the user to see.
    2. Matches only a window titled "Security - Unsigned Add-In" or
       "Security - Signed Add-In" (English Revit). Any other title: no click.
    3. Reads the dialog text with UI Automation (names the add-in and its path)
       and checks that a button named "Do Not Load" exists (a native task dialog
       shows it as class CCPushButton or CCCommandLink). Text or button not
       found: no click (status Unconfirmed).
    4. Text names pyRevit (pyRevit, PyRevitLoader): no click (status PyRevit).
       The agent host cannot load without pyRevit. The user must start Revit
       once and choose Always Load for pyRevit.
    5. Otherwise it presses Do Not Load:
         - window class #32770 (a native task dialog): SendMessageTimeout with
           TDM_CLICK_BUTTON (0x466) and button id 1003 (this works on a hidden
           task dialog too), then it checks that the window is destroyed
           (IsWindow). A window that is only hidden is NOT closed;
         - else, or when the window stays open: UI Automation InvokePattern on
           the "Do Not Load" button, then it checks again. (A native task
           dialog has no InvokePattern: there TDM_CLICK_BUTTON is the only way.)
       The button id 1003 is fixed in code. It never presses Always Load (1001)
       or Load Once (1002), never sends a keystroke, never uses the foreground
       window, never writes the CodeSigning registry key or a certificate store.

  Returns one object: Status, Title, Hwnd, Pid, AddinName, AddinPath, Text,
  Method, Message. Status is one of:
    None         no matching dialog window.
    Answered     Do Not Load pressed, and the window closed.
    PyRevit      the dialog is about pyRevit: nothing pressed. The caller stops with an error.
    NotAnswered  Do Not Load pressed, but the window is still open.
    Unconfirmed  a matching title, but the text or the button could not be read: nothing pressed.
                 This is also the result for a hidden dialog that UI Automation cannot read.

  Revit does not store a Do Not Load answer. The user's normal Revit does not change.
  Windows PowerShell 5.1, ASCII only, also under Set-StrictMode -Version 2.
#>

function Initialize-AddinPromptNative {
    if ('AmAddinPromptNative' -as [type]) { return }
    Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public static class AmAddinPromptNative {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumWindowsProc cb, IntPtr lParam);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] static extern bool IsWindow(IntPtr hWnd);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam, uint flags, uint timeout, out IntPtr result);

    public class Win {
        public long Hwnd;
        public uint Pid;
        public string Title;
        public string ClassName;
        public bool Visible;
    }

    // Visible top-level windows that belong to one of the given process ids. Nothing else is returned.
    public static List<Win> TopLevel(uint[] pids) {
        return TopLevel(pids, false);
    }

    // Top-level windows that belong to one of the given process ids. With includeHidden, a window that is not
    // visible is returned too (Windows hides the pop-up windows of a minimized owner). Nothing else is returned.
    public static List<Win> TopLevel(uint[] pids, bool includeHidden) {
        List<Win> found = new List<Win>();
        List<uint> want = new List<uint>(pids);
        EnumWindows(delegate (IntPtr h, IntPtr l) {
            uint pid;
            GetWindowThreadProcessId(h, out pid);
            if (!want.Contains(pid)) { return true; }
            bool vis = IsWindowVisible(h);
            if (!vis && !includeHidden) { return true; }
            StringBuilder t = new StringBuilder(256);
            GetWindowText(h, t, 256);
            StringBuilder c = new StringBuilder(256);
            GetClassName(h, c, 256);
            Win w = new Win();
            w.Hwnd = h.ToInt64(); w.Pid = pid; w.Title = t.ToString(); w.ClassName = c.ToString(); w.Visible = vis;
            found.Add(w);
            return true;
        }, IntPtr.Zero);
        return found;
    }

    // True while the window exists. A window that is only hidden still exists: Revit still waits on it.
    public static bool IsOpen(long hwnd) {
        return IsWindow(new IntPtr(hwnd));
    }

    // Shows a hidden window again without activating it (SW_SHOWNOACTIVATE = 4): no focus change, no keystroke.
    public static void ShowNoActivate(long hwnd) {
        ShowWindow(new IntPtr(hwnd), 4);
    }

    // TDM_CLICK_BUTTON (WM_USER + 102 = 0x466) with button id 1003 (Do Not Load). The id is fixed here on purpose:
    // there is no way to press another button with this method.
    public static bool ClickDoNotLoad(long hwnd) {
        IntPtr res;
        IntPtr r = SendMessageTimeout(new IntPtr(hwnd), 0x466, new IntPtr(1003), IntPtr.Zero, 2 /* SMTO_ABORTIFHUNG */, 2000, out res);
        return r != IntPtr.Zero;
    }
}
'@
}

# The title of the dialog that this helper answers. English Revit only.
function Test-AddinSecurityTitle([string]$Title) {
    return ($Title -match '^\s*Security - (Unsigned|Signed) Add-In\s*$')
}

# Reads the dialog with UI Automation. Returns @{ Ok; Text; Button; Error }. Button is the "Do Not Load" element or $null.
function Read-AddinPromptDialog([long]$Hwnd) {
    $r = @{ Ok = $false; Text = ''; Button = $null; Error = '' }
    try {
        Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes -ErrorAction Stop
        $root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$Hwnd)
        $items = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
        $texts = New-Object System.Collections.Generic.List[string]
        foreach ($e in $items) {
            $name = [string]$e.Current.Name
            if (-not $name) { continue }
            # A native task dialog shows its buttons as Pane elements of class CCPushButton or CCCommandLink
            # (checked with a real task dialog: no InvokePattern there). Other dialogs use ControlType Button.
            $cls = [string]$e.Current.ClassName
            $isButton = ($e.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button) -or ($cls -match '^(CCPushButton|CCCommandLink|Button)$')
            if ($isButton) {
                if ($null -eq $r.Button -and $name -match '^\s*&?Do Not Load\b') { $r.Button = $e }
            } elseif (-not $texts.Contains($name)) {
                $texts.Add($name)
            }
        }
        $r.Text = ($texts.ToArray() -join "`n")
        $r.Ok = $true
    } catch {
        $r.Error = $_.Exception.Message
    }
    return $r
}

# Best effort: the add-in name and path from the dialog text. The text layout is not documented.
function Get-AddinPromptFacts([string]$Text) {
    $name = ''; $path = ''
    $pm = [regex]::Match($Text, '[A-Za-z]:\\[^\r\n"<>|]+?\.(addin|dll)\b')
    if ($pm.Success) { $path = $pm.Value }
    $nm = [regex]::Match($Text, '(?im)^\s*(?:Add-?in\s+)?Name\s*[:=]\s*(.+?)\s*$')
    if ($nm.Success) { $name = $nm.Groups[1].Value }
    if (-not $name -and $path) { $name = [IO.Path]::GetFileName($path) }
    if (-not $name) {
        $fm = [regex]::Match($Text, '[\w.\-]+\.addin\b')
        if ($fm.Success) { $name = $fm.Value }
    }
    if (-not $name) { $name = '(unknown)' }
    return @{ Name = $name; Path = $path }
}

# Looks for the add-in security dialog of the given test Revit process(es) and answers it with Do Not Load.
function Resolve-AddinSecurityPrompt {
    [CmdletBinding()]
    param([Parameter(Mandatory = $true)][AllowEmptyCollection()][int[]]$RevitPid)
    $res = [pscustomobject]@{
        Status = 'None'; Title = ''; Hwnd = [long]0; Pid = [int]0; AddinName = ''; AddinPath = ''; Text = ''; Method = ''; Message = ''
    }
    if (@($RevitPid | Where-Object { $_ -gt 0 }).Count -eq 0) { return $res }
    Initialize-AddinPromptNative
    $pids = [uint32[]]@($RevitPid | Where-Object { $_ -gt 0 } | ForEach-Object { [uint32]$_ })
    # includeHidden: only the two security titles pass the filter, so no other hidden window is looked at.
    $wins = @([AmAddinPromptNative]::TopLevel($pids, $true) | Where-Object { Test-AddinSecurityTitle $_.Title })
    if ($wins.Count -eq 0) { return $res }
    $w = $wins[0]
    $res.Title = [string]$w.Title; $res.Hwnd = [long]$w.Hwnd; $res.Pid = [int]$w.Pid

    # UI Automation cannot read a hidden window: show a hidden native task dialog again (no activation), then read it.
    if (-not $w.Visible -and $w.ClassName -eq '#32770') {
        [AmAddinPromptNative]::ShowNoActivate($w.Hwnd)
        Start-Sleep -Milliseconds 300
    }
    $dlg = Read-AddinPromptDialog $w.Hwnd
    $res.Text = [string]$dlg.Text
    if (-not $dlg.Ok -or -not $res.Text -or $null -eq $dlg.Button) {
        $res.Status = 'Unconfirmed'
        $why = $(if (-not $dlg.Ok) { "UI Automation failed: $($dlg.Error)" } elseif (-not $res.Text) { 'no text found' } else { 'no "Do Not Load" button found' })
        $res.Message = "A '$($res.Title)' window of pid $($res.Pid) was found, but it was not answered ($why)."
        return $res
    }
    $facts = Get-AddinPromptFacts $res.Text
    $res.AddinName = $facts.Name; $res.AddinPath = $facts.Path

    if ($res.Text -match '(?i)pyrevit' -or $res.Title -match '(?i)pyrevit') {
        $res.Status = 'PyRevit'
        $res.Message = 'The Security dialog is about pyRevit. Nothing was pressed. The agent host cannot load without pyRevit. Start Revit once by hand and choose Always Load for pyRevit.'
        return $res
    }

    # 1. A native task dialog: TDM_CLICK_BUTTON with the fixed id 1003.
    if ($w.ClassName -eq '#32770') {
        $sent = [AmAddinPromptNative]::ClickDoNotLoad($w.Hwnd)
        if ($sent) {
            for ($i = 0; $i -lt 20; $i++) {
                if (-not [AmAddinPromptNative]::IsOpen($w.Hwnd)) { break }
                Start-Sleep -Milliseconds 150
            }
            if (-not [AmAddinPromptNative]::IsOpen($w.Hwnd)) {
                $res.Status = 'Answered'; $res.Method = 'TDM_CLICK_BUTTON'
                $res.Message = "Do Not Load answered (TDM_CLICK_BUTTON) for $($res.AddinName)."
                return $res
            }
        }
    }
    # 2. Fallback (also for a window class that is not #32770): UI Automation InvokePattern on the Do Not Load button only.
    try {
        $inv = $dlg.Button.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        $inv.Invoke()
        for ($i = 0; $i -lt 20; $i++) {
            if (-not [AmAddinPromptNative]::IsOpen($w.Hwnd)) { break }
            Start-Sleep -Milliseconds 150
        }
        if (-not [AmAddinPromptNative]::IsOpen($w.Hwnd)) {
            $res.Status = 'Answered'; $res.Method = 'UIA Invoke'
            $res.Message = "Do Not Load answered (UI Automation) for $($res.AddinName)."
            return $res
        }
    } catch {
        $res.Message = "UI Automation Invoke failed: $($_.Exception.Message)"
    }
    $res.Status = 'NotAnswered'
    if (-not $res.Message) { $res.Message = "Do Not Load was pressed for $($res.AddinName), but the window is still open." }
    return $res
}

# ---- The part of one -Start run that decides WHICH processes may be answered ------------------------------------

# State of one -Start run: the pid of the process that -Start started, the Revit pids that were already running
# before the start (never touched), and the file name of the test copy that -Start opened.
function New-AddinPromptState {
    param([int]$StartedPid, [int[]]$PidsBefore = @(), [string]$CopyName = '')
    return @{
        StartedPid = $StartedPid; PidsBefore = $PidsBefore; CopyName = $CopyName; AgentPid = 0
        TestPids = @(); PollCount = 0
        Skipped = (New-Object System.Collections.Generic.List[string]); Warned = @{}
    }
}

# The process ids of the TEST Revit: the process that -Start started, plus a NEW Revit.exe (not running before the
# start) whose command line holds the name of the test copy. A Revit that ran before -Start is never in the list.
# $Extra (the pid that the agent host lists) counts only when it is new and its command line is not readable or
# holds the test copy name. Returns the pids (write @(Get-TestRevitPids ...): a list of 0 or 1 pid is not an array).
function Get-TestRevitPids {
    param([int]$StartedPid, [int[]]$Before = @(), [string]$CopyName = '', [int]$Extra = 0)
    $ids = New-Object System.Collections.Generic.List[int]
    if ($StartedPid -gt 0) { $ids.Add($StartedPid) }
    try {
        $cands = @(Get-CimInstance -ClassName Win32_Process -Filter "Name = 'Revit.exe'" -ErrorAction Stop)
        foreach ($c in $cands) {
            $id = [int]$c.ProcessId
            if (($Before -contains $id) -or $ids.Contains($id)) { continue }
            $cmd = [string]$c.CommandLine
            if ($CopyName -and $cmd -and $cmd.IndexOf($CopyName, [StringComparison]::OrdinalIgnoreCase) -ge 0) { $ids.Add($id) }
            elseif ($id -eq $Extra -and (-not $cmd -or -not $CopyName)) { $ids.Add($id) }
        }
    } catch {
        if ($Extra -gt 0 -and -not ($Before -contains $Extra) -and -not $ids.Contains($Extra)) { $ids.Add($Extra) }
    }
    return $ids.ToArray()
}

# One poll for one -Start run. Answers the add-in security dialog of the test Revit with Do Not Load; several dialogs in
# a row are answered one after the other. Returns the events (write @(Update-AddinPromptState ...); the caller prints them):
#   Kind Answered : Do Not Load was pressed (AddinName, AddinPath, Method, Pid).
#   Kind PyRevit  : the dialog is about pyRevit, nothing was pressed (the caller must stop with an error).
#   Kind Warn     : a dialog could not be answered, or the check failed (printed once per window).
function Update-AddinPromptState {
    param([hashtable]$State)
    $events = New-Object System.Collections.Generic.List[object]
    try {
        if (($State.PollCount % 5) -eq 0 -or $State.TestPids.Count -eq 0) {
            $State.TestPids = @(Get-TestRevitPids -StartedPid $State.StartedPid -Before $State.PidsBefore -CopyName $State.CopyName -Extra $State.AgentPid)
        }
        $State.PollCount = $State.PollCount + 1
        for ($i = 0; $i -lt 30; $i++) {
            $r = Resolve-AddinSecurityPrompt -RevitPid $State.TestPids
            if ($r.Status -eq 'None') { break }
            if ($r.Status -eq 'Answered') {
                [void]$State.Skipped.Add($r.AddinName)
                $events.Add([pscustomobject]@{ Kind = 'Answered'; AddinName = $r.AddinName; AddinPath = $r.AddinPath; Method = $r.Method; Pid = $r.Pid; Message = $r.Message })
                Start-Sleep -Milliseconds 700
                continue
            }
            if ($r.Status -eq 'PyRevit') {
                $events.Add([pscustomobject]@{ Kind = 'PyRevit'; AddinName = $r.AddinName; AddinPath = $r.AddinPath; Method = ''; Pid = $r.Pid; Message = $r.Message })
                break
            }
            $key = [string]$r.Hwnd
            if (-not $State.Warned.ContainsKey($key)) {
                $State.Warned[$key] = $true
                $events.Add([pscustomobject]@{ Kind = 'Warn'; AddinName = $r.AddinName; AddinPath = $r.AddinPath; Method = ''; Pid = $r.Pid; Message = $r.Message })
            }
            break
        }
    } catch {
        if (-not $State.Warned.ContainsKey('error')) {
            $State.Warned['error'] = $true
            $events.Add([pscustomobject]@{ Kind = 'Warn'; AddinName = ''; AddinPath = ''; Method = ''; Pid = 0; Message = "The add-in security dialog check failed: $($_.Exception.Message). Nothing was pressed." })
        }
    }
    return $events.ToArray()
}
