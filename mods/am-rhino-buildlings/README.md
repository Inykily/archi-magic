# am-rhino-buildlings (game mod)

Buildlings is a small creature-collector game. It runs inside Rhino 8.

You walk a site plan. Creatures live in the unbuilt lots. Each creature is a building element drawn as a wireframe: a cantilever beast, a brick golem, a curtain-wall sprite and more. Wear a creature down, then commission it into your portfolio. When your portfolio holds three creatures, challenge the rival studio, Atelier Plumb.

The game only draws on screen (a Rhino `DisplayConduit`). It does not add, change or save anything in your Rhino document.

## Install

You need Rhino 8 (Python 3 scripts). The game is one file: `rhino/buildlings.py`.

- With the plugin: `/plugin install am-rhino-buildlings@archi-magic`. Then type `/am-rhino-buildlings` in Claude Code. Claude shows you the full path of the file.
- Without the plugin: download `rhino/buildlings.py` from this repo to any folder.

## Start

Use one of these two ways:

1. In Rhino, type `ScriptEditor`. Open `buildlings.py`. Press Run.
2. In Rhino, type `_-RunPythonScript`. Give the full path of `buildlings.py` in quotes.

The game panel opens in the middle of the active viewport.

## Controls

Pick an option on the Rhino command line. Click it, or type its name and press Enter.

| Screen | Options |
|---|---|
| Starter | `Glulamb`, `Brickard` or `Glazelle` |
| Site walk | `North`, `South`, `East`, `West` |
| Battle | the two moves of your creature, `Commission`, `Swap`, `Leave` |
| Portfolio full | `Drop<Name>` to replace a creature, or `LetGo` |
| Finish | `PlayAgain` |

- Hatched lots: you can meet a wild creature there.
- `O` is the site office. Step on it to rest all creatures and top up your permits.
- The double square is the rival studio. It accepts you only with three creatures.
- `Commission` uses one permit. The chance gets better when the wild creature has less HP.
- When all your creatures are tired, you go back to the site office.

## Exit

Press Esc, or pick `Quit`. The panel goes away at once. The game always switches its drawing off on exit, also after an error. If a crash leaves the panel on screen, run the game again and quit: a new run removes the old panel first.

## Rules

- Five materials make one ring. Each material beats the next one:
  steel > timber > masonry > glass > concrete > steel.
  Steel saws through timber. Roots split masonry joints. A loose brick breaks glass. Solar gain cracks a curing slab. Concrete encases steel.
- A hit on the material that yours beats does 1.5 times the damage ("Overloaded"). A hit the other way does 0.67 times the damage.
- There are three kinds of move: a hit, a brace (more defence, up to 3 steps) and a repair (35 % of max HP back).
- Nine creatures: Cantilevix and Trussel (steel), Glulamb and Joistle (timber), Brickard and Voussy (masonry), Glazelle (glass), Slabbit and Domeling (concrete).

## Files

| File | What it is |
|---|---|
| `rhino/buildlings.py` | The game. Part 1 (core) is plain Python with no Rhino import: creatures, moves, the material ring, battle rules, the site plan and the wireframe shapes. Part 2 is the Rhino 8 front end: the conduit and the command-line prompts. |
| `tests/test_core.py` | Tests for Part 1. They run without Rhino: `py -3 -m pytest -q tests` in this folder. |
| `commands/am-rhino-buildlings.md` | The `/am-rhino-buildlings` command. It tells you how to start the game. |

## A Revit version

Rhino and Revit are equal hosts in archi-magic. A Revit (pyRevit) version goes in a `revit/` folder beside `rhino/`. Copy Part 1 of `buildlings.py` as it is. Write only a new front end, for example a pyRevit form for the menus and a `DirectContext3D` server for the drawing. pyRevit buttons often run IronPython 2.7. Part 1 was not tested under IronPython. At least `random.choices` is Python 3 only: replace it with a weighted pick.

## Check it inside Rhino without playing

The game waits for input on the command line, so do not run `run()` through an automation call: that call blocks. Run a self-test instead:

```python
ns = {"__name__": "buildlings_test"}
exec(open(r"<path>\buildlings.py").read(), ns)
print(ns["rhino_selftest"](7, "battle"))   # plays one full game, then shows a battle screen
# look at the viewport, then:
ns["rhino_cleanup"]()                       # switch the drawing off
```

`rhino_selftest` takes `"title"`, `"map"` or `"battle"` as the screen to show.

## Design

The panel follows `design/DESIGN-SYSTEM.md`: paper and ink only, 1 px hairlines, square corners, monospace type, one solid dot (you, on the site plan). Materials are told apart by name, tag (`STL`, `TMB`, `MAS`, `GLS`, `CON`) and shape, not by colour. A colour version of the creatures would need a maintainer decision, like the pet exception in the design system.

## Credits and originality

The genre (walk, meet creatures, collect a team, battle a rival) is inspired by creature-collector games in general. Everything in this mod is original: the game name, every creature, name, move, material ring, rule, phrase, the site-plan map, the wireframe art and the panel layout. The mod uses no assets, names, art, music or text from any other game. All drawing is made in code. There is no sound.
