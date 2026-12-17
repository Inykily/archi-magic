# -*- coding: utf-8 -*-
import pytest


@pytest.fixture
def mods(parts):
    return parts["city"], parts["world"], parts["geom"], parts["car"]


class Inp(object):
    def __init__(self, throttle=0.0, steer=0.0):
        self.throttle = throttle
        self.steer = steer


def town(mods, kind="R", level=3, at=(3, 3)):
    city, world, _, _ = mods
    c = city.City(seed=1)
    c.zone[at[1]][at[0]] = kind
    c.level[at[1]][at[0]] = level
    return c, world.World(c)


def run(car, w, secs, inp, boxes=(), dt=0.05):
    out = []
    for _ in range(int(round(secs / dt))):
        out += car.step(dt, inp, w, list(boxes))
    return out


def test_throttle_accelerates_to_max_speed(mods):
    _, _, _, car = mods
    _, w = town(mods)
    k = car.Car(0.0, 5.0, 0.0)
    run(k, w, 1.0, Inp(1.0))
    assert 12.0 < k.speed < 15.0
    run(k, w, 1.5, Inp(1.0))
    assert k.speed == pytest.approx(car.MAX_SPEED)


def test_brake_stops(mods):
    _, _, _, car = mods
    _, w = town(mods)
    k = car.Car(0.0, 5.0, 0.0)
    run(k, w, 2.0, Inp(1.0))
    assert k.speed > 20
    run(k, w, 1.0, Inp(-1.0))
    assert k.speed < 1.0                            # braked hard, now at rest or just reversing
    k.speed = 10.0
    run(k, w, 5.0, Inp(0.0))
    assert k.speed == 0.0                           # drag alone stops it


def test_steer_turns_left_and_reverse_flips(mods):
    _, _, _, car = mods
    _, w = town(mods)
    k = car.Car(0.0, 5.0, 0.0)
    k.speed = 10.0
    run(k, w, 0.5, Inp(0.0, 1.0))
    assert k.heading > 0
    k2 = car.Car(0.0, 5.0, 0.0)
    k2.speed = -5.0
    k2.step(0.05, Inp(0.0, 1.0), w, [])
    assert k2.heading < 0
    k3 = car.Car(0.0, 5.0, 0.0)
    k3.step(0.5, Inp(0.0, 1.0), w, [])
    assert k3.heading == 0.0                        # no turn when standing still


def test_car_never_enters_a_building(mods):
    _, _, geom, car = mods
    _, w = town(mods)
    box = w.building_box(3, 3)
    k = car.Car(box[0] - 30.0, (box[1] + box[4]) / 2.0, 0.0)
    for _ in range(100):
        k.step(0.05, Inp(1.0), w, [])
        assert not geom.circle_hits_box(k.x, k.y, car.CAR_R, box)
    assert k.x < box[0]


def test_fast_hit_reports_building_contact_and_slow_hit_does_not(mods):
    _, _, _, car = mods
    _, w = town(mods)
    box = w.building_box(3, 3)
    y = (box[1] + box[4]) / 2.0
    k = car.Car(box[0] - 20.0, y, 0.0)
    k.speed = 20.0
    got = run(k, w, 2.0, Inp(0.0))
    assert len(got) == 1
    kind, c, r, spd = got[0]
    assert (kind, c, r) == ("building", 3, 3)
    assert spd > 10.0
    assert k.speed == 0.0
    slow = car.Car(box[0] - 5.0, y, 0.0)
    slow.speed = 3.0
    assert run(slow, w, 3.0, Inp(0.0)) == []        # coasts or bumps below 5 m/s: no report


def test_ram_reports_monster_contact(mods):
    _, _, geom, car = mods
    _, w = town(mods, level=0)
    mbox = (50.0, 0.0, 0.0, 60.0, 10.0, 20.0)
    k = car.Car(40.0, 5.0, 0.0)
    k.speed = 15.0
    got = run(k, w, 3.0, Inp(0.0), [(7, mbox)])
    assert len(got) == 1 and got[0][:2] == ("monster", 7)
    assert got[0][2] >= 5.0
    assert not geom.circle_hits_box(k.x, k.y, car.CAR_R, mbox)


def test_hitting_a_tree_reports_tree_contact(mods):
    city, world, _, car = mods
    c = city.City(seed=1)
    c.zone[6][6] = "G"
    c.trees[6][6] = 5
    c._touch(6, 6)
    w = world.World(c)
    tid, box = w.tree_boxes(6, 6)[0]
    k = car.Car(box[0] - 15.0, (box[1] + box[4]) / 2.0, 0.0)
    k.speed = 18.0
    got = run(k, w, 2.0, Inp(0.0))
    assert got and got[0][0] == "tree"
    assert got[0][1] >= world.TREE_ID0 and w.tree_plot(got[0][1]) == (6, 6)


def test_car_can_drive_out_of_a_monster_box(mods):
    # A scale switch can put the car centre inside a monster box. The box must not
    # trap the car there: it drives out, and the exit contact still reports.
    _, _, geom, car = mods
    _, w = town(mods, level=0)
    mbox = (50.0, 0.0, 0.0, 62.0, 12.0, 20.0)
    k = car.Car(56.0, 6.0, 0.0)
    got = run(k, w, 3.0, Inp(1.0), [(7, mbox)])
    assert k.x > mbox[3]                     # the centre is out: not trapped inside
    assert ("monster", 7) in [c[:2] for c in got]
