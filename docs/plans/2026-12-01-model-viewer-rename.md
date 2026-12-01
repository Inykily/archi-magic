# Rename am-bim-viewer to am-model-viewer and add a Rhino source

Date: 2026-12-01. Status: revised after review (4 lenses, all NEEDS WORK, findings folded in below).
Part of epic #324 (model to simulated presentation link).

## What changes and why

The user wants one generic viewer, not a Revit-only one. A rename alone does not make it generic. The generic
parts are the JSON shape and one exporter per source app. Two PRs.

### PR 1: rename only, no behaviour change

1. `git mv skills/am-bim-viewer skills/am-model-viewer` and `git mv mods/am-bim-viewer mods/am-model-viewer`.
   SKILL.md `name` and description say "Revit or Rhino". Triggers keep "bim viewer", "3D viewer", "/bim-view".
2. Mod: plugin.json `name`, marketplace entry, and a top-level `renames: {"am-bim-viewer": "am-model-viewer"}`
   in `.claude-plugin/marketplace.json` (supported: code.claude.com/docs/en/plugins/host-marketplace,
   "Rename or remove a plugin"; append-only). Installed users run `/plugin install am-model-viewer@archi-magic`
   once. The skill lives in the `archi-magic` plugin and has no alias mechanism: `/archi-magic:am-bim-viewer`
   stops working; old trigger words still match.
3. Mod command `/model-view` plus `/bim-view` as a second registration sharing one handler (two
   `command.register` calls, two `command.run` filters). Pane id `am-model-view`, `PANE.plugin` updated
   (the pane state is per session, not persisted). `BimPaneView` type renamed.
4. Schema: new exports write `am-model-viewer/1`. Readers accept both: `workspace_model.py:29-30` (the only strict
   check), `build.mjs:5` `SCHEMA` (declared, unused; keep both names for documentation). Old files stay readable.
5. Every path that breaks CI if missed: `.github/workflows/check-skills.yml:21,24`, `requirements-dev.txt:10`,
   `scripts/lib/shared-files.ps1:9-14` and its fixture in `scripts/tests/test-checks.ps1:63,68,170`,
   `scripts/lib/design-templates.ps1:4`, cross-skill paths `skills/am-issue-board/scripts/mep_qa.py:526`,
   `skills/am-safe-change/tests/test_element_split_preview.py:69`, `test_mep_route_preview.py:47`,
   `test_mep_sizing_preview.py:57`, relative paths in viewer tests/tools (`load-core.mjs:6`, `mutate.mjs:11`,
   `gumball.test.mjs:11`, `interaction.test.mjs:12`, `typed.test.mjs:10`, `design.test.mjs:15`,
   `make-demo.mjs:13`), `package.json`/`package-lock.json` name, `%TEMP%` folder names
   (`export_bim_json.py:52,277`, `mutate.mjs:13`), the mod error text (`register.tsx:101`),
   `register.test.ts:38,53,74,76,91`. Docs: README, CONTRIBUTING, am-welcome, am-revit-api-docs, am-safe-change
   SKILL.md and recipe, `design/DESIGN-SYSTEM.md`.
6. **Keep the old name (compatibility)**: element-transforms requests keep `"source": "am-bim-viewer"`
   (`viewer-core.mjs:911` both copies, `browser-check.js:220`, `gumball.test.mjs:151`, `typed.test.mjs:61`, the
   two am-safe-change fixtures, `test_transforms.py:19,232`). It is a request tag, not a path; changing it buys
   nothing and breaks saved requests. `transforms.py` never checks it.
7. **Keep as history**: dated files in `docs/plans`, `docs/rfcs`, `docs/feedback`. Exception: edit
   `docs/plans/2026-10-24-plugin-split.md` (skill list, S1 shared files) so the split, if it resumes, uses the
   new name. The split is not in flight (no `plugins/`, no split branch), so the rename goes first.
8. No version bump (`scripts/check-version-bump.ps1` rejects pinned versions). No CHANGELOG file exists: the
   reinstall note goes in the merge-commit subject (release notes come from `git log --first-parent`), README,
   and an am-doctor finding when the old mod is still installed.
9. The CI does not compare `mods/*` manifest names with marketplace entries (`check-skills.ps1:211-222` scans
   `plugins/*` only). Extend that block to `mods/*` in this PR, and watch it fail once on a deliberate mismatch.

### PR 2: Rhino source

1. Extend the existing exporter, do not write a new one: `skills/am-rhino-model-health/scripts/rhino_option_export.py`
   (from #198, PR #202) already handles visibility with parents, option inventory, near-black colour remap, stray
   crop and the no-render-mesh stop. Add an output mode that writes `am-model-viewer/1` JSON, or a thin
   `export_rhino_json.py` in the viewer skill that imports its functions.
2. App tag inside the existing object: `source: {title, view, generator, app: "revit"|"rhino"}`. Old files with no
   `app` read as Revit.
3. Ids: Rhino elements use the object GUID as a string id. `workspace_model.py:51-52` accepts a GUID string when
   `source.app == "rhino"`. The "Copy changes for Revit" button shows only for `app == "revit"`
   (`transforms.py:87` needs int ids > 0).
4. Geometry: render meshes; else `Mesh.CreateFromBrep(brep, MeshingParameters)`; extrusions and SubD through
   `ToBrep()`; block instances by walking the definition and applying the instance transform. Units to feet with
   `RhinoMath.UnitScale(doc.ModelUnitSystem, UnitSystem.Feet)` (the viewer never reads `units`).
5. Caps and time: the same caps as Revit (`MAX_ELEMENTS=5000`, `MAX_TRIANGLES=1.5M`, `MAX_PARAMS=40`), a skip
   counter in the summary, a deadline at about 240 s that writes a partial file with `truncated: true`. Write the
   JSON to a file; print one `RESULT_PREFIX` summary line (`check-skills.ps1:229-245`). Large output goes through
   `build-viewer.mjs` (node), not `/model-view` (the mod reads at most 4 MiB, about 80k triangles).
6. Category: leaf layer name by default (full path makes hundreds of filter entries); full path in params.
7. Privacy modes. `private` (default, local page): layer path, object name, user text, material name in params.
   `public` (any page that is published or embedded, `recipes/public-embed.md`): flat leaf layer names only, no
   object names, user text, notes, named views or materials; read the written JSON back and refuse to publish if
   any survive (#198 follow-up, #324 stage 1). Test: a fixture with user text fails the public check.
8. Known feature gaps for Rhino models, listed in SKILL.md: envelope peel, roof offset and floor/wall snapping use
   Revit category names (`template.html:942,967,1367-1368`); level features see one level. Optional mapping:
   a layer named like a Revit category (Walls, Floors, Roofs) gets that category.
9. Reserve in the schema (documented, optional, not read yet): `layers` and `rooms` arrays for #318/#321-#323.

## Assumptions and how each is verified

| Assumption | Check |
|---|---|
| `renames` moves installed users to the new mod | install the old mod from a local marketplace copy, apply the rename, run `/plugin`; record what it shows |
| `git mv` keeps history | `git log --follow` on one moved file |
| Old `am-bim-viewer/1` files open | viewer test with the unchanged old `demo.json`; a workspace test with an old-schema file |
| Old element-transforms requests still apply | the existing fixtures and `test_transforms.py` pass unchanged |
| Rhino read is read-only and fast enough | live run in a slot I start, on a sample file (never the user's open file); time a 5000-object export |
| Units convert to feet | export the same box from a mm file and a ft file; compare viewer bounding boxes |
| No other repo hard-codes the name | grep the plugin cache and senzhang-plugin-hub |

## Rollout order and rollback

1. PR 1 after #286 (or rebased on it; one README hunk, no viewer lines). Rollback: `git revert -m 1`.
2. PR 2 on top. Rollback: revert PR 2 only.

## Success metrics

- CI green on both PRs; viewer `npm test` and `npm run mutate` green; the new mods/* manifest check fails on a
  planted mismatch and passes after.
- Grep for `am-bim-viewer|bim-view|BimPane|am-bim-view` returns only the "keep" list (item 6), history docs,
  the `renames` entry and the `/bim-view` alias.
- A Rhino file and a Revit export open in the same viewer build; layer filter and data panel work for Rhino
  (Browser pane check); a public export of a file with user text is refused.

## Open questions

- Drop `/bim-view` after one release, or keep it?
- Move the NYU-style simulation (people, heat map, tour) into this viewer later? Not in this plan.

## External dependencies

- Claude Code marketplace `renames` behaviour.
- rhino-mcp `run_python` in Rhino 8.

## Non-goals and trade-offs

- No viewer feature or look change in PR 1.
- No IFC or SketchUp exporter (`source.app` leaves room).
- Trade-off: `/archi-magic:am-bim-viewer` breaks for anyone who types it; old trigger words still work.
