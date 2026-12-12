# archi-magic in OpenAI Codex (CLI and IDE extension)

Read `providers/README.md` and `providers/shared/ARCHI-MAGIC.md` first. This file holds only what is special for Codex.
Facts come from `providers-research.md` (2026-12-12). A mark "(unconfirmed)" means the official page could not be read. Check it before you rely on it.

## What works and what does not

| Item | Status |
|---|---|
| Skills | Works. Codex reads `SKILL.md` folders from `.agents/skills`. |
| Session rules | No SessionStart hook is set up here. Codex has a `SessionStart` hook, but its JSON format is unconfirmed. The agent reads `providers/shared/ARCHI-MAGIC.md` through `AGENTS.md` instead. |
| Questions | A `request_user_input` tool exists in the Codex source. It may be off in your build (unconfirmed). If the tool is missing, ask in chat with numbered options. |
| Subagents | Codex has subagent files (`.codex/agents/*.toml`). Fields are unconfirmed. The skills run each step in sequence instead. |
| Keep/Discard in Revit | Unchanged. It stays the approval. A chat answer never replaces it. |
| Windows | Native Windows and WSL behavior is unconfirmed. Use native Windows PowerShell 5.1 for the archi-magic scripts. |

## Where instructions go

- `AGENTS.md` in the project root. Codex reads one file for each folder, from the root down to the working folder.
- Global file: `~/.codex/AGENTS.md`.
- Size limit: 32 KiB for all files together (`project_doc_max_bytes`). Keep the block short.
- Codex has no documented `@file` import (unconfirmed). Use the path pointer that the installer writes.

## Where skills go

- Project: `.agents/skills/<skill>/SKILL.md`.
- User: `~/.agents/skills/`.
- Optional files such as `agents/openai.yaml` are unconfirmed. Do not add them.

## MCP (pyRevit)

- Codex has no `--project` mode in `pyrevit mcp install`. The command writes the user file `~/.codex/config.toml`:
  `pyrevit mcp install codex`
- This repository also has `scripts/setup-codex.ps1`, which sets up pyRevit 7 for Codex (see the README).
- Codex reads a project file `.codex/config.toml` only in a trusted project. Write it by hand if you need it.
- Restart Codex after a change. The tool time limit is 60 s by default. The pyRevit entry sets `tool_timeout_sec = 3600`.
- Rhino: `providers/shared/mcp-servers.json` lists the rhino-mcp server (command `node`). No source says how to register it in Codex. Add it by hand to `config.toml` as `[mcp_servers.rhino-mcp]` (unconfirmed).

## Quick start

1. Install pyRevit 7 (skill `am-pyrevit7-setup`).
2. Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-provider.ps1 -Provider codex -Workspace <your project folder> -WhatIf`. Read the plan.
3. Run it again without `-WhatIf`. Then run it with `-Scope user` for the MCP entry.
4. Restart Codex in your project folder.
5. Ask: "Read providers/shared/ARCHI-MAGIC.md. Then check my Revit connection."

To undo, run the same command with `-Remove`.
