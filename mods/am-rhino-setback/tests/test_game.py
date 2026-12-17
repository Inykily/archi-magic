# -*- coding: utf-8 -*-
import json
import math
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.normpath(os.path.join(HERE, "..", "game", "setback.py"))


def game(parts, seed=1):
    return parts["game"].Game(seed=seed)


def one_monster(parts, g, x=345.0, y=15.0, name="Slabbit"):
    m = parts["monsters"].Monster(999, name, x, y)
    g.monsters = [m]
    g.pending_choice = None
    return m


def drive_at(parts, g, m, seconds=30.0):
    """Drive straight at a monster with the autopilot street input."""
    gm = parts["game"]
    st = gm._auto_state(g)
    st["target"] = m.mid
    for _ in range(int(seconds * 30)):
        g.step(1 / 30.0, gm._street_input(g, st))
        if g.scale == "ground":
            break


@pytest.mark.parametrize("scale", ["plan", "street", "ground"])
def test_clock_runs_in_every_scale(parts, scale):
    g = game(parts)
    assert g.switch(scale)
    month = g.city.month
    for _ in range(80):                      # 8 game seconds at dt 0.1
        g.step(0.1, {})
    assert g.city.month == month + 2
    assert g.stats["months"] == 2


def test_new_game_is_not_lost_at_start(parts):
    g = game(parts)
    assert g.state == "play"
    assert g.health() > 0
    assert g.scale == "plan"
    assert g.monsters                        # the first wave is already out


def test_ramming_switches_to_ground_automatically(parts):
    g = game(parts)
    m = one_monster(parts, g)
    g.car.x, g.car.y, g.car.heading, g.car.speed = 285.0, 15.0, 0.0, 0.0
    g.switch("street")
    drive_at(parts, g, m)
    assert g.scale == "ground"
    assert g.stats["auto_switches"] == 1
    assert m.state == parts["monsters"].FIGHTING
    assert m.rams >= 3


def test_no_defeat_in_street_scale(parts):
    g = game(parts)
    m = one_monster(parts, g)
    m.hp = 1.0
    g.car.x, g.car.y, g.car.heading = 285.0, 15.0, 0.0
    g.switch("street")
    drive_at(parts, g, m, seconds=10.0)
    assert m.hp >= 1.0
    assert m.state != parts["monsters"].BEATEN


def test_beaten_monster_waits_for_recruit_or_scrap(parts):
    g = game(parts)
    m = one_monster(parts, g)
    assert m.shot(9999)
    g.step(0.01, {})
    assert g.pending_choice == m.mid
    assert m in g.monsters                   # it waits; nothing removes it by itself
    ok, _ = g.choose(True)
    assert ok
    assert m not in g.monsters
    assert len(g.party) == 1
    assert g.party[0]["species"] == m.species
    assert g.follower is not None
    assert g.stats["recruited"] == 1


def test_recruit_refused_when_party_full(parts):
    g = game(parts)
    g.party = [{"species": "Joistle", "material": "timber", "hp": 10, "max_hp": 10,
                "boost": 1.0}] * 3
    m = one_monster(parts, g)
    m.shot(9999)
    g.step(0.01, {})
    ok, msg = g.choose(True)
    assert not ok and "full" in msg
    assert g.pending_choice == m.mid         # scrap is still possible
    ok, _ = g.choose(False)
    assert ok


def test_scrap_adds_budget(parts):
    g = game(parts)
    m = one_monster(parts, g)
    m.boost = 2.0
    m.shot(9999)
    g.step(0.01, {})
    before = g.city.budget
    ok, _ = g.choose(False)
    assert ok
    assert g.city.budget == before + parts["game"].SCRAP_VALUE * 2.0
    assert g.stats["scrapped"] == 1


def test_player_damage_counts(parts):
    g = game(parts)
    g.monsters = []
    plot = sorted(g.world.hp)[0]
    box = g.world.building_box(*plot)
    g.world.hp[plot] = 5.0                   # one hit ruins it, so health must fall
    health_before = g.health()
    # Car hit from the west.
    g.car.x, g.car.y = box[0] - 30.0, (box[1] + box[4]) / 2.0
    g.car.heading, g.car.speed = 0.0, 20.0
    g.switch("street")
    for _ in range(90):
        g.step(1 / 30.0, {"throttle": 1.0, "steer": 0.0})
        if g.world.damage_log["car"]:
            break
    assert g.world.damage_log["car"] > 0
    assert g.health() < health_before
    # A missed shot that stops on a building.
    plot2 = sorted(g.world.hp)[0]
    box2 = g.world.building_box(*plot2)
    g.switch("ground")
    g.walker.x, g.walker.y = box2[0] - 20.0, (box2[1] + box2[4]) / 2.0
    g.walker.yaw, g.walker.pitch = 0.0, 0.0
    g.step(0.01, {"fire": True})
    assert g.world.damage_log["shot"] > 0


def test_game_ends_only_when_health_reaches_zero(parts):
    g = game(parts)
    for plot in list(g.world.hp):
        g.world.damage_building(plot[0], plot[1], 999999, "monster")
    g.step(0.01, {})
    assert g.health() == 0
    assert g.state == "over"
    # A healthy city with no monsters never ends, over 500 city months.
    g2 = game(parts)
    g2.monsters = []
    for _ in range(500):
        g2.city.grow_month()
        g2.world.sync()
        g2.step(0.01, {})
        assert g2.state == "play"
    assert g2.health() > 0


def test_pause_keeps_monster_states(parts):
    g = game(parts)
    g.switch("street")
    g.step(0.1, {"throttle": 1.0})
    before = [(m.state, m.x, m.y, m.hp) for m in g.monsters]
    month, car_xy = g.city.month, (g.car.x, g.car.y)
    g.paused = True
    for _ in range(50):                      # 5 seconds paused
        g.step(0.1, {"throttle": 1.0, "steer": 1.0})
    assert [(m.state, m.x, m.y, m.hp) for m in g.monsters] == before
    assert g.city.month == month
    assert (g.car.x, g.car.y) == car_xy


@pytest.mark.parametrize("scale", ["plan", "street", "ground"])
def test_exit_request_from_any_scale_and_switch(parts, scale):
    g = game(parts)
    g.switch(scale)
    g.step(0.01, {"exit": True})
    assert g.state == "exit"
    # Exit also works while paused, and in the step that would corner a monster.
    g2 = game(parts)
    m = one_monster(parts, g2)
    m.rams = 2
    m.set_state(parts["monsters"].FLEEING)
    g2.car.x, g2.car.y, g2.car.heading, g2.car.speed = 320.0, 15.0, 0.0, 25.0
    g2.switch("street")
    g2.paused = True
    g2.step(0.01, {"exit": True, "throttle": 1.0})
    assert g2.state == "exit"


def test_switch_places_walker_beside_car_and_keeps_car(parts):
    g = game(parts)
    g.car.x, g.car.y, g.car.heading = 225.0, 15.0, 0.0
    assert g.switch("street")
    assert g.switch("ground")
    assert math.hypot(g.walker.x - g.car.x, g.walker.y - g.car.y) <= 3.5
    assert g.walker.yaw == g.car.heading
    car_xy = (g.car.x, g.car.y)
    assert g.switch("street")                # back in the car where it was left
    assert (g.car.x, g.car.y) == car_xy
    assert not g.switch("orbit")
    assert g.scale == "street"


def test_decisions_bias_defense_repair_respond(parts):
    g = game(parts)
    ok, _ = g.decide("bias", (0, 0))
    assert ok and g.city.bias[(0, 0)] == "shops"
    budget = g.city.budget
    ok, _ = g.decide("defense", (0, 0))
    assert ok and g.world.defense[(0, 0)] == 1
    assert g.city.budget == budget - parts["game"].DEFENSE_COST
    plot = sorted(g.world.hp)[0]
    g.world.hp[plot] -= 10.0
    ok, _ = g.decide("repair", plot)
    assert ok
    ok, _ = g.decide("respond", (0, 0))      # no monster on that plot
    assert not ok
    m = one_monster(parts, g)
    ok, _ = g.decide("respond", parts["monsters"].cell_of(m.x, m.y))
    assert ok and g.scale == "street"
    # The car starts at a clean distance, not on the monster.
    assert math.hypot(g.car.x - m.x, g.car.y - m.y) >= parts["game"].RESPOND_MIN_DIST
    assert g.stats["decisions"] == {"bias": 1, "defense": 1, "repair": 1, "respond": 1}


def test_cycle_follower(parts):
    g = game(parts)
    assert not g.cycle_follower()
    for name in ("Joistle", "Slabbit"):
        m = one_monster(parts, g, name=name)
        m.shot(9999)
        g.step(0.01, {})
        assert g.choose(True)[0]
    assert g.follower_member()["species"] == "Joistle"
    assert g.cycle_follower()
    assert g.follower_member()["species"] == "Slabbit"


def test_metrics_keys(parts):
    g = game(parts)
    met = g.metrics()
    for key in ("months", "health", "population", "peak_population", "recruited",
                "scrapped", "monsters_active", "states_seen", "scale_switches",
                "auto_switches", "grid_size"):
        assert key in met
    json.dumps(met)                          # the result line must be JSON


def test_autopilot_visits_every_scale_and_monster_state(parts):
    gm = parts["game"]
    g = gm.Game(seed=1)
    scales = set()
    for _ in range(240 * 30):                # 240 game seconds at dt 1/30
        scales.add(g.scale)
        g.step(1 / 30.0, gm.autopilot(g))
    assert scales == {"plan", "street", "ground"}
    assert g.stats["states_seen"] == {"roaming", "attacking", "fleeing", "cornered",
                                      "fighting", "beaten"}
    assert g.stats["recruited"] >= 1
    assert g.stats["scrapped"] >= 1
    assert g.stats["auto_switches"] >= 1
    assert g.stats["decisions"]["bias"] >= 1
    assert g.stats["decisions"]["defense"] >= 1
    assert g.stats["decisions"]["repair"] >= 1
    assert g.state == "play"
