# Chain: design to presentation

Use to take a massing from a design tool into Revit and then into a board or portfolio.

| Step | Skill | Kind passed on |
|---|---|---|
| 1 | Rhino or SketchUp massing (the user's own work) | `geometry` |
| 2 | `am-rhino2revit`, or an IFC file checked with `am-ifc-check` | `geometry` |
| 3 | `am-model-viewer` shows the result in 3D | `change-set` |
| 4 | `am-adobe-scripting` prepares the images | `image-set` |
| 5 | `am-portfolio-layout` builds the pages in InDesign | none |

## Steps

1. Export the massing. Check the units with the user.
2. Send the geometry to Revit with `am-rhino2revit`. For an IFC file, read it with `am-ifc-check` first.
3. Look at the model in 3D. Any move found there goes to `am-safe-change` as a `change-set`.
4. Prepare the images on copies. Never overwrite an original image.
5. Plan and build the pages. Ask for the output folder and file name before saving.

## Approval points

- Step 2: the user approves the preview, then picks Keep or Discard in Revit.
- Step 3: the user approves each change before `am-safe-change` applies it.
- Step 4 and 5: the user names the output folder and file name.

## Phase 1

Hand-off files are not written yet. Pass results by hand.
