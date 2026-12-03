---
description: Start Plot Twist, a small zoning game in the Rhino 8 viewport, or run its self-playing demo.
argument-hint: "[demo]"
---

Help the user play Plot Twist in Rhino 8. Write to the user in short, plain sentences.

The game is one Python 3 file: `game/plot_twist.py` in this plugin's folder (`${CLAUDE_PLUGIN_ROOT}/game/plot_twist.py`). If that path does not resolve, find the file with Glob (`**/am-rhino-city/game/plot_twist.py`). Give the user the full absolute path.

The game adds no objects, deletes nothing and never saves. While it runs, it hides the user's objects in the game view only, and it restores the view camera, projection, display mode, grid and axes when it ends.

## Play (default)

Do not start the interactive game through rhino-mcp: the tool call would wait until the game ends, and the user needs Rhino in front. Tell the user to do this in Rhino 8:

1. Click in the viewport to play in (a large Perspective view works best).
2. Type `_-RunPythonScript`, press Enter, paste the full path in quotes, and press Enter. Or open the file in `_ScriptEditor` and click Run.
3. Pick a tool on the command line (`Tool`), then click plots in the view.

Controls: the command-line options `Tool` (Street, Housing, Shops, Civic, Park, Clear), `Brush` (Plot or Area: two clicks paint a rectangle), `Clock` (Run or Pause), `Speed` and `Restart`. Enter pauses or runs the clock. Esc exits.

Goal: 2,000 residents with 70% happiness and no debt, before month 240. Density grows only on plots next to a street that reaches the site edge. Civic and park reach, and demand, raise it further.

## Demo (argument `demo`)

Only when the user asks for the demo, and only when the rhino-mcp tools work. Call `get_context` first. If the document has objects, ask before you use that Rhino. Call `run_python` with this script (put in the real paths):

```
p = r"<full path>/plot_twist.py"
with open(p, "r") as f:
    src = f.read()
ns = {"__name__": "__main__", "__rhino_doc__": __rhino_doc__,
      "INPUTS": {"demo_seconds": 8, "capture": r"<scratch folder>/plot-twist.png"}}
exec(compile(src, p, "exec"), ns)
```

The planner plays itself for 8 seconds (one game month every 0.05 s) and prints one line that starts with `AM_RESULT `. Parse the JSON after it. Report the month, `state`, `population`, `happiness`, `budget`, `measured_fps`, and `doc_modified_before` / `doc_modified_after` and `doc_objects_before` / `doc_objects_after`. Show the captured picture.
