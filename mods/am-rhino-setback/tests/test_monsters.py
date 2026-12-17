# -*- coding: utf-8 -*-
import math
import random
import time

import pytest


def setup(parts, level=2, at=(5, 1)):
    city, world, mon = parts["city"], parts["world"], parts["monsters"]
    c = city.City(seed=1)
    c.zone[at[1]][at[0]] = "R"
    c.level[at[1]][at[0]] = level
    return c, world.World(c), mon


def ctx(scale="street", car=(5000.0, 5000.0), follower=None):
    return {"scale": scale, "car_xy": car, "player_xy": (0.0, 0.0), "follower": follower,
            "rng": random.Random(3)}


def monster(mon, x=165.0, y=15.0, name="Slabbit"):
    return mon.Monster(1, name, x, y)


def run(mon, ms, w, cx, secs, dt=0.1, until=None):
    out = []
    for _ in range(int(secs / dt)):
        ev = mon.step_monsters(ms, w, cx, dt)
        out += ev
        if until and any(e[0] == until for e in ev):
            break
    return out


def test_allowed_table_matches_spec_states(parts):
    mon = parts["monsters"]
    assert set(mon.ALLOWED) == {"roaming", "attacking", "fleeing", "cornered", "fighting",
                                "beaten"}
    assert mon.ALLOWED[mon.BEATEN] == set()


def test_illegal_transition_is_refused(parts):
    mon = parts["monsters"]
    m = monster(mon)
    assert m.set_state(mon.BEATEN) is False
    assert m.state == mon.ROAMING
    assert m.set_state(mon.ATTACKING) is True
    assert mon.ATTACKING in m.seen and mon.ROAMING in m.seen


def test_roaming_monster_attacks_and_ruins_a_building(parts):
    _, w, mon = setup(parts)
    m = monster(mon)
    ev = run(mon, [m], w, ctx(), 60, until="ruined")
    assert ("ruined", 5, 1) in ev
    assert mon.ATTACKING in m.seen
    assert m.state == mon.ROAMING


def test_roaming_monster_walks_to_a_far_building(parts):
    _, w, mon = setup(parts, at=(12, 1))
    m = monster(mon, x=45.0, y=15.0)
    ev = run(mon, [m], w, ctx(), 120, until="ruined")
    assert ("ruined", 12, 1) in ev


@pytest.mark.parametrize("scale", ["plan", "street", "ground"])
def test_monsters_keep_damaging_in_every_scale(parts, scale):
    _, w, mon = setup(parts)
    m = monster(mon)
    run(mon, [m], w, ctx(scale), 2.0)
    assert w.hp[(5, 1)] < 200.0
    assert w.damage_log["monster"] > 0


def test_car_near_makes_it_flee(parts):
    _, w, mon = setup(parts)
    m = monster(mon)
    mon.step_monsters([m], w, ctx(car=(185.0, 15.0)), 0.1)
    assert m.state == mon.FLEEING


def test_car_near_does_not_scare_it_outside_street_scale(parts):
    _, w, mon = setup(parts)
    m = monster(mon)
    mon.step_monsters([m], w, ctx("plan", car=(185.0, 15.0)), 0.1)
    assert m.state != mon.FLEEING


def test_lost_car_returns_it_to_roaming(parts):
    _, w, mon = setup(parts)
    m = monster(mon)
    assert m.set_state(mon.FLEEING)
    run(mon, [m], w, ctx(car=(2000.0, 2000.0)), 5.0)
    assert m.state == mon.FLEEING
    run(mon, [m], w, ctx(car=(2000.0, 2000.0)), 2.0)
    assert m.state != mon.FLEEING


def test_three_rams_corner_it_and_ramming_never_beats_it(parts):
    _, w, mon = setup(parts)
    m = monster(mon)
    for _ in range(10):
        m.rammed(999)
        assert m.hp >= 1
    assert m.state == mon.CORNERED
    assert ("cornered", 1) in mon.step_monsters([m], w, ctx(), 0.1)


def test_cornered_times_out_outside_ground(parts):
    _, w, mon = setup(parts)
    m = monster(mon)
    for _ in range(3):
        m.rammed(1)
    assert m.state == mon.CORNERED
    run(mon, [m], w, ctx("street"), 7.0)
    assert m.state == mon.CORNERED
    run(mon, [m], w, ctx("street"), 1.5)
    assert m.state == mon.FLEEING
    assert m.rams == 0


def test_cornered_fights_in_ground(parts):
    _, w, mon = setup(parts)
    m = monster(mon)
    for _ in range(3):
        m.rammed(1)
    ev = run(mon, [m], w, ctx("ground"), 0.2)
    assert m.state == mon.FIGHTING
    assert ("fighting", 1) in ev


def test_fighting_monster_is_beaten_at_zero_hp(parts):
    _, w, mon = setup(parts)
    m = monster(mon)
    m.hurt(5)
    assert m.hp == m.max_hp                       # not fighting: no effect
    assert m.shot(10) is True                     # roaming -> fighting, then hurt
    assert m.state == mon.FIGHTING and m.hp == m.max_hp - 10
    m.hurt(10000)
    assert m.state == mon.BEATEN and m.hp == 0
    assert ("beaten", 1) in mon.step_monsters([m], w, ctx("ground"), 0.1)
    assert m.set_state(mon.ROAMING) is False


def test_leaving_ground_makes_a_fighter_flee(parts):
    _, w, mon = setup(parts)
    m = monster(mon)
    m.shot(1)
    mon.step_monsters([m], w, ctx("ground"), 0.1)
    assert m.state == mon.FIGHTING
    mon.step_monsters([m], w, ctx("street"), 0.1)
    assert m.state == mon.FLEEING


def test_follower_slows_a_fleeing_monster(parts):
    _, w, mon = setup(parts, at=(2, 1))

    def travel(follower):
        m = monster(mon, x=255.0, y=15.0, name="Glazelle")
        assert m.set_state(mon.FLEEING)
        cx = ctx(car=(215.0, 15.0), follower=follower)
        d = 0.0
        for _ in range(10):
            x0, y0 = m.x, m.y
            mon.step_monsters([m], w, cx, 0.1)
            d += math.hypot(m.x - x0, m.y - y0)
        return d, m.speed * 1.0
    free, spd = travel(None)
    slow, _ = travel(True)
    assert free > 0.8 * spd
    assert 0 < slow <= 0.5 * spd + 1e-6


def test_monster_is_blocked_by_a_building(parts):
    _, w, mon = setup(parts)
    m = monster(mon)
    box = w.building_box(5, 1)
    m.x, m.y = w.index.move_circle(165.0, 15.0, 0.0, 40.0, m.radius)
    assert m.y + m.radius <= box[1] + 1e-6 or m.y == 15.0   # did not enter the box
    assert not (box[0] < m.x < box[3] and box[1] < m.y < box[4])


def test_waves_grow_with_population_and_cap(parts):
    c, w, mon = setup(parts)
    rng = random.Random(5)
    c.population = lambda: 0
    assert len(mon.spawn_wave(w, 0, rng, [])) == 1
    c.population = lambda: 800
    three = mon.spawn_wave(w, 12, rng, [])
    assert len(three) == 3
    assert all(abs(m.boost - 1.16) < 1e-9 for m in three)
    assert all(m.y < 30.0 for m in three)       # edge street (south row)
    c.population = lambda: 100000
    many = mon.spawn_wave(w, 0, rng, [])
    assert len(many) == mon.MAX_MONSTERS
    assert mon.spawn_wave(w, 0, rng, many) == []
    assert len(mon.spawn_wave(w, 0, rng, many[:10])) == 2


def test_step_is_cheap_for_twelve_monsters(parts):
    _, w, mon = setup(parts, at=(12, 1))
    ms = [mon.Monster(i, "Trussel", 45.0 + 20 * i, 15.0) for i in range(12)]
    cx = ctx()
    t = time.time()
    for _ in range(100):
        mon.step_monsters(ms, w, cx, 1.0 / 30.0)
    assert (time.time() - t) / 100 < 0.1  # loose: CI runners are slow; catches only a per-frame BFS blowup


def test_fleeing_monster_moves_when_far_streets_are_unreachable(parts):
    # Street rows are not all joined. A flee goal on another row is unreachable, so the
    # monster must take the best reachable street instead of standing still.
    city, world, mon = parts["city"], parts["world"], parts["monsters"]
    c = city.City(seed=1)
    c.seed_town(24)
    w = world.World(c)
    m = mon.Monster(1, "Cantilevix", 345.0, 15.0)
    assert m.set_state(mon.FLEEING)
    x0, y0 = m.x, m.y
    run(mon, [m], w, ctx(car=(345.0, 45.0)), 5.0)
    assert (m.x, m.y) != (x0, y0)
