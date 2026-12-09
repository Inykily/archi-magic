# Upstream issue draft: `script_path` argument for `run_query` and `run_modify`

Status: DRAFT. Not filed. The archi-magic file list in the last section stays out of the public issue.

---

## Title

MCP `run_query` / `run_modify`: add a `script_path` argument so an agent can run a script file without passing its text

## Problem

Today the agent must pass the whole script as the `script` string. Long scripts (200 to 1500 lines) are common in skills. The agent then has to print the file and send its text back. Two things go wrong:

- It retypes or shortens the text, and the run uses a different script than the one the skill reviewed.
- It writes its own smaller script instead. In one session an agent replaced a 300-line ownership read with its own 25-line read. The result had the same shape, so the next check accepted it.

## Workaround that works today

A short loader as `script` reads the file inside Revit:

```python
p = r"<absolute path>\script.py"
with open(p) as f:
    src = f.read()
exec(compile(src, p, "exec"), globals())
```

`doc`, `uidoc`, `inputs` and `result` stay visible to the loaded code. This ran in IronPython 2.7 and in CPython 3 on `run_query`, and on `run_modify` with `dry_run` and with a real Keep/Discard run.

The workaround has costs:

- The run record holds the loader, not the script. `get_run` shows 4 lines, so a reviewer cannot read what ran.
- Policy checks and the dry-run content check see the loader text only.
- Every skill must carry the same 4 lines and tell the agent how to fill in the path.

## Proposal

Add an optional `script_path` string next to `script` on `run_query` and `run_modify`. Exactly one of the two must be given.

- The host reads the file (UTF-8) and runs it as if the text had been passed as `script`.
- The run record stores the resolved path and a SHA-256 of the file text, and also stores the text itself.
- The policy check applies to the file text.
- A relative path is an error. A missing or unreadable file returns a clear error code.
- Optional `expected_sha256`: the host refuses to run when the file hash differs. A skill can then pin the reviewed script.

## Not decided

- Whether `__file__` should be set for the loaded file (the workaround does not set it).
- Whether a path outside the user's agent folders needs an extra policy rule.

## archi-magic references (do not include in the public issue)

- zsenarchitect/archi-magic issue 297, and the loader pattern in `skills/am-schedule-view/SKILL.md`.
