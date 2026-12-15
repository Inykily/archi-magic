# archi-magic in OpenAI Codex (CLI and IDE extension)

Read `providers/README.md` and `providers/shared/ARCHI-MAGIC.md` first. This file holds only what is special for Codex.
Facts come from `providers-research.md` (2026-12-12) and, for the marks changed on 2026-12-13, from the source of the `openai/codex` repository (paths below are under `https://github.com/openai/codex/blob/main/`). The OpenAI docs site could not be read. A mark "(unconfirmed)" means no source was found. Check it before you rely on it.

## What works and what does not

| Item | Status |
|---|---|
| Skills | Works. Codex reads `SKILL.md` folders from `.agents/skills`. |
| Session rules | No SessionStart hook is set up here. Codex has a `SessionStart` hook. The hook prints JSON `{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "<text>"}}`, or plain text, and Codex adds it as model context (`codex-rs/hooks/src/schema.rs`, `codex-rs/hooks/src/events/session_start.rs`). The hook is declared in `hooks.json` in a config folder, or in `config.toml` (`codex-rs/hooks/src/engine/discovery.rs`). The exact project path `.codex/hooks.json` is inferred from that code (unconfirmed). The agent reads `providers/shared/ARCHI-MAGIC.md` through `AGENTS.md` instead. |
| Questions | A `request_user_input` tool exists. It is on in Plan mode. In Default mode it is on only when the feature `DefaultModeRequestUserInput` is enabled (`codex-rs/tools/src/tool_config.rs`). The Default-mode prompt tells the agent to use it only when it is listed, and otherwise to ask one plain-text question (`codex-rs/collaboration-mode-templates/templates/default.md`). If the tool is missing, ask in chat. |
| Subagents | Codex has agent role files: `agents/*.toml` in a config folder. Fields: `name`, `description`, `nickname_candidates`, and `developer_instructions` (required, not blank). Any other `config.toml` key is also allowed (`codex-rs/agent-roles/src/agent_role_config.rs`, `loader.rs`). The same roles can be declared as `[agents.<role>]` with `description`, `config_file` and `nickname_candidates` in `config.toml`. The skills run each step in sequence instead. |
| Keep/Discard in Revit | Unchanged. It stays the approval. A chat answer never replaces it. |
| Windows | `docs/install.md` lists "Windows 11 via WSL2" as the system requirement. The source also has a Windows sandbox crate (`codex-rs/windows-sandbox-rs`), but no document says that native Windows is supported (unconfirmed). Use native Windows PowerShell 5.1 for the archi-magic scripts. |

## Where instructions go

- `AGENTS.md` in the project root. Codex reads one file for each folder, from the root down to the working folder.
- Global file: `~/.codex/AGENTS.md`.
- Size limit: 32 KiB for all files together (`project_doc_max_bytes = 32768`, `codex-rs/config/defaults.toml`). Keep the block short.
- The project root is the first parent folder with a `.git` entry (`project_root_markers`). `AGENTS.override.md` is a local override name (`codex-rs/core/src/agents_md.rs`).
- That code has no `@file` import for `AGENTS.md`. Use the path pointer that the installer writes.

## Where skills go

- Project: `.agents/skills/<skill>/SKILL.md`.
- User: `~/.agents/skills/`.
- Optional files such as `agents/openai.yaml` are unconfirmed. Do not add them.

## MCP (pyRevit)

- Codex has no `--project` mode in `pyrevit mcp install`. The command writes the user file `~/.codex/config.toml`:
  `pyrevit mcp install codex`
- This repository also has `scripts/setup-codex.ps1`, which sets up pyRevit 7 for Codex (see the README).
- Codex loads a project file `.codex/config.toml`, but disables it when the folder is not trusted (`codex-rs/config/src/loader/mod.rs`, comment on the layers). Write it by hand if you need it, and trust the folder.
- Restart Codex after a change. The tool time limit is 60 s by default. The pyRevit entry sets `tool_timeout_sec = 3600`.
- Rhino: `providers/shared/mcp-servers.json` lists the rhino-mcp server (command `node`). No source says how to register it in Codex. Add it by hand to `config.toml` as `[mcp_servers.rhino-mcp]` (unconfirmed).

## Quick start

1. Install pyRevit 7 (skill `am-pyrevit7-setup`).
2. Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-provider.ps1 -Provider codex -Workspace <your project folder> -WhatIf`. Read the plan.
3. Run it again without `-WhatIf`. Then run it with `-Scope user` for the MCP entry.
4. Restart Codex in your project folder.
5. Ask: "Read providers/shared/ARCHI-MAGIC.md. Then check my Revit connection."

To undo, run the same command with `-Remove`.
