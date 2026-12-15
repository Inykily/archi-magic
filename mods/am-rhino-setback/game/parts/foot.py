#! python3
# -*- coding: utf-8 -*-
"""Setback part: the on-foot player (Walker) and the party follower. Pure Python, no Rhino.

Walker looks, walks, reloads and fires a neutral gun. The solids are the world's GridIndex.
A shot that stops on a building hurts it (source "shot"); a tree that is shot falls.
A shot that hits a monster only reports it: the game applies the damage.
Follower walks behind the Walker and reports damage on fighting monsters. It never hurts buildings.
"""
import math

import am_setback_geom as geom
import am_setback_species as species
import am_setback_world as world

EYE_H = 1.6
PLAYER_R = 0.3
PLAYER_SPEED = 4.5
PLAYER_HP = 100
MAG_SIZE = 12
RELOAD_TIME = 1.3
FIRE_INTERVAL = 0.18
SHOT_DAMAGE = 34
TRACER_TIME = 0.08
MAX_PITCH = math.radians(80)
SHOT_RANGE = 200.0
TRACER_LEN = 60.0           # length of a tracer that hits nothing

FOLLOW_DIST = 3.0
FOLLOWER_DPS = 18.0
FOLLOWER_RANGE = 6.0
FOLLOWER_SPEED = 5.0
FOLLOWER_R = 0.3
FOLLOWER_TELEPORT = 40.0    # farther than this from the Walker: snap back to it


class Walker(object):
    def __init__(self, x, y, yaw=0.0):
        self.x = float(x)
        self.y = float(y)
        self.yaw = float(yaw)
        self.pitch = 0.0
        self.hp = PLAYER_HP
        self.ammo = MAG_SIZE
        self.reload_timer = 0.0
        self.fire_timer = 0.0
        self.tracers = []
        self.shots_fired = 0
        self.shots_hit = 0

    # -- queries -----------------------------------------------------------------------------
    def eye(self):
        return (self.x, self.y, EYE_H)

    def view_dir(self):
        cp = math.cos(self.pitch)
        return (cp * math.cos(self.yaw), cp * math.sin(self.yaw), math.sin(self.pitch))

    # -- actions -----------------------------------------------------------------------------
    def start_reload(self):
        if self.reload_timer <= 0 and self.ammo < MAG_SIZE:
            self.reload_timer = RELOAD_TIME

    def fire(self, w, monster_boxes=()):
        """Hitscan shot along the view direction.

        monster_boxes: [(mid, box)]. Returns ("monster", mid), ("building", c, r),
        ("tree", id) or None. The nearest thing on the ray wins.
        """
        if self.reload_timer > 0 or self.fire_timer > 0:
            return None
        if self.ammo <= 0:
            self.start_reload()
            return None
        self.ammo -= 1
        self.fire_timer = FIRE_INTERVAL
        self.shots_fired += 1
        o, d = self.eye(), self.view_dir()
        t_static, sid = w.index.ray(o, d, SHOT_RANGE)
        best_t, best_mid = None, None
        for mid, box in monster_boxes:
            t = geom.ray_box(o, d, box)
            if t is None or t > SHOT_RANGE:
                continue
            if t_static is not None and t >= t_static:
                continue
            if best_t is None or t < best_t:
                best_t, best_mid = t, mid
        if best_t is not None:
            t_end = best_t
        elif t_static is not None:
            t_end = t_static
        elif d[2] < -1e-9:
            t_end = min(TRACER_LEN, o[2] / -d[2])      # the shot lands on the ground
        else:
            t_end = TRACER_LEN
        end = (o[0] + d[0] * t_end, o[1] + d[1] * t_end, o[2] + d[2] * t_end)
        start = (o[0] + d[0] * 0.4, o[1] + d[1] * 0.4, o[2] - 0.15)
        self.tracers.append([start, end, TRACER_TIME, True])
        result = None
        if best_mid is not None:
            self.shots_hit += 1
            result = ("monster", best_mid)
        elif t_static is not None:
            if sid >= world.TREE_ID0:
                w.hit_tree(sid)
                result = ("tree", sid)
            else:
                c, r = w.plot_of_id(sid)
                w.damage_building(c, r, SHOT_DAMAGE, "shot")
                result = ("building", c, r)
        if self.ammo == 0:
            self.start_reload()
        return result

    def step(self, dt, inp, w):
        """Advance by dt seconds. inp keys: forward, strafe (right +), yaw, pitch (radians to add),
        reload. The game calls fire() itself, because a shot needs the monster boxes."""
        inp = inp or {}
        dt = max(0.0, min(dt, 0.1))
        for tr in self.tracers:
            tr[2] -= dt
        self.tracers = [tr for tr in self.tracers if tr[2] > 0]
        self.fire_timer = max(0.0, self.fire_timer - dt)
        if self.reload_timer > 0:
            self.reload_timer -= dt
            if self.reload_timer <= 0:
                self.reload_timer = 0.0
                self.ammo = MAG_SIZE
        self.yaw = (self.yaw + inp.get("yaw", 0.0)) % (2 * math.pi)
        self.pitch = max(-MAX_PITCH, min(MAX_PITCH, self.pitch + inp.get("pitch", 0.0)))
        f, s = inp.get("forward", 0.0), inp.get("strafe", 0.0)
        if f or s:
            n = math.hypot(f, s)
            f, s = f / n, s / n
            cy, sy = math.cos(self.yaw), math.sin(self.yaw)
            dx = (f * cy + s * sy) * PLAYER_SPEED * dt
            dy = (f * sy - s * cy) * PLAYER_SPEED * dt
            self.x, self.y = w.index.move_circle(self.x, self.y, dx, dy, PLAYER_R)
        if inp.get("reload"):
            self.start_reload()


class Follower(object):
    def __init__(self, member):
        self.member = member
        self.x = None
        self.y = None

    def _goal(self, walker):
        return (walker.x - FOLLOW_DIST * math.cos(walker.yaw),
                walker.y - FOLLOW_DIST * math.sin(walker.yaw))

    def step(self, dt, walker, monsters, w):
        """Follow the walker and attack the nearest fighting monster in range.
        Returns [("hit", mid, damage)]. Monsters and buildings are not changed."""
        dt = max(0.0, min(dt, 0.1))
        if self.x is None or math.hypot(walker.x - self.x, walker.y - self.y) > FOLLOWER_TELEPORT:
            self.x, self.y = walker.x, walker.y
        gx, gy = self._goal(walker)
        dx, dy = gx - self.x, gy - self.y
        dist = math.hypot(dx, dy)
        if dist > 0.25:
            step = min(dist, FOLLOWER_SPEED * dt)
            self.x, self.y = w.index.move_circle(self.x, self.y, dx / dist * step,
                                                 dy / dist * step, FOLLOWER_R)
        best, best_d = None, None
        for m in monsters:
            if m.state != "fighting":
                continue
            d = math.hypot(m.x - self.x, m.y - self.y)
            if d <= FOLLOWER_RANGE and (best_d is None or d < best_d):
                best, best_d = m, d
        if best is None:
            return []
        dmg = FOLLOWER_DPS * dt * species.multiplier(self.member.get("material"), best.material)
        return [("hit", best.mid, dmg)]
