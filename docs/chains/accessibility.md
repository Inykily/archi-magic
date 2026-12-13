# Chain: accessibility

Use to prepare accessibility plans from the Revit model and issue them.

| Step | Skill | Kind passed on |
|---|---|---|
| 1 | `am-accessibility-plan` reads rooms, doors and ramps | `findings` |
| 2 | `am-safe-change` draws the markups (routes, clearances, legend) | verified changes |
| 3 | `am-pdf-set-compile` builds the PDF set of the plan sheets | none |

## Steps

1. Ask the user for the code values. The skill does not decide them.
2. Run the read part. Read the table of door widths, corridors and routes with the user.
3. Send each drawing change to `am-safe-change`. Do not draw in any other way.
4. Compile the plan sheets into one PDF set in the order of the drawing list.

## Approval points

- Step 2: the user confirms the code values and the rooms in scope.
- Step 3: the user approves the preview, then picks Keep or Discard in Revit.
- Step 4: the user approves the output folder and file name.

## Phase 1

Hand-off files are not written yet. Pass results by hand.
