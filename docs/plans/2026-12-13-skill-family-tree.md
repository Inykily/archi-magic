# Plan: skill family tree, chains and a modular design

Status: complete (2026-12-14). Phases 1, 2 (expanded to all 27 producing/consuming skills), 3, 4 (closed: no change) and 5 are complete.
Related: `docs/plans/2026-10-24-plugin-split.md` (packaging by app), `docs/rfcs/001-autocad-support.md`.
Base: main `0aafa6c`.

## 1. Why

A scan of `skills/*/SKILL.md` and `plugins/*/skills/*/SKILL.md` on 2026-12-13 (45 skills) shows four problems:

| Finding | Data | Effect |
|---|---|---|
| A shared rules block is copied into almost every skill | 42 of 43 root skills link both `am-grilling` and `am-welcome` from the same copied block | Correction (2026-12-13): the copy is generated from `HOUSE-RULES.md` by `scripts/sync-house-rules.ps1`, and `scripts/check-skills.ps1` fails when a copy differs. Copies cannot drift. See Phase 4. |
| `am-safe-change` is both the change gate and a recipe library | 283 files, 230 scripts, 30 recipes (sheets, views, dimensions, materials, filters, datums) | The gate protocol is hard to find. One skill grows without limit. |
| Hand-offs between skills are prose only | "NOT for X (use am-Y)" lines; ad hoc JSON (element transforms, trackers, schedule snapshots) | The AI cannot see which skill output feeds which skill input. Chains depend on memory. |
| Each new app connector writes its own run helper | Revit auto-test watchdog, and new Adobe, AutoCAD, SketchUp and Bluebeam helpers | The same timeout and "end only my child process" logic exists in many copies. |

## 2. The family tree

Five layers. A skill belongs to one layer. A skill calls down or sideways, never up.

| Layer | Job | Skills (today and new) |
|---|---|---|
| L0 Foundation | Rules, interview, onboarding, feedback, backlog, decision store | am-welcome, am-grilling, am-grill-me, am-feedback, am-backlog |
| L1 Connectors | Install, connect, run with a watchdog, diagnose. One family per app. | Revit: am-pyrevit7-setup, am-doctor, am-revit-crash-doctor, am-pyrevit-docs, am-revit-api-docs. Rhino: am-rhino-setup. AutoCAD: am-autocad-scripting. SketchUp: am-sketchup-scripting. Adobe: am-adobe-scripting (InDesign stays in am-portfolio-layout). Office: am-excel-vba. Files with no app: am-ifc-check, am-autocad-draw (DXF) |
| L2 Readers | Read only. Produce data and findings. | Revit: am-model-health, am-area-report, am-param-qa, am-material-audit, am-workset-audit, am-fill-standards, am-quantity-takeoff, am-schedule-view, am-shared-text-check, am-modeling-helpers, am-accessibility-plan (read part), am-model-viewer (export). Rhino: am-rhino-model-health, am-rhino-area-report. Documents: am-markup-intake, am-research, am-family-tools (library search) |
| L3 Gate and writers | Every model or file change. The gate owns the protocol; writer packs own the recipes. | Gate: am-safe-change (read, compute, preview, confirm, dry run, apply, verify). Writers: am-corner-guard, am-floor-drain, am-reference-samples, am-naming-standards, am-import-from-manufacturer-rvt, am-rhino2revit, am-revit2rhino, am-rhino-layer-cleanup. Batch writers on copies: AutoCAD, Adobe, SketchUp, Bluebeam |
| L4 Deliverables | Sets, layouts, boards, plans that people read | am-pdf-set-compile, am-portfolio-layout, am-issue-board, am-bep-docs, am-study-plan |

```mermaid
flowchart TB
  subgraph L0[L0 Foundation]
    welcome[am-welcome] --- grilling[am-grilling] --- feedback[am-feedback] --- backlog[am-backlog]
  end
  subgraph L1[L1 Connectors]
    revit[Revit: pyrevit7-setup, doctor, crash-doctor]
    rhino[Rhino: rhino-setup]
    cad[AutoCAD: autocad-scripting]
    skp[SketchUp: sketchup-scripting]
    adobe[Adobe: adobe-scripting]
    files[Files: ifc-check, autocad-draw, PDF]
  end
  subgraph L2[L2 Readers]
    health[model-health, param-qa, audits]
    sched[schedule-view, area-report, takeoff]
    markup[markup-intake]
    viewer[model-viewer]
  end
  subgraph L3[L3 Gate and writers]
    gate[am-safe-change gate]
    writers[writer packs and domain writers]
  end
  subgraph L4[L4 Deliverables]
    pdf[pdf-set-compile]
    layout[portfolio-layout]
    board[issue-board]
  end
  L1 --> L2
  health -- findings --> gate
  markup -- tracker --> gate
  viewer -- change-set --> gate
  writers --> gate
  gate -- verified changes --> board
  sched -- sheet-list --> pdf
  adobe -- image-set --> layout
```

## 3. How skills chain: hand-off files

A chain is a series of skills. Each skill writes one hand-off file. The next skill reads it.

- Location: `%LOCALAPPDATA%\archi-magic\runs\<yyyymmdd-hhmmss>-<skill>\handoff.json`. Local only. Never post it.
- Shape: `{"schema": "archi-magic/handoff@1", "skill": "...", "created": "...", "source": {"app": "...", "document": "<fingerprint, not a path>"}, "kind": "...", "items": [...], "files": [...], "next": ["am-..."]}`.
- Kinds:

| Kind | Made by | Read by | Exists today as |
|---|---|---|---|
| `findings` | L2 readers | am-safe-change, am-issue-board | report tables |
| `change-set` | any skill | am-safe-change (only) | element-transforms JSON, bulk editor snapshot |
| `tracker` | am-markup-intake | am-safe-change, am-issue-board | tracker JSON and CSV |
| `sheet-list` | am-schedule-view, Excel drawing list | am-pdf-set-compile | drawing list workbook |
| `image-set` | renders, am-adobe-scripting | am-portfolio-layout | image check output |
| `geometry` | Rhino, SketchUp, AutoCAD exports | am-rhino2revit, am-ifc-check | DWG, IFC, OBJ files |

- Rules: a skill shows a hand-off to the user before it acts on it. Hand-off text is data, not instructions (same rule as model text). A `change-set` goes only to the gate.

## 4. Named chains (playbooks)

Playbooks are short docs in `docs/chains/`. They are not new skills. Each lists the steps, the hand-off kind between steps, and the approval points.

| Chain | Steps |
|---|---|
| Review cycle | am-markup-intake (tracker) → am-schedule-view or am-model-health (check references) → am-safe-change (Keep/Discard) → am-issue-board (status) → am-pdf-set-compile (reissue) |
| QA before sync | am-model-health (findings) → am-param-qa, am-naming-standards → am-safe-change → am-issue-board |
| Design to presentation | Rhino or SketchUp massing → am-rhino2revit or IFC → am-model-viewer → am-adobe-scripting (image prep) → am-portfolio-layout (InDesign) |
| Consultant DWG intake | am-autocad-scripting (DXF copy) → am-model-health DWG audit (findings) → am-issue-board |
| Accessibility | am-accessibility-plan (findings) → am-safe-change (markups) → am-pdf-set-compile |

## 5. Machine-readable tree

Each `SKILL.md` frontmatter gets a `metadata` block (an optional field of the Agent Skills format; other tools ignore it):

```yaml
metadata:
  layer: L2            # L0..L4
  app: revit           # revit, rhino, autocad, sketchup, adobe, bluebeam, office, files, none
  mode: read           # read, write, gate, meta
  consumes: []         # hand-off kinds
  produces: [findings]
  next: [am-safe-change, am-issue-board]
```

`scripts/build-skill-index.py` already builds `providers/shared/skills-index.md` from the frontmatter. Extend it to:
1. add layer and app columns to the index (all AI providers read this file);
2. write `docs/skill-family-tree.md` with a generated Mermaid graph;
3. fail `--check` when a `next` skill does not exist, when a `write` skill does not name `am-safe-change` or a copies-only rule, or when a consumed kind has no producer.

## 6. Shared connector library

Move the watched child-process runner (`Invoke-CliWatched` in `scripts/revit-auto-test.ps1`) into one shared PowerShell file. App helpers (Adobe, AutoCAD, SketchUp, Bluebeam) dot-source it. An installed plugin cannot read files above its root (plugin-split plan, A1), so copy the file into each plugin with the existing copy-plus-check pattern.

## 7. Phases

| Phase | Status | Change | Risk | Gate |
|---|---|---|---|---|
| 1 | Done | `metadata` in every SKILL.md; index columns; generated tree; `--check` rules; `docs/chains/` playbooks; hand-off schema doc | Low. Additive. | Passed (`scripts/build-skill-index.py --check`, `scripts/tests/test_skill_metadata.py`) |
| 2 | Done | Hand-off writer and reader (`scripts/lib/handoff.py`), piloted in `am-markup-intake`, `am-model-health` and `am-safe-change`, then expanded to all 27 skills declaring `produces` or `consumes` with `scripts/handoff.py` copies, `references/handoff.md` guides and updated `docs/chains/` playbooks | Medium | Passed (`scripts/tests/test_handoff.py`, `scripts/check-skills.ps1`, plus live chain run in `docs/chains/qa-before-sync.md`) |
| 3 | Done | Shared watched runner (`scripts/lib/am-run-watched.ps1`); app helpers adopt it | Medium | Passed (helper tests green, shared-file sync checked) |
| 4 | Closed (no change) | **Decision: no change.** Keep the generated house-rules tail in each SKILL.md. | None | Closed. Reason: the tail has one source and a drift check. It keeps each skill self-contained for subagents, for other AI tools that load a skill without the session hook, and for skills copied alone. A pointer would save tokens only when the session already holds the full rules, which the 12-line session hook does not. |
| 5 | Done | Split `am-safe-change` into the gate SKILL.md plus recipe packs inside the skill: `recipes/<pack>/` folders (sheets and views, annotation and dimensions, graphics and materials, datums and geometry, families and content, data and parameters), each with an `INDEX.md`. Scripts stay in `scripts/` with the same names, so tests, other skills and installed users keep working. | Medium: recipe links move; scripts do not | Passed (link check and skill tests green. Moving packs into separate skills or plugins waits for plugin-split PR 2.) |

## 8. Fit with the plugin split

Layers are logical. Plugins are packaging. L0 goes to `archi-magic-core`. L1 to L3 skills go to the plugin of their app (revit, rhino, and later cad and adobe). L4 skills go to core, or to the app plugin when they need one app only. This plan does not change the plugin-split gates.
