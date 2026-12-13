# Chain: QA before sync

Use before Sync to Central, to find and fix model problems.

| Step | Skill | Kind passed on |
|---|---|---|
| 1 | `am-model-health` checks the model | `findings` |
| 2 | `am-param-qa` and `am-naming-standards` check parameters and names | `findings` |
| 3 | `am-safe-change` applies the approved fixes | verified changes |
| 4 | `am-issue-board` records what stays open | none |

## Steps

1. Run `am-model-health`. Read the ranked report with the user.
2. Run `am-param-qa` for missing parameters. Run `am-naming-standards` for names. Both start with a read of the model.
3. Choose the fixes the user wants. Send them to `am-safe-change`.
4. Write the open items in the issue board. The team reads it before Sync to Central.

## Approval points

- Step 3: the user approves the before and after table, then picks Keep or Discard in Revit.
- Step 3: the user says "yes" before any rename.
- Step 4: the user reads the note before Sync to Central.

## Phase 1

Hand-off files are not written yet. Pass results by hand.
