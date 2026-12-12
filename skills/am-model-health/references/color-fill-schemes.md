# Color fill scheme usage

Read this file from [SKILL.md](../SKILL.md) when the user asks what uses a color fill scheme, or wants unused schemes cleaned up. The core rules in SKILL.md still apply to everything here.

### Color fill scheme usage

`result.color_schemes[]` has one row for each color fill scheme. A color fill scheme colors rooms, spaces or areas by a value (for example area, department, occupancy). A view shows one color scheme per category. A color fill legend is the key box on a drawing that shows the colors of one scheme.

Each row has: `name`, `category` (Areas, Rooms or Spaces), `area_scheme` (the area scheme the scheme belongs to; empty for Rooms and Spaces), `entry_count` (the number of color entries in the scheme), `legend_title` (the title the legend shows), `views[]` (each with `name`, `template` and `sheet`), `templates[]`, `legends[]` (each with `owner_view`), and the exact totals `views_count`, `templates_count` and `legends_count`. The lists stop at 200 rows per scheme. The counts stay exact, so a stopped list never hides a user.

- A view is always reported with the scheme the view itself uses. Never use the view template's scheme for the view. A template can show one area scheme's color scheme while its views each use their own area scheme's color scheme. The template's setting is the wrong answer for those views.
- The Edit Color Scheme dialog hides duplicates: one area scheme can carry a scheme with the same name as another area scheme's scheme. The report shows the area scheme for each row, so the duplicates stay visible.

| Flag | Meaning |
|---|---|
| `unused` | No view, no template and no legend uses the scheme. These are the cleanup candidates. |
| `same name on several area schemes` | Two or more area schemes carry a scheme with this name. Check the area scheme before you delete one. |
| `default legend title` | The legend title is still `Schema 1 Legend`. Rename it so the drawing key is clear. |
| `used by templates only` | Templates use the scheme, but no view does. The scheme still affects new views that use those templates. |

The metric `color_schemes` counts the unused schemes. Its details list the flagged schemes only. The full list of all schemes is in `result.color_schemes`. The dashboard shows the metric cell. It does not show the full rows. Read the rows from the result JSON.

This check is read only. Cleanup goes through `am-safe-change` as a separate task, with its preview, confirm, dry run and Keep/Discard steps. Give `am-safe-change` the flagged unused scheme IDs. It must do two things before it deletes:
1. Recheck first. Run this section again. Drop any scheme that gained a user since the report.
2. Never delete the last scheme of an area scheme. If the only remaining scheme of an area scheme is unused, keep it and say so.
