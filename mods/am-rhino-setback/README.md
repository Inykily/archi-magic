# am-rhino-setback (mod): Setback

Setback is an original game in the Rhino 8 viewport. One city grows by itself. You play at three scales in the same city. Plan scale is a top view for big decisions. Street scale is a car chase. Ground scale is a fight on foot.

Monsters damage buildings and lower the city health. Your car and your shots also damage the city. Fight too hard, and you destroy the city. Fight too little, and the monsters destroy it. The game has no win state. It ends only when the city health reaches zero.

This mod is a game, not a work tool. The plugin part adds only the `/am-rhino-setback` command. That command tells you how to start the game. Nothing in this mod runs on its own. It has no hooks and no startup script.

## What it does to your file

- It adds no objects. It deletes nothing. It never saves.
- It draws with a display conduit. A display conduit draws in a view. It makes no document objects.
- While the game runs, it hides your objects in the game view only.
- When the game ends, it restores the camera and the camera target. It also restores the projection, display mode, grid and axes.
- When the game ends, the conduit is off. The timer is stopped. The cursor is shown again.
- It works in any model unit. It scales the city to your unit.
- Python 3 and Grasshopper: after you start this script with `_-RunPythonScript`, Grasshopper Python 3 components without an `out` output can print to the Rhino command line until Rhino restarts. Keep the `out` output on those components.

## Install

Option 1, through Claude Code:

```
/plugin install am-rhino-setback@archi-magic
```

Then type `/am-rhino-setback`. Claude gives you the path of the game file and the steps below.

Option 2, without Claude: download the `game` folder from this mod. Keep `setback.py` and the `parts` folder together. The entry file loads its parts from the folder next to it.

## Start

1. Open Rhino 8. Use a new, empty file if you can.
2. Click in the viewport to play in. A large Perspective view works best.
3. Type `_-RunPythonScript` and press Enter. Paste the full path of `setback.py` in quotes and press Enter.
4. Or type `_ScriptEditor`, open `setback.py`, and click Run.

The game starts in plan scale. A control bar sits at the bottom of the view. Click the bar if the game shows PAUSED. The game pauses when Rhino is not the front window.

## Controls

Press `1` for plan scale. Press `2` for street scale. Press `3` for ground scale. The city clock runs at every scale. One city month passes every 4 seconds.

### Plan scale

Move the mouse over a block to pick it. You do not draw zones or roads. The city zones and builds by itself. It starts at 16 x 16 plots. It can grow to 32 x 32 plots.

| Key | What it does |
|---|---|
| `B` | Change the growth bias of the district. Bias is housing, shops, or civic and park. |
| `F` | Buy defense for the district. Defense costs 300. It cuts monster damage there. |
| `X` | Repair the picked block. Repair costs 60. |
| `Enter` | Respond. Go to street scale near the monster on the picked block. |

Budget comes from city taxes. Budget also comes from scrapped monsters.

### Street scale

| Key | What it does |
|---|---|
| `W` / `S` | Drive forward / brake and reverse. |
| `A` / `D` | Steer left / steer right. |

Chase a fleeing monster. Ram it three times to corner it. The game then switches to ground scale by itself. A monster cannot be beaten in street scale. A fast hit on a building or a tree damages the city.

### Ground scale

| Key | What it does |
|---|---|
| `W` `A` `S` `D` | Move. |
| Mouse | Look. The arrow keys also look. |
| Click or `Space` | Fire. A shot that misses can damage a building. |
| `R` | Reload. |

### Party

A beaten monster waits for your choice.

| Key | What it does |
|---|---|
| `E` | Recruit the beaten monster. The party holds at most three members. |
| `Q` | Scrap the beaten monster for budget. |
| `Tab` | Cycle the follower. One party member follows you. |

The follower slows a fleeing monster in street scale. The follower fights beside you in ground scale. Each monster has a material. A follower does extra damage to a weak material. The ring under a monster shows its state. Grey is roaming. Red is attacking or fighting. Orange is fleeing. Purple is cornered. Green is beaten.

## Exit

Press `Esc` to exit. You can exit at any scale. You can also exit during the automatic switch to ground scale. The view comes back as it was. After the end screen, press `Enter` to play again. Press `Esc` to exit.

## Self-playing demo

Claude can run a short demo through the rhino-mcp tool `run_python`. Type `/am-rhino-setback demo` to ask for it. The command file `commands/am-rhino-setback.md` has the exact script. The demo plays by itself for 30 seconds. It makes plan decisions. It chases a monster by car. It fights on foot. It recruits one monster and scraps the next one.

The demo prints one line that starts with `AM_RESULT `. The line holds JSON. It reports months, health, population, recruited and scrapped counts, monster states seen, scale switches, the measured frame rate, and the frame rate per scale. It also reports the document modified flag and object count before and after. It reports the camera restore error. It reports that the conduit, the sticky key and the timer are off after the demo.

Outside Rhino, `python game/setback.py` runs a headless demo. It plays 240 game seconds with the same autopilot. It prints one `AM_RESULT ` line.

## Tested / Not tested

Tested:

- Pure game logic: `py -3 -m pytest -q tests` in this folder. CI runs these tests. The tests cover geometry, species, city growth, camera math, HUD layout, the shared world, monsters, the car, the walker, the game orchestrator and the autopilot.
- The autopilot test plays 240 game seconds. It visits all three scales. It sees all six monster states. It recruits at least one monster. It scraps at least one monster.
- The headless run prints one result line. A test checks the line and its keys.

Not tested yet:

- The Rhino layer has not run in live Rhino 8 in this change. The conduit, the three cameras, the control bar, mouse picking, the demo frame rate, a millimetre document, and a narrow 600 px view still need a live check. Please test in an empty file first. Report what you see.
- The interactive keys and the Esc exit still need a live check by a person.

## Files

- `game/setback.py`: the entry file. It loads the parts. It holds the Rhino layer and the demo.
- `game/parts/`: the pure game logic. No file here imports Rhino.
- `tests/`: tests of the pure logic and the entry file.
- `commands/am-rhino-setback.md`: the `/am-rhino-setback` command.

## Naming

The folder name is `am-rhino-<name>`. A Revit game can sit next to it as `mods/am-revit-<name>` under the same rules. Setback is an architecture term. It is the step-back of a tall building. The name, the monsters and the rules are original to this mod.
