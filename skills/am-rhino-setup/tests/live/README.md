# Live Rhino test harness (opt-in, issue #381)

This harness runs a few read-only checks in a real Rhino 8 or 9. It uses no AI. CI does not run it. A person runs it by hand.

## Run

```
python skills/am-rhino-setup/tests/live/run_live.py --run
```

You can set `AM_RHINO_LIVE=1` in place of `--run`. Set `RHINO_EXE` to use a Rhino.exe in another place.

## What it does

- It starts its own Rhino process with an empty new document (`/notemplate`). It never uses a Rhino that you opened. It never opens or saves a file.
- It runs the checks with the RhinoCode fallback route of am-rhino-setup: the Rhino command `_-RunPythonScript` and the file contract of `scripts/rhinocode_job.py`.
- It prints PASS or FAIL for each check. Exit code 0 means all passed or skipped. Exit code 1 means a failure.
- If Rhino is still open after 180 seconds, it ends only its own process.

## Skip

It exits 0 with one line that starts with `skipped:` when you did not opt in, when Rhino 8 or 9 is not found, or when the system is not Windows.

## Not done yet

- The MCP route (router, `spawn_slot`, `run_python`) is not covered. It needs Node.js and the pinned plugin.
- The skill scripts (model health, area report, layer cleanup, revit2rhino, rhino2revit) are not run yet.
- CI wiring needs the repo owner.

Offline tests for the skip paths: `python -m pytest skills/am-rhino-setup/tests`.
