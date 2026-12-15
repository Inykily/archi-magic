# Chain: review cycle

Use when a reviewer sends markups and the team must act on them and reissue the set.

| Step | Skill | Kind passed on |
|---|---|---|
| 1 | `am-markup-intake` reads the markups | `tracker` |
| 2 | `am-schedule-view` or `am-model-health` checks the sheet, room and door references | `findings` |
| 3 | `am-safe-change` applies the approved changes | verified changes |
| 4 | `am-issue-board` records the status of each comment | none |
| 5 | `am-pdf-set-compile` rebuilds the set for the new issue | none |

## Steps

1. Run `am-markup-intake`. Read the tracker with the user. Remove duplicates and settle conflicts.
2. Check each reference in the Revit model. This step is read only.
3. Send the approved items to `am-safe-change`. Do not change the model in any other way.
4. Update the issue board in the model. Close only the items that were verified.
5. Rebuild the PDF set from the drawing list.

## Approval points

- Step 3: the user approves the preview, then picks Keep or Discard in Revit.
- Step 4: the user reads the changed text note before Sync to Central.
- Step 5: the user approves the output folder and the file name before the set is saved.

## Hand-off commands

- Step 1: `am-markup-intake` writes a `tracker` hand-off (`handoff.py write --kind tracker ...`). It prints the path.
- Step 2: `am-model-health` writes a `findings` hand-off (`handoff.py write --kind findings ...`). `am-schedule-view` writes a `sheet-list` hand-off (`handoff.py write --kind sheet-list ...`).
- Step 3: `am-safe-change` runs `handoff.py latest --kind tracker`, then `handoff.py show <path>`. The user picks the rows. The 8 steps run as usual, with the preview and Keep/Discard.
- Step 4: `am-issue-board` runs `handoff.py latest --kind tracker` (or `--kind findings`), then `handoff.py show <path>`. The user picks the items to update. The board runs its five steps with preview, dry run and Keep/Discard.
- Step 5: `am-pdf-set-compile` runs `handoff.py latest --kind sheet-list`, then `handoff.py show <path>`, confirms the sheet list and asks for the folders and output file name.

See `docs/chains/README.md` for the full command list.
