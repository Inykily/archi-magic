# Claude Code quota guard

The optional adapter reads actual plan quota reported to Claude Code's native
status line: `rate_limits.five_hour` and `rate_limits.seven_day`. It records
remaining percentages and reset timestamps locally, keyed by session ID. The
native `UserPromptSubmit` hook blocks new prompts below 20% remaining. It also
supports the explicit session override `override usage guard: <reason>` until
the observed reset. State and snapshots live in the Claude config directory
(`~/.claude`, or `$CLAUDE_CONFIG_DIR`). Stale snapshots fail open unless the
same session already has a durable pause.

## Install

From this directory, run:

```powershell
py -3 .\install_quota_guard.py
```

The installer merges only the `UserPromptSubmit` command hook and, when no
status line exists, a `statusLine` entry in the user `settings.json`. It keeps
unrelated settings and hook groups. It preserves an existing custom status
line and prints a reminder. In that case, add snapshot capture to the existing
status-line script after it parses Claude's input JSON:

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path.home() / ".claude" / "hooks"))
from archi_magic_claude_quota import capture_statusline

# `data` is the JSON object your existing status-line script read from stdin.
capture_statusline(data)
```

Keep your existing status-line output. The helper only stores the snapshot.
The installer copies the small shared policy module beside the adapter.

The installer does not change permission settings or workspace trust. Review
the new command in Claude Code `/hooks`. Claude Code requires workspace trust
before it runs hooks. To uninstall, remove only the named
`archi-magic Claude quota guard` entry, restore your previous `statusLine`, and
delete `archi_magic_claude_quota.py` from the user hooks directory.

## Verify

```powershell
py -3 -m unittest .\test_claude_quota.py
```

Claude's status-line JSON and hook event are implementation surfaces that can
change. The adapter validates percentages, reset times, and snapshot age.
Missing or malformed quota data does not create a new pause.

The adapter uses the documented [Claude Code status-line data](https://code.claude.com/docs/en/statusline)
and [hook input/output contract](https://code.claude.com/docs/en/hooks).
