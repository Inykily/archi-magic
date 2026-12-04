---
description: Show how to start Buildlings, the creature-collector mini-game for Rhino 8.
---

Tell the user how to start the Buildlings game in Rhino 8. Use short, plain sentences.

1. The game file is `${CLAUDE_PLUGIN_ROOT}/game/buildlings.py`. Give the user the full path.
2. In Rhino 8, type `ScriptEditor`, open that file and press Run. Or type `_-RunPythonScript` and give the full path in quotes.
3. Play with the options on the Rhino command line. Press Esc or pick Quit to leave.
4. The game only draws on screen. It does not add, change or save anything in the document.

Do not run the game for the user through `run_python`: the game waits for input on the Rhino command line, and that call would block. Only when the user asks for a check, run `rhino_selftest(7, "battle", "<scratch folder>/buildlings.png")` from the file instead (see the mod README). It saves a picture and switches its drawing off before it returns. Show the picture.
