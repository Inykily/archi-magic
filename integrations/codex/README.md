# Codex usage guard

This optional per-user Codex hook watches the session transcript's latest token
rate-limit event. At less than 20% remaining in the tightest active window, it
blocks new submitted prompts and asks the current turn to wrap up, commit and
push intended task changes, report blockers, then pause. It never starts shell
commands, commits, pushes, or changes permissions by itself. Missing or
unreadable transcript data fails open.

## Install on Windows

From this directory, run:

```powershell
py -3 .\install_usage_guard.py
```

The installer copies the hook to `%USERPROFILE%\.codex\hooks` (or
`%CODEX_HOME%\hooks` when `CODEX_HOME` is set) and merges its
`UserPromptSubmit` and `PostToolUse` handlers into that Codex home's
`hooks.json`. Existing hook entries and `config.toml` are preserved. Re-running
the installer updates these handlers without adding duplicates.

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
