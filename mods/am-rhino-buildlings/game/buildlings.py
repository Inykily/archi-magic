#! python3
# -*- coding: utf-8 -*-
"""
BUILDLINGS - a small creature-collector mini-game for Rhino 8.

Walk a site plan, meet building-element creatures in the unbuilt lots,
commission them into a portfolio of three, then beat the rival studio.

Run it in Rhino 8 (Python 3):
    ScriptEditor: open this file, press Run.
    Command line: _-RunPythonScript "<path>\\buildlings.py"
Play with the command-line options. Press Esc (or pick Quit) to leave.

The game never adds, changes or saves anything in the Rhino document.
It only draws on screen with a DisplayConduit, and switches it off on exit.

File layout:
    Part 1 (CORE) is plain Python with no Rhino import. It holds the
    creatures, moves, material cycle, battle rules, map and wire shapes.
    A Revit (pyRevit) port can copy Part 1 as-is. Tests import it outside
    Rhino (see ../tests/test_core.py).
    Part 2 (RHINO) is the thin Rhino 8 front end: conduit and prompts.

Every creature, name, move and rule in this file is original to this mod.
"""
from __future__ import division

import math
import random

# =====================================================================
# PART 1 - CORE (no Rhino imports below this line until PART 2)
# =====================================================================

TITLE = "BUILDLINGS"
STICKY_KEY = "am_rhino_buildlings.conduit"
RESULT_PREFIX = "AM_RESULT "

# Five construction materials. Each one beats the next in the ring.
MATERIALS = ["steel", "timber", "masonry", "glass", "concrete"]
BEATS = {
    "steel": "timber",       # steel saws through timber
    "timber": "masonry",     # timber roots split masonry joints
    "masonry": "glass",      # a loose brick breaks a glass pane
    "glass": "concrete",     # glass heat gain cracks a curing slab
    "concrete": "steel",     # concrete encases steel
}
WHY = {
    "steel": "steel saws through timber",
    "timber": "roots split the masonry joints",
    "masonry": "a loose brick breaks the glass",
    "glass": "solar gain cracks the concrete",
    "concrete": "concrete encases the steel",
}
STRONG = 1.5
WEAK = 0.67
TAG = {"steel": "STL", "timber": "TMB", "masonry": "MAS", "glass": "GLS", "concrete": "CON"}


def multiplier(attack_material, defend_material):
    """Damage multiplier of an attack material against a creature material."""
    if attack_material is None:
        return 1.0
    if BEATS.get(attack_material) == defend_material:
        return STRONG
    if BEATS.get(defend_material) == attack_material:
        return WEAK
    return 1.0


# Moves: kind is "hit", "brace" (defence up one step) or "repair" (heal).
MOVES = {
    "Moment Slam":     {"kind": "hit", "material": "steel", "power": 46},
    "Counterweight":   {"kind": "brace"},
    "Triangulate":     {"kind": "hit", "material": "steel", "power": 38},
    "Gusset Pour":     {"kind": "hit", "material": "concrete", "power": 32},
    "Running Bond":    {"kind": "hit", "material": "masonry", "power": 42},
    "Repoint":         {"kind": "repair"},
    "Keystone Drop":   {"kind": "hit", "material": "masonry", "power": 46},
    "Thrust Line":     {"kind": "hit", "material": "timber", "power": 30},
    "Glare":           {"kind": "hit", "material": "glass", "power": 46},
    "Mullion Grid":    {"kind": "brace"},
    "Grain Charge":    {"kind": "hit", "material": "timber", "power": 44},
    "Laminate":        {"kind": "brace"},
    "Pour":            {"kind": "hit", "material": "concrete", "power": 42},
    "Cure":            {"kind": "repair"},
    "Shell Press":     {"kind": "hit", "material": "concrete", "power": 42},
    "Oculus Beam":     {"kind": "hit", "material": "glass", "power": 34},
    "Splinter Volley": {"kind": "hit", "material": "timber", "power": 40},
    "Notch":           {"kind": "hit", "material": "steel", "power": 30},
}
ACCURACY = 0.92
BRACE_MAX = 3
REPAIR_SHARE = 0.35

SPECIES = {
    "Cantilevix": {"material": "steel", "hp": 68, "atk": 62, "df": 44, "spd": 58,
                   "moves": ["Moment Slam", "Counterweight"],
                   "blurb": "a beast that is mostly overhang"},
    "Trussel":    {"material": "steel", "hp": 60, "atk": 56, "df": 50, "spd": 66,
                   "moves": ["Triangulate", "Gusset Pour"],
                   "blurb": "a lattice that never sags"},
    "Brickard":   {"material": "masonry", "hp": 84, "atk": 52, "df": 60, "spd": 34,
                   "moves": ["Running Bond", "Repoint"],
                   "blurb": "a golem laid in running bond"},
    "Voussy":     {"material": "masonry", "hp": 70, "atk": 58, "df": 50, "spd": 48,
                   "moves": ["Keystone Drop", "Thrust Line"],
                   "blurb": "an arch that holds a grudge"},
    "Glazelle":   {"material": "glass", "hp": 58, "atk": 66, "df": 38, "spd": 72,
                   "moves": ["Glare", "Mullion Grid"],
                   "blurb": "a curtain-wall sprite"},
    "Glulamb":    {"material": "timber", "hp": 72, "atk": 56, "df": 50, "spd": 52,
                   "moves": ["Grain Charge", "Laminate"],
                   "blurb": "laminated, curved and stubborn"},
    "Joistle":    {"material": "timber", "hp": 62, "atk": 60, "df": 42, "spd": 62,
                   "moves": ["Splinter Volley", "Notch"],
                   "blurb": "its back is all joists"},
    "Slabbit":    {"material": "concrete", "hp": 76, "atk": 54, "df": 56, "spd": 46,
                   "moves": ["Pour", "Cure"],
                   "blurb": "a flat slab with column ears"},
    "Domeling":   {"material": "concrete", "hp": 80, "atk": 50, "df": 62, "spd": 30,
                   "moves": ["Shell Press", "Oculus Beam"],
                   "blurb": "a shell with one bright eye"},
}
STARTERS = ["Glulamb", "Brickard", "Glazelle"]
WILD_POOL = ["Cantilevix", "Trussel", "Slabbit", "Joistle", "Voussy", "Domeling",
             "Glulamb", "Brickard", "Glazelle"]
WILD_WEIGHTS = [3, 3, 3, 3, 2, 2, 1, 1, 1]
RIVAL_NAME = "Atelier Plumb"
RIVAL_TEAM = ["Voussy", "Trussel", "Domeling"]
RIVAL_BOOST = 1.08
PARTY_MAX = 3
START_PERMITS = 6
ENCOUNTER_CHANCE = 0.25
FLEE_CHANCE = 0.8

# Site plan. X = existing building (blocked), # = unbuilt lot (creatures),
# O = site office (rest), R = rival studio, S = start, . = paved site.
SITE = [
    "XXXXXXXXXXXXX",
    "X...####...RX",
    "X..#####....X",
    "X.....X..##.X",
    "X.##..X.###.X",
    "X.###...###.X",
    "X.....O.....X",
    "X.S..####...X",
    "X....####...X",
    "XXXXXXXXXXXXX",
]
STEPS = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}


def key_for(text):
    """Turn a label into a Rhino command-line option name (letters and digits only)."""
    out = "".join(ch for ch in text.title() if ch.isalnum())
    return out or "Option"


class Mon(object):
    """One creature in a battle or in the portfolio."""

    def __init__(self, species, boost=1.0):
        sp = SPECIES[species]
        self.species = species
        self.material = sp["material"]
        self.max_hp = int(round(sp["hp"] * boost))
        self.hp = self.max_hp
        self.atk = sp["atk"] * boost
        self.df = sp["df"] * boost
        self.spd = sp["spd"] * boost
        self.moves = list(sp["moves"])
        self.brace = 0

    @property
    def fainted(self):
        return self.hp <= 0

    def heal(self):
        self.hp = self.max_hp
        self.brace = 0


def damage(attacker, defender, move_name, roll):
    """Damage of one hit. roll is a number from 0.9 to 1.1."""
    mv = MOVES[move_name]
    df = defender.df * (1.0 + 0.25 * defender.brace)
    raw = mv["power"] * attacker.atk / (attacker.atk + df)
    raw *= multiplier(mv["material"], defender.material) * roll * 0.95
    return max(1, int(round(raw)))


def commission_chance(target):
    """Chance that a commission attempt succeeds. Lower HP gives a better chance."""
    return 0.2 + 0.65 * (1.0 - target.hp / float(target.max_hp))


class Action(object):
    def __init__(self, aid, key, label):
        self.id = aid
        self.key = key
        self.label = label


class Game(object):
    """The whole game state. Front ends call actions(), then apply(id)."""

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.mode = "title"
        self.log = []
        self.party = []
        self.active = 0
        self.permits = START_PERMITS
        self.enemy_team = []
        self.enemy_index = 0
        self.battle_kind = None
        self.pending = None
        self.over = False
        self.won = False
        self.caught = 0
        self.pos = self._find("S")
        self.office = self._find("O")
        self.say("Pick a first creature for your portfolio.")

    # ---- helpers --------------------------------------------------
    def _find(self, ch):
        for y, row in enumerate(SITE):
            x = row.find(ch)
            if x >= 0:
                return (x, y)
        raise ValueError("no %r on the site plan" % ch)

    def say(self, text):
        self.log.append(text)
        del self.log[:-6]

    def tile(self, pos=None):
        x, y = pos or self.pos
        return SITE[y][x]

    @property
    def me(self):
        return self.party[self.active] if self.party else None

    @property
    def enemy(self):
        if self.enemy_team and self.enemy_index < len(self.enemy_team):
            return self.enemy_team[self.enemy_index]
        return None

    def alive_others(self):
        return [i for i, m in enumerate(self.party) if i != self.active and not m.fainted]

    def prompt(self):
        return {
            "title": "Pick a starter",
            "map": "Walk the site",
            "battle": "Your move",
            "swap": "Swap to",
            "faint_swap": "Send in",
            "replace": "Portfolio full - replace one?",
            "end": "Studio won",
        }.get(self.mode, "Choose")

    # ---- actions --------------------------------------------------
    def actions(self):
        acts = []
        if self.mode == "title":
            for name in STARTERS:
                sp = SPECIES[name]
                acts.append(Action("starter:" + name, name,
                                   "%s  %s  %s" % (name, sp["material"], sp["blurb"])))
        elif self.mode == "map":
            for d in ("north", "south", "east", "west"):
                acts.append(Action("go:" + d, key_for(d), "walk " + d))
        elif self.mode == "battle":
            for i, mv in enumerate(self.me.moves):
                m = MOVES[mv]
                if m["kind"] == "hit":
                    lab = "%s  %s %d" % (mv, m["material"], m["power"])
                elif m["kind"] == "brace":
                    lab = "%s  brace +1" % mv
                else:
                    lab = "%s  repair %d%%" % (mv, int(REPAIR_SHARE * 100))
                acts.append(Action("move:%d" % i, key_for(mv), lab))
            if self.battle_kind == "wild" and self.permits > 0:
                acts.append(Action("commission", "Commission",
                                   "commission it (%d permits, %d%%)" % (
                                       self.permits, int(100 * commission_chance(self.enemy)))))
            if self.alive_others():
                acts.append(Action("swap", "Swap", "swap creature"))
            if self.battle_kind == "wild":
                acts.append(Action("flee", "Leave", "leave the lot"))
        elif self.mode in ("swap", "faint_swap"):
            for i in self.alive_others():
                m = self.party[i]
                acts.append(Action("swapto:%d" % i, m.species,
                                   "%s  %d/%d" % (m.species, m.hp, m.max_hp)))
            if self.mode == "swap":
                acts.append(Action("back", "Back", "back"))
        elif self.mode == "replace":
            for i, m in enumerate(self.party):
                acts.append(Action("replace:%d" % i, "Drop" + m.species,
                                   "drop %s, keep %s" % (m.species, self.pending.species)))
            acts.append(Action("letgo", "LetGo", "let %s go" % self.pending.species))
        elif self.mode == "end":
            acts.append(Action("again", "PlayAgain", "play again"))
        acts.append(Action("quit", "Quit", "quit"))
        return acts

    def apply(self, aid):
        if aid == "quit":
            self.over = True
            return
        kind, _, arg = aid.partition(":")
        if self.mode == "title" and kind == "starter":
            self.party = [Mon(arg)]
            self.active = 0
            self.mode = "map"
            self.say("%s joins your portfolio. Find two more in the hatched lots." % arg)
        elif self.mode == "map" and kind == "go":
            self._walk(arg)
        elif self.mode == "battle":
            self._battle_turn(kind, arg)
        elif self.mode == "swap":
            if kind == "back":
                self.mode = "battle"
            elif kind == "swapto":
                self.active = int(arg)
                self.mode = "battle"
                self.say("You send in %s." % self.me.species)
                self._enemy_acts()
                self._after_exchange()
        elif self.mode == "faint_swap" and kind == "swapto":
            self.active = int(arg)
            self.mode = "battle"
            self.say("You send in %s." % self.me.species)
        elif self.mode == "replace":
            if kind == "replace":
                old = self.party[int(arg)]
                self.party[int(arg)] = self.pending
                self.say("%s leaves. %s joins the portfolio." % (old.species, self.pending.species))
            else:
                self.say("You let %s go." % self.pending.species)
            self.pending = None
            self.mode = "map"
        elif self.mode == "end" and kind == "again":
            self.__init__(self.rng.random())

    # ---- map ------------------------------------------------------
    def _walk(self, direction):
        dx, dy = STEPS[direction]
        nxt = (self.pos[0] + dx, self.pos[1] + dy)
        t = self.tile(nxt)
        if t == "X":
            self.say("An existing building blocks the way.")
            return
        if t == "R":
            if len(self.party) < PARTY_MAX:
                self.say("%s: come back with a portfolio of %d." % (RIVAL_NAME, PARTY_MAX))
                return
            self.pos = nxt
            self._start_battle("rival", [Mon(n, RIVAL_BOOST) for n in RIVAL_TEAM])
            self.say("%s challenges you. Three against three." % RIVAL_NAME)
            return
        self.pos = nxt
        if t == "O":
            for m in self.party:
                m.heal()
            self.permits = max(self.permits, START_PERMITS)
            self.say("Site office: portfolio rested, permits topped up.")
        elif t == "#" and self.rng.random() < ENCOUNTER_CHANCE:
            name = self.rng.choices(WILD_POOL, WILD_WEIGHTS)[0]
            wild = Mon(name, self.rng.uniform(0.9, 1.05))
            self._start_battle("wild", [wild])
            self.say("A wild %s steps out of the lot!" % name)

    def _start_battle(self, kind, team):
        self.battle_kind = kind
        self.enemy_team = team
        self.enemy_index = 0
        for m in self.party:
            m.brace = 0
        if self.me.fainted and self.alive_others():
            self.active = self.alive_others()[0]
        self.mode = "battle"

    # ---- battle ---------------------------------------------------
    def _use_move(self, user, target, move_name, who):
        mv = MOVES[move_name]
        if mv["kind"] == "brace":
            if user.brace < BRACE_MAX:
                user.brace += 1
                self.say("%s %s uses %s. Braced (%d)." % (who, user.species, move_name, user.brace))
            else:
                self.say("%s %s uses %s. It is fully braced." % (who, user.species, move_name))
            return
        if mv["kind"] == "repair":
            before = user.hp
            user.hp = min(user.max_hp, user.hp + int(round(user.max_hp * REPAIR_SHARE)))
            self.say("%s %s uses %s. +%d HP." % (who, user.species, move_name, user.hp - before))
            return
        if self.rng.random() > ACCURACY:
            self.say("%s %s uses %s. It misses the grid." % (who, user.species, move_name))
            return
        dmg = damage(user, target, move_name, self.rng.uniform(0.9, 1.1))
        target.hp = max(0, target.hp - dmg)
        m = multiplier(mv["material"], target.material)
        note = ""
        if m > 1:
            note = " Overloaded: %s!" % WHY[mv["material"]]
        elif m < 1:
            note = " Well detailed, little effect."
        self.say("%s %s uses %s: %d.%s" % (who, user.species, move_name, dmg, note))

    def _enemy_choice(self):
        foe, me = self.enemy, self.me
        if self.battle_kind == "wild":
            return self.rng.choice(foe.moves)
        best, best_score = foe.moves[0], -1.0
        for mv in foe.moves:
            m = MOVES[mv]
            if m["kind"] == "hit":
                score = m["power"] * multiplier(m["material"], me.material)
            elif m["kind"] == "repair":
                score = 70.0 if foe.hp < 0.35 * foe.max_hp else 5.0
            else:
                score = 20.0 if foe.brace < 2 else 0.0
            score *= self.rng.uniform(0.85, 1.15)
            if score > best_score:
                best, best_score = mv, score
        return best

    def _enemy_acts(self):
        foe = self.enemy
        if foe is None or foe.fainted or self.me.fainted:
            return
        who = "Wild" if self.battle_kind == "wild" else "Rival"
        self._use_move(foe, self.me, self._enemy_choice(), who)

    def _battle_turn(self, kind, arg):
        me, foe = self.me, self.enemy
        if kind == "move":
            mine = me.moves[int(arg)]
            theirs = self._enemy_choice()
            enemy_first = foe.spd > me.spd or (foe.spd == me.spd and self.rng.random() < 0.5)
            order = [("foe", theirs), ("me", mine)] if enemy_first else [("me", mine), ("foe", theirs)]
            for side, mv in order:
                if me.fainted or foe.fainted:
                    break
                if side == "me":
                    self._use_move(me, foe, mv, "Your")
                else:
                    who = "Wild" if self.battle_kind == "wild" else "Rival"
                    self._use_move(foe, me, mv, who)
            self._after_exchange()
        elif kind == "commission" and self.battle_kind == "wild" and self.permits > 0:
            self.permits -= 1
            if self.rng.random() < commission_chance(foe):
                self._caught(foe)
            else:
                self.say("The permit is refused. %s resists." % foe.species)
                self._enemy_acts()
                self._after_exchange()
        elif kind == "swap" and self.alive_others():
            self.mode = "swap"
        elif kind == "flee" and self.battle_kind == "wild":
            if self.rng.random() < FLEE_CHANCE:
                self.say("You leave the lot quietly.")
                self._end_battle()
            else:
                self.say("The way out is fenced off.")
                self._enemy_acts()
                self._after_exchange()

    def _caught(self, foe):
        self.caught += 1
        foe.brace = 0
        self.say("Permit approved! %s is commissioned." % foe.species)
        self._end_battle()
        if len(self.party) < PARTY_MAX:
            self.party.append(foe)
        else:
            self.pending = foe
            self.mode = "replace"

    def _end_battle(self):
        self.enemy_team = []
        self.enemy_index = 0
        self.battle_kind = None
        self.mode = "map"

    def _after_exchange(self):
        foe = self.enemy
        if foe is not None and foe.fainted:
            if self.battle_kind == "wild":
                self.say("Wild %s is out of stamina." % foe.species)
                self._end_battle()
                return
            self.enemy_index += 1
            if self.enemy is None:
                self.say("%s is out of creatures. Your studio wins the commission!" % RIVAL_NAME)
                self.won = True
                self.enemy_team = []
                self.battle_kind = None
                self.mode = "end"
                return
            self.say("%s sends in %s." % (RIVAL_NAME, self.enemy.species))
        if self.me.fainted:
            self.say("Your %s is out of stamina." % self.me.species)
            if self.alive_others():
                self.mode = "faint_swap"
            else:
                self.say("Whole portfolio tired. Back to the site office to rest.")
                for m in self.party:
                    m.heal()
                self.pos = self.office
                self._end_battle()


# ---- wire shapes (pure geometry, local metres, z up) --------------

def _box(a, b):
    x0, y0, z0 = a
    x1, y1, z1 = b
    ring = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    out = [[(x, y, z0) for x, y in ring], [(x, y, z1) for x, y in ring]]
    out += [[(x, y, z0), (x, y, z1)] for x, y in ring[:4]]
    return out


def _arc(c, r, plane="xy", a0=0.0, a1=2 * math.pi, n=24):
    pts = []
    for i in range(n + 1):
        t = a0 + (a1 - a0) * i / n
        u, v = r * math.cos(t), r * math.sin(t)
        if plane == "xy":
            pts.append((c[0] + u, c[1] + v, c[2]))
        elif plane == "xz":
            pts.append((c[0] + u, c[1], c[2] + v))
        else:
            pts.append((c[0], c[1] + u, c[2] + v))
    return [pts]


def _cyl(c, r, h, n=20):
    out = _arc(c, r, "xy", n=n) + _arc((c[0], c[1], c[2] + h), r, "xy", n=n)
    for k in range(4):
        t = math.pi / 4 + k * math.pi / 2
        x, y = c[0] + r * math.cos(t), c[1] + r * math.sin(t)
        out.append([(x, y, c[2]), (x, y, c[2] + h)])
    return out


def _poly(*pts):
    return [list(pts)]


def creature_wire(species):
    """Return (polylines, eyes) for a species. Front face is y = 0."""
    L, eyes = [], []
    if species == "Cantilevix":
        L += _box((0.0, 0.0, 0.0), (0.5, 0.5, 1.4))
        L += _box((-0.9, 0.0, 1.4), (2.6, 0.5, 1.8))
        L += _box((-0.9, 0.05, 0.85), (-0.4, 0.45, 1.4))
        L += _poly((2.6, 0.0, 1.4), (2.45, 0.0, 1.22), (2.3, 0.0, 1.4), (2.15, 0.0, 1.22), (2.0, 0.0, 1.4))
        eyes = [(2.35, 0.0, 1.62), (2.05, 0.0, 1.62)]
    elif species == "Trussel":
        for y in (0.0, 0.5):
            L += _poly((0.0, y, 0.6), (2.4, y, 0.6))
            L += _poly((0.0, y, 1.4), (2.4, y, 1.4))
            L += _poly(*[(0.4 * i, y, 0.6 if i % 2 == 0 else 1.4) for i in range(7)])
        for x in (0.0, 2.4):
            L += _poly((x, 0.0, 1.4), (x, 0.5, 1.4))
            L += _poly((x, 0.0, 0.6), (x, 0.5, 0.6))
        for x in (0.2, 2.2):
            L += _poly((x, 0.25, 0.6), (x - 0.15, 0.25, 0.0))
            L += _poly((x, 0.25, 0.6), (x + 0.15, 0.25, 0.0))
        eyes = [(2.1, 0.0, 1.15), (1.85, 0.0, 1.15)]
    elif species == "Brickard":
        L += _box((0.1, 0.1, 0.0), (0.45, 0.6, 0.6))
        L += _box((0.75, 0.1, 0.0), (1.1, 0.6, 0.6))
        L += _box((0.0, 0.0, 0.6), (1.2, 0.7, 1.6))
        for k in range(1, 5):
            z = 0.6 + 0.2 * k
            L += _poly((0.0, 0.0, z), (1.2, 0.0, z))
        for k in range(5):
            z0 = 0.6 + 0.2 * k
            off = 0.15 if k % 2 else 0.45
            x = off
            while x < 1.2:
                L += _poly((x, 0.0, z0), (x, 0.0, z0 + 0.2))
                x += 0.6
        L += _box((0.3, 0.1, 1.6), (0.9, 0.6, 2.0))
        L += _box((-0.35, 0.15, 0.9), (0.0, 0.55, 1.4))
        L += _box((1.2, 0.15, 0.9), (1.55, 0.55, 1.4))
        eyes = [(0.48, 0.1, 1.82), (0.72, 0.1, 1.82)]
    elif species == "Voussy":
        L += _box((0.0, 0.0, 0.0), (0.5, 0.6, 1.0))
        L += _box((1.7, 0.0, 0.0), (2.2, 0.6, 1.0))
        for y in (0.0, 0.6):
            L += _arc((1.1, y, 1.0), 0.6, "xz", 0.0, math.pi, 16)
            L += _arc((1.1, y, 1.0), 1.1, "xz", 0.0, math.pi, 16)
        for k in range(1, 7):
            t = math.pi * k / 7
            L += _poly((1.1 + 0.6 * math.cos(t), 0.0, 1.0 + 0.6 * math.sin(t)),
                       (1.1 + 1.1 * math.cos(t), 0.0, 1.0 + 1.1 * math.sin(t)))
        L += _box((0.95, 0.0, 2.1), (1.25, 0.6, 2.35))
        eyes = [(0.95, 0.0, 1.85), (1.25, 0.0, 1.85)]
    elif species == "Glazelle":
        L += _box((0.0, 0.0, 0.3), (1.0, 0.12, 2.8))
        for x in (0.25, 0.5, 0.75):
            L += _poly((x, 0.0, 0.3), (x, 0.0, 2.8))
        for z in (0.8, 1.3, 1.8, 2.3):
            L += _poly((0.0, 0.0, z), (1.0, 0.0, z))
        L += _poly((0.2, 0.06, 0.3), (0.1, 0.06, 0.0))
        L += _poly((0.8, 0.06, 0.3), (0.9, 0.06, 0.0))
        L += _poly((-0.2, 0.06, 2.95), (0.5, 0.06, 3.2), (1.2, 0.06, 2.95))
        eyes = [(0.37, 0.0, 2.05), (0.63, 0.0, 2.05)]
    elif species == "Glulamb":
        for i, r in enumerate((0.95, 1.05, 1.15)):
            L += _arc((1.0, 0.0, 0.4), r, "xz", 0.25, math.pi - 0.25, 18)
            L += _arc((1.0, 0.6, 0.4), r, "xz", 0.25, math.pi - 0.25, 18)
        for x in (0.2, 0.55, 1.45, 1.8):
            L += _box((x - 0.06, 0.24, 0.0), (x + 0.06, 0.36, 0.75))
        L += _box((1.9, 0.05, 0.9), (2.4, 0.55, 1.3))
        L += _poly((1.9, 0.05, 1.3), (2.0, 0.05, 1.55), (2.1, 0.05, 1.3))
        eyes = [(2.07, 0.05, 1.13), (2.28, 0.05, 1.13)]
    elif species == "Joistle":
        L += _box((0.0, 0.0, 0.3), (2.0, 0.6, 0.8))
        for k in range(8):
            x = 0.15 + 0.24 * k
            h = 1.2 + 0.25 * math.sin(k * 0.9)
            L += _box((x, 0.2, 0.8), (x + 0.06, 0.4, h))
        for x in (0.2, 1.7):
            L += _poly((x, 0.3, 0.3), (x, 0.3, 0.0))
        L += _poly((2.0, 0.1, 0.65), (2.35, 0.3, 0.5), (2.0, 0.5, 0.65))
        eyes = [(1.8, 0.0, 0.62), (1.6, 0.0, 0.62)]
    elif species == "Slabbit":
        for x, y in ((0.2, 0.2), (1.4, 0.2), (0.2, 0.8), (1.4, 0.8)):
            L += _cyl((x, y, 0.0), 0.08, 0.6, 10)
        L += _box((0.0, 0.0, 0.6), (1.6, 1.0, 0.85))
        L += _cyl((0.5, 0.5, 0.85), 0.11, 0.9, 12)
        L += _cyl((1.1, 0.5, 0.85), 0.11, 0.9, 12)
        eyes = [(0.6, 0.0, 0.73), (1.0, 0.0, 0.73)]
    elif species == "Domeling":
        L += _cyl((1.0, 1.0, 0.0), 1.0, 0.5, 28)
        for a in (0.0, math.pi / 2):
            pts = []
            for i in range(17):
                t = math.pi * i / 16
                pts.append((1.0 + math.cos(t) * math.cos(a), 1.0 + math.cos(t) * math.sin(a),
                            0.5 + math.sin(t)))
            L.append(pts)
        L += _arc((1.0, 1.0, 1.21), 0.71, "xy", n=24)
        L += _arc((1.0, 1.0, 1.47), 0.22, "xy", n=12)
        eyes = [(0.85, 0.0, 0.28), (1.15, 0.0, 0.28)]
    else:
        raise KeyError(species)
    return L, eyes


def project(points, yaw=0.55, elevation=0.42, mirror=False):
    """Axonometric view of 3D points as 2D (x right, y up)."""
    cy, sy = math.cos(yaw), math.sin(yaw)
    ce, se = math.cos(elevation), math.sin(elevation)
    out = []
    for x, y, z in points:
        xr = x * cy - y * sy
        yr = x * sy + y * cy
        u = xr
        v = z * ce + yr * se
        out.append((-u if mirror else u, v))
    return out


def fit_to_box(polylines2d, eyes2d, left, top, width, height):
    """Scale and centre 2D wire (y up) into a screen box (y down). Returns new lists."""
    pts = [p for pl in polylines2d for p in pl] + list(eyes2d)
    if not pts:
        return [], []
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    bw = max(max(xs) - min(xs), 1e-6)
    bh = max(max(ys) - min(ys), 1e-6)
    s = 0.9 * min(width / bw, height / bh)
    cx, cy = (max(xs) + min(xs)) / 2.0, min(ys)
    ox, oy = left + width / 2.0, top + height - 0.05 * height

    def tf(p):
        return (ox + (p[0] - cx) * s, oy - (p[1] - cy) * s)
    return [[tf(p) for p in pl] for pl in polylines2d], [tf(p) for p in eyes2d]


def screen_wire(species, left, top, width, height, mirror=False):
    """Creature wire in screen pixels, ready to draw."""
    lines, eyes = creature_wire(species)
    p2 = [project(pl, mirror=mirror) for pl in lines]
    e2 = project(eyes, mirror=mirror)
    return fit_to_box(p2, e2, left, top, width, height)


def autoplay(seed=7, max_steps=4000):
    """Play a whole game with simple rules. Used by tests and the Rhino self-test."""
    g = Game(seed)
    rng = random.Random(seed + 1)
    route = ["north", "east", "south", "west"]
    for step in range(max_steps):
        if g.over or g.mode == "end":
            break
        acts = [a.id for a in g.actions() if a.id != "quit"]
        if g.mode == "map":
            if len(g.party) >= PARTY_MAX and all(not m.fainted for m in g.party):
                tx, ty = g._find("R")
                x, y = g.pos
                opts = []
                if tx > x and g.tile((x + 1, y)) != "X":
                    opts.append("go:east")
                if ty < y and g.tile((x, y - 1)) != "X":
                    opts.append("go:north")
                choice = rng.choice(opts) if opts else "go:" + rng.choice(route)
            else:
                choice = "go:" + rng.choice(route)
        elif g.mode == "battle":
            moves = [a for a in acts if a.startswith("move:")]
            if "commission" in acts and len(g.party) < PARTY_MAX and g.enemy.hp < 0.6 * g.enemy.max_hp:
                choice = "commission"
            else:
                choice = rng.choice(moves)
        elif g.mode == "replace":
            choice = "letgo"
        else:
            choice = rng.choice(acts)
        g.apply(choice)
    return g


# =====================================================================
# PART 2 - RHINO 8 FRONT END (draws only; never edits the document)
# =====================================================================

PAPER = (244, 244, 241)
INK = (10, 10, 10)
INK2 = (96, 96, 92)
INK3 = (160, 160, 155)
PANEL_W, PANEL_H = 820, 500
PANEL_MARGIN = 8   # pixels kept free on each side of the panel
MIN_TEXT_PX = 7    # the smallest text size the scaled panel uses
CHAR_W = 0.6       # width of one monospace character, per pixel of text size
LOG_X = 30         # left edge of the message log (panel units)
OPTIONS_X = 500    # left edge of the battle option list (panel units)


# ---- panel layout (pure Python, so the tests can check it without Rhino) -----------------
def panel_layout(view_w, view_h, margin=PANEL_MARGIN):
    """Place the PANEL_W x PANEL_H panel in a view of view_w x view_h pixels.
    The panel is drawn in panel units; this gives the screen position and the scale.
    It scales down (never up) until the panel fits inside the view with `margin` pixels
    free on each side, then centres it. Returns (left, top, scale)."""
    room_w = max(1.0, view_w - 2.0 * margin)
    room_h = max(1.0, view_h - 2.0 * margin)
    scale = min(1.0, room_w / PANEL_W, room_h / PANEL_H)
    return (view_w - PANEL_W * scale) / 2.0, (view_h - PANEL_H * scale) / 2.0, scale


def text_px(size, scale):
    """Screen size of a panel text of `size` pixels. Rounded down, so scaled text does not
    grow out of its scaled place (only MIN_TEXT_PX can make it larger)."""
    return max(MIN_TEXT_PX, int(size * scale))


def text_width(text, size):
    """Approximate width in pixels of monospace text of `size` pixels."""
    return len(text) * size * CHAR_W


def wrap_lines(messages, max_chars, max_rows):
    """Word-wrap log messages to max_chars and keep the last max_rows lines.
    Returns a list of (line, from_newest_message)."""
    rows = []
    for i, msg in enumerate(messages):
        newest = i == len(messages) - 1
        line = ""
        for word in msg.split():
            while len(word) > max_chars:
                if line:
                    rows.append((line, newest))
                    line = ""
                rows.append((word[:max_chars], newest))
                word = word[max_chars:]
            if not line:
                line = word
            elif len(line) + 1 + len(word) <= max_chars:
                line += " " + word
            else:
                rows.append((line, newest))
                line = word
        rows.append((line, newest))
    return rows[-max_rows:]


def log_rows(mode, log):
    """The message log lines to draw and where: (rows, top). In a battle the log stays left
    of the option list; on other screens it uses the full panel width."""
    if mode in ("battle", "swap", "faint_swap"):
        room, top, max_rows = OPTIONS_X - 20 - LOG_X, 332, 6
    else:
        room, top, max_rows = PANEL_W - 18 - LOG_X, PANEL_H - 118, 4
    return wrap_lines(log[-4:], int(room / (12 * CHAR_W)), max_rows), top


def _rhino():
    import Rhino
    import System
    import scriptcontext
    return Rhino, System, scriptcontext


def _font(System):
    try:
        names = set(f.Name for f in System.Drawing.FontFamily.Families)
    except Exception:
        names = set()
    for f in ("IBM Plex Mono", "Consolas", "Courier New"):
        if f in names:
            return f
    return "Consolas"


def make_conduit(game):
    """Build the DisplayConduit class at run time, so Part 1 imports without Rhino."""
    Rhino, System, sc = _rhino()
    Color = System.Drawing.Color
    PointF = System.Drawing.PointF
    Rect = System.Drawing.Rectangle
    Point2d = Rhino.Geometry.Point2d
    font = _font(System)
    paper = Color.FromArgb(*PAPER)
    ink = Color.FromArgb(*INK)
    ink2 = Color.FromArgb(*INK2)
    ink3 = Color.FromArgb(*INK3)

    class BuildlingsConduit(Rhino.Display.DisplayConduit):
        def __init__(self, g):
            super(BuildlingsConduit, self).__init__()
            self.game = g
            # panel units -> screen pixels; set for each frame in DrawForeground
            self.ox, self.oy, self.s = 0.0, 0.0, 1.0

        def at(self, x, y):
            return self.ox + self.s * x, self.oy + self.s * y

        # -- primitives --
        def line(self, d, a, b, color=None):
            ax, ay = self.at(a[0], a[1])
            bx, by = self.at(b[0], b[1])
            d.Draw2dLine(PointF(float(ax), float(ay)), PointF(float(bx), float(by)),
                         color or ink, 1.0)

        def pline(self, d, pts, color=None):
            for a, b in zip(pts[:-1], pts[1:]):
                self.line(d, a, b, color)

        def text(self, d, s, x, y, size=13, color=None, centre=False):
            sx, sy = self.at(x, y)
            d.Draw2dText(s, color or ink, Point2d(sx, sy), centre, text_px(size, self.s), font)

        def rect(self, d, x, y, w, h, fill=None, stroke=None):
            sx, sy = self.at(x, y)
            d.Draw2dRectangle(Rect(int(round(sx)), int(round(sy)), max(1, int(round(w * self.s))),
                                   max(1, int(round(h * self.s)))), stroke or ink, 1,
                              fill if fill is not None else Color.Transparent)

        def ring(self, d, cx, cy, r, color=None, n=14):
            pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n))
                   for i in range(n + 1)]
            self.pline(d, pts, color)

        def creature(self, d, species, x, y, w, h, mirror=False):
            lines, eyes = screen_wire(species, x, y, w, h, mirror)
            for pl in lines:
                self.pline(d, pl)
            for ex, ey in eyes:
                self.ring(d, ex, ey, 3.2)

        def hp_bar(self, d, m, x, y, w=220):
            self.rect(d, x, y, w, 7, stroke=ink)
            fill_w = int((w - 2) * max(0, m.hp) / float(m.max_hp))
            if fill_w > 0:
                self.rect(d, x + 1, y + 1, fill_w, 5, fill=ink, stroke=ink)
            self.text(d, "%d / %d" % (max(0, m.hp), m.max_hp), x + w + 10, y - 3, 11, ink2)

        # -- screens --
        def DrawForeground(self, e):
            try:
                view = sc.doc.Views.ActiveView
                if view is not None and e.Viewport.Id != view.ActiveViewportID:
                    return
                b = e.Viewport.Bounds
                # Draw in panel units from (0, 0); at() scales them to fit this view.
                self.ox, self.oy, self.s = panel_layout(b.Width, b.Height)
                x0, y0 = 0, 0
                d = e.Display
                self.rect(d, x0, y0, PANEL_W, PANEL_H, fill=paper, stroke=ink)
                g = self.game
                screen = {"title": "starter", "map": "site walk", "battle": "battle",
                          "swap": "battle", "faint_swap": "battle", "replace": "portfolio",
                          "end": "finish"}.get(g.mode, g.mode)
                self.text(d, TITLE, x0 + 18, y0 + 12, 11, ink)
                self.text(d, screen.upper(), x0 + PANEL_W - 160, y0 + 12, 11, ink2)
                self.line(d, (x0 + 18, y0 + 32), (x0 + PANEL_W - 18, y0 + 32), ink3)
                if g.mode == "title":
                    self.draw_title(d, x0, y0)
                elif g.mode in ("map", "replace"):
                    self.draw_map(d, x0, y0)
                elif g.mode in ("battle", "swap", "faint_swap"):
                    self.draw_battle(d, x0, y0)
                elif g.mode == "end":
                    self.draw_end(d, x0, y0)
                self.draw_footer(d, x0, y0)
            except Exception as ex:  # never break the viewport; show the error instead
                e.Display.Draw2dText("buildlings draw error: %s" % ex, ink, Point2d(20, 20), False, 12)

        def draw_title(self, d, x0, y0):
            self.text(d, "a site-walk creature collector. pick your first creature.",
                      x0 + 18, y0 + 44, 13, ink)
            for i, name in enumerate(STARTERS):
                cx = x0 + 30 + i * 260
                self.creature(d, name, cx, y0 + 90, 220, 190)
                sp = SPECIES[name]
                self.text(d, name, cx, y0 + 300, 15)
                self.text(d, "%s  hp %d  atk %d  def %d  spd %d" % (
                    TAG[sp["material"]], sp["hp"], sp["atk"], sp["df"], sp["spd"]), cx, y0 + 322, 11, ink2)
                self.text(d, sp["blurb"], cx, y0 + 340, 11, ink2)
            self.text(d, "cycle: " + " > ".join(MATERIALS + [MATERIALS[0]]), x0 + 18, y0 + 44 + 18, 11, ink2)

        def draw_map(self, d, x0, y0):
            g = self.game
            cs = 30
            gx, gy = x0 + 18, y0 + 48
            for r, row in enumerate(SITE):
                for c, ch in enumerate(row):
                    x, y = gx + c * cs, gy + r * cs
                    if ch == "X":
                        self.rect(d, x, y, cs, cs, fill=ink2, stroke=ink2)
                        continue
                    self.rect(d, x, y, cs, cs, stroke=ink3)
                    if ch == "#":
                        for k in range(1, 4):
                            o = k * cs / 4.0
                            self.line(d, (x + o, y + cs), (x + cs, y + o), ink2)
                            self.line(d, (x, y + o), (x + o, y), ink2)
                    elif ch == "O":
                        self.ring(d, x + cs / 2.0, y + cs / 2.0, 9, ink)
                        self.text(d, "O", x + cs / 2.0, y + cs / 2.0, 10, ink, True)
                    elif ch == "R":
                        self.rect(d, x + 5, y + 5, cs - 10, cs - 10, stroke=ink)
                        self.rect(d, x + 10, y + 10, cs - 20, cs - 20, stroke=ink)
            px, py = g.pos
            dx, dy = self.at(gx + px * cs + cs / 2.0, gy + py * cs + cs / 2.0)
            d.DrawDot(float(dx), float(dy), "", ink, ink)
            # side bar: portfolio
            sx = gx + len(SITE[0]) * cs + 28
            self.text(d, "PORTFOLIO  %d / %d" % (len(g.party), PARTY_MAX), sx, y0 + 48, 11)
            for i, m in enumerate(g.party):
                yy = y0 + 72 + i * 70
                self.creature(d, m.species, sx, yy, 70, 56)
                self.text(d, "%s  %s" % (m.species, TAG[m.material]), sx + 84, yy + 4, 13)
                self.hp_bar(d, m, sx + 84, yy + 28, 150)
            ly = y0 + 290
            self.text(d, "permits  %d" % g.permits, sx, ly, 12)
            self.text(d, "hatched lot   creatures live here", sx, ly + 24, 11, ink2)
            self.text(d, "O   site office: rest, permits", sx, ly + 42, 11, ink2)
            self.text(d, "double square   rival studio", sx, ly + 60, 11, ink2)
            self.text(d, "cycle  stl>tmb>mas>gls>con>stl", sx, ly + 84, 11, ink2)

        def draw_battle(self, d, x0, y0):
            g = self.game
            me, foe = g.me, g.enemy
            if foe is not None:
                tag = "WILD" if g.battle_kind == "wild" else "%s  %d / %d" % (
                    RIVAL_NAME.upper(), g.enemy_index + 1, len(g.enemy_team))
                self.text(d, tag, x0 + 440, y0 + 46, 11, ink2)
                self.text(d, "%s  %s" % (foe.species, TAG[foe.material]), x0 + 440, y0 + 64, 15)
                self.hp_bar(d, foe, x0 + 440, y0 + 90)
                if foe.brace:
                    self.text(d, "braced %d" % foe.brace, x0 + 440, y0 + 104, 11, ink2)
                self.creature(d, foe.species, x0 + 470, y0 + 120, 300, 200, mirror=True)
            self.text(d, "YOURS", x0 + 30, y0 + 46, 11, ink2)
            self.text(d, "%s  %s" % (me.species, TAG[me.material]), x0 + 30, y0 + 64, 15)
            self.hp_bar(d, me, x0 + 30, y0 + 90)
            if me.brace:
                self.text(d, "braced %d" % me.brace, x0 + 30, y0 + 104, 11, ink2)
            self.creature(d, me.species, x0 + 40, y0 + 120, 300, 200)
            self.line(d, (x0 + 30, y0 + 322), (x0 + PANEL_W - 30, y0 + 322), ink3)
            ax = x0 + OPTIONS_X
            for i, a in enumerate(a for a in g.actions() if a.id != "quit"):
                self.text(d, "%s   %s" % (a.key, a.label.split("  ", 1)[-1]), ax, y0 + 332 + i * 17, 11, ink2)

        def draw_end(self, d, x0, y0):
            g = self.game
            self.text(d, "%s is out of creatures." % RIVAL_NAME, x0 + PANEL_W / 2.0, y0 + 70, 15, ink, True)
            self.text(d, "your studio wins the commission.", x0 + PANEL_W / 2.0, y0 + 94, 13, ink, True)
            for i, m in enumerate(g.party):
                self.creature(d, m.species, x0 + 60 + i * 240, y0 + 130, 200, 170)
                self.text(d, m.species, x0 + 60 + i * 240, y0 + 310, 13)

        def draw_footer(self, d, x0, y0):
            g = self.game
            rows, top = log_rows(g.mode, g.log)
            for i, (msg, newest) in enumerate(rows):
                self.text(d, msg, x0 + LOG_X, y0 + top + i * 20, 12, ink if newest else ink2)
            self.line(d, (x0 + 18, y0 + PANEL_H - 30), (x0 + PANEL_W - 18, y0 + PANEL_H - 30), ink3)
            self.text(d, "choose on the command line.  esc quits.  your document is not changed.",
                      x0 + 18, y0 + PANEL_H - 22, 11, ink2)

    return BuildlingsConduit(game)


def _disable_stale(sc):
    old = sc.sticky.get(STICKY_KEY)
    if old is not None:
        try:
            old.Enabled = False
        except Exception:
            pass
        sc.sticky.pop(STICKY_KEY, None)


def run(seed=None):
    """Interactive game loop. Esc or Quit exits; the conduit is always switched off."""
    Rhino, System, sc = _rhino()
    GetResult = Rhino.Input.GetResult
    _disable_stale(sc)
    game = Game(seed)
    conduit = make_conduit(game)
    sc.sticky[STICKY_KEY] = conduit
    conduit.Enabled = True
    sc.doc.Views.Redraw()
    try:
        while not game.over:
            acts = game.actions()
            go = Rhino.Input.Custom.GetOption()
            go.SetCommandPrompt("%s - %s" % (TITLE, game.prompt()))
            by_index = {}
            for a in acts:
                by_index[go.AddOption(a.key)] = a
            res = go.Get()
            if res == GetResult.Option:
                act = by_index.get(go.OptionIndex())
                if act is not None:
                    game.apply(act.id)
            elif res == GetResult.Cancel:
                game.over = True
            sc.doc.Views.Redraw()
    finally:
        conduit.Enabled = False
        sc.sticky.pop(STICKY_KEY, None)
        sc.doc.Views.Redraw()
        Rhino.RhinoApp.WriteLine("%s closed. Your document was not changed." % TITLE)


def rhino_selftest(seed=7, show="battle", capture=None):
    """Non-interactive check inside Rhino: play a full game, draw one screen,
    save it to `capture` (a .png path) if given, then switch the drawing off.
    Nothing stays running after this returns."""
    Rhino, System, sc = _rhino()
    _disable_stale(sc)
    done = autoplay(seed)
    g = Game(seed)
    g.apply("starter:Glulamb")
    for _ in range(400):
        if show == "map" or g.mode == "battle":
            break
        g.apply(g.rng.choice(["go:north", "go:south", "go:east", "go:west"]))
    if show == "title":
        g = Game(seed)
    conduit = make_conduit(g)
    sc.sticky[STICKY_KEY] = conduit
    result = {"autoplay_won": done.won, "autoplay_caught": done.caught,
              "autoplay_party": [m.species for m in done.party], "shown": g.mode}
    try:
        conduit.Enabled = True
        view = sc.doc.Views.ActiveView
        view.Redraw()
        if capture:
            bmp = view.CaptureToBitmap()
            if bmp is not None:
                bmp.Save(capture)
                result["capture"] = capture
    finally:
        conduit.Enabled = False
        sc.sticky.pop(STICKY_KEY, None)
        sc.doc.Views.Redraw()
    return result


def rhino_cleanup():
    """Kept for older scripts. rhino_selftest already switches its drawing off."""
    Rhino, System, sc = _rhino()
    _disable_stale(sc)
    sc.doc.Views.Redraw()
    return True


if __name__ == "__main__":
    run()
