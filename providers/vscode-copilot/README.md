# archi-magic in VS Code with GitHub Copilot (agent mode)

Read `providers/README.md` and `providers/shared/ARCHI-MAGIC.md` first. This file holds only what is special for VS Code.
Facts come from the VS Code docs dated 2026-12-09 (read directly) and `providers-research.md`. The docs describe two harnesses: "Local" (deprecated, removed Feb 2027) and the native "Copilot" harness. File names differ between them.

## What works and what does not

| Item | Status |
|---|---|
| Skills | Works. Folder list is not on the docs overview page. pyRevit uses `.github/skills` (project) and `~/.copilot/skills` (user). Whether VS Code also reads `.claude/skills` or `.agents/skills` is unconfirmed. |
| Session rules | VS Code has a preview `sessionStart` hook. Whether its output can add context is unconfirmed. The agent reads `providers/shared/ARCHI-MAGIC.md` through `AGENTS.md` instead. |
| Questions | No ask tool is documented (unconfirmed). Ask in chat with numbered options. |
| Subagents | Custom agents exist (`.github/agents/*.agent.md`). The skills run each step in sequence instead. |
| Keep/Discard in Revit | Unchanged. It stays the approval. |
| Windows | Hooks have a `powershell` field. No other Windows note was found. |

## Where instructions go

- `AGENTS.md` in the project root (cross-agent). The installer writes a managed block there. Nested `AGENTS.md` and the setting `chat.useAgentsMdFile` are unconfirmed.
- Other files that VS Code reads: `.github/copilot-instructions.md`, `CLAUDE.md`, `.github/instructions/*.instructions.md`.

## Where skills go

- Project: `.github/skills/<skill>/SKILL.md` (from pyRevit's list).
- User: `~/.copilot/skills/`.
- Frontmatter `name` should match the folder name.

## MCP (pyRevit)

- `pyrevit mcp install vscode --project` writes `.vscode/mcp.json` (key `servers`, `"type": "stdio"`).
- `pyrevit mcp install vscode` writes `%APPDATA%\Code\User\mcp.json`.
- That is the format of the deprecated Local harness. The native Copilot harness reads `~/.copilot/mcp-config.json` or workspace `.mcp.json` (key `mcpServers`, experimental setting). If the tools do not appear, copy the entry by hand.
- Rhino: no source says how to register rhino-mcp here. Add the entry from `providers/shared/mcp-servers.json` by hand (unconfirmed).

## Quick start

1. Install pyRevit 7 (skill `am-pyrevit7-setup`).
2. Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-provider.ps1 -Provider vscode-copilot -Workspace <your project folder> -WhatIf`. Read the plan.
3. Run it again without `-WhatIf`.
4. Reload VS Code. Open Copilot Chat in agent mode. Trust the workspace.
5. Ask: "Read providers/shared/ARCHI-MAGIC.md. Then check my Revit connection."

To undo, run the same command with `-Remove`.
