# archi-magic in Cursor

Read `providers/README.md` and `providers/shared/ARCHI-MAGIC.md` first. This file holds only what is special for Cursor.
Facts come from `providers-research.md` (2026-12-12). The Cursor docs could not be read directly (HTTP 403). Most Cursor facts are "(unconfirmed)".

## What works and what does not

| Item | Status |
|---|---|
| Skills | Works. Cursor reads `.cursor/skills` and `.agents/skills`. A forum post says the agent CLI did not see `.agents/skills` (may be old). Use `.cursor/skills`. |
| Session rules | Do not use a hook. A `sessionStart` hook exists (`additional_context`). Forum reports say the text never reaches the model. Use `archi-magic.mdc` (always apply) or `AGENTS.md` instead. |
| Questions | The `AskQuestion` tool exists (changelog 2.4). It is not offered under `agent acp`. If it is missing, ask in chat with numbered options. |
| Subagents | Markdown files in `.cursor/agents/`. The skills run each step in sequence instead. |
| Keep/Discard in Revit | Unchanged. It stays the approval. |
| Windows | A forum post reports "Internal Error" on MCP tool calls on Windows (unresolved as far as seen). If it happens, tell the user. |

## Where instructions go

- `AGENTS.md` in the project root (the installer writes a managed block there). Exact Cursor behavior for nested files and size is unconfirmed.
- Or a rule file `.cursor/rules/archi-magic.mdc`. Copy the template `providers/cursor/archi-magic.mdc` and fix the path inside it.

## Where skills go

- Project: `.cursor/skills/`, `.agents/skills/`. Cursor also reads `.claude/skills/` and `.codex/skills/`.
- User: `~/.cursor/skills/`.

## MCP (pyRevit)

- `pyrevit mcp install cursor --project` writes `.cursor/mcp.json` (key `mcpServers`) in the current folder.
- `pyrevit mcp install cursor` writes `%USERPROFILE%\.cursor\mcp.json`.
- Restart Cursor after a change.
- Rhino: no source says how to register rhino-mcp in Cursor. Add the entry from `providers/shared/mcp-servers.json` to `mcp.json` by hand (unconfirmed).

## Quick start

1. Install pyRevit 7 (skill `am-pyrevit7-setup`).
2. Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-provider.ps1 -Provider cursor -Workspace <your project folder> -WhatIf`. Read the plan.
3. Run it again without `-WhatIf`.
4. Restart Cursor and open the project folder.
5. In the agent chat ask: "Read providers/shared/ARCHI-MAGIC.md. Then check my Revit connection."

To undo, run the same command with `-Remove`.
