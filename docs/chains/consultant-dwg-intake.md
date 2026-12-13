# Chain: consultant DWG intake

Use when a consultant sends DWG files and the team must check them before use.

| Step | Skill | Kind passed on |
|---|---|---|
| 1 | `am-autocad-scripting` makes a DXF copy of each DWG | `geometry` |
| 2 | `am-model-health` runs the DWG audit | `findings` |
| 3 | `am-issue-board` records the problems | none |

## Steps

1. Work on a copy. Never open or change the original DWG.
2. Run the DWG audit on the copy. Read the findings with the user.
3. Write each problem in the issue board, with the consultant file name.
4. Send the list to the consultant by the team's normal way. This chain does not send anything.

## Approval points

- Step 1: the user names the folder for the copies.
- Step 3: the user reads the note before Sync to Central.
- Step 4: the user sends the message. The AI does not send it.

## Phase 1

Hand-off files are not written yet. Pass results by hand. The `am-autocad-scripting` skill may not be on `main` yet; see `docs/skill-family-tree.md`.
