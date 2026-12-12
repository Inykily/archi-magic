# Recipe: color a view by a parameter with filters and a legend

Example request: "Color the rooms in this plan by Department, with a legend."

This recipe is for issue #141. It makes one view filter for each value of one parameter, gives each filter a color in the view, and makes a legend with one swatch and label for each value. A filter that already has the same rule is reused. The read, the preview and the rollback trial are older ([plan](../../../docs/plans/2026-11-12-color-by-parameter.md)). The apply script is new. It is not verified live. Tell the user this before the real run.

Files:

| Step | File | Where it runs |
|---|---|---|
| Read values, rules, reuse and legend resources | `scripts/read_color_parameter_values.py` | Revit `run_query` |
| Proposal and preview | `scripts/view_color_preview.py` | Terminal |
| Dry run and real run | `scripts/apply_color_filters.py` | Revit `run_modify` |
| Rollback trial (optional) | `scripts/probe_color_legend.py` | Revit `run_modify`, dry run |

## 1. Read and preview

1. Run `read_color_parameter_values.py` with `view_id`, `parameter_id`, `category_ids`, `check_rules: true`, `check_reuse: true` and a `legend_types` object. Read the plan document for the exact fields.
2. Save the full record. Run `python scripts/view_color_preview.py <record> > review.json`. The file has `proposal` and `preview`.
3. Show `preview` to the user: a row for each value with the action (`Reuse filter`, `Create filter` or `Unresolved match`), the name and the color. Stop when `blocked` is true. Common causes: a filter with a different rule and the same name, two filters that match one value, a parameter that is not filterable in every category.
4. The view must be independent, unplaced and without a template. It must have no other applied filters and no per-element overrides. Say this to the user. For a view with a template, change the template with the filter-transfer recipe first.

## 2. Ownership and confirm

Another user must not borrow the view. Ask the user to approve the exact rows and the legend name.

## 3. Dry run

Run `scripts/apply_color_filters.py` with `run_modify`, `dry_run: true` and `inputs: {"request": <request>, "proposal": <proposal>, "preview": <preview>}`. Add `"allow_borrowing": true` only when the user approved it.

The script reads the model again and rebuilds the proposal. It stops with nothing changed when they differ. It creates the missing filters, adds them to the view with the reviewed color, and creates the legend view in one transaction group. It then reads the filters, the legend, the source values and the rules again. It rolls the whole group back when any value differs, or when a fresh proposal still finds work to do. When filters and legend are already in place, it returns `no_changes` and opens no transaction.

Run `python scripts/dry_run_checks.py failures --run dryrun.json`. The added ids in the run record must be the new filters, the legend view and its swatches and labels. The only modified element is the view.

## 4. Real run with Keep or Discard

Run the same inputs without `dry_run`. Ask the user to Keep or Discard in Revit.

## 5. Verify

Run steps 1 and 2 again. The new proposal must show `no_change_candidate: true`: every filter is `Reuse filter` and the legend is reused. This is the check that a re-run reuses and does not duplicate. Then open the view and the legend and compare the colors by eye. Check that the filters cover every value that the view shows. Linked elements and views that inherit from a template need their own check.

## Live check to run (not done yet)

Use a copy of the Revit template, never the template itself.

1. In the copy, put 3 to 5 walls or rooms in one plan with 3 different values of one text parameter. Make the plan independent and unplaced, with no template.
2. Run steps 1 to 3 and a real run, then Keep. Check the view shows 3 colors and the legend shows 3 swatches with the right labels.
3. Run steps 1 and 2 again. Check `no_change_candidate` is true and that the project still has 3 filters, not 6. Run the apply script again. It must return `no_changes`.
4. Add an element with a 4th value. Run the steps again. Check that the 3 old filters are reused and 1 filter is new. The legend already exists with 3 rows, so the script may stop with a message about the legend. Write down what it does.
5. Run a dry run, then Discard. Check nothing changed.
