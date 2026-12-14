# archi-magic in Google Antigravity (IDE and CLI)

Read `providers/README.md` and `providers/shared/ARCHI-MAGIC.md` first. This file holds only what is special for Antigravity.

Facts come from the official docs at `https://antigravity.google/docs/` (read 2026-12-13). Each fact names its page. A mark "(unconfirmed)" means no source was found. Check it before you rely on it.

**Two surfaces.** The Antigravity CLI (command `agy`) and the Antigravity IDE (standalone editor, and extensions for VS Code, JetBrains and others) read the same project files. The few differences are listed below. Antigravity also has a desktop App; it is not covered here. Antigravity CLI replaced Gemini CLI on 2026-06-18 (see `providers/gemini/README.md`).

## What works and what does not

| Item | Status |
|---|---|
| Skills | Works. `SKILL.md` folders in `.agents/skills/` (`/docs/skills/`). The CLI turns each skill into a slash command. |
| Session rules | Antigravity has a `SessionStart` hook in `hooks.json`. The hook may return `injectSteps` such as `systemMessage` (`/docs/hooks/`). No hook is set up here. The agent reads `providers/shared/ARCHI-MAGIC.md` through `AGENTS.md` instead. |
| Questions | No dedicated ask-user tool is documented (`/docs/tools/`, `/docs/cli/reference/`) (unconfirmed). The slash command `/grill-me` makes the agent ask one question at a time. If no choice tool is available, ask in chat with numbered options. |
| Subagents | Markdown files in `.agents/agents/` (`/docs/subagents/`). The skills run each step in sequence instead. |
| Keep/Discard in Revit | Unchanged. It stays the approval. A chat answer never replaces it. |
| Windows | Works. The CLI installs with `irm https://antigravity.google/cli/install.ps1 \| iex`. The IDE supports Windows 10 (64-bit) and later (`/docs/getting-started/`). Hook and MCP details for Windows are not documented (unconfirmed). |

## Where instructions go

- Project: `AGENTS.md` or `GEMINI.md`, or `.agents/rules/*.md`, in the workspace folder and its parents up to the repository root. The agent loads all files it finds; the docs give no priority between `AGENTS.md` and `GEMINI.md` (`/docs/rules/`).
- Global: `~/.gemini/AGENTS.md` or `~/.gemini/GEMINI.md` (`/docs/rules/`). Both CLI and IDE read these. The CLI and App also read `~/.gemini/config/AGENTS.md`; the IDE page does not list that file.
- `AGENTS.md` and `GEMINI.md` have no frontmatter and are always on. A file over 24,000 bytes is cut. Keep the block short (`/docs/rules/`).
- `@[label](path)` in a rule file inlines the target file (`/docs/rules/`). The installer does not use it. It writes an absolute path pointer.
- The installer writes `AGENTS.md`, because other tools read it too. Use `GEMINI.md` by hand if you prefer it.

## Where skills go

- Project: `.agents/skills/<skill>/SKILL.md` in the workspace and its parents up to the repository root. The older `.agent/skills` also works (`/docs/skills/`). Codex reads the same folder, so one junction set serves both.
- User, for CLI and IDE: `~/.gemini/config/skills/`. The legacy `~/.gemini/antigravity/skills/` is also read by the IDE (`/docs/skills/`).
- CLI only: `~/.gemini/antigravity-cli/skills/` and `~/.gemini/skills/` (`/docs/skills/`, `/docs/customization-discovery/`). Their skills take priority over all others. The installer does not use them.
- After you add skills, start a new conversation or run `/skills reload`. List them with `/skills` (`/docs/customization-discovery/`).
- `SKILL.md` needs a `description`. `name` is optional (`/docs/skills/`).

## MCP (pyRevit)

- `pyrevit mcp install` supports `claude`, `codex`, `cursor`, `vscode` and `opencode` only. It has no antigravity client (output of `pyrevit mcp --help`, pyRevit 7 on the test PC, 2026-12-13). The pyRevit source on that PC has no Antigravity entry. The installer prints a snippet and does not edit your JSON.
- Config file (`/docs/mcp/`): project `.agents/mcp_config.json` (CLI and IDE); user `~/.gemini/config/mcp_config.json` (CLI and IDE). The App shows its path under **Copy Config File Path**.
- Add this to the file. Use the real path of `pyrevit.exe`. `timeoutSeconds` replaces the default limits of 300 s (connect) and 180 s (tool call) (`/docs/mcp/`).

```json
{
  "mcpServers": {
    "pyrevit": {
      "command": "C:\\Users\\<you>\\AppData\\Roaming\\pyRevit-Master\\bin\\pyrevit.exe",
      "args": ["mcp"],
      "timeoutSeconds": 3600
    }
  }
}
```

- CLI alternative: `agy mcp add pyrevit -- <pyrevit.exe> mcp` (`/docs/mcp/`). Subcommands: `remove`, `list`, `enable`, `disable`. Use `/mcp` in the CLI to see the state.
- A community article says `env` values were not passed on and the top-level `timeout` is not supported (`https://dev.to/gde/configuring-mcp-servers-and-skills-for-antigravity-cli-and-ide-2bh0`). The official page lists `env`; test it before you rely on it.
- Rhino: add the rhino-mcp entry from `providers/shared/mcp-servers.json` the same way (unconfirmed for this server).

## Hooks

`hooks.json` in `.agents/` (project) or `~/.gemini/config/` (user). Events: `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop`. The handler type is `command` (`/docs/hooks/`). Hooks in `~/.gemini/antigravity-cli/settings.json` are not loaded. No hook is installed by archi-magic.

## Usage guard

The usage guard watches your plan limits: the 5-hour limit and the weekly limit. Before a limit, it asks the agent to wrap up and to plan the resume. It is a soft guard. It only adds a short text. It never blocks a tool or a prompt. The rules are in `hooks/usage-guard/RULES.md`.

archi-magic installs no hook for it. You copy a template by hand.

### Hook (CLI only)

The hook adds a short nudge at `SessionStart` and at `PreInvocation`. Antigravity keeps each injected step in the conversation history (`/docs/hooks/`). So the guard prints at most one nudge in 10 minutes.

1. Copy `providers/antigravity/usage-guard-hooks.json` to the user file `~/.gemini/config/hooks.json`. For one project only, copy it to `.agents/hooks.json`. If the file exists, add the `archi-magic-usage-guard` entry to it by hand.
2. Replace `<ARCHI_MAGIC_ROOT>` with the folder of this repository. The file is JSON, so write each backslash twice.
3. Start `agy` and run `/hooks`. The list must show `archi-magic-usage-guard`.

- Hooks work in the CLI. Forum reports say they do not run in the IDE (unconfirmed).
- The docs do not say which shell runs a hook on Windows, or if a hook needs a trust step (unconfirmed). If `/hooks` shows the hook but no text arrives, run the command by hand in a terminal.

### Status line helper (optional)

The helper records the quota numbers with no model step. Add this `statusLine` object to `~/.gemini/antigravity-cli/settings.json` BY HAND. The guard never edits a settings file.

```json
{
  "statusLine": {
    "type": "command",
    "command": "powershell.exe -NoProfile -ExecutionPolicy Bypass -File \"<ARCHI_MAGIC_ROOT>\\hooks\\usage-guard\\adapters\\antigravity-statusline.ps1\"",
    "stack_with_default": true
  }
}
```

- `stack_with_default` keeps the default status line. The helper adds one short line, for example `5h 10% | 7d 75%`.
- Antigravity sends the helper a JSON object on stdin (`/docs/cli/statusline/`). The helper reads only the `quota` numbers: `remaining_fraction` (the amount left), `reset_time`, `reset_in_seconds` and `disabled`. It reads no file and uses no network.
- The ids of the quota buckets are not documented. The helper trusts only an id that names a weekly window or a 5-hour window. It skips every other id (unconfirmed). If the line shows `usage n/a`, no id matched. Then the agent reads usage with `agy usage`.
- The status line runs only in the terminal UI.

### Without the helper

The nudge tells the agent to run `agy usage`. The command prints one row for each limit: the amount left and the reset time (`/docs/cli/commands/usage/`). It needs a plan sign-in. It does not work with a Gemini API key.

A Google forum answer says that third-party software must not wrap `agy -p` (unconfirmed; the official FAQ allows a headless run). So the guard never starts `agy` by itself. The agent runs `agy usage` inside your session.

### Resume

- The wait is 60 minutes or less: the agent calls the `schedule` tool with a cron time. The timer runs in the same conversation. It works only while the conversation stays open (`/docs/commands/schedule/`).
- The wait is longer: the agent tells you the reset time and the handoff note path. After the reset, run `agy -c` in the project folder.

### Opt out

Set `ARCHI_MAGIC_NO_USAGE_GUARD=1`, or run `powershell -NoProfile -ExecutionPolicy Bypass -File hooks\usage-guard\usage-guard.ps1 -Disable`.

## Quick start

1. Install pyRevit 7 (skill `am-pyrevit7-setup`).
2. Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-provider.ps1 -Provider antigravity -Workspace <your project folder> -WhatIf`. Read the plan.
3. Run it again without `-WhatIf`. Add the printed snippet to `.agents/mcp_config.json`. For all projects, run it with `-Scope user` and add the snippet to `~/.gemini/config/mcp_config.json`.
4. Start `agy` in the project folder, or open the folder in the Antigravity IDE. Run `/skills` and `/mcp`.
5. Ask: "Read providers/shared/ARCHI-MAGIC.md. Then check my Revit connection."

To undo, run the same command with `-Remove`. Remove the snippet by hand. Codex shares `.agents/skills`: `-Remove` for either tool removes the junctions for both, and the next install of the other tool makes them again.
