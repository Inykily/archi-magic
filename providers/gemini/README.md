# archi-magic in Gemini CLI (replaced by Antigravity CLI)

Read `providers/README.md` and `providers/shared/ARCHI-MAGIC.md` first. This file holds only what is special for Gemini CLI.

**Succession.** Google replaced Gemini CLI with Antigravity CLI. From 2026-06-18 Gemini CLI no longer serves requests for Google AI Pro and Ultra users and for free individual Gemini Code Assist users (`https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/`). Agent Skills, hooks and subagents carry over; extensions become Antigravity plugins. Gemini CLI stays available with paid API keys and for Standard or Enterprise licenses (same page). Migration steps: `https://antigravity.google/docs/cli/gcli-migration`. **For new setups use `providers/antigravity/README.md`.** Everything below is Gemini CLI.

Facts come from geminicli.com docs (read directly) and `providers-research.md` (2026-12-12).

## What works and what does not

| Item | Status |
|---|---|
| Skills | Works. The model calls `activate_skill` and the user confirms. `.claude/skills` is not read. |
| Session rules | Gemini CLI has a `SessionStart` hook. How it returns context is unconfirmed, and its shell on Windows is unconfirmed. The agent reads `providers/shared/ARCHI-MAGIC.md` through `GEMINI.md` instead. |
| Questions | The `ask_user` tool exists (1 to 4 questions). |
| Subagents | Markdown files in `.gemini/agents/`. The skills run each step in sequence instead. |
| Keep/Discard in Revit | Unchanged. It stays the approval. |
| Windows | MCP `env` accepts `%VAR%`. Use a `.cmd`, `.ps1` or `node` command for hooks, not `.sh`. |

## Where instructions go

- `GEMINI.md` in the project folder. Global: `~/.gemini/GEMINI.md`. All found files are joined.
- `GEMINI.md` can import a file with `@path`. Copy `providers/gemini/GEMINI.md` as a template.
- To read `AGENTS.md` too, set `context.fileName` to `["AGENTS.md", "GEMINI.md"]` in `settings.json`.
- Check with `/memory show`.

## Where skills go

- Project: `.gemini/skills/` or `.agents/skills/` (`.agents` wins).
- User: `~/.gemini/skills/` or `~/.agents/skills/`.
- Commands: `/skills list`, `/skills reload`.

## MCP (pyRevit)

`pyrevit mcp install` has no gemini client. The installer prints this snippet and does not edit your JSON. Add it to `.gemini/settings.json` (project) or `~/.gemini/settings.json` (user). Use the real path of `pyrevit.exe`.

```json
{
  "mcpServers": {
    "pyrevit": {
      "command": "C:\\Users\\<you>\\AppData\\Roaming\\pyRevit-Master\\bin\\pyrevit.exe",
      "args": ["mcp"],
      "timeout": 600000,
      "trust": false
    }
  }
}
```

- Keep `"trust": false`. Gemini then asks before each tool call.
- Or use `gemini mcp add -s project pyrevit <pyrevit.exe> mcp`.
- Avoid underscores in server names.
- Rhino: add the rhino-mcp entry from `providers/shared/mcp-servers.json` the same way (unconfirmed for this server).

## Quick start

1. Install pyRevit 7 (skill `am-pyrevit7-setup`).
2. Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-provider.ps1 -Provider gemini -Workspace <your project folder> -WhatIf`. Read the plan.
3. Run it again without `-WhatIf`. Add the printed snippet to `settings.json`.
4. Start `gemini` in the project folder. Run `/skills list` and `/memory show`.
5. Ask: "Read providers/shared/ARCHI-MAGIC.md. Then check my Revit connection."

To undo, run the same command with `-Remove`. Remove the snippet by hand.
