#! python3
# -*- coding: utf-8 -*-
"""Setback game: the orchestrator for the plan, street and ground scales.

Pure Python, no Rhino. One Game owns the city, the shared world, the monsters, the car, the
walker and the party. The clock runs in every scale. A rammed monster that is cornered sends
the game to ground scale by itself. A beaten monster waits for a recruit or scrap choice.

Input dict for step(dt, inp), all keys optional:
  switch        scale name to switch to ("plan", "street" or "ground")
  pick          plot (c, r) the player points at in plan scale
  decide        (kind, plot) with kind "bias", "defense", "repair" or "respond"
  choose        True to recruit the beaten monster, False to scrap it
  cycle_follower  True to make the next party member the follower
  exit          True to end the game (works in every scale, also while paused)
  restart       True to start a new game from the end screen
  throttle, steer   car input, -1 to 1 (street scale)
  forward, strafe, yaw, pitch, fire, reload   walker input (ground scale)
"""
import math
import random

import am_setback_geom as geom
import am_setback_city as city
import am_setback_world as world
import am_setback_monsters as monsters
import am_setback_car as car_mod
import am_setback_foot as foot

SCALES = ("plan", "street", "ground")
MONTH_SECONDS = 4.0        # game seconds per city month, in every scale
SCRAP_VALUE = 120          # budget for a scrapped monster, times its boost
DEFENSE_COST = world.DEFENSE_COST
REPAIR_COST = world.REPAIR_COST
LOSE_AFTER_MONTH = 3       # no lose check at or before this city month
PARTY_MAX = 3
SEED_MONTHS = 24           # months the city grows before the first frame
MAX_DT = 0.1               # a longer frame is cut to this, so nothing tunnels through a wall
RAM_DAMAGE_K = 2.0         # ram damage per m/s of car speed at contact
CAR_DAMAGE_K = 4.0         # building damage per m/s of car speed at contact
RESPOND_MIN_DIST = 45.0    # the car starts a respond at least this far from the monster


class Game(object):
    def __init__(self, seed=None):
        self.seed = seed
        self.rng = random.Random(seed)
        self.city = city.City(seed=seed)
        self.city.seed_town(SEED_MONTHS)
        self.world = world.World(self.city)
        self.start_month = self.city.month
        self.monsters = monsters.spawn_wave(self.world, self.city.month, self.rng, [])
        sx, sy = self.world.nearest_street(self.city.w * city.CELL / 2.0, city.CELL / 2.0)
        self.car = car_mod.Car(sx, sy, 0.0)
        self.walker = foot.Walker(sx, sy + 3.0, 0.0)
        self.party = []                 # member dicts: species, material, hp, max_hp, boost
        self.follower_index = 0
        self.follower = None            # foot.Follower for the current member, or None
        self.scale = "plan"
        self.state = "play"             # "play", "over" or "exit"
        self.paused = False
        self.pending_choice = None      # mid of a beaten monster that waits, or None
        self.pick = None                # plot (c, r) picked in plan scale, or None
        self.note = "The city grows by itself. Pick a block, or press 2 to drive."
        self.stats = {"months": 0, "peak_population": self.city.population(),
                      "recruited": 0, "scrapped": 0, "scale_switches": 0, "auto_switches": 0,
                      "states_seen": set(m.state for m in self.monsters),
                      "decisions": {"bias": 0, "defense": 0, "repair": 0, "respond": 0}}
        self._month_acc = 0.0
        self._next_wave_month = self.city.month + monsters.WAVE_MONTHS
        self._health_key = None
        self._health_value = 100
        self._auto = None               # autopilot state, set by autopilot()

    # ---- queries ---------------------------------------------------------------------------
    def monster_by_id(self, mid):
        for m in self.monsters:
            if m.mid == mid:
                return m
        return None

    def active_monsters(self):
        return [m for m in self.monsters if m.state != monsters.BEATEN]

    def health(self):
        """City health 0 to 100: intact-building share times happiness.

        Start rule: health is 100 until a building exists.
        """
        share = self.world.intact_share()
        if not self.world.hp and share >= 1.0:
            return 100
        key = (self.city.month, self.city.rev, round(share, 6))
        if key != self._health_key:
            self._health_key = key
            self._health_value = int(round(100.0 * share * self.city.happiness() / 100.0))
        return self._health_value

    def metrics(self):
        return {"months": self.stats["months"], "health": self.health(),
                "population": self.city.population(),
                "peak_population": self.stats["peak_population"],
                "recruited": self.stats["recruited"], "scrapped": self.stats["scrapped"],
                "monsters_active": len(self.active_monsters()),
                "states_seen": sorted(self.stats["states_seen"]),
                "scale_switches": self.stats["scale_switches"],
                "auto_switches": self.stats["auto_switches"],
                "grid_size": [self.city.w, self.city.h],
                "budget": round(self.city.budget), "scale": self.scale, "state": self.state,
                "party": len(self.party), "damage_log": dict(self.world.damage_log),
                "decisions": dict(self.stats["decisions"])}

    # ---- scale switches --------------------------------------------------------------------
    def _place_walker_beside_car(self):
        dx = -math.sin(self.car.heading) * 3.0
        dy = math.cos(self.car.heading) * 3.0
        self.walker.x, self.walker.y = self.world.index.move_circle(
            self.car.x, self.car.y, dx, dy, foot.PLAYER_R)
        self.walker.yaw = self.car.heading
        self.walker.pitch = 0.0
        if self.follower is not None:
            self.follower.x = self.follower.y = None

    def switch(self, scale):
        """Switch scale. The car and the walker keep their places, with two moves:
        plan to street puts the car on the street nearest the picked block, and a switch
        to ground puts the walker beside the car. Returns False for a bad scale name."""
        if scale not in SCALES:
            return False
        if scale == self.scale:
            return True
        old = self.scale
        if scale == "street" and old == "plan" and self.pick is not None:
            cx = (self.pick[0] + 0.5) * city.CELL
            cy = (self.pick[1] + 0.5) * city.CELL
            self.car.x, self.car.y = self.world.nearest_street(cx, cy)
            self.car.speed = 0.0
        if scale == "ground":
            self._place_walker_beside_car()
        self.scale = scale
        self.stats["scale_switches"] += 1
        return True

    def request_exit(self):
        self.state = "exit"

    def restart(self):
        seed = self.seed
        self.__init__(seed=seed)

    # ---- plan-scale decisions ----------------------------------------------------------------
    def decide(self, kind, target):
        """One plan-scale decision on plot target (c, r). Returns (ok, message)."""
        if target is None or not self.city.inside(target[0], target[1]):
            return False, "Pick a block inside the city first."
        c, r = target
        d = self.city.district_of(c, r)
        if kind == "bias":
            cur = self.city.bias[d]
            nxt = city.BIASES[(city.BIASES.index(cur) + 1) % len(city.BIASES)]
            self.city.bias[d] = nxt
            msg = "District %s now prefers %s." % (city.plot_name(c, r), nxt.replace("_", " "))
        elif kind == "defense":
            if self.world.defense[d] >= world.DEFENSE_MAX:
                return False, "That district has full defense."
            if not self.world.buy_defense(d):
                return False, "Defense costs %d. The budget is too low." % DEFENSE_COST
            msg = "Defense level %d for the district of %s." % (self.world.defense[d],
                                                               city.plot_name(c, r))
        elif kind == "repair":
            if not self.world.repair(c, r):
                return False, "Nothing to repair at %s, or the budget is too low." \
                    % city.plot_name(c, r)
            msg = "Repaired %s for %d." % (city.plot_name(c, r), REPAIR_COST)
        elif kind == "respond":
            near = [m for m in self.active_monsters()
                    if monsters.cell_of(m.x, m.y) == (c, r) or m.target == (c, r)]
            if not near:
                return False, "No monster is active at %s." % city.plot_name(c, r)
            m = near[0]
            pts = self.world.street_points()
            far = [p for p in pts if math.hypot(p[0] - m.x, p[1] - m.y) >= RESPOND_MIN_DIST]
            pool = far or pts
            # Switch first: switch() places the car at the picked block, and the respond
            # placement below must win over that, or the car lands on the monster.
            self.pick = (c, r)
            self.switch("street")
            if pool:
                self.car.x, self.car.y = min(pool, key=lambda p: (p[0] - m.x) ** 2
                                             + (p[1] - m.y) ** 2)
            self.car.heading = math.atan2(m.y - self.car.y, m.x - self.car.x)
            self.car.speed = 0.0
            msg = "Respond: chase the %s at %s." % (m.species, city.plot_name(c, r))
        else:
            return False, "Unknown decision: %s." % kind
        self.stats["decisions"][kind] += 1
        self.note = msg
        return True, msg

    # ---- beaten monster choice ---------------------------------------------------------------
    def _refresh_pending(self):
        if self.pending_choice is not None:
            m = self.monster_by_id(self.pending_choice)
            if m is not None and m.state == monsters.BEATEN:
                return
            self.pending_choice = None
        for m in self.monsters:
            if m.state == monsters.BEATEN:
                self.pending_choice = m.mid
                self.note = "%s is beaten. Press E to recruit it, or Q to scrap it." % m.species
                return

    def choose(self, recruit):
        """Recruit (True) or scrap (False) the beaten monster that waits. (ok, message)."""
        self._refresh_pending()
        if self.pending_choice is None:
            return False, "No beaten monster waits for a choice."
        m = self.monster_by_id(self.pending_choice)
        if recruit and len(self.party) >= PARTY_MAX:
            return False, "The party is full (%d). Scrap it with Q." % PARTY_MAX
        self.monsters.remove(m)
        self.pending_choice = None
        if recruit:
            member = {"species": m.species, "material": m.material,
                      "hp": m.max_hp, "max_hp": m.max_hp, "boost": m.boost}
            self.party.append(member)
            if len(self.party) == 1:
                self.follower_index = 0
                self.follower = foot.Follower(member)
            self.stats["recruited"] += 1
            msg = "%s joins the party. Tab cycles the follower." % m.species
        else:
            gain = SCRAP_VALUE * m.boost
            self.city.budget += gain
            self.stats["scrapped"] += 1
            msg = "Scrapped %s for %d budget." % (m.species, round(gain))
        self.note = msg
        self._refresh_pending()
        return True, msg

    def cycle_follower(self):
        if not self.party:
            return False
        self.follower_index = (self.follower_index + 1) % len(self.party)
        self.follower = foot.Follower(self.party[self.follower_index])
        self.note = "Follower: %s." % self.party[self.follower_index]["species"]
        return True

    def follower_member(self):
        if not self.party:
            return None
        return self.party[self.follower_index % len(self.party)]

    # ---- the step ----------------------------------------------------------------------------
    def _monster_boxes(self):
        return [(m.mid, m.box()) for m in self.monsters if m.state != monsters.BEATEN]

    def _apply_contacts(self, contacts):
        """Car contacts become damage. One hit per building, tree and monster per step."""
        best = {}
        for contact in contacts:
            # building: (kind, c, r, speed); tree/monster: (kind, id, speed)
            key = (contact[0], contact[1], contact[2]) if contact[0] == "building" \
                else (contact[0], contact[1])
            if key not in best or contact[-1] > best[key][-1]:
                best[key] = contact
        for contact in best.values():
            speed = contact[-1]
            if contact[0] == "building":
                self.world.damage_building(contact[1], contact[2],
                                           CAR_DAMAGE_K * speed, "car")
            elif contact[0] == "tree":
                self.world.hit_tree(contact[1])
            elif contact[0] == "monster":
                m = self.monster_by_id(contact[1])
                if m is not None:
                    m.rammed(RAM_DAMAGE_K * speed)
                    self.note = "Ram! %s has %d of %d rams." % (m.species, m.rams,
                                                                monsters.RAMS_TO_CORNER)

    def step(self, dt, inp=None):
        inp = inp or {}
        if inp.get("exit"):
            self.request_exit()
            return
        if self.state == "over" and inp.get("restart"):
            self.restart()
            return
        if self.paused or self.state != "play":
            return
        dt = max(0.0, min(float(dt), MAX_DT))

        # Player actions that are not movement.
        if inp.get("pick") is not None:
            self.pick = inp["pick"]
        if inp.get("switch"):
            self.switch(inp["switch"])
        if inp.get("decide"):
            kind, target = inp["decide"]
            self.decide(kind, target)
        if inp.get("choose") is not None:
            self.choose(bool(inp["choose"]))
        if inp.get("cycle_follower"):
            self.cycle_follower()

        # The clock runs in every scale.
        self._month_acc += dt
        while self._month_acc >= MONTH_SECONDS:
            self._month_acc -= MONTH_SECONDS
            self.city.grow_month()
            self.stats["months"] = self.city.month - self.start_month
            self.stats["peak_population"] = max(self.stats["peak_population"],
                                                self.city.population())

        # The active scale's actor, then the follower.
        if self.scale == "street":
            contacts = self.car.step(dt, inp, self.world, self._monster_boxes())
            self._apply_contacts(contacts)
        elif self.scale == "ground":
            self.walker.step(dt, inp, self.world)
            if inp.get("fire"):
                hit = self.walker.fire(self.world, self._monster_boxes())
                if hit is not None and hit[0] == "monster":
                    m = self.monster_by_id(hit[1])
                    if m is not None:
                        m.shot(foot.SHOT_DAMAGE)
            if self.follower is not None:
                for _, mid, damage in self.follower.step(dt, self.walker, self.monsters,
                                                         self.world):
                    m = self.monster_by_id(mid)
                    if m is not None:
                        m.hurt(damage)

        # Monsters move and damage buildings in every scale.
        ctx = {"scale": self.scale, "car_xy": (self.car.x, self.car.y),
               "player_xy": (self.walker.x, self.walker.y),
               "follower": self.follower if (self.party and self.scale == "street") else None,
               "rng": self.rng}
        events = monsters.step_monsters(self.monsters, self.world, ctx, dt)
        for event in events:
            if event[0] == "cornered":
                m = self.monster_by_id(event[1])
                self.switch("ground")
                self.stats["auto_switches"] += 1
                if m is not None and m.state == monsters.CORNERED:
                    m.set_state(monsters.FIGHTING)
                    self.note = "%s is cornered. Fight it on foot." % m.species
            elif event[0] == "ruined":
                self.note = "A building at %s is a ruin." % city.plot_name(event[1], event[2])
        # A cornered monster also counts when the ram and the event land in one step.
        for m in self.monsters:
            if m.state == monsters.CORNERED and self.scale != "ground":
                self.switch("ground")
                self.stats["auto_switches"] += 1
                m.set_state(monsters.FIGHTING)
                self.note = "%s is cornered. Fight it on foot." % m.species

        self.world.sync()

        # Waves: a new wave every WAVE_MONTHS city months.
        while self.city.month >= self._next_wave_month:
            self._next_wave_month += monsters.WAVE_MONTHS
            self.monsters.extend(monsters.spawn_wave(self.world, self.city.month, self.rng,
                                                     self.monsters))

        for m in self.monsters:
            self.stats["states_seen"].update(m.seen)
            self.stats["states_seen"].add(m.state)
        self._refresh_pending()

        if self.city.month > LOSE_AFTER_MONTH and self.health() <= 0:
            self.state = "over"
            self.note = "The city has fallen. Press Enter to play again."


# ---- autopilot ---------------------------------------------------------------------------------
def _auto_state(game):
    if game._auto is None:
        game._auto = {"wait": 0, "bias_done": False, "defense_done": False,
                      "repair_done": False, "target": None, "stuck": 0, "reverse": 0,
                      "visit_defense": False, "visit_repair": False,
                      "cycled": False, "scale_calls": 0, "last_scale": None}
    return game._auto


def _repairable(game):
    """A plot that repair() will accept: a ruin, or a damaged standing building."""
    for (c, r), hp in sorted(game.world.hp.items()):
        if hp < world.BUILDING_HP * game.city.floors(c, r):
            return (c, r)
    for r in range(game.city.h):
        for c in range(game.city.w):
            if game.city.ruin[r][c] and (c, r) in game.world._ruined_level:
                return (c, r)
    return None


def _plan_input(game, st):
    """Plan-scale decisions, one at a time, then Respond on a monster block."""
    if st["wait"] > 0:
        st["wait"] -= 1
        return {}
    if not st["bias_done"]:
        st["bias_done"] = True
        st["wait"] = 15
        return {"decide": ("bias", (0, 0))}
    if not st["defense_done"]:
        st["defense_done"] = True
        st["visit_defense"] = True
        st["wait"] = 15
        return {"decide": ("defense", (8, 8) if game.city.inside(8, 8) else (0, 0))}
    # One more defense and one repair per plan visit, while the budget allows. Defense
    # cuts monster damage in a district; repair brings a ruin or a hurt building back.
    if not st["visit_defense"]:
        st["visit_defense"] = True
        weak = [d for d in game.city.districts()
                if game.world.defense[d] < world.DEFENSE_MAX]
        if weak and game.city.budget > 2 * DEFENSE_COST:
            d = min(weak, key=lambda q: game.world.defense[q])
            st["wait"] = 15
            return {"decide": ("defense", (d[0] * city.DISTRICT, d[1] * city.DISTRICT))}
    if not st["visit_repair"]:
        st["visit_repair"] = True
        plot = _repairable(game)
        if plot is not None and game.city.budget > REPAIR_COST:
            st["repair_done"] = True
            st["wait"] = 15
            return {"decide": ("repair", plot)}
    active = game.active_monsters()
    if active:
        m = min(active, key=lambda q: (q.x - game.car.x) ** 2 + (q.y - game.car.y) ** 2)
        st["target"] = m.mid
        return {"decide": ("respond", monsters.cell_of(m.x, m.y))}
    return {}


def _street_input(game, st):
    st["visit_defense"] = st["visit_repair"] = False
    active = game.active_monsters()
    if not active:
        return {"switch": "plan"}
    m = game.monster_by_id(st["target"])
    if m is None or m.state == monsters.BEATEN:
        m = min(active, key=lambda q: (q.x - game.car.x) ** 2 + (q.y - game.car.y) ** 2)
        st["target"] = m.mid
    if m.state == monsters.CORNERED:
        return {"switch": "ground"}
    # Aim at where the monster will be soon, not where it is.
    lead = 0.6 if m.state == monsters.FLEEING else 0.0
    tx = m.x + math.cos(m.yaw) * m.speed * lead
    ty = m.y + math.sin(m.yaw) * m.speed * lead
    dx, dy = tx - game.car.x, ty - game.car.y
    dist = math.hypot(dx, dy)
    want = math.atan2(dy, dx)
    diff = geom.angle_diff(want, game.car.heading)
    steer = max(-1.0, min(1.0, diff * 1.6))
    # Stuck against a building or a tree: back up and turn, then chase again.
    if st["reverse"] > 0:
        st["reverse"] -= 1
        return {"throttle": -1.0, "steer": -steer if steer else 1.0}
    if abs(game.car.speed) < 1.0:
        st["stuck"] += 1
        if st["stuck"] > 30:
            st["stuck"] = 0
            st["reverse"] = 25
            return {"throttle": -1.0, "steer": 1.0}
    else:
        st["stuck"] = 0
    if abs(diff) > 2.2 and game.car.speed > 6.0:
        throttle = -1.0            # brake: the monster is behind the car
    elif abs(diff) > 1.4 and dist > 25.0:
        throttle = 0.3             # turn first, then speed up
    else:
        throttle = 1.0
    return {"throttle": throttle, "steer": steer}


def _ground_input(game, st):
    st["visit_defense"] = st["visit_repair"] = False
    fighting = [m for m in game.monsters
                if m.state in (monsters.FIGHTING, monsters.CORNERED)]
    if not fighting:
        if game.active_monsters():
            return {"switch": "plan"}
        return {"switch": "plan"}
    m = min(fighting, key=lambda q: (q.x - game.walker.x) ** 2 + (q.y - game.walker.y) ** 2)
    st["target"] = m.mid
    dx, dy = m.x - game.walker.x, m.y - game.walker.y
    dist = math.hypot(dx, dy)
    want_yaw = math.atan2(dy, dx)
    aim_z = min(2.0, m.height * 0.5)
    want_pitch = math.atan2(aim_z - foot.EYE_H, max(dist, 1.0))
    dyaw = geom.angle_diff(want_yaw, game.walker.yaw)
    dpitch = want_pitch - game.walker.pitch
    inp = {"yaw": max(-0.15, min(0.15, dyaw)),
           "pitch": max(-0.08, min(0.08, dpitch)),
           "forward": 1.0 if dist > 14.0 else 0.0,
           "fire": abs(dyaw) < 0.04 and abs(dpitch) < 0.05 and dist < 90.0,
           "reload": game.walker.ammo == 0}
    return inp


def autopilot(game):
    """Inputs for a self-playing demo. It walks all three scales in order: plan decisions,
    Respond, a car chase with three rams, the automatic switch to ground, a fight on foot,
    then recruit the first beaten monster and scrap the second. Then it repeats."""
    st = _auto_state(game)
    if game.state == "over":
        return {"restart": True}
    if game.state != "play":
        return {}
    if game.pending_choice is not None:
        recruit = len(game.party) < PARTY_MAX and \
            game.stats["recruited"] <= game.stats["scrapped"]
        return {"choose": recruit}
    # A chase or a fight that makes no progress for a long time starts again from plan
    # scale: Respond puts the car back at a clean distance from a monster.
    if game.scale != st["last_scale"]:
        st["last_scale"] = game.scale
        st["scale_calls"] = 0
    else:
        st["scale_calls"] += 1
    if game.scale == "street" and st["scale_calls"] > 900:
        st["scale_calls"] = 0
        return {"switch": "plan"}
    if game.scale == "ground" and st["scale_calls"] > 600:
        st["scale_calls"] = 0
        return {"switch": "plan"}
    if len(game.party) >= 2 and not st["cycled"]:
        st["cycled"] = True
        return {"cycle_follower": True}
    if game.scale == "plan":
        return _plan_input(game, st)
    if game.scale == "street":
        return _street_input(game, st)
    return _ground_input(game, st)
