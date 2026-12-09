# -*- coding: utf-8 -*-
"""Tests for the pure game logic of game/plot_twist.py (no Rhino needed).

Run from mods/am-rhino-city:  py -3 -m pytest -q tests
"""
import importlib.util
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
GAME_PATH = os.path.join(HERE, "..", "game", "plot_twist.py")


def load():
    spec = importlib.util.spec_from_file_location("plot_twist", GAME_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


g = load()


def street_row(city, r):
    for c in range(g.W):
        city.zone[r][c] = g.ROAD


def test_file_is_ascii():
    with open(GAME_PATH, "rb") as f:
        data = f.read()
    assert [i for i, ch in enumerate(data) if ch > 127] == []


def test_first_line_selects_python3():
    with open(GAME_PATH, "r") as f:
        assert f.readline().strip() == "#! python3"


def test_new_site_has_only_the_south_street():
    city = g.City()
    assert city.cells(g.ROAD) == [(c, 0) for c in range(g.W)]
    assert city.budget == g.START_BUDGET
    assert city.state == "play"
    assert city.population() == 0 and city.jobs() == 0


def test_paint_charges_the_cost_and_resets_density():
    city = g.City()
    ok, _ = city.paint(3, 1, g.RES)
    assert ok
    assert city.budget == g.START_BUDGET - g.COST[g.RES]
    city.level[1][3] = 3
    ok, _ = city.paint(3, 1, g.COM)
    assert ok and city.level[1][3] == 0 and city.zone[1][3] == g.COM


def test_paint_refuses_same_zone_locked_street_outside_and_over_budget():
    city = g.City()
    city.paint(3, 1, g.RES)
    before = city.budget
    assert city.paint(3, 1, g.RES)[0] is False
    assert city.paint(3, 0, g.EMPTY) == (False, "the existing street stays")
    assert city.paint(-1, 4, g.RES)[0] is False
    city.budget = g.COST[g.CIV] - 1
    ok, msg = city.paint(5, 5, g.CIV)
    assert not ok and msg.startswith("over budget")
    assert city.zone[5][5] == g.EMPTY
    assert city.budget == g.COST[g.CIV] - 1
    assert before == g.START_BUDGET - g.COST[g.RES]


def test_paint_rect_stops_when_money_runs_out():
    city = g.City()
    city.budget = 3 * g.COST[g.RES] + 1
    n, msg = city.paint_rect((0, 1), (4, 2), g.RES)
    assert n == 3
    assert msg.startswith("over budget")
    assert len(city.cells(g.RES)) == 3


def test_street_network_needs_a_way_to_the_site_edge():
    city = g.City()
    city.zone[8][8] = g.ROAD                   # an island street
    net = city.road_network()
    assert (8, 8) not in net
    for r in range(1, 8):
        city.zone[r][8] = g.ROAD               # link it to the south street
    assert (8, 8) in city.road_network()


def test_no_street_access_means_no_growth():
    city = g.City()
    city.zone[5][5] = g.RES
    city.tick()
    assert city.level[5][5] == 0
    assert city.analyze()[1][(5, 5)]["access"] is False


def test_density_rises_with_civic_and_park_reach():
    plain = g.City()
    plain.zone[1][3] = g.RES
    served = g.City()
    served.zone[1][3] = g.RES
    served.zone[1][5] = g.CIV                  # on the south street, 2 plots away
    served.zone[2][3] = g.GRN
    assert plain.analyze()[1][(3, 1)]["target"] == 2      # access + demand
    assert served.analyze()[1][(3, 1)]["target"] == 4     # + civic + park
    for _ in range(6):
        plain.tick()
        served.tick()
    assert plain.level[1][3] == 2
    assert served.level[1][3] == 4
    assert served.far(3, 1) > plain.far(3, 1)


def test_civic_without_street_access_does_not_serve():
    city = g.City()
    city.zone[1][3] = g.RES
    city.zone[6][3] = g.CIV                    # 5 plots away and no street: no reach
    assert city.analyze()[1][(3, 1)]["civic"] is False
    city.zone[4][3] = g.CIV                    # 3 away, but no street next to it
    assert city.analyze()[1][(3, 1)]["civic"] is False
    street_row(city, 5)
    assert city.analyze()[1][(3, 1)]["civic"] is True


def test_setback_far_numbers():
    city = g.City()
    city.zone[1][3] = g.RES
    city.level[1][3] = g.MAX_LEVEL
    # 30 m plot, 5 m setback: 20 x 20 footprint, 6 floors
    assert city.gfa(3, 1) == 400.0 * 6
    assert city.far(3, 1) == pytest.approx(2400.0 / 900.0)
    assert city.population() == int(2400 / g.M2_PER_RESIDENT)
    city.zone[1][4] = g.COM
    city.level[1][4] = g.MAX_LEVEL
    assert city.gfa(4, 1) == 24.0 * 24.0 * 10
    assert city.jobs() == int(5760 / g.M2_PER_JOB)


def test_growth_is_limited_per_month():
    city = g.City()
    for c in range(g.W):
        city.zone[1][c] = g.RES
    city.tick()
    assert sum(city.level[1]) == g.GROW_PER_TICK


def test_removing_the_street_makes_buildings_decline():
    city = g.City()
    street_row(city, 3)
    city.locked = set()
    city.zone[4][2] = g.RES
    city.level[4][2] = 2
    for c in range(g.W):
        city.zone[3][c] = g.EMPTY
    city.tick()
    assert city.level[4][2] == 1


def test_tick_collects_taxes_and_pays_upkeep():
    city = g.City()
    city.zone[1][3] = g.RES
    city.level[1][3] = 4
    city.zone[1][4] = g.CIV
    before = city.budget
    city.tick()
    pop = city.population()
    expected = pop * g.TAX_RESIDENT - (g.W * g.UPKEEP[g.ROAD] + g.UPKEEP[g.CIV])
    assert city.budget == pytest.approx(before + expected)
    assert city.month == 1


def test_happiness_scores():
    city = g.City()
    assert city.happiness() == 0
    city.zone[1][3] = g.RES
    city.level[1][3] = 2
    assert city.happiness() == 25
    city.zone[2][3] = g.GRN
    assert city.happiness() == 60
    city.zone[1][5] = g.CIV
    assert city.happiness() == 100


def big_served_city():
    """Rows 1, 3 and 5 of full housing, a park row, civic plots on the street rows."""
    city = g.City()
    street_row(city, 4)
    for r in (1, 3, 5):
        for c in range(g.W):
            city.zone[r][c] = g.RES
            city.level[r][c] = g.MAX_LEVEL
    for c in range(g.W):
        city.zone[2][c] = g.GRN
    for c in (3, 12):
        city.zone[0][c] = g.CIV                # on the south street row, still on the edge
        city.zone[4][c] = g.CIV
    return city


def test_win_needs_population_happiness_and_no_debt(monkeypatch):
    monkeypatch.setattr(g, "GROW_PER_TICK", 0)    # hold density still for this check
    city = big_served_city()
    assert city.population() >= g.GOAL_POP
    assert city.happiness() >= g.GOAL_HAPPY
    city.tick()
    assert city.state == "won", city.metrics()

    city = big_served_city()
    city.budget = -10 ** 6                      # deep in debt (the debt loss is turned off below)
    monkeypatch.setattr(g, "DEBT_LIMIT", -10 ** 9)
    city.tick()
    assert city.state == "play"                 # debt blocks the win

    city = big_served_city()
    for c in range(g.W):
        city.zone[2][c] = g.EMPTY               # no parks: happiness falls below the goal
    city.tick()
    assert city.happy < g.GOAL_HAPPY and city.state == "play"


def test_lose_on_debt_and_on_deadline():
    city = g.City()
    city.budget = g.DEBT_LIMIT + 1
    city.tick()                                # 16 street plots of upkeep
    assert city.state == "lost" and "debt" in city.reason
    city = g.City()
    city.month = g.MAX_MONTHS - 1
    city.tick()
    assert city.state == "lost" and "deadline" in city.reason
    assert city.paint(3, 3, g.RES)[0] is False  # no building after the round ends


def test_reset_starts_over():
    city = g.City()
    city.paint(3, 1, g.RES)
    city.tick()
    city.reset()
    assert city.month == 0 and city.cells(g.RES) == [] and city.budget == g.START_BUDGET


def test_plan_puts_every_zoned_plot_next_to_a_street():
    city = g.City()
    for kind, c, r in g.city_plan():
        city.zone[r][c] = kind
    net = city.road_network()
    for kind in (g.RES, g.COM, g.CIV):
        for (c, r) in city.cells(kind):
            assert city.access(c, r, net), (kind, c, r)


def test_autopilot_wins_before_the_deadline_and_dips_into_debt_safely():
    city = g.City()
    pilot = g.Autopilot()
    low = city.budget
    while city.state == "play":
        pilot.step(city)
        city.tick()
        low = min(low, city.budget)
    assert city.state == "won", city.metrics()
    assert city.month < g.MAX_MONTHS // 2
    assert low > g.DEBT_LIMIT
    assert city.happy >= g.GOAL_HAPPY


def test_plot_names_read_like_grid_lines():
    assert g.plot_name(0, 0) == "A-1"
    assert g.plot_name(15, 15) == "P-16"


# ---- camera save and restore (the orbit pivot moved after a run) ------------------------------

class _V(object):
    def __init__(self, x, y, z):
        self.X, self.Y, self.Z = float(x), float(y), float(z)

    def xyz(self):
        return (self.X, self.Y, self.Z)


class _FakeViewport(object):
    """Copies the RhinoViewport calls the game makes. SetViewProjection with
    updateTargetLocation=True puts a new target on the line of sight, as Rhino does."""

    def __init__(self, target=(0, 0, 0)):
        self.CameraLocation = _V(-300, -520, 420)
        self.CameraTarget = _V(*target)
        self.CameraDirection = _V(300, 520, -420)
        self.CameraUp = _V(0, 0, 1)
        self.calls = []

    def info(self):
        return (self.CameraLocation, self.CameraDirection, self.CameraUp)

    def SetViewProjection(self, info, update_target):
        self.calls.append(("SetViewProjection", update_target))
        self.CameraLocation, self.CameraDirection, self.CameraUp = info
        if update_target:
            loc, d = self.CameraLocation, self.CameraDirection
            self.CameraTarget = _V(loc.X + 3 * d.X, loc.Y + 3 * d.Y, loc.Z + 3 * d.Z)

    def SetCameraTarget(self, t, update_location):
        self.calls.append(("SetCameraTarget", update_location))
        assert update_location is False
        loc = self.CameraLocation
        self.CameraTarget = t
        self.CameraDirection = _V(t.X - loc.X, t.Y - loc.Y, t.Z - loc.Z)

    def SetCameraDirection(self, d, update_target):
        self.calls.append(("SetCameraDirection", update_target))
        assert update_target is False
        self.CameraDirection = d

    def play(self):
        """The game moves the camera, as place_camera does."""
        self.CameraLocation = _V(500, -900, 300)
        self.CameraTarget = _V(700, 300, 0)
        self.CameraDirection = _V(200, 1200, -300)
        self.CameraUp = _V(0, 0.2, 1)


@pytest.mark.parametrize("target", [(0, 0, 0), (40, -15, 7)])
def test_restore_view_puts_the_camera_back_exactly(target):
    # (0,0,0) is on the line of sight; (40,-15,7) is not, and must still come back.
    vp = _FakeViewport(target)
    before = (vp.CameraTarget.xyz(), vp.CameraLocation.xyz(), vp.CameraDirection.xyz(),
              vp.CameraUp.xyz())
    saved = g.save_view(vp, vp.info())
    vp.play()
    err = g.restore_view(vp, saved)
    after = (vp.CameraTarget.xyz(), vp.CameraLocation.xyz(), vp.CameraDirection.xyz(),
             vp.CameraUp.xyz())
    assert after == before
    assert err == {"target": 0.0, "location": 0.0, "direction": 0.0, "up": 0.0}
    assert ("SetViewProjection", True) not in vp.calls
