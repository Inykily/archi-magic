# Upstream issue draft: rhino-mcp slot names, open_doc units and materials, viewport capture size

Status: DRAFT, NOT FILED. Recorded here per archi-magic issues #289, #292 and #293. No issue has been filed with the rhino-mcp owner (McNeel) for these yet.

## Summary

Field sessions in Rhino 8 through the rhino-mcp tools (`spawn_slot`, `list_slots`, `close_slot`, `open_doc`, `run_python`, `get_viewport_image`) met five plugin behaviors. archi-magic documents workarounds (see below). The real fixes belong in rhino-mcp.

1. **Slot names change for the same process.** `spawn_slot` returned one name. Later, `list_slots` showed the same pid and port under a new name. Calls with the old name failed with `rhino_not_installed: the default Rhino couldn't be auto-spawned` or with `slot_not_found`. The first message points at the install, not at a stale name.
2. **A slot that the agent started becomes `adopted: true`.** After the rename, `close_slot` refused with `cannot_close_adopted` and said to ask the user to close a Rhino window that the user never opened.
3. **A user-started Rhino is not listed.** The user's own interactive Rhino did not appear in `list_slots`, and no message said why.
4. **`open_doc` keeps the new document's units and the previous file's materials.** Into a new slot, a file in feet came in at the default millimeters (scaled by 304.8), with a different absolute tolerance. `clearFirst` deletes objects only: materials and textures of the previous file stay in the document.
5. **`get_viewport_image` results go over the tool-result limit or come back blank.** A 900 x 560 capture was about 63,000 characters, so the client saved it to a file. One capture right after a layer visibility change was almost empty.

Also seen: long `open_doc` and `run_python` calls end at the 300 second client timeout while Rhino keeps working. The agent cannot tell whether the job finished.

## Suggested fix (upstream)

- Keep a slot id stable for the life of its process. If it must change, keep "spawned by the agent", so `close_slot` still works on it.
- For an unknown slot name, return "slot not found, current slots: ..." with names and pids.
- In `list_slots`, say why a running Rhino is not listed (for example, the plugin is not loaded in that session).
- `open_doc`: when the document is new or empty, match the units and tolerances of the source file. Or return both the source and the document units, with a warning when they differ. Make `clearFirst` also remove unused materials, or report how many materials stayed.
- `get_viewport_image`: keep the result under the tool-output limit (lower quality or size automatically), or save to a file and return the path. Report a blank capture in the metadata. Redraw before the capture.
- Give long calls a job id that a later call can read.

## Not verified

- What triggers the rename (an adopt, a timeout, a router restart).
- Whether `clearFirst: false` behaves differently for units.
- The cause of the blank capture.

## Environment

- Windows 11, Rhino 8, rhino-mcp plugin as pinned by archi-magic, Claude Code desktop app.
- Session dates: 2026-11 (archi-magic issues #289, #292, #293).

## What archi-magic changed instead (docs and read-only checks)

- `skills/am-rhino-setup/references/rhino-gotchas.md`: slots (stale names, the pid as the key, adopted slots, a missing user Rhino), after a timeout, the unit and tolerance check after `open_doc`, open instead of import, and capture limits.
- `skills/am-rhino-setup/references/texture-repath.md` and `skills/am-rhino-model-health/scripts/rhino_texture_check.py`: the texture repath recipe and its read-only check.
