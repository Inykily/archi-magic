#! python3
# -*- coding: utf-8 -*-
"""Setback monsters: state machine, street steering and waves. Pure Python, no Rhino.

A monster walks on street plots (BFS paths, recomputed every few seconds, never every frame),
attacks the intact building next to it, flees from the car in street scale, gets cornered by
rams and fights on foot in ground scale. Damage to buildings goes through
world.damage_building(..., "monster"), so district defense applies.
"""
from __future__ import division

import heapq
import math
import random

import am_setback_geom as geom
import am_setback_species as species
import am_setback_city as city
import am_setback_world as world_mod  # noqa: F401  (load order: monsters comes after world)

ROAMING, ATTACKING, FLEEING, CORNERED, FIGHTING, BEATEN = (
    "roaming", "attacking", "fleeing", "cornered", "fighting", "beaten")

ALLOWED = {
    ROAMING: {ATTACKING, FLEEING, FIGHTING},
    ATTACKING: {ROAMING, FLEEING, FIGHTING},
    FLEEING: {ROAMING, CORNERED},
    CORNERED: {FIGHTING, FLEEING},
    FIGHTING: {FLEEING, BEATEN},
    BEATEN: set(),
}

RAMS_TO_CORNER = 3
CORNER_TIMEOUT = 8.0
FLEE_RADIUS = 60.0
LOSE_RADIUS = 150.0
LOSE_TIME = 6.0
WAVE_MONTHS = 6
MAX_MONSTERS = 12

SPEED_K = 0.12            # metres per second per speed point
ATK_K = 0.5               # building hit points per second per attack point
REACH = 24.0              # metres from the monster centre to a building box
MAX_RADIUS = 6.0
TURN_RATE = 4.0           # radians per second
FOLLOWER_SLOW = 0.4       # fleeing speed factor while a follower is on the street
PATH_EVERY = 3.0
FLEE_PATH_EVERY = 1.5
RETARGET_EVERY = 2.0
FLEE_SAMPLE = 60          # street points scored when choosing a flee spot
EVENT_STATES = (CORNERED, FIGHTING, BEATEN)

_RNG = random.Random(7)
_ids = [0]


class Monster(object):
    def __init__(self, mid, species_name, x, y, boost=1.0):
        sp = species.SPECIES[species_name]
        self.mid = mid
        self.species = species_name
        self.x = float(x)
        self.y = float(y)
        self.yaw = 0.0
        self.boost = float(boost)
        self.material = sp["material"]
        self.max_hp = float(sp["hp"]) * self.boost
        self.hp = self.max_hp
        self.atk = float(sp["atk"]) * self.boost
        self.speed = float(sp["spd"]) * SPEED_K
        b = species.wire_bounds(species_name)
        s = species.MONSTER_SCALE
        self.radius = min(MAX_RADIUS, max(b[3] - b[0], b[4] - b[1]) * s / 2.0)
        self.height = b[5] * s
        self.state = ROAMING
        self.rams = 0
        self.target = None          # plot (c, r) of the building it goes for
        self.timer = 0.0            # seconds in the current state where that matters
        self.seen = {ROAMING}       # every state it has been in
        self.path = []              # waypoints (x, y)
        self.path_t = 0.0
        self.retarget_t = 0.0
        self.dest = None            # wander goal cell
        self._reported = ROAMING

    @property
    def id(self):
        return self.mid

    def box(self):
        r = self.radius
        return (self.x - r, self.y - r, 0.0, self.x + r, self.y + r, self.height)

    def set_state(self, new):
        if new not in ALLOWED[self.state]:
            return False
        self.state = new
        self.seen.add(new)
        self.timer = 0.0
        self.path = []
        self.path_t = 0.0
        self.dest = None
        if new in (FLEEING, FIGHTING, CORNERED):
            self.target = None
        return True

    def rammed(self, damage):
        """The car hit it. No defeat here: hp stays at 1 or more."""
        if self.state == BEATEN:
            return
        self.hp = max(1.0, self.hp - damage)
        self.rams += 1
        if self.state in (ROAMING, ATTACKING):
            self.set_state(FLEEING)
        if self.rams >= RAMS_TO_CORNER and self.state == FLEEING:
            self.set_state(CORNERED)

    def hurt(self, damage):
        """On-foot damage. Counts only while fighting; at hp 0 the monster is beaten."""
        if self.state != FIGHTING:
            return
        self.hp -= damage
        if self.hp <= 0:
            self.hp = 0.0
            self.set_state(BEATEN)

    def shot(self, damage):
        """The player's shot or the follower hit it on foot. Roaming or attacking monsters
        start fighting first. Returns False (no effect) when it cannot fight right now."""
        if self.state in (ROAMING, ATTACKING):
            self.set_state(FIGHTING)
        if self.state != FIGHTING:
            return False
        self.hurt(damage)
        return True


def cell_of(x, y):
    return (int(x // city.CELL), int(y // city.CELL))


def _centre(cell):
    return ((cell[0] + 0.5) * city.CELL, (cell[1] + 0.5) * city.CELL)


class _Env(object):
    """Street data for one step_monsters call, built only when a path is needed."""

    def __init__(self, world):
        self.world = world
        self._cells = None
        self._blocked = None
        self._points = None

    def points(self):
        if self._points is None:
            self._points = self.world.street_points()
        return self._points

    def cells(self):
        if self._cells is None:
            self._cells = set(cell_of(x, y) for x, y in self.points())
        return self._cells

    def blocked(self):
        if self._blocked is None:
            cy = self.world.city
            st = self.cells()
            self._blocked = set((c, r) for r in range(cy.h) for c in range(cy.w)
                                if (c, r) not in st)
        return self._blocked


def _dist_to_box(x, y, box):
    nx = min(max(x, box[0]), box[3])
    ny = min(max(y, box[1]), box[4])
    return math.hypot(x - nx, y - ny)


def _near_building(m, world):
    """The intact building plot closest to the monster and within REACH, or None."""
    c0, r0 = cell_of(m.x, m.y)
    best, best_d = None, REACH
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            p = (c0 + dc, r0 + dr)
            if p not in world.hp:
                continue
            box = world.building_box(p[0], p[1])
            if box is None:
                continue
            d = _dist_to_box(m.x, m.y, box)
            if d <= best_d:
                best, best_d = p, d
    return best


def _make_path(m, env, goal):
    """Path over street plots to goal. True when a path exists. Street rows are not all
    joined, so a goal on another row can be unreachable: callers try the next goal."""
    cy = env.world.city
    cells = geom.bfs_path(env.blocked(), cy.w, cy.h, cell_of(m.x, m.y), goal)
    m.path = [_centre(c) for c in cells]
    if len(m.path) > 1:     # do not walk back to the centre of the cell it already crossed
        a, b = m.path[0], m.path[1]
        if math.hypot(b[0] - m.x, b[1] - m.y) < math.hypot(b[0] - a[0], b[1] - a[1]):
            m.path.pop(0)
    return bool(cells)


def _follow(m, world, dt, speed):
    """Turn at TURN_RATE and walk along m.path. Pops waypoints as it reaches them."""
    step = speed * dt
    while m.path and math.hypot(m.path[0][0] - m.x, m.path[0][1] - m.y) < max(3.0, step):
        m.path.pop(0)
    if not m.path:
        return False
    tx, ty = m.path[0]
    dx, dy = tx - m.x, ty - m.y
    n = math.hypot(dx, dy)
    want = math.atan2(dy, dx)
    m.yaw += max(-TURN_RATE * dt, min(TURN_RATE * dt, geom.angle_diff(want, m.yaw)))
    step = min(n, step)
    m.x, m.y = world.index.move_circle(m.x, m.y, dx / n * step, dy / n * step, m.radius)
    return True


def _face(m, c, r, dt):
    want = math.atan2((r + 0.5) * city.CELL - m.y, (c + 0.5) * city.CELL - m.x)
    m.yaw += max(-TURN_RATE * dt, min(TURN_RATE * dt, geom.angle_diff(want, m.yaw)))


def _roam(m, world, env, rng, dt):
    m.path_t -= dt
    m.retarget_t -= dt
    if m.target is not None and m.target not in world.hp:
        m.target = None
        m.path = []
    if m.target is None and m.retarget_t <= 0:
        m.retarget_t = RETARGET_EVERY
        c0, r0 = cell_of(m.x, m.y)
        near = heapq.nsmallest(
            3, world.hp, key=lambda p: (abs(p[0] - c0) + abs(p[1] - r0), p[1], p[0]))
        if near:
            m.target = rng.choice(near)
            m.path_t = 0.0
    if m.path_t <= 0 or (not m.path and m.dest is None):
        m.path_t = PATH_EVERY + rng.random()
        goals = []
        if m.target is not None:
            tc, tr = m.target
            adj = [q for q in ((tc + 1, tr), (tc - 1, tr), (tc, tr + 1), (tc, tr - 1))
                   if q in env.cells()]
            goals = sorted(adj, key=lambda q: abs(q[0] * city.CELL - m.x)
                           + abs(q[1] * city.CELL - m.y))
        if not goals:
            pts = env.points()
            goals = [cell_of(*rng.choice(pts)) for _ in range(8)] if pts else []
        m.dest = None
        for goal in goals:
            if _make_path(m, env, goal):
                m.dest = goal
                break
    if not _follow(m, world, dt, m.speed):
        m.dest = None


def _flee(m, world, env, car, rng, dt, follower):
    m.path_t -= dt
    if m.path_t <= 0 or not m.path:
        m.path_t = FLEE_PATH_EVERY
        pts = env.points()
        if len(pts) > FLEE_SAMPLE:
            stride = len(pts) / float(FLEE_SAMPLE)
            pts = [pts[int(i * stride)] for i in range(FLEE_SAMPLE)]
        if pts:
            if car is not None:
                ranked = sorted(pts, key=lambda q: math.hypot(q[0] - car[0], q[1] - car[1])
                                - 0.5 * math.hypot(q[0] - m.x, q[1] - m.y), reverse=True)
            else:
                ranked = list(pts)
                rng.shuffle(ranked)
            for best in ranked[:16]:
                if _make_path(m, env, cell_of(*best)):
                    break
    sp = m.speed * (FOLLOWER_SLOW if follower else 1.0)
    _follow(m, world, dt, sp)


def _report(m, events):
    if m.state != m._reported:
        m._reported = m.state
        if m.state in EVENT_STATES:
            events.append((m.state, m.mid))


def step_monsters(monsters, world, ctx, dt):
    """Advance every monster by dt seconds. ctx: dict with scale ("plan", "street" or
    "ground"), car_xy, player_xy, follower and an optional rng.

    Events: ("ruined", c, r), and ("cornered" | "fighting" | "beaten", mid) when a monster
    enters that state, including through rammed(), shot() or hurt() between steps."""
    rng = ctx.get("rng") or _RNG
    scale = ctx.get("scale")
    car = ctx.get("car_xy")
    follower = ctx.get("follower")
    env = _Env(world)
    events = []
    for m in monsters:
        _report(m, events)
        s = m.state
        if s == BEATEN:
            continue
        cd = math.hypot(car[0] - m.x, car[1] - m.y) if car is not None else float("inf")
        if s in (ROAMING, ATTACKING) and scale == "street" and cd <= FLEE_RADIUS:
            m.set_state(FLEEING)
        elif s == ROAMING:
            tgt = _near_building(m, world)
            if tgt is not None:
                m.set_state(ATTACKING)
                m.target = tgt
            else:
                _roam(m, world, env, rng, dt)
        elif s == ATTACKING:
            tgt = m.target
            if tgt is None or tgt not in world.hp:
                m.set_state(ROAMING)
            else:
                _face(m, tgt[0], tgt[1], dt)
                if world.damage_building(tgt[0], tgt[1], m.atk * ATK_K * dt, "monster"):
                    events.append(("ruined", tgt[0], tgt[1]))
                    m.set_state(ROAMING)
        elif s == FLEEING:
            if cd > LOSE_RADIUS:
                m.timer += dt
                if m.timer >= LOSE_TIME:
                    m.set_state(ROAMING)
                    _report(m, events)
                    continue
            else:
                m.timer = 0.0
            _flee(m, world, env, car, rng, dt, follower if scale == "street" else None)
        elif s == CORNERED:
            m.timer += dt
            if scale == "ground":
                m.set_state(FIGHTING)
            elif m.timer >= CORNER_TIMEOUT:
                m.rams = 0
                m.set_state(FLEEING)
        elif s == FIGHTING:
            if scale != "ground":
                m.rams = 0
                m.set_state(FLEEING)
        _report(m, events)
    return events


def spawn_wave(w, month, rng, existing):
    """New monsters for this month's wave, capped so len(existing) + new <= MAX_MONSTERS.
    They appear on street plots at the edge of the city."""
    wave = int(month) // WAVE_MONTHS
    n = 1 + int(w.city.population()) // 400
    n = max(0, min(n, MAX_MONSTERS - len(existing)))
    cy = w.city
    pts = w.street_points()
    edge = [p for p in pts
            if p[0] < city.CELL or p[1] < city.CELL
            or p[0] > (cy.w - 1) * city.CELL or p[1] > (cy.h - 1) * city.CELL]
    pts = edge or pts
    if not pts or n == 0:
        return []
    boost = 1.0 + 0.08 * wave
    out = []
    for _ in range(n):
        name = rng.choices(species.WILD_POOL, weights=species.WILD_WEIGHTS)[0]
        x, y = rng.choice(pts)
        _ids[0] += 1
        out.append(Monster(_ids[0], name, x, y, boost))
    return out
