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

## Hand-off commands

- Step 1: `am-autocad-scripting` writes a `geometry` hand-off (`handoff.py write --kind geometry ...`) listing the DXF copies in the new output folder. It prints the path.
- Step 2: `am-model-health` audits the DXF copies and writes a `findings` hand-off (`handoff.py write --kind findings ...`). It prints the path.
- Step 3: `am-issue-board` runs `handoff.py latest --kind findings`, then `handoff.py show <path>`. The user picks the issues to log. The board runs its five steps with preview, dry run and Keep/Discard.

See `docs/chains/README.md` for the full command list.
