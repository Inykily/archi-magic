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

## Quick start

1. Install pyRevit 7 (skill `am-pyrevit7-setup`).
2. Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-provider.ps1 -Provider antigravity -Workspace <your project folder> -WhatIf`. Read the plan.
3. Run it again without `-WhatIf`. Add the printed snippet to `.agents/mcp_config.json`. For all projects, run it with `-Scope user` and add the snippet to `~/.gemini/config/mcp_config.json`.
4. Start `agy` in the project folder, or open the folder in the Antigravity IDE. Run `/skills` and `/mcp`.
5. Ask: "Read providers/shared/ARCHI-MAGIC.md. Then check my Revit connection."

To undo, run the same command with `-Remove`. Remove the snippet by hand. Codex shares `.agents/skills`: `-Remove` for either tool removes the junctions for both, and the next install of the other tool makes them again.
