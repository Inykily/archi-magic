# -*- coding: utf-8 -*-
import math

import pytest


@pytest.fixture
def mods(parts):
    return parts["city"], parts["world"], parts["foot"], parts["species"]


class Mon(object):
    def __init__(self, mid, x, y, state="fighting", material="timber"):
        self.mid, self.x, self.y, self.state, self.material = mid, x, y, state, material


def make(mods, kind="R", level=2, at=(3, 3)):
    city, world, foot, _ = mods
    c = city.City(seed=1)
    c.zone[at[1]][at[0]] = kind
    c.level[at[1]][at[0]] = level
    return c, world.World(c)


def walker_facing_building(mods):
    # Plot (3,3) spans 90..120; stand south of it and face +y.
    return mods[2].Walker(105.0, 60.0, math.pi / 2)


def test_shot_hits_a_monster_box(mods):
    c, w = make(mods)
    me = walker_facing_building(mods)
    before = dict(w.damage_log)
    box = (103.0, 70.0, 0.0, 107.0, 74.0, 3.0)
    assert me.fire(w, [(7, box)]) == ("monster", 7)
    assert me.shots_hit == 1 and me.shots_fired == 1
    assert w.damage_log == before                       # the monster stopped the shot
    assert len(me.tracers) == 1
    assert me.tracers[0][1][1] == pytest.approx(70.0)


def test_monster_behind_a_building_is_not_hit(mods):
    c, w = make(mods)
    me = walker_facing_building(mods)
    far = (103.0, 125.0, 0.0, 107.0, 129.0, 3.0)
    assert me.fire(w, [(9, far)]) == ("building", 3, 3)


def test_missed_shot_damages_the_building_behind(mods):
    c, w = make(mods)
    me = walker_facing_building(mods)
    hp = w.hp[(3, 3)]
    assert w.damage_log["shot"] == 0
    assert me.fire(w, []) == ("building", 3, 3)
    assert w.damage_log["shot"] == 1
    assert w.hp[(3, 3)] == hp - mods[2].SHOT_DAMAGE
    assert len(me.tracers) == 1


def test_shot_at_a_tree_removes_it(mods):
    city, world, foot, _ = mods
    c = city.City(seed=1)
    c.zone[3][3] = "G"
    c.trees[3][3] = 5
    w = world.World(c)
    tid, box = w.tree_boxes(3, 3)[0]
    cx, cy = (box[0] + box[3]) / 2, (box[1] + box[4]) / 2
    me = foot.Walker(cx, cy - 10.0, math.pi / 2)
    res = me.fire(w, [])
    assert res == ("tree", tid)
    assert tid not in [i for i, _ in w.tree_boxes(3, 3)]


def test_shot_into_the_sky_hits_nothing(mods):
    c, w = make(mods)
    me = walker_facing_building(mods)
    me.pitch = math.radians(60)
    assert me.fire(w, []) is None
    assert me.shots_fired == 1 and len(me.tracers) == 1


def test_magazine_empties_then_reloads(mods):
    foot = mods[2]
    c, w = make(mods)
    me = foot.Walker(105.0, 60.0, -math.pi / 2)         # face away from everything
    for _ in range(foot.MAG_SIZE):
        me.fire_timer = 0
        me.fire(w, [])
    assert me.ammo == 0 and me.reload_timer > 0
    me.fire_timer = 0
    assert me.fire(w, []) is None                      # no shot while reloading
    for _ in range(int(foot.RELOAD_TIME * 60) + 2):
        me.step(1 / 60.0, {}, w)
    assert me.ammo == foot.MAG_SIZE


def test_fire_interval_blocks_a_second_shot(mods):
    c, w = make(mods)
    me = walker_facing_building(mods)
    me.fire(w, [])
    assert me.fire(w, []) is None
    assert me.shots_fired == 1


def test_walking_never_enters_a_building(mods):
    foot = mods[2]
    c, w = make(mods)
    me = walker_facing_building(mods)
    box = w.building_box(3, 3)
    for _ in range(400):
        me.step(0.05, {"forward": 1.0}, w)
        inside = box[0] < me.x < box[3] and box[1] < me.y < box[4]
        assert not inside
    # it pushed against the south wall and stopped there
    assert me.y <= box[1] - foot.PLAYER_R + 1e-6
    assert me.y > box[1] - 2.0


def test_walker_moves_in_open_ground_and_clamps_pitch(mods):
    foot = mods[2]
    c, w = make(mods)
    me = foot.Walker(10.0, 10.0, 0.0)
    me.step(0.1, {"forward": 1.0, "pitch": 5.0}, w)
    assert me.x == pytest.approx(10.0 + foot.PLAYER_SPEED * 0.1)
    assert me.pitch == pytest.approx(foot.MAX_PITCH)


def _follower_setup(mods):
    c, w = make(mods)
    foot = mods[2]
    me = foot.Walker(10.0, 10.0, 0.0)
    f = foot.Follower({"species": "Cantilevix", "material": "steel", "hp": 60, "max_hp": 60})
    f.step(0.05, me, [], w)                              # places it
    return foot, w, me, f


def test_follower_does_extra_damage_to_a_weak_material(mods):
    foot, w, me, f = _follower_setup(mods)
    assert mods[3].BEATS["steel"] == "timber"
    weak = Mon(1, f.x + 2.0, f.y, "fighting", "timber")
    neutral = Mon(2, f.x + 2.0, f.y, "fighting", "steel")
    hit = f.step(0.05, me, [weak], w)
    base = f.step(0.05, me, [neutral], w)
    assert hit[0][:2] == ("hit", 1) and base[0][:2] == ("hit", 2)
    assert hit[0][2] == pytest.approx(foot.FOLLOWER_DPS * 0.05 * 1.5)
    assert base[0][2] == pytest.approx(foot.FOLLOWER_DPS * 0.05)
    assert hit[0][2] == pytest.approx(1.5 * base[0][2])


def test_follower_attacks_only_nearest_fighting_in_range(mods):
    foot, w, me, f = _follower_setup(mods)
    near = Mon(1, f.x + 3.0, f.y, "fighting")
    nearer_idle = Mon(2, f.x + 1.0, f.y, "wild")
    far = Mon(3, f.x + foot.FOLLOWER_RANGE + 5.0, f.y, "fighting")
    assert [h[1] for h in f.step(0.05, me, [far, nearer_idle, near], w)] == [1]
    assert f.step(0.05, me, [far, nearer_idle], w) == []
    assert not hasattr(near, "hp")                       # monsters are not changed


def test_follower_never_damages_buildings(mods):
    c, w = make(mods)
    foot = mods[2]
    me = foot.Walker(105.0, 60.0, math.pi / 2)
    f = foot.Follower({"species": "Trussel", "material": "steel", "hp": 60, "max_hp": 60})
    mon = Mon(1, 105.0, 80.0)
    hp = dict(w.hp)
    for _ in range(100):
        f.step(0.05, me, [mon], w)
    assert w.hp == hp and w.damage_log == {"monster": 0, "car": 0, "shot": 0}


def test_follower_trails_the_walker_and_stays_outside_buildings(mods):
    foot, w, me, f = _follower_setup(mods)
    me.x, me.y = 105.0, 60.0
    me.yaw = math.pi / 2
    box = w.building_box(3, 3)
    for _ in range(300):
        me.step(0.05, {"forward": 1.0}, w)
        f.step(0.05, me, [], w)
        assert not (box[0] < f.x < box[3] and box[1] < f.y < box[4])
    assert math.hypot(f.x - me.x, f.y - me.y) < foot.FOLLOW_DIST + 3.0
