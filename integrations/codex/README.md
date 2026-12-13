# Codex usage guard

This optional per-user Codex hook applies a provider-neutral quota policy. The
Codex adapter reads the latest token rate-limit event from the session
transcript. Other providers can supply `quota_snapshot` with
`remaining_percent` and `reset_at` through an adapter. Below 20% remaining in
the tightest active window, the hook asks the current turn to wrap up and
blocks later prompts for that session until reset. Pause state is stored under
the Codex home in `usage-guard`. Missing usage data fails open.

The explicit session override is `override usage guard: <reason>`. It expires
at the observed reset time and cancels a queued continuation. When the provider
reports a reset time, the hook schedules a one-shot trusted CLI resume for 90
seconds after reset. It accepts only the fixed Codex executable lookup and
fixed resume prompt in `resume_queue.py`; it does not accept commands from hook
input or bypass provider permissions. Only Codex CLI sessions with a UUID
session ID and a valid working directory can be resumed automatically. If the
provider reports that the same session already has an active writer, the helper
keeps the pending record and retries after 2, 5, and 10 minutes. A per-session
OS lock prevents two helpers from starting concurrent writers. After the retry
limit, the pending record remains for recovery on a later hook event.

## Install on Windows

From this directory, run:

```powershell
py -3 .\install_usage_guard.py
```

The installer copies the hook to `%USERPROFILE%\.codex\hooks` (or
`%CODEX_HOME%\hooks` when `CODEX_HOME` is set) and merges its
`UserPromptSubmit` and `PostToolUse` handlers into that Codex home's
`hooks.json`. Existing hook entries and `config.toml` are preserved. Re-running
the installer updates these handlers without adding duplicates. It also
installs the fixed `resume_queue.py` helper when present.

Codex requires you to review and trust non-managed hooks before they run. Open
`/hooks` and review both entries. The installer does not alter hook trust or
use `--dangerously-bypass-hook-trust`. The hook can be disabled or removed in
`/hooks`; uninstalling also means deleting only this hook's two handlers from
`hooks.json` and `archi_magic_usage_guard.py` from the user hooks directory.

Codex transcripts are an implementation detail that may change. The guard
scans at most the last 8 MiB and does not contact any service. Verify with:

```powershell
py -3 -m unittest .\test_usage_guard.py
```

Hook behavior follows the [official Codex hooks documentation](https://developers.openai.com/codex/hooks/):
user hooks live in `$CODEX_HOME/hooks.json` (default `%USERPROFILE%\.codex\hooks.json`),
`UserPromptSubmit` supports `decision: block`, and `PostToolUse` accepts
`systemMessage` and `hookSpecificOutput.additionalContext`.
