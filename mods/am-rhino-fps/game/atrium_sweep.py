#! python3
# -*- coding: utf-8 -*-
"""Atrium Sweep: a small first-person shooter that runs inside the Rhino 8 viewport.

Part of the archi-magic mod am-rhino-fps. Original game: an atrium courtyard with a colonnade,
five drafting robots, one player. Simple box geometry, drawn in grays like a working drawing.

How it runs
  - Run this file in Rhino 8 (ScriptEditor > Run, or _-RunPythonScript with the file path).
  - The game draws through display pipeline events (a "display conduit"). It adds no objects,
    deletes nothing and never saves. It hides your objects in the game view only while it runs.
  - A thin modal control bar at the bottom of the view takes the keyboard and the clicks, so
    no key reaches the Rhino command line and no click reaches your model.
  - Esc (or Alt+F4 on the bar) ends the game. The camera, projection, display mode, grid and
    axes of the view come back as they were.

Controls: W A S D move, mouse look (arrow keys also turn), left click or Space fire,
R reload, Enter play again after a round, Esc exit.

Optional inputs: put a line `INPUTS = {...}` before this script (for example from rhino-mcp
run_python). With "demo_seconds" the game plays itself with no keyboard or mouse and prints one
AM_RESULT line with frame statistics.
  demo_seconds   run the self-playing demo for this many seconds (default: off = interactive)
  capture        path of a .png to write from the middle of the demo (optional)
  autoplay       false = the player stands still in the demo (default true: it plays)
  seed           random seed (optional)

The pure game logic at the top has no Rhino imports, so tests load this file with plain Python
(tests/test_atrium_sweep.py). The Rhino part runs only inside Rhino.

Inspiration: the open-source AutoCAD-CS project (github.com/mihonder/AutoCAD-CS), which draws a
shooter with AutoCAD's own graphics. No code, names, map or art come from it or from any
commercial game.
"""
import json
import math
import random
import time

INPUTS = globals().get("INPUTS") or {}
RESULT_PREFIX = "AM_RESULT "
TITLE = "ATRIUM SWEEP"

# ---------------------------------------------------------------------------------------------
# World constants (meters). The Rhino layer scales everything to the document unit.
# ---------------------------------------------------------------------------------------------
CELL = 2.0
WALL_H = 3.4
COLUMN_HALF = 0.35
PLANTER_H = 0.9
EYE_H = 1.6
PLAYER_R = 0.3
PLAYER_SPEED = 4.5
PLAYER_HP = 100
MAG_SIZE = 12
RELOAD_TIME = 1.3
FIRE_INTERVAL = 0.18
SHOT_DAMAGE = 34
HEAD_Z = 1.4
BOT_R = 0.3
BOT_H = 1.75
BOT_EYE = 1.55
BOT_HP = 100
BOT_SPEED = 2.6
BOT_DAMAGE = 9
BOT_RANGE = 28.0
BOT_REACTION = 0.6
BOT_KEEP_DISTANCE = 7.0
TRACER_TIME = 0.08
MAX_PITCH = math.radians(80)

# The atrium. Row 0 is north (top of the plan). Legend:
#   #  wall (full cell, full height)     c  column (0.7 m square)
#   p  planter (low, blocks walking)     .  open floor
#   P  player start                      b  robot start
ATRIUM = [
    "####################",
    "#P.......#........b#",
    "#.c..c..c#c..c..c..#",
    "#..................#",
    "#.c.pp...b...pp..c.#",
    "#....##......##....#",
    "#.c..#........#..c.#",
    "#.......####.......#",
    "#.......####.....b.#",
    "#.c..#........#..c.#",
    "#....##......##....#",
    "#.c.pp.......pp..c.#",
    "#..................#",
    "#.c..c..c#c..c..c..#",
    "#b.......#.......b.#",
    "####################",
]


# ---------------------------------------------------------------------------------------------
# Map parsing
# ---------------------------------------------------------------------------------------------
def cell_center(col, row, rows_count):
    """World XY of a cell center. Row 0 is the north edge, so y grows to the north."""
    return ((col + 0.5) * CELL, (rows_count - 1 - row + 0.5) * CELL)


def world_to_cell(x, y, rows_count):
    col = int(math.floor(x / CELL))
    row = rows_count - 1 - int(math.floor(y / CELL))
    return col, row


def parse_map(rows):
    """Return a dict with solids (boxes), blocked cells, start points and the map size.

    A box is a tuple (x0, y0, z0, x1, y1, z1). Runs of wall cells in one row merge into one box.
    """
    h = len(rows)
    w = len(rows[0]) if h else 0
    for r in rows:
        if len(r) != w:
            raise ValueError("map rows must have the same length")
    solids, kinds, blocked = [], [], set()
    player, bots = None, []
    for r, line in enumerate(rows):
        c = 0
        while c < w:
            ch = line[c]
            if ch == "#":
                c2 = c
                while c2 + 1 < w and line[c2 + 1] == "#":
                    c2 += 1
                y0 = (h - 1 - r) * CELL
                solids.append((c * CELL, y0, 0.0, (c2 + 1) * CELL, y0 + CELL, WALL_H))
                kinds.append("wall")
                for k in range(c, c2 + 1):
                    blocked.add((k, r))
                c = c2 + 1
                continue
            cx, cy = cell_center(c, r, h)
            if ch == "c":
                solids.append((cx - COLUMN_HALF, cy - COLUMN_HALF, 0.0,
                               cx + COLUMN_HALF, cy + COLUMN_HALF, WALL_H))
                kinds.append("column")
                blocked.add((c, r))
            elif ch == "p":
                solids.append((cx - 0.9, cy - 0.9, 0.0, cx + 0.9, cy + 0.9, PLANTER_H))
                kinds.append("planter")
                blocked.add((c, r))
            elif ch == "P":
                player = (cx, cy)
            elif ch == "b":
                bots.append((cx, cy))
            elif ch != ".":
                raise ValueError("unknown map character %r" % ch)
            c += 1
    if player is None:
        raise ValueError("map has no player start (P)")
    return {"w": w, "h": h, "solids": solids, "kinds": kinds, "blocked": blocked,
            "player": player, "bots": bots, "size": (w * CELL, h * CELL)}


# ---------------------------------------------------------------------------------------------
# Geometry helpers (pure)
# ---------------------------------------------------------------------------------------------
def ray_box(o, d, box):
    """Distance t >= 0 along ray o + t*d to box, or None. d need not be unit length."""
    tmin, tmax = 0.0, float("inf")
    for i in range(3):
        lo, hi = box[i], box[i + 3]
        if abs(d[i]) < 1e-12:
            if o[i] < lo or o[i] > hi:
                return None
            continue
        t1 = (lo - o[i]) / d[i]
        t2 = (hi - o[i]) / d[i]
        if t1 > t2:
            t1, t2 = t2, t1
        if t1 > tmin:
            tmin = t1
        if t2 < tmax:
            tmax = t2
        if tmin > tmax:
            return None
    return tmin


def first_hit(o, d, boxes, max_t=float("inf")):
    """(t, index) of the nearest box hit before max_t, or (None, -1)."""
    best, idx = None, -1
    for i, b in enumerate(boxes):
        t = ray_box(o, d, b)
        if t is not None and t <= max_t and (best is None or t < best):
            best, idx = t, i
    return best, idx


def segment_clear(a, b, boxes):
    """True when the straight segment a-b touches no box."""
    d = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    t, _ = first_hit(a, d, boxes, 1.0)
    return t is None


def circle_hits_box(x, y, r, box):
    nx = min(max(x, box[0]), box[3])
    ny = min(max(y, box[1]), box[4])
    return (x - nx) ** 2 + (y - ny) ** 2 < r * r


def move_circle(x, y, dx, dy, r, boxes):
    """Move a walking circle by (dx, dy) and slide along walls (one axis at a time)."""
    nx = x + dx
    if any(circle_hits_box(nx, y, r, b) for b in boxes):
        nx = x
    ny = y + dy
    if any(circle_hits_box(nx, ny, r, b) for b in boxes):
        ny = y
    return nx, ny


def bfs_path(blocked, w, h, start, goal):
    """Shortest 4-neighbor path of cells from start to goal (both included), or []."""
    if start == goal:
        return [start]
    if goal in blocked or not (0 <= goal[0] < w and 0 <= goal[1] < h):
        return []
    prev = {start: None}
    queue = [start]
    head = 0
    while head < len(queue):
        cur = queue[head]
        head += 1
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nxt = (cur[0] + dc, cur[1] + dr)
            if nxt in prev or nxt in blocked:
                continue
            if not (0 <= nxt[0] < w and 0 <= nxt[1] < h):
                continue
            prev[nxt] = cur
            if nxt == goal:
                path = [nxt]
                while prev[path[-1]] is not None:
                    path.append(prev[path[-1]])
                path.reverse()
                return path
            queue.append(nxt)
    return []


def angle_diff(a, b):
    """Signed smallest difference a - b in radians."""
    return (a - b + math.pi) % (2 * math.pi) - math.pi


def bot_box(bot):
    return (bot.x - BOT_R, bot.y - BOT_R, 0.0, bot.x + BOT_R, bot.y + BOT_R, BOT_H)


# ---------------------------------------------------------------------------------------------
# Game state (pure)
# ---------------------------------------------------------------------------------------------
class Bot(object):
    def __init__(self, x, y, yaw):
        self.x, self.y, self.yaw = x, y, yaw
        self.hp = BOT_HP
        self.alive = True
        self.cooldown = 0.0
        self.seen_time = 0.0
        self.sees_player = False
        self.los_timer = 0.0
        self.path = []
        self.repath_timer = 0.0
        self.last_known = None
        self.flash = 0.0
        self.strafe_phase = 0.0


class Game(object):
    def __init__(self, rows=None, seed=None):
        self.map = parse_map(rows or ATRIUM)
        self.solids = self.map["solids"]
        self.rng = random.Random(seed)
        self.reset()

    def reset(self):
        m = self.map
        self.px, self.py = m["player"]
        self.yaw = self._open_yaw(self.px, self.py)
        self.pitch = 0.0
        self.hp = PLAYER_HP
        self.ammo = MAG_SIZE
        self.reload_timer = 0.0
        self.fire_timer = 0.0
        self.hurt_timer = 0.0
        self.time = 0.0
        self.state = "play"
        self.tracers = []       # [start, end, time_left, from_player]
        self.shots_fired = 0
        self.shots_hit = 0
        self.bots = []
        for (x, y) in m["bots"]:
            b = Bot(x, y, self._yaw_to_center(x, y))
            b.strafe_phase = self.rng.uniform(0, 6.28)
            self.bots.append(b)

    def _open_yaw(self, x, y):
        """Of 16 headings, the one with the longest clear view at eye height."""
        best, best_t = 0.0, -1.0
        for i in range(16):
            a = i * math.pi / 8
            t, _ = first_hit((x, y, EYE_H), (math.cos(a), math.sin(a), 0.0), self.solids, 500.0)
            t = 500.0 if t is None else t
            if t > best_t + 1e-6:
                best, best_t = a, t
        return best

    def _yaw_to_center(self, x, y):
        sx, sy = self.map["size"]
        return math.atan2(sy / 2.0 - y, sx / 2.0 - x)

    # --- queries -----------------------------------------------------------------------------
    def eye(self):
        return (self.px, self.py, EYE_H)

    def view_dir(self):
        cp = math.cos(self.pitch)
        return (cp * math.cos(self.yaw), cp * math.sin(self.yaw), math.sin(self.pitch))

    def bots_alive(self):
        return sum(1 for b in self.bots if b.alive)

    def cell_of(self, x, y):
        return world_to_cell(x, y, self.map["h"])

    def free_cells(self):
        m = self.map
        return [(c, r) for r in range(m["h"]) for c in range(m["w"]) if (c, r) not in m["blocked"]]

    # --- player actions ------------------------------------------------------------------------
    def fire(self):
        """Hitscan shot along the view direction. Returns 'bot', 'head', 'wall' or None."""
        if self.state != "play" or self.reload_timer > 0 or self.fire_timer > 0:
            return None
        if self.ammo <= 0:
            self.start_reload()
            return None
        self.ammo -= 1
        self.fire_timer = FIRE_INTERVAL
        self.shots_fired += 1
        o, d = self.eye(), self.view_dir()
        t_wall, _ = first_hit(o, d, self.solids, 200.0)
        best_t, best_bot = None, None
        for b in self.bots:
            if not b.alive:
                continue
            t = ray_box(o, d, bot_box(b))
            if t is not None and (t_wall is None or t < t_wall) and (best_t is None or t < best_t):
                best_t, best_bot = t, b
        t_end = best_t if best_t is not None else (t_wall if t_wall is not None else 60.0)
        end = (o[0] + d[0] * t_end, o[1] + d[1] * t_end, o[2] + d[2] * t_end)
        start = (o[0] + d[0] * 0.4, o[1] + d[1] * 0.4, o[2] - 0.15)
        self.tracers.append([start, end, TRACER_TIME, True])
        if best_bot is None:
            if self.ammo == 0:
                self.start_reload()
            return "wall" if t_wall is not None else None
        head = end[2] >= HEAD_Z
        best_bot.hp -= BOT_HP if head else SHOT_DAMAGE
        best_bot.flash = 0.12
        best_bot.last_known = (self.px, self.py)
        self.shots_hit += 1
        if best_bot.hp <= 0:
            best_bot.alive = False
        if self.ammo == 0:
            self.start_reload()
        if self.bots_alive() == 0:
            self.state = "won"
        return "head" if head else "bot"

    def start_reload(self):
        if self.reload_timer <= 0 and self.ammo < MAG_SIZE:
            self.reload_timer = RELOAD_TIME

    # --- simulation ----------------------------------------------------------------------------
    def step(self, dt, inp=None):
        """Advance the game by dt seconds. inp keys: forward, strafe (right +), yaw, pitch
        (radians to add), fire, reload, restart (bools)."""
        inp = inp or {}
        dt = max(0.0, min(dt, 0.1))
        self.time += dt
        for tr in self.tracers:
            tr[2] -= dt
        self.tracers = [tr for tr in self.tracers if tr[2] > 0]
        if self.state != "play":
            if inp.get("restart"):
                self.reset()
            return
        self.fire_timer = max(0.0, self.fire_timer - dt)
        self.hurt_timer = max(0.0, self.hurt_timer - dt)
        if self.reload_timer > 0:
            self.reload_timer -= dt
            if self.reload_timer <= 0:
                self.reload_timer = 0.0
                self.ammo = MAG_SIZE
        # look
        self.yaw = (self.yaw + inp.get("yaw", 0.0)) % (2 * math.pi)
        self.pitch = max(-MAX_PITCH, min(MAX_PITCH, self.pitch + inp.get("pitch", 0.0)))
        # move
        f, s = inp.get("forward", 0.0), inp.get("strafe", 0.0)
        if f or s:
            n = math.hypot(f, s)
            f, s = f / n, s / n
            cy, sy = math.cos(self.yaw), math.sin(self.yaw)
            dx = (f * cy + s * sy) * PLAYER_SPEED * dt
            dy = (f * sy - s * cy) * PLAYER_SPEED * dt
            self.px, self.py = move_circle(self.px, self.py, dx, dy, PLAYER_R, self.solids)
        if inp.get("reload"):
            self.start_reload()
        if inp.get("fire"):
            self.fire()
        if self.state == "play":
            self._step_bots(dt)

    def _step_bots(self, dt):
        m = self.map
        player_eye = self.eye()
        for b in self.bots:
            if not b.alive:
                continue
            b.flash = max(0.0, b.flash - dt)
            b.cooldown = max(0.0, b.cooldown - dt)
            dist = math.hypot(self.px - b.x, self.py - b.y)
            b.los_timer -= dt
            if b.los_timer <= 0:
                b.los_timer = 0.1
                b.sees_player = dist < BOT_RANGE and segment_clear(
                    (b.x, b.y, BOT_EYE), player_eye, self.solids)
            if b.sees_player:
                b.last_known = (self.px, self.py)
                b.seen_time += dt
                want = math.atan2(self.py - b.y, self.px - b.x)
                b.yaw += max(-4.0 * dt, min(4.0 * dt, angle_diff(want, b.yaw)))
                if dist > BOT_KEEP_DISTANCE:
                    self._walk_toward(b, self.px, self.py, dt)
                else:
                    b.strafe_phase += dt
                    side = 1.0 if math.sin(b.strafe_phase * 1.3) > 0 else -1.0
                    sx, sy = -math.sin(b.yaw) * side, math.cos(b.yaw) * side
                    b.x, b.y = move_circle(b.x, b.y, sx * BOT_SPEED * 0.5 * dt,
                                           sy * BOT_SPEED * 0.5 * dt, BOT_R, self.solids)
                facing = abs(angle_diff(want, b.yaw)) < 0.25
                if facing and b.seen_time > BOT_REACTION and b.cooldown <= 0:
                    self._bot_shoot(b, dist)
            else:
                b.seen_time = 0.0
                b.repath_timer -= dt
                if not b.path or b.repath_timer <= 0:
                    b.repath_timer = 1.5
                    goal = b.last_known
                    if goal is None or self.cell_of(*goal) == self.cell_of(b.x, b.y):
                        b.last_known = None
                        goal = cell_center(*self.rng.choice(self.free_cells()), rows_count=m["h"])
                    b.path = bfs_path(m["blocked"], m["w"], m["h"],
                                      self.cell_of(b.x, b.y), self.cell_of(*goal))[1:]
                if b.path:
                    tx, ty = cell_center(b.path[0][0], b.path[0][1], m["h"])
                    if math.hypot(tx - b.x, ty - b.y) < 0.3:
                        b.path.pop(0)
                    else:
                        want = math.atan2(ty - b.y, tx - b.x)
                        b.yaw += max(-5.0 * dt, min(5.0 * dt, angle_diff(want, b.yaw)))
                        self._walk_toward(b, tx, ty, dt)

    def _walk_toward(self, b, tx, ty, dt):
        dx, dy = tx - b.x, ty - b.y
        n = math.hypot(dx, dy)
        if n < 1e-6:
            return
        step = min(n, BOT_SPEED * dt)
        b.x, b.y = move_circle(b.x, b.y, dx / n * step, dy / n * step, BOT_R, self.solids)

    def _bot_shoot(self, b, dist):
        b.cooldown = self.rng.uniform(0.8, 1.4)
        chance = max(0.15, 0.7 - 0.02 * dist)
        start = (b.x + math.cos(b.yaw) * 0.35, b.y + math.sin(b.yaw) * 0.35, 1.25)
        if self.rng.random() < chance:
            self.hp -= BOT_DAMAGE
            self.hurt_timer = 0.25
            end = (self.px, self.py, EYE_H - 0.3)
            if self.hp <= 0:
                self.hp = 0
                self.state = "lost"
        else:
            end = (self.px + self.rng.uniform(-1.2, 1.2), self.py + self.rng.uniform(-1.2, 1.2),
                   EYE_H + self.rng.uniform(-0.6, 0.6))
        self.tracers.append([start, end, TRACER_TIME, False])


def autopilot(game):
    """Inputs for a self-playing player: walk to the nearest robot, aim at it, fire."""
    targets = [b for b in game.bots if b.alive]
    if not targets or game.state != "play":
        return {"restart": False}
    eye = game.eye()
    targets.sort(key=lambda b: math.hypot(b.x - game.px, b.y - game.py))
    for b in targets:
        aim = (b.x, b.y, 1.0)
        if segment_clear(eye, aim, game.solids):
            want_yaw = math.atan2(b.y - game.py, b.x - game.px)
            flat = math.hypot(b.x - game.px, b.y - game.py)
            want_pitch = math.atan2(aim[2] - EYE_H, flat)
            dy = angle_diff(want_yaw, game.yaw)
            dp = want_pitch - game.pitch
            return {"yaw": max(-0.12, min(0.12, dy)), "pitch": max(-0.08, min(0.08, dp)),
                    "fire": abs(dy) < 0.04 and abs(dp) < 0.06, "forward": 0.0}
    b = targets[0]
    m = game.map
    path = bfs_path(m["blocked"], m["w"], m["h"], game.cell_of(game.px, game.py),
                    game.cell_of(b.x, b.y))
    if len(path) >= 2:
        tx, ty = cell_center(path[1][0], path[1][1], m["h"])
    else:
        tx, ty = b.x, b.y
    want_yaw = math.atan2(ty - game.py, tx - game.px)
    dy = angle_diff(want_yaw, game.yaw)
    return {"yaw": max(-0.15, min(0.15, dy)), "pitch": -game.pitch * 0.2,
            "forward": 1.0 if abs(dy) < 0.6 else 0.0}


# ---------------------------------------------------------------------------------------------
# Rhino layer. Everything below needs Rhino 8 (RhinoCommon, Eto, Windows user32).
# ---------------------------------------------------------------------------------------------
INK = (10, 10, 10)
INK_2 = (90, 90, 88)
PAPER = (244, 244, 241)


# ---- save and restore the camera (pure Python: the viewport is passed in) -------------------
def save_view(vp, info):
    """Remember the camera before the game takes over the view. `info` is
    Rhino.DocObjects.ViewportInfo(vp). The target is kept as a separate value, because
    the ViewportInfo restore alone does not bring the target back."""
    return {"info": info, "target": vp.CameraTarget, "location": vp.CameraLocation,
            "direction": vp.CameraDirection, "up": vp.CameraUp}


def _gap(a, b):
    return math.sqrt((a.X - b.X) ** 2 + (a.Y - b.Y) ** 2 + (a.Z - b.Z) ** 2)


def _turn(a, b):
    """Angle in radians between two vectors (0 when one of them has no length)."""
    la = math.sqrt(a.X * a.X + a.Y * a.Y + a.Z * a.Z)
    lb = math.sqrt(b.X * b.X + b.Y * b.Y + b.Z * b.Z)
    if la == 0 or lb == 0:
        return 0.0
    c = (a.X * b.X + a.Y * b.Y + a.Z * b.Z) / (la * lb)
    return math.acos(max(-1.0, min(1.0, c)))


def restore_view(vp, saved, tol=1e-6):
    """Put the camera back as save_view found it, then read it back.
    Returns the remaining errors: target and location in model units, direction and up in
    radians. All are 0 when the restore is exact."""
    # updateTargetLocation must be False. With True, Rhino puts a new target on the line of
    # sight: the picture stays the same, but the orbit pivot moves (seen after a game run).
    vp.SetViewProjection(saved["info"], False)
    if _gap(vp.CameraTarget, saved["target"]) > tol:
        vp.SetCameraTarget(saved["target"], False)
    if _turn(vp.CameraDirection, saved["direction"]) > tol:
        vp.SetCameraDirection(saved["direction"], False)
    if _turn(vp.CameraUp, saved["up"]) > tol:
        vp.CameraUp = saved["up"]
    return {"target": _gap(vp.CameraTarget, saved["target"]),
            "location": _gap(vp.CameraLocation, saved["location"]),
            "direction": _turn(vp.CameraDirection, saved["direction"]),
            "up": _turn(vp.CameraUp, saved["up"])}


def _rhino_main():
    import ctypes
    from ctypes import wintypes
    import System
    import Rhino
    from Rhino.Geometry import Point3d, Point2d, Line, BoundingBox, Mesh, Transform, Vector3d
    import Rhino.Display as rd
    from System.Drawing import Color, Rectangle

    doc = globals().get("__rhino_doc__") or Rhino.RhinoDoc.ActiveDoc
    view = doc.Views.ActiveView if doc else None
    if view is None:
        print(RESULT_PREFIX + json.dumps({"ok": False, "error": "no active view"}))
        return
    vp = view.ActiveViewport
    vp_id = vp.Id
    scale = Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Meters, doc.ModelUnitSystem)
    demo_seconds = float(INPUTS.get("demo_seconds") or 0)
    game = Game(seed=INPUTS.get("seed"))

    def P(x, y, z):
        return Point3d(x * scale, y * scale, z * scale)

    def col(rgb):
        return Color.FromArgb(rgb[0], rgb[1], rgb[2])

    # ---- static geometry, built once --------------------------------------------------------
    def box_mesh(boxes):
        mesh = Mesh()
        for b in boxes:
            bb = BoundingBox(P(b[0], b[1], b[2]), P(b[3], b[4], b[5]))
            mesh.Append(Mesh.CreateFromBox(bb, 1, 1, 1))
        mesh.Normals.ComputeNormals()
        return mesh

    kinds = game.map["kinds"]
    high = [b for b, k in zip(game.solids, kinds) if k != "planter"]
    low = [b for b, k in zip(game.solids, kinds) if k == "planter"]
    wall_mesh = box_mesh(high)
    planter_mesh = box_mesh(low)
    sx, sy = game.map["size"]
    floor_mesh = box_mesh([(0, 0, -0.05, sx, sy, 0.0)])
    grid_lines = []
    for i in range(game.map["w"] + 1):
        grid_lines.append(Line(P(i * CELL, 0, 0.002), P(i * CELL, sy, 0.002)))
    for j in range(game.map["h"] + 1):
        grid_lines.append(Line(P(0, j * CELL, 0.002), P(sx, j * CELL, 0.002)))
    bot_mesh = Mesh()
    for b in ((-BOT_R, -BOT_R, 0.0, BOT_R, BOT_R, 1.35),
              (-0.18, -0.18, HEAD_Z, 0.18, 0.18, BOT_H),
              (0.18, -0.12, 1.5, 0.26, 0.12, 1.62)):
        bot_mesh.Append(Mesh.CreateFromBox(BoundingBox(Point3d(b[0], b[1], b[2]),
                                                       Point3d(b[3], b[4], b[5])), 1, 1, 1))
    bot_mesh.Normals.ComputeNormals()
    arena_box = BoundingBox(P(-1, -1, -1), P(sx + 1, sy + 1, WALL_H + 2))

    mat_wall = rd.DisplayMaterial(Color.FromArgb(216, 216, 212))
    mat_planter = rd.DisplayMaterial(Color.FromArgb(188, 188, 182))
    mat_floor = rd.DisplayMaterial(Color.FromArgb(236, 236, 232))
    mat_bot = rd.DisplayMaterial(Color.FromArgb(38, 38, 38))
    mat_flash = rd.DisplayMaterial(Color.FromArgb(250, 250, 248))
    c_ink, c_ink2, c_paper = col(INK), col(INK_2), col(PAPER)
    c_grid = Color.FromArgb(200, 200, 194)
    c_wire = Color.FromArgb(60, 60, 58)

    hud = {"fps": 0.0, "paused": False, "frames": 0}

    # ---- display pipeline handlers ----------------------------------------------------------
    def is_game_view(e):
        try:
            return e.Viewport.Id == vp_id
        except Exception:
            return False

    def on_cull(sender, e):
        if is_game_view(e):
            e.CullObject = True

    def on_bbox(sender, e):
        if is_game_view(e):
            e.IncludeBoundingBox(arena_box)

    def on_post_draw(sender, e):
        if not is_game_view(e):
            return
        d = e.Display
        d.DrawMeshShaded(floor_mesh, mat_floor)
        d.DrawLines(grid_lines, c_grid, 1)
        d.DrawMeshShaded(wall_mesh, mat_wall)
        d.DrawMeshWires(wall_mesh, c_wire)
        d.DrawMeshShaded(planter_mesh, mat_planter)
        d.DrawMeshWires(planter_mesh, c_wire)
        for b in game.bots:
            if b.alive:
                xf = Transform.Multiply(Transform.Scale(Point3d.Origin, scale), Transform.Multiply(
                    Transform.Translation(Vector3d(b.x, b.y, 0)),
                    Transform.Rotation(b.yaw, Vector3d.ZAxis, Point3d.Origin)))
                d.PushModelTransform(xf)
                d.DrawMeshShaded(bot_mesh, mat_flash if b.flash > 0 else mat_bot)
                d.DrawMeshWires(bot_mesh, c_ink)
                d.PopModelTransform()
            else:
                circle = Rhino.Geometry.Circle(Rhino.Geometry.Plane(P(b.x, b.y, 0.01), Vector3d.ZAxis),
                                               0.45 * scale)
                d.DrawCircle(circle, c_ink2, 1)
                d.DrawLine(P(b.x - 0.45, b.y, 0.01), P(b.x + 0.45, b.y, 0.01), c_ink2, 1)
                d.DrawLine(P(b.x, b.y - 0.45, 0.01), P(b.x, b.y + 0.45, 0.01), c_ink2, 1)
        for tr in game.tracers:
            s, t = tr[0], tr[1]
            d.DrawLine(P(*s), P(*t), c_ink if tr[3] else c_ink2, 2 if tr[3] else 1)

    def text(d, s, x, y, size=13, color=None, center=False):
        d.Draw2dText(s, color or c_ink, Point2d(x, y), center, size, "Consolas")

    def on_foreground(sender, e):
        if not is_game_view(e):
            return
        d = e.Display
        rect = e.Viewport.Bounds
        w, h = rect.Width, rect.Height
        cx, cy = w // 2, h // 2
        # panels behind the text, so it reads on any viewport background
        d.Draw2dRectangle(Rectangle(12, 12, 260, 46), c_paper, 1, c_paper)
        text(d, TITLE, 22, 18, 11, c_ink2)
        text(d, "robots %02d / %02d" % (game.bots_alive(), len(game.bots)), 22, 34, 14)
        d.Draw2dRectangle(Rectangle(w - 112, 12, 100, 28), c_paper, 1, c_paper)
        text(d, "fps %3d" % int(round(hud["fps"])), w - 102, 18, 13)
        d.Draw2dRectangle(Rectangle(12, h - 58, 300, 46), c_paper, 1, c_paper)
        text(d, "health %3d" % game.hp, 22, h - 52, 14)
        ammo = "reloading" if game.reload_timer > 0 else "ammo %2d / %d" % (game.ammo, MAG_SIZE)
        text(d, ammo, 22, h - 32, 14, c_ink2)
        # crosshair: four hairlines and the one focal dot
        for (ax, ay, bx, by) in ((cx - 14, cy, cx - 5, cy), (cx + 5, cy, cx + 14, cy),
                                 (cx, cy - 14, cx, cy - 5), (cx, cy + 5, cx, cy + 14)):
            d.Draw2dLine(System.Drawing.Point(ax, ay), System.Drawing.Point(bx, by), c_ink, 1)
        d.Draw2dRectangle(Rectangle(cx - 2, cy - 2, 4, 4), c_ink, 1, c_ink)
        if game.hurt_timer > 0:
            d.Draw2dRectangle(Rectangle(2, 2, w - 4, h - 4), c_ink, 6, Color.Transparent)
        msg = None
        if game.state == "won":
            msg = ("ATRIUM CLEAR", "time %.1f s   hits %d / %d" % (game.time, game.shots_hit,
                                                                  game.shots_fired))
        elif game.state == "lost":
            msg = ("YOU ARE DOWN", "robots left %d" % game.bots_alive())
        elif hud["paused"]:
            msg = ("PAUSED", "click the bar at the bottom of this view to play")
        if msg:
            d.Draw2dRectangle(Rectangle(cx - 230, cy - 80, 460, 110), c_ink, 1, c_paper)
            text(d, msg[0], cx, cy - 58, 22, c_ink, True)
            text(d, msg[1], cx, cy - 28, 13, c_ink2, True)
            if not hud["paused"]:
                text(d, "enter  play again      esc  exit", cx, cy + 2, 12, c_ink2, True)

    def place_camera():
        eye = P(*game.eye())
        dvec = game.view_dir()
        target = P(game.px + dvec[0] * 10, game.py + dvec[1] * 10, EYE_H + dvec[2] * 10)
        vp.SetCameraLocations(target, eye)

    # ---- save the view state, then take over the view --------------------------------------
    saved_view = save_view(vp, Rhino.DocObjects.ViewportInfo(vp))
    saved_mode = vp.DisplayMode
    saved_flags = (vp.ConstructionGridVisible, vp.ConstructionAxesVisible, vp.WorldAxesVisible)
    was_modified = doc.Modified
    handlers = ((rd.DisplayPipeline.ObjectCulling, on_cull),
                (rd.DisplayPipeline.CalculateBoundingBox, on_bbox),
                (rd.DisplayPipeline.PostDrawObjects, on_post_draw),
                (rd.DisplayPipeline.DrawForeground, on_foreground))
    attached = []
    result = {"ok": True, "mode": "demo" if demo_seconds > 0 else "interactive"}
    stats = {"frames": 0, "frame_ms": []}
    cursor = {"hidden": False}
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    try:
        rd.DisplayPipeline.ObjectCulling += on_cull
        attached.append(0)
        rd.DisplayPipeline.CalculateBoundingBox += on_bbox
        attached.append(1)
        rd.DisplayPipeline.PostDrawObjects += on_post_draw
        attached.append(2)
        rd.DisplayPipeline.DrawForeground += on_foreground
        attached.append(3)
        vp.ConstructionGridVisible = False
        vp.ConstructionAxesVisible = False
        vp.WorldAxesVisible = False
        shaded = rd.DisplayModeDescription.FindByName("Shaded")
        if shaded is not None:
            vp.DisplayMode = shaded
        vp.ChangeToPerspectiveProjection(True, 24.0)
        place_camera()
        view.Redraw()

        def frame(dt, inp):
            t0 = time.perf_counter()
            game.step(dt, inp)
            place_camera()
            view.Redraw()
            stats["frames"] += 1
            stats["frame_ms"].append((time.perf_counter() - t0) * 1000.0)
            if dt > 0:
                # smooth the frame time, not 1/dt: an average of 1/dt overstates the rate
                hud["dt"] = hud["dt"] * 0.9 + dt * 0.1 if hud.get("dt") else dt
                hud["fps"] = 1.0 / hud["dt"]

        if demo_seconds > 0:
            _run_demo(game, frame, demo_seconds, view, result)
        else:
            _run_interactive(game, frame, view, hud, user32, cursor)
    except Exception as ex:
        result["ok"] = False
        result["error"] = "%s: %s" % (type(ex).__name__, ex)
    finally:
        if cursor["hidden"]:
            user32.ShowCursor(True)
        for i in attached:
            try:
                ev, fn = handlers[i]
                if i == 0:
                    rd.DisplayPipeline.ObjectCulling -= fn
                elif i == 1:
                    rd.DisplayPipeline.CalculateBoundingBox -= fn
                elif i == 2:
                    rd.DisplayPipeline.PostDrawObjects -= fn
                else:
                    rd.DisplayPipeline.DrawForeground -= fn
            except Exception as ex:
                result.setdefault("cleanup_errors", []).append(str(ex))
        try:
            result["camera_restore_error"] = restore_view(vp, saved_view)
            vp.DisplayMode = saved_mode
            vp.ConstructionGridVisible, vp.ConstructionAxesVisible, vp.WorldAxesVisible = saved_flags
            view.Redraw()
        except Exception as ex:
            result.setdefault("cleanup_errors", []).append(str(ex))
    ms = sorted(stats["frame_ms"])
    result.update({
        "frames": stats["frames"],
        "avg_fps": round(hud["fps"], 1),
        "frame_ms_median": round(ms[len(ms) // 2], 2) if ms else None,
        "frame_ms_p95": round(ms[int(len(ms) * 0.95)], 2) if ms else None,
        "state": game.state,
        "robots_left": game.bots_alive(),
        "player_hp": game.hp,
        "shots": [game.shots_hit, game.shots_fired],
        "doc_modified_before": was_modified,
        "doc_modified_after": doc.Modified,
        "doc_objects": doc.Objects.Count,
        "unit_scale": scale,
    })
    print(RESULT_PREFIX + json.dumps(result))


def _run_demo(game, frame, seconds, view, result):
    """Self-playing loop, no input read. Pumps Rhino messages between frames."""
    import Rhino
    capture = INPUTS.get("capture")
    captured = False
    start = last = time.perf_counter()
    while True:
        now = time.perf_counter()
        if now - start >= seconds:
            result["measured_fps"] = round(result.get("_frames", 0) / (now - start), 1)
            result.pop("_frames", None)
            break
        result["_frames"] = result.get("_frames", 0) + 1
        dt = now - last
        last = now
        inp = autopilot(game) if INPUTS.get("autoplay", True) else {}
        if game.state != "play":
            inp = {"restart": True}
        frame(dt, inp)
        if capture and not captured and now - start >= seconds / 2.0:
            bmp = view.CaptureToBitmap()
            if bmp is not None:
                bmp.Save(capture)
                result["capture"] = capture
            captured = True
        Rhino.RhinoApp.Wait()


def _run_interactive(game, frame, view, hud, user32, cursor):
    """Modal control bar + UI timer. The bar owns keyboard focus and receives the clicks."""
    import ctypes
    from ctypes import wintypes
    import Rhino
    import Eto.Forms as ef
    import Eto.Drawing as ed

    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.ShowCursor.argtypes = [wintypes.BOOL]
    my_pid = ctypes.windll.kernel32.GetCurrentProcessId()
    main_hwnd = int(Rhino.RhinoApp.MainWindowHandle().ToInt64())

    def down(vk):
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)

    def foreground():
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return hwnd if pid.value == my_pid else None

    def set_cursor_hidden(hide):
        if hide != cursor["hidden"]:
            user32.ShowCursor(not hide)
            cursor["hidden"] = hide

    # the bar sits along the bottom edge of the game view
    rect = view.ScreenRectangle
    try:
        dpi = float(ef.Screen.PrimaryScreen.LogicalPixelSize) or 1.0
    except Exception:
        dpi = 1.0
    bar_h = 64
    dlg = ef.Dialog()
    dlg.Title = TITLE
    dlg.WindowStyle = getattr(ef.WindowStyle, "None")
    dlg.Resizable = False
    dlg.Minimizable = False
    dlg.Maximizable = False
    dlg.ShowInTaskbar = False
    dlg.BackgroundColor = ed.Color.FromArgb(10, 10, 10)
    label = ef.Label()
    label.Text = ("%s    w a s d  move    mouse  look    click / space  fire    r  reload    "
                  "enter  again    esc  exit" % TITLE)
    label.TextColor = ed.Color.FromArgb(244, 244, 241)
    label.VerticalAlignment = ef.VerticalAlignment.Center
    label.TextAlignment = ef.TextAlignment.Center
    dlg.Content = label
    dlg.ClientSize = ed.Size(max(320, int(rect.Width / dpi)), bar_h)
    dlg.Location = ed.Point(int(rect.Left / dpi), int(rect.Bottom / dpi) - bar_h)

    state = {"last": time.perf_counter(), "anchor": None, "was_active": False, "fire_prev": False,
             "closing": False}
    sens = 0.0025
    turn_rate = 2.2
    timer = ef.UITimer()
    timer.Interval = 0.012

    def tick(sender, e):
        if state["closing"]:
            return
        now = time.perf_counter()
        dt = now - state["last"]
        state["last"] = now
        hwnd = foreground()
        active = hwnd is not None and int(hwnd) != main_hwnd
        if active and state["anchor"] is None:
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            state["anchor"] = ((r.left + r.right) // 2, (r.top + r.bottom) // 2)
        if active and down(0x1B):            # Esc
            state["closing"] = True
            timer.Stop()
            dlg.Close()
            return
        inp = {}
        if active and state["anchor"]:
            set_cursor_hidden(True)
            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            ax, ay = state["anchor"]
            if state["was_active"]:
                inp["yaw"] = -(pt.x - ax) * sens
                inp["pitch"] = -(pt.y - ay) * sens
            user32.SetCursorPos(ax, ay)
            if down(0x25):
                inp["yaw"] = inp.get("yaw", 0.0) + turn_rate * dt
            if down(0x27):
                inp["yaw"] = inp.get("yaw", 0.0) - turn_rate * dt
            if down(0x26):
                inp["pitch"] = inp.get("pitch", 0.0) + turn_rate * 0.6 * dt
            if down(0x28):
                inp["pitch"] = inp.get("pitch", 0.0) - turn_rate * 0.6 * dt
            inp["forward"] = (1.0 if down(0x57) else 0.0) - (1.0 if down(0x53) else 0.0)
            inp["strafe"] = (1.0 if down(0x44) else 0.0) - (1.0 if down(0x41) else 0.0)
            inp["fire"] = down(0x01) or down(0x20)
            inp["reload"] = down(0x52)
            inp["restart"] = down(0x0D)
            state["was_active"] = True
        else:
            set_cursor_hidden(False)
            state["was_active"] = False
        hud["paused"] = not active
        if active:
            frame(dt, inp)
        else:
            view.Redraw()

    timer.Elapsed += tick
    dlg.Shown += lambda s, e: timer.Start()
    try:
        dlg.ShowModal(Rhino.UI.RhinoEtoApp.MainWindow)
    finally:
        timer.Stop()
        set_cursor_hidden(False)


if __name__ == "__main__":
    try:
        import Rhino  # noqa: F401
        _in_rhino = True
    except ImportError:
        _in_rhino = False
    if _in_rhino:
        _rhino_main()
    else:
        g = Game(seed=1)
        t = 0.0
        while g.state == "play" and t < 300:
            g.step(1 / 60.0, autopilot(g))
            t += 1 / 60.0
        print(RESULT_PREFIX + json.dumps({"ok": True, "mode": "headless", "state": g.state,
                                          "seconds": round(t, 1), "robots_left": g.bots_alive(),
                                          "player_hp": g.hp}))
