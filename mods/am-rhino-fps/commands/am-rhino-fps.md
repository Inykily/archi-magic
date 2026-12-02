---
description: Start Atrium Sweep, a small first-person shooter in the Rhino 8 viewport, or run its self-playing demo.
argument-hint: "[demo]"
---

Help the user play Atrium Sweep in Rhino 8. Write to the user in short, plain sentences.

The game is one Python 3 file: `game/atrium_sweep.py` in this plugin's folder (`${CLAUDE_PLUGIN_ROOT}/game/atrium_sweep.py`). If that path does not resolve, find the file with Glob (`**/am-rhino-fps/game/atrium_sweep.py`). Give the user the full absolute path.

The game adds no objects, deletes nothing and never saves. While it runs, it hides the user's objects in the game view only, and it restores the view camera, projection, display mode, grid and axes when it ends.

## Play (default)

Do not start the interactive game through rhino-mcp: the tool call would wait until the game ends, and the user needs Rhino in front. Tell the user to do this in Rhino 8:

1. Click in the viewport to play in (a large Perspective view works best).
2. Type `_-RunPythonScript`, press Enter, paste the full path in quotes, and press Enter. Or open the file in `_ScriptEditor` and click Run.
3. Click the black bar at the bottom of the view if the game shows "PAUSED".

Controls: W A S D move. Move the mouse to look (arrow keys also turn). Left click or Space fires. R reloads. Enter starts a new round. Esc exits.

## Demo (argument `demo`)

Only when the user asks for the demo, and only when the rhino-mcp tools work. Call `get_context` first. If the document has objects, ask before you use that Rhino. Call `run_python` with this script (put in the real paths):

```
p = r"<full path>/atrium_sweep.py"
with open(p, "r") as f:
    src = f.read()
ns = {"__name__": "__main__", "__rhino_doc__": __rhino_doc__,
      "INPUTS": {"demo_seconds": 8, "capture": r"<scratch folder>/atrium-sweep.png"}}
exec(compile(src, p, "exec"), ns)
```

The game plays itself for 8 seconds and prints one line that starts with `AM_RESULT `. Parse the JSON after it. Report the frame count, `measured_fps` (frames divided by time), the round state, and `doc_modified_before` / `doc_modified_after`. Show the captured picture.
