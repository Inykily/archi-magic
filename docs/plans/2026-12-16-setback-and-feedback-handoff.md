# Handoff: Setback game and feedback fixes (2026-12-16)

The coordinator session for this work is closing. This note lists what is done, what is left, and the next step for each item.

## Setback (one Rhino game with three scales)

- Design: `docs/superpowers/specs/2026-12-09-rhino-one-game-design.md` (approved by the user).
- Plan: `docs/superpowers/plans/2026-12-10-setback.md` (15 tasks, open questions confirmed by the user on 2026-12-10).

### Done

- Tasks 1 to 11 are on `main` through PR #561 (merged 2026-12-15): CI runs `mods/*/tests`, the mod scaffold, and the parts `geom`, `species`, `city`, `view`, `hud`, `world`, `monsters`, `car` and `foot`, each with tests.

### Left

- Task 12: `parts/game.py`, the orchestrator, chase-fight flow and autopilot.
- Task 13: the Rhino layer in `setback.py`.
- Task 14: the live check in Rhino 8 through rhino-mcp (own slot, no Raytraced mode; check `AM_RESULT`, `measured_fps` at least 30, the document unchanged, the camera target restored, nothing left running, the HUD fits a 600 px view).
- Task 15: delete `mods/am-rhino-city`, `mods/am-rhino-fps` and `mods/am-rhino-buildlings` and every reference to them (marketplace entries, README rows, install rows). Also repoint break cases 5d and 5e in `scripts/tests/test-checks.ps1`, which still name `mods\am-rhino-city` and `mods\am-rhino-fps` (see the comment on #360).

### Next step

Start a new session. Make a worktree from `origin/main` on a new branch. Follow the plan from Task 12. Keep the house rule: the game runs only when the user starts it, leaves nothing running, and never changes the Rhino document. Open one PR. Merge only after the user approves it by PR number.

## Feedback items posted on 2026-12-12

- #481 (CI does not run `mods/*/tests`): fixed on `main` by PR #561 (`scripts/run-python-tests.ps1` now collects `mods`). The issue is still open. Next step: confirm a failing mod test turns CI red, then close the issue with a link to #561.
- #483 (am-feedback handoff note before an archive): closed on 2026-12-14. Nothing left.
- #360 comment (game-mod folder names in test-checks break cases 5d and 5e): not fixed. It is part of Setback Task 15 above.
- #482 (installed plugin older than `main`, no notice): not started. Next step: read the session-start update check in `hooks/`, find why an old plugin copy gave no notice, and fix it or comment the findings on #482.

## Branches and worktrees

- `feat/setback` and `docs/rhino-one-game-design` were merged and deleted on the remote. Nothing on them is lost.
- The local fix branch for the feedback items holds only a copy of the CI change that #561 already landed. It is not needed.
- A second local worktree from the planning step holds an early copy of Task 1. #561 supersedes it. It is not needed.
