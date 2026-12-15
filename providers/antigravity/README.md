# archi-magic in Google Antigravity (IDE, CLI and App)

Read `providers/README.md` and `providers/shared/ARCHI-MAGIC.md` first. This file holds only what is special for Antigravity.

Facts come from the official docs at `https://antigravity.google/docs/` (read 2026-12-13) and the Antigravity built-in tool and hook behavior verified on 2026-12-14. Each fact names its page. A mark "(unconfirmed)" means no source was found. Check it before you rely on it.

**Three surfaces.** Antigravity IDE (standalone editor and extensions for VS Code, JetBrains and others), Antigravity CLI (command `agy`), and Antigravity App (2.0) all share `.agents/` for project files and `~/.gemini/config/` for user files. The few differences are listed below. Antigravity CLI replaced Gemini CLI on 2026-06-18 (see `providers/gemini/README.md`).

## What works and what does not

| Item | Status |
|---|---|
| Skills | Works. `SKILL.md` folders in `.agents/skills/` (`/docs/skills/`). The CLI turns each skill into a slash command. |
| Session rules | Works. The installer adds a `SessionStart` hook (`archi-magic-session-rules`) to `hooks.json` (`/docs/hooks/`). The hook injects `hooks/session-rules.md` as a `systemMessage` step at the start of each session. `AGENTS.md` also points to `providers/shared/ARCHI-MAGIC.md`. |
| Questions | Works. Antigravity has a built-in `ask_question` tool (`BuiltinTools.ASK_QUESTION`) for structured multiple-choice questions. Use it in place of `AskUserQuestion`. If `ask_question` is disabled or unavailable in your surface, ask in chat with numbered options and mark the first option "(Recommended)". |
| Subagents | Markdown files in `.agents/agents/` (`/docs/subagents/`). The skills run each step in sequence instead. |
| Keep/Discard in Revit | Unchanged. It stays the approval. A chat answer never replaces it. |
| Windows and macOS/Linux | Works. On Windows, install the CLI with `irm https://antigravity.google/cli/install.ps1 \| iex`; the IDE supports Windows 10 (64-bit) and later (`/docs/getting-started/`). Use `scripts\install-provider.ps1` on Windows and `scripts/install-provider.sh` on macOS or Linux. |

## Where instructions go

- Project: `AGENTS.md` or `GEMINI.md`, or `.agents/rules/*.md`, in the workspace folder and its parents up to the repository root. The agent loads all files it finds; the docs give no priority between `AGENTS.md` and `GEMINI.md` (`/docs/rules/`).
- Global: `~/.gemini/AGENTS.md` or `~/.gemini/GEMINI.md` (`/docs/rules/`). All three surfaces read these. The CLI and App also read `~/.gemini/config/AGENTS.md`; the IDE page does not list that file.
- `AGENTS.md` and `GEMINI.md` have no frontmatter and are always on. A file over 24,000 bytes is cut. Keep the block short (`/docs/rules/`).
- `@[label](path)` in a rule file inlines the target file (`/docs/rules/`). The installer does not use it. It writes an absolute path pointer.
- The installer writes `AGENTS.md`, because other tools read it too. Use `GEMINI.md` by hand if you prefer it.

## Where skills go

- Project: `.agents/skills/<skill>/SKILL.md` in the workspace and its parents up to the repository root. The older `.agent/skills` also works (`/docs/skills/`). Codex reads the same folder, so one set of links serves both.
- User, for IDE, CLI and App: `~/.gemini/config/skills/`. The legacy `~/.gemini/antigravity/skills/` is also read by the IDE (`/docs/skills/`).
- CLI only: `~/.gemini/antigravity-cli/skills/` and `~/.gemini/skills/` (`/docs/skills/`, `/docs/customization-discovery/`). Their skills take priority over all others. The installer does not use them.
- After you add skills, start a new conversation or run `/skills reload`. List them with `/skills` (`/docs/customization-discovery/`).
- `SKILL.md` needs a `description`. `name` is optional (`/docs/skills/`).

## MCP (pyRevit and Rhino)

- `pyrevit mcp install` supports `claude`, `codex`, `cursor`, `vscode` and `opencode` only. It has no antigravity client (output of `pyrevit mcp --help`, pyRevit 7 on the test PC, 2026-12-13).
- Config file (`/docs/mcp/`): project `.agents/mcp_config.json`; user `~/.gemini/config/mcp_config.json`. All three surfaces share these paths. The App also shows its path under **Copy Config File Path**.
- On Windows, `scripts\install-provider.ps1` adds and updates the `pyrevit` entry in `mcp_config.json` automatically. It keeps all other servers and top-level keys. `-Remove` deletes only the `pyrevit` entry (and removes the file if nothing else remains).
- On macOS and Linux, `scripts/install-provider.sh` manages `pyrevit` in `mcp_config.json` when you pass `--pyrevit <path>` or when `pyrevit` is on `PATH`. Otherwise it skips `pyrevit` (pyRevit is Windows-only) and points you to `providers/shared/mcp-servers.json` for `rhino-mcp`.
- The `pyrevit` entry uses `timeoutSeconds: 3600` to replace the default limits of 300 s (connect) and 180 s (tool call) (`/docs/mcp/`):

```json
{
  "mcpServers": {
    "pyrevit": {
      "command": "C:\\Users\\jdoe\\AppData\\Roaming\\pyRevit-Master\\bin\\pyrevit.exe",
      "args": ["mcp"],
      "timeoutSeconds": 3600
    }
  }
}
```

- CLI alternative: `agy mcp add pyrevit -- <pyrevit.exe> mcp` (`/docs/mcp/`). Subcommands: `remove`, `list`, `enable`, `disable`. Run `/mcp` in the CLI to check the server state.
- A community article says `env` values were not passed on and the top-level `timeout` is not supported (`https://dev.to/gde/configuring-mcp-servers-and-skills-for-antigravity-cli-and-ide-2bh0`). The official page lists `env`; test it before you rely on it.
- Rhino: add the `rhino-mcp` entry from `providers/shared/mcp-servers.json` to `mcp_config.json` under `mcpServers` (unconfirmed for this server).

## Hooks

- Config file (`/docs/hooks/`): `.agents/hooks.json` (project) or `~/.gemini/config/hooks.json` (user). All three surfaces share these paths. Hooks in `~/.gemini/antigravity-cli/settings.json` are not loaded.
- Events: `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop`. The handler type is `command` (`/docs/hooks/`).
- Shell execution: Antigravity runs hook commands through `cmd /c` on Windows and `sh -c` on macOS and Linux.
- Installed hook: both installers add the top-level key `archi-magic-session-rules` with a `SessionStart` command hook (`timeout: 10`). They keep all other hooks in `hooks.json`.
  - On Windows, the hook runs `providers\antigravity\session-rules-hook.ps1` with `powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass`.
  - On macOS and Linux, the hook runs `providers/antigravity/session-rules-hook.sh` with `bash`.
- Each hook script reads `hooks/session-rules.md`, replaces `{PLUGIN_ROOT}` with the repository path, and writes `{"injectSteps":[{"systemMessage":{"systemMessage":"..."}}]}` to stdout. On any error, it writes `{}` and exits 0 so it never blocks a session.
- Removing the provider deletes only `archi-magic-session-rules` (and deletes `hooks.json` only if no other hooks remain).

## Quick start

### Windows

1. Install pyRevit 7 (skill `am-pyrevit7-setup`).
2. Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-provider.ps1 -Provider antigravity -Workspace C:\Work\MyProject -WhatIf`. Read the plan.
3. Run the same command without `-WhatIf`. For all projects, use `-Scope user` instead of `-Workspace`.
4. Start `agy` in the project folder, or open the folder in Antigravity IDE or Antigravity App. Run `/skills` and `/mcp`.
5. Ask: "Read providers/shared/ARCHI-MAGIC.md. Then check my Revit connection."

To undo, run the same command with `-Remove`.

### macOS and Linux

1. Run `scripts/install-provider.sh --provider antigravity --workspace /path/to/my-project --what-if`. Read the plan.
2. Run the same command without `--what-if`. For all projects, use `--scope user` instead of `--workspace`.
3. If you use Rhino on macOS, add `rhino-mcp` from `providers/shared/mcp-servers.json` to `.agents/mcp_config.json` (or `~/.gemini/config/mcp_config.json`).
4. Start `agy` in the project folder, or open the folder in Antigravity IDE or Antigravity App. Run `/skills` and `/mcp`.
5. Ask: "Read providers/shared/ARCHI-MAGIC.md. Then list the available skills."

To undo, run the same command with `--remove`.

Codex shares `.agents/skills`: removing either tool removes the skill links for both, and the next install of the other tool makes them again.
