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

## Hand-off commands

- Step 1: `am-model-health` writes a `findings` hand-off (`handoff.py write --kind findings ...`). It prints the path.
- Step 2: `am-param-qa` writes a `findings` hand-off (`handoff.py write --kind findings ...`). `am-naming-standards` can start from a `findings` hand-off (`handoff.py latest --kind findings`, then `handoff.py show <path>`).
- Step 3: `am-safe-change` runs `handoff.py latest --kind findings`, then `handoff.py show <path>`. The user picks the findings. The 8 steps run as usual, with the preview and Keep/Discard.
- Step 4: `am-issue-board` runs `handoff.py latest --kind findings`, then `handoff.py show <path>`. The user picks the open items to record. The board runs its five steps with preview, dry run and Keep/Discard.

See `docs/chains/README.md` for the full command list.

## Live run

One run in Revit 2026 (pyRevit 7.0.0) on a template copy. `am-model-health` read the model. Its `handoff.py write` made a `findings` hand-off with 2 items. `am-safe-change` read it with `handoff.py latest`, `show` and `read`. One row (a room that is not enclosed) went through the preview, the dry run, the apply and the re-read. The re-read matched the preview.
