<#
.SYNOPSIS
  archi-magic usage guard: core library. Dot-source it. It defines functions only
  and runs nothing.

.DESCRIPTION
  The guard watches plan usage. This library keeps the state file and makes the
  decisions. It never reads a credential file and never uses the network. A
  reading comes from the model (get_usage) or from a documented statusLine field.
  The caller passes it in.

  State file: %LOCALAPPDATA%\archi-magic\usage-guard.json (UTF-8 without BOM).
  Every time is an ISO 8601 round-trip string in UTC ("o" format). Keys:
    enabled               true or false
    thresholds            { fiveHour, weekly }  percent; a bad value means the default
    checkIntervalMinutes  minutes between checks; a bad value means the default
    lastCheck, lastNudge  time of the last reading, time of the last nudge
    readings              { fiveHour, weekly }, each { percent, resetsAt, source,
                          recordedAt } or null. resetsAt can be null.
    overage               { percent, recordedAt }
    planStatus            ok | not_applicable | unavailable
    planStatusAt          time of planStatus
    pausedUntil           resume time (reset time + buffer), or null
    resumeUnknown         true when the guard is over a limit but no reset time is known
    wrapupAnnouncedAt     time when the wrap-up nudge went out, or null
    overageApproval       { window, windowResetsAt, approvedAt }  one limit window only
    noSourceSession       session id that already got the "no usage source" nudge

  Read-UsageGuardState always returns an object with every key. A missing key
  is null (or the default for enabled and resumeUnknown). Callers never test for
  a missing property. It adds one more property, Unreadable, that is true when
  the file exists but cannot be used.

  The caller picks the weekly reading. The core stores what it is given. The
  weekly percent is the highest weekly window.

  Callers: wrap a call to Get-UsageOverWindows in @() to get an array.
#>

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

function Get-UsageGuardProp($Object, [string]$Name) {
    # Read a property or key. Missing object or missing key gives null.
    if ($null -eq $Object) { return $null }
    if ($Object -is [System.Collections.IDictionary]) {
        if ($Object.Contains($Name)) { return $Object[$Name] }
        return $null
    }
    $prop = $Object.PSObject.Properties[$Name]
    if ($null -eq $prop) { return $null }
    return $prop.Value
}

function ConvertTo-UsageGuardNumber($Value) {
    # A number, a numeric text, or null. A boolean, a list or NaN gives null.
    if ($null -eq $Value) { return $null }
    if ($Value -is [bool]) { return $null }
    $d = 0.0
    if ($Value -is [string]) {
        if (-not [double]::TryParse($Value, [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$d)) { return $null }
    }
    elseif ($Value -is [int] -or $Value -is [long] -or $Value -is [double] -or $Value -is [single] -or
            $Value -is [decimal] -or $Value -is [int16] -or $Value -is [byte] -or $Value -is [uint32] -or $Value -is [uint64]) {
        $d = [double]$Value
    }
    else { return $null }
    if ([double]::IsNaN($d) -or [double]::IsInfinity($d)) { return $null }
    return $d
}

function ConvertTo-UsageGuardTime($Value) {
    # A UTC [datetime] or null. Accepts a [datetime] or a date text.
    # Windows PowerShell 5.1 gives date strings from ConvertFrom-Json, so parse them here.
    if ($null -eq $Value) { return $null }
    if ($Value -is [datetime]) {
        if ($Value.Kind -eq [DateTimeKind]::Local) { return $Value.ToUniversalTime() }
        return [datetime]::SpecifyKind($Value, [DateTimeKind]::Utc)
    }
    if ($Value -is [DateTimeOffset]) { return $Value.UtcDateTime }
    if ($Value -isnot [string]) { return $null }
    if ([string]::IsNullOrWhiteSpace($Value)) { return $null }
    try {
        return [datetime]::Parse($Value.Trim(), [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::AdjustToUniversal)
    } catch { return $null }
}

function Format-UsageGuardTime($Value) {
    # An ISO 8601 round-trip UTC string, or null.
    $t = ConvertTo-UsageGuardTime $Value
    if ($null -eq $t) { return $null }
    return $t.ToString('o', [Globalization.CultureInfo]::InvariantCulture)
}

function ConvertTo-UsageGuardText($Value) {
    if ($null -eq $Value) { return $null }
    if ($Value -isnot [string] -and $Value -isnot [ValueType]) { return $null }
    $text = [string]$Value
    if ($text -eq '') { return $null }
    return $text
}

function ConvertTo-UsageGuardReading($Raw) {
    # A clean reading { percent, resetsAt, source, recordedAt }, or null when the percent is not a number.
    if ($null -eq $Raw) { return $null }
    $percent = ConvertTo-UsageGuardNumber (Get-UsageGuardProp $Raw 'percent')
    if ($null -eq $percent) { return $null }
    return [pscustomobject][ordered]@{
        percent    = $percent
        resetsAt   = (Format-UsageGuardTime (Get-UsageGuardProp $Raw 'resetsAt'))
        source     = (ConvertTo-UsageGuardText (Get-UsageGuardProp $Raw 'source'))
        recordedAt = (Format-UsageGuardTime (Get-UsageGuardProp $Raw 'recordedAt'))
    }
}

function ConvertTo-UsageGuardState($Raw) {
    # Build a state object that has every key. $Raw can be null, a PSCustomObject or a hashtable.
    # Thresholds and the interval stay as they are: Get-UsageGuardConfig checks them.
    $enabled = $true
    $e = Get-UsageGuardProp $Raw 'enabled'
    if ($e -is [bool]) { $enabled = $e }
    elseif ($e -is [string] -and $e.Trim() -ieq 'false') { $enabled = $false }

    $resumeUnknown = $false
    if ((Get-UsageGuardProp $Raw 'resumeUnknown') -is [bool] -and (Get-UsageGuardProp $Raw 'resumeUnknown')) { $resumeUnknown = $true }

    $th = Get-UsageGuardProp $Raw 'thresholds'
    $rd = Get-UsageGuardProp $Raw 'readings'
    $ov = Get-UsageGuardProp $Raw 'overage'
    $ap = Get-UsageGuardProp $Raw 'overageApproval'
    $overagePercent = ConvertTo-UsageGuardNumber (Get-UsageGuardProp $ov 'percent')

    return [pscustomobject][ordered]@{
        enabled              = $enabled
        thresholds           = [pscustomobject][ordered]@{
            fiveHour = (Get-UsageGuardProp $th 'fiveHour')
            weekly   = (Get-UsageGuardProp $th 'weekly')
        }
        checkIntervalMinutes = (Get-UsageGuardProp $Raw 'checkIntervalMinutes')
        lastCheck            = (Format-UsageGuardTime (Get-UsageGuardProp $Raw 'lastCheck'))
        lastNudge            = (Format-UsageGuardTime (Get-UsageGuardProp $Raw 'lastNudge'))
        readings             = [pscustomobject][ordered]@{
            fiveHour = (ConvertTo-UsageGuardReading (Get-UsageGuardProp $rd 'fiveHour'))
            weekly   = (ConvertTo-UsageGuardReading (Get-UsageGuardProp $rd 'weekly'))
        }
        overage              = [pscustomobject][ordered]@{
            percent    = $overagePercent
            recordedAt = (Format-UsageGuardTime (Get-UsageGuardProp $ov 'recordedAt'))
        }
        planStatus           = (ConvertTo-UsageGuardText (Get-UsageGuardProp $Raw 'planStatus'))
        planStatusAt         = (Format-UsageGuardTime (Get-UsageGuardProp $Raw 'planStatusAt'))
        pausedUntil          = (Format-UsageGuardTime (Get-UsageGuardProp $Raw 'pausedUntil'))
        resumeUnknown        = $resumeUnknown
        wrapupAnnouncedAt    = (Format-UsageGuardTime (Get-UsageGuardProp $Raw 'wrapupAnnouncedAt'))
        overageApproval      = [pscustomobject][ordered]@{
            window         = (ConvertTo-UsageGuardText (Get-UsageGuardProp $ap 'window'))
            windowResetsAt = (Format-UsageGuardTime (Get-UsageGuardProp $ap 'windowResetsAt'))
            approvedAt     = (Format-UsageGuardTime (Get-UsageGuardProp $ap 'approvedAt'))
        }
        noSourceSession      = (ConvertTo-UsageGuardText (Get-UsageGuardProp $Raw 'noSourceSession'))
    }
}

# ---------------------------------------------------------------------------
# Defaults, path, state file, config
# ---------------------------------------------------------------------------

function Get-UsageGuardDefaults {
    return @{
        FiveHourPercent      = 85
        WeeklyPercent        = 90
        CheckIntervalMinutes = 10
        ResumeBufferMinutes  = 2
        InSessionMaxMinutes  = 60
    }
}

function Get-UsageGuardStatePath([string]$Override) {
    # The override, else %LOCALAPPDATA%\archi-magic\usage-guard.json, else an empty string.
    if ($Override) { return $Override }
    $base = $env:LOCALAPPDATA
    if (-not $base) { return '' }
    return (Join-Path $base 'archi-magic\usage-guard.json')
}

function Read-UsageGuardState([string]$Path) {
    # Never throws. A missing file or an empty path gives an empty state.
    # A file that exists but cannot be used (empty, not JSON, not an object,
    # not readable) gives an empty state with Unreadable = true.
    $unreadable = $false
    $raw = $null
    try {
        if ($Path -and (Test-Path -LiteralPath $Path)) {
            $text = [IO.File]::ReadAllText($Path)
            if ([string]::IsNullOrWhiteSpace($text)) { $unreadable = $true }
            else {
                $obj = $text | ConvertFrom-Json -ErrorAction Stop
                # [pscustomobject] is an alias of PSObject and matches every value. Use the real type.
                if ($obj -is [System.Management.Automation.PSCustomObject]) { $raw = $obj } else { $unreadable = $true }
            }
        }
    } catch {
        $unreadable = $true
        $raw = $null
    }
    $state = ConvertTo-UsageGuardState $raw
    $state | Add-Member -NotePropertyName 'Unreadable' -NotePropertyValue $unreadable
    return $state
}

function Save-UsageGuardState([string]$Path, $State) {
    # UTF-8 without BOM. Creates the folder. An empty path does nothing.
    # The caller catches write errors.
    if (-not $Path) { return }
    $dir = Split-Path -Parent $Path
    if ($dir) { [void][IO.Directory]::CreateDirectory($dir) }
    $clean = ConvertTo-UsageGuardState $State
    [IO.File]::WriteAllText($Path, ($clean | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding $false))
}

function Get-UsageGuardConfig($State) {
    # Defaults, then the state values when they are valid, then the env opt-out.
    # A threshold must be a number from 1 to 100. The interval must be from 1 to 1440.
    $cfg = Get-UsageGuardDefaults
    $cfg['Enabled'] = $true

    $on = Get-UsageGuardProp $State 'enabled'
    if ($on -is [bool] -and -not $on) { $cfg['Enabled'] = $false }

    $th = Get-UsageGuardProp $State 'thresholds'
    $v = ConvertTo-UsageGuardNumber (Get-UsageGuardProp $th 'fiveHour')
    if ($null -ne $v -and $v -ge 1 -and $v -le 100) { $cfg['FiveHourPercent'] = $v }
    $v = ConvertTo-UsageGuardNumber (Get-UsageGuardProp $th 'weekly')
    if ($null -ne $v -and $v -ge 1 -and $v -le 100) { $cfg['WeeklyPercent'] = $v }
    $v = ConvertTo-UsageGuardNumber (Get-UsageGuardProp $State 'checkIntervalMinutes')
    if ($null -ne $v -and $v -ge 1 -and $v -le 1440) { $cfg['CheckIntervalMinutes'] = $v }

    if ($env:ARCHI_MAGIC_NO_USAGE_GUARD -eq '1') { $cfg['Enabled'] = $false }
    return $cfg
}

# ---------------------------------------------------------------------------
# Decisions
# ---------------------------------------------------------------------------

function Get-EffectiveReading($Reading, [datetime]$Now) {
    # The reading, or null when there is none or its window is over.
    # A reading with resetsAt at or before $Now has expired: the window reset.
    # A reading with no resetsAt stays valid.
    if ($null -eq $Reading) { return $null }
    if ($null -eq (ConvertTo-UsageGuardNumber (Get-UsageGuardProp $Reading 'percent'))) { return $null }
    $resets = ConvertTo-UsageGuardTime (Get-UsageGuardProp $Reading 'resetsAt')
    if ($null -ne $resets -and $resets -le $Now) { return $null }
    return $Reading
}

function Test-UsageCheckDue($State, [datetime]$Now) {
    # Due when the later of lastCheck and lastNudge is at least one interval old.
    # With neither time (first run) it is due.
    $cfg = Get-UsageGuardConfig $State
    $anchor = $null
    foreach ($key in @('lastCheck', 'lastNudge')) {
        $t = ConvertTo-UsageGuardTime (Get-UsageGuardProp $State $key)
        if ($null -ne $t -and ($null -eq $anchor -or $t -gt $anchor)) { $anchor = $t }
    }
    if ($null -eq $anchor) { return $true }
    return [bool](($Now - $anchor).TotalMinutes -ge $cfg['CheckIntervalMinutes'])
}

function Get-UsageOverWindows($State, [datetime]$Now) {
    # Names of the windows (fiveHour, weekly) whose effective reading is at or above the threshold.
    # Wrap the call in @() to get an array.
    $cfg = Get-UsageGuardConfig $State
    $readings = Get-UsageGuardProp $State 'readings'
    $limits = [ordered]@{ fiveHour = $cfg['FiveHourPercent']; weekly = $cfg['WeeklyPercent'] }
    foreach ($name in @($limits.Keys)) {
        $r = Get-EffectiveReading (Get-UsageGuardProp $readings $name) $Now
        if ($null -eq $r) { continue }
        $percent = ConvertTo-UsageGuardNumber (Get-UsageGuardProp $r 'percent')
        if ($percent -ge $limits[$name]) { $name }
    }
}

function Test-UsageResumeDue($State, [datetime]$Now) {
    # True when pausedUntil is set and it is not later than $Now.
    $until = ConvertTo-UsageGuardTime (Get-UsageGuardProp $State 'pausedUntil')
    if ($null -eq $until) { return $false }
    return [bool]($until -le $Now)
}

function Test-OverageApprovalValid($State, [datetime]$Now) {
    # An approval counts for one limit window only. It is valid when:
    #   the window is fiveHour or weekly,
    #   $Now is before windowResetsAt,
    #   the current effective reading of that window has the same resetsAt.
    # A new window has a new resetsAt, so an old approval does not carry over.
    # Two times are the same window when they are equal to the second (get_usage can jitter).
    $approval = Get-UsageGuardProp $State 'overageApproval'
    $window = [string](Get-UsageGuardProp $approval 'window')
    if ($window -ne 'fiveHour' -and $window -ne 'weekly') { return $false }
    $approvedEnd = ConvertTo-UsageGuardTime (Get-UsageGuardProp $approval 'windowResetsAt')
    if ($null -eq $approvedEnd) { return $false }
    if (-not ($Now -lt $approvedEnd)) { return $false }
    $r = Get-EffectiveReading (Get-UsageGuardProp (Get-UsageGuardProp $State 'readings') $window) $Now
    if ($null -eq $r) { return $false }
    $current = ConvertTo-UsageGuardTime (Get-UsageGuardProp $r 'resetsAt')
    if ($null -eq $current) { return $false }
    $perSecond = [TimeSpan]::TicksPerSecond
    return [bool](($current.Ticks - ($current.Ticks % $perSecond)) -eq ($approvedEnd.Ticks - ($approvedEnd.Ticks % $perSecond)))
}

# ---------------------------------------------------------------------------
# Record a reading, pause and resume plan
# ---------------------------------------------------------------------------

function Update-UsageGuardState($State, [hashtable]$Reading, [datetime]$Now) {
    # Return a new state. The input state does not change.
    # $Reading keys, all optional: FiveHour, FiveHourResetsAt, Weekly, WeeklyResetsAt,
    # Overage, PlanStatus, Source. Percents are numbers. A resetsAt is an ISO text or a [datetime].
    # The caller passes the highest weekly window as Weekly. The core stores what it is given.
    #
    # Plan reading:
    #   - PlanStatus 'unavailable': set lastCheck only. Nothing else changes.
    #   - PlanStatus 'not_applicable': store it, clear the pause, set lastCheck. The
    #     readings in the call are ignored.
    #   - Any other PlanStatus (or none): store the readings. planStatus becomes 'ok'
    #     when PlanStatus is given or a percent is given.
    #   - A window with no valid percent in the call keeps its old reading.
    #
    # Pause rule: when a window is over its threshold and no overage approval is valid,
    # pausedUntil = the latest resetsAt among the over windows + the buffer.
    # If any over window has no resetsAt, pausedUntil is null and resumeUnknown is true.
    # In every other case the pause and the wrap-up mark are cleared.
    # The wrap-up mark is kept when a new pause replaces an old one, so a resume that
    # finds usage still high does not send the wrap-up nudge again.
    if ($null -eq $Reading) { $Reading = @{} }
    $s = ConvertTo-UsageGuardState $State
    $nowText = Format-UsageGuardTime $Now
    $s.lastCheck = $nowText

    $status = ConvertTo-UsageGuardText $Reading['PlanStatus']
    if ($null -ne $status) { $status = $status.Trim().ToLowerInvariant() }
    if ($status -eq 'unavailable') { return $s }
    if ($status -eq 'not_applicable') {
        $s.planStatus = 'not_applicable'
        $s.planStatusAt = $nowText
        $s.pausedUntil = $null
        $s.resumeUnknown = $false
        $s.wrapupAnnouncedAt = $null
        return $s
    }

    $source = ConvertTo-UsageGuardText $Reading['Source']
    $gotPercent = $false
    $windows = @(
        @{ Name = 'fiveHour'; Percent = 'FiveHour'; Resets = 'FiveHourResetsAt' },
        @{ Name = 'weekly'; Percent = 'Weekly'; Resets = 'WeeklyResetsAt' }
    )
    foreach ($w in $windows) {
        $percent = ConvertTo-UsageGuardNumber $Reading[$w.Percent]
        if ($null -eq $percent) { continue }
        $gotPercent = $true
        $s.readings.($w.Name) = [pscustomobject][ordered]@{
            percent    = $percent
            resetsAt   = (Format-UsageGuardTime $Reading[$w.Resets])
            source     = $source
            recordedAt = $nowText
        }
    }
    $overage = ConvertTo-UsageGuardNumber $Reading['Overage']
    if ($null -ne $overage) {
        $s.overage = [pscustomobject][ordered]@{ percent = $overage; recordedAt = $nowText }
    }
    if ($null -ne $status -or $gotPercent) {
        $s.planStatus = 'ok'
        $s.planStatusAt = $nowText
    }

    $over = @(Get-UsageOverWindows $s $Now)
    if ($over.Count -gt 0 -and -not (Test-OverageApprovalValid $s $Now)) {
        $cfg = Get-UsageGuardConfig $s
        $latest = $null
        $unknown = $false
        foreach ($name in $over) {
            $r = Get-EffectiveReading (Get-UsageGuardProp $s.readings $name) $Now
            $resets = ConvertTo-UsageGuardTime (Get-UsageGuardProp $r 'resetsAt')
            if ($null -eq $resets) { $unknown = $true }
            elseif ($null -eq $latest -or $resets -gt $latest) { $latest = $resets }
        }
        if ($unknown -or $null -eq $latest) {
            $s.pausedUntil = $null
            $s.resumeUnknown = $true
        } else {
            $s.pausedUntil = Format-UsageGuardTime ($latest.AddMinutes($cfg['ResumeBufferMinutes']))
            $s.resumeUnknown = $false
        }
    } else {
        $s.pausedUntil = $null
        $s.resumeUnknown = $false
        $s.wrapupAnnouncedAt = $null
    }
    return $s
}

function Get-ResumePlan($State, [datetime]$Now, $Adapter, [TimeZoneInfo]$TimeZone) {
    # How to resume after a pause. Returns Method, FireAtUtc, FireAtLocalIso, Cron.
    #   wait = pausedUntil - $Now
    #   in-session-timer: the adapter has ResumeInSession and the wait is at most InSessionMaxMinutes
    #   scheduled-task:   else the adapter has ResumeScheduled
    #   notify:           else, and always when pausedUntil is null (no reset time known)
    # $Adapter is a hashtable (or object) with ResumeInSession and ResumeScheduled
    # (text or empty). A missing key counts as empty.
    # FireAtUtc is a UTC [datetime]. It is pausedUntil rounded up to a whole minute, so
    # a cron line never fires early. A pause time that has passed fires 1 minute after $Now.
    # FireAtLocalIso is ISO 8601 with the offset of $TimeZone (default: local zone).
    # Cron is "M H D Mon *" in $TimeZone. These three are set for every method when
    # pausedUntil is known, so the notify text can show the time.
    $plan = [pscustomobject][ordered]@{ Method = 'notify'; FireAtUtc = $null; FireAtLocalIso = $null; Cron = $null }
    $until = ConvertTo-UsageGuardTime (Get-UsageGuardProp $State 'pausedUntil')
    if ($null -eq $until) { return $plan }
    if ($null -eq $TimeZone) { $TimeZone = [TimeZoneInfo]::Local }
    $cfg = Get-UsageGuardDefaults

    $waitMinutes = ($until - $Now).TotalMinutes
    $fire = $until
    if ($fire -le $Now) { $fire = $Now.AddMinutes(1) }
    $remainder = $fire.Ticks % [TimeSpan]::TicksPerMinute
    if ($remainder -ne 0) { $fire = $fire.AddTicks([TimeSpan]::TicksPerMinute - $remainder) }
    $fire = [datetime]::SpecifyKind($fire, [DateTimeKind]::Utc)

    $local = [datetime]::SpecifyKind([TimeZoneInfo]::ConvertTimeFromUtc($fire, $TimeZone), [DateTimeKind]::Unspecified)
    $offset = $TimeZone.GetUtcOffset($fire)
    $withOffset = New-Object DateTimeOffset -ArgumentList $local, $offset
    $plan.FireAtUtc = $fire
    $plan.FireAtLocalIso = $withOffset.ToString("yyyy-MM-dd'T'HH:mm:sszzz", [Globalization.CultureInfo]::InvariantCulture)
    $plan.Cron = ('{0} {1} {2} {3} *' -f $local.Minute, $local.Hour, $local.Day, $local.Month)

    $inSession = [string](Get-UsageGuardProp $Adapter 'ResumeInSession')
    $scheduled = [string](Get-UsageGuardProp $Adapter 'ResumeScheduled')
    if ($inSession.Trim() -ne '' -and $waitMinutes -le $cfg['InSessionMaxMinutes']) { $plan.Method = 'in-session-timer' }
    elseif ($scheduled.Trim() -ne '') { $plan.Method = 'scheduled-task' }
    return $plan
}
