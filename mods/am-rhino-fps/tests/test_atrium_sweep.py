# -*- coding: utf-8 -*-
"""Tests for the pure game logic of game/atrium_sweep.py (no Rhino needed).

Run from mods/am-rhino-fps:  py -3 -m pytest -q tests
"""
import importlib.util
import math
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
GAME_PATH = os.path.join(HERE, "..", "game", "atrium_sweep.py")


def load():
    spec = importlib.util.spec_from_file_location("atrium_sweep", GAME_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


g = load()


def test_file_is_ascii():
    with open(GAME_PATH, "rb") as f:
        data = f.read()
    bad = [i for i, ch in enumerate(data) if ch > 127]
    assert bad == []


def test_map_parses_with_one_player_and_five_robots():
    m = g.parse_map(g.ATRIUM)
    assert m["w"] == 20 and m["h"] == 16
    assert len(m["bots"]) == 5
    assert m["player"] == g.cell_center(1, 1, 16)


def test_every_robot_start_is_reachable_from_the_player():
    m = g.parse_map(g.ATRIUM)
    start = g.world_to_cell(m["player"][0], m["player"][1], m["h"])
    for (x, y) in m["bots"]:
        goal = g.world_to_cell(x, y, m["h"])
        assert g.bfs_path(m["blocked"], m["w"], m["h"], start, goal), goal


def test_bad_maps_are_refused():
    with pytest.raises(ValueError):
        g.parse_map(["###", "#.#", "###"])          # no player
    with pytest.raises(ValueError):
        g.parse_map(["####", "#P#", "####"])        # ragged rows
    with pytest.raises(ValueError):
        g.parse_map(["###", "#Px", "###"])          # unknown character


def test_wall_runs_merge_into_one_box():
    m = g.parse_map(["#####", "#P..#", "#####"])
    walls = [b for b, k in zip(m["solids"], m["kinds"]) if k == "wall"]
    # top run, bottom run, and the two single cells of the middle row
    assert len(walls) == 4
    assert (0.0, 4.0, 0.0, 10.0, 6.0, g.WALL_H) in walls


def test_ray_box_hit_miss_and_inside():
    box = (2, -1, 0, 3, 1, 2)
    assert g.ray_box((0, 0, 1), (1, 0, 0), box) == pytest.approx(2.0)
    assert g.ray_box((0, 0, 1), (-1, 0, 0), box) is None
    assert g.ray_box((0, 5, 1), (1, 0, 0), box) is None
    assert g.ray_box((2.5, 0, 1), (1, 0, 0), box) == 0.0


def test_segment_blocked_by_wall_but_clear_over_a_planter():
    wall = (2, -1, 0, 3, 1, g.WALL_H)
    planter = (2, -1, 0, 3, 1, g.PLANTER_H)
    a, b = (0, 0, g.EYE_H), (5, 0, g.EYE_H)
    assert not g.segment_clear(a, b, [wall])
    assert g.segment_clear(a, b, [planter])


def test_walking_never_enters_a_wall():
    box = (1, -5, 0, 2, 5, 3)
    x, y = 0.0, 0.0
    for _ in range(100):
        x, y = g.move_circle(x, y, 0.1, 0.02, g.PLAYER_R, [box])
        assert not g.circle_hits_box(x, y, g.PLAYER_R, box)
    assert x < 1 - g.PLAYER_R + 1e-9
    assert y > 1.0                                  # it slides along the wall


def put_bot_in_front(game, dist=6.0):
    b = game.bots[0]
    b.x = game.px + math.cos(game.yaw) * dist
    b.y = game.py + math.sin(game.yaw) * dist
    return b


def open_room_game():
    rows = ["##########",
            "#P......b#",
            "#........#",
            "##########"]
    return g.Game(rows=rows, seed=3)


def test_body_shot_damages_and_head_shot_kills():
    game = open_room_game()
    b = put_bot_in_front(game)
    game.pitch = math.atan2(1.0 - g.EYE_H, 6.0)     # aim at the chest
    assert game.fire() == "bot"
    assert b.hp == g.BOT_HP - g.SHOT_DAMAGE and b.alive
    game.fire_timer = 0
    game.pitch = math.atan2(1.6 - g.EYE_H, 6.0)     # aim at the head
    assert game.fire() == "head"
    assert not b.alive
    assert game.state == "won"


def test_wall_stops_a_shot():
    game = open_room_game()
    b = put_bot_in_front(game, 6.0)
    game.solids.append((game.px + 2, game.py - 1, 0, game.px + 2.5, game.py + 1, g.WALL_H))
    assert game.fire() == "wall"
    assert b.hp == g.BOT_HP


def test_magazine_empties_then_reloads():
    game = open_room_game()
    game.yaw += math.pi                             # face the wall, away from the robot
    for _ in range(g.MAG_SIZE):
        game.fire_timer = 0
        game.fire()
    assert game.ammo == 0 and game.reload_timer > 0
    for _ in range(int(g.RELOAD_TIME * 60) + 2):
        game.step(1 / 60.0, {})
    assert game.ammo == g.MAG_SIZE


def test_robot_that_sees_the_player_shoots_and_can_win():
    game = open_room_game()
    for _ in range(60 * 120):
        game.step(1 / 60.0, {})
        if game.state != "play":
            break
    assert game.hp < g.PLAYER_HP
    assert game.state == "lost"


def test_restart_after_a_round_resets_everything():
    game = open_room_game()
    game.hp = 0
    game.state = "lost"
    game.step(1 / 60.0, {"restart": True})
    assert game.state == "play" and game.hp == g.PLAYER_HP and game.bots_alive() == 1


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_self_playing_rounds_always_end(seed):
    game = g.Game(seed=seed)
    t = 0.0
    while game.state == "play" and t < 300:
        game.step(1 / 60.0, g.autopilot(game))
        t += 1 / 60.0
    assert game.state in ("won", "lost")


def test_autopilot_wins_some_rounds():
    wins = 0
    for seed in range(10):
        game = g.Game(seed=seed)
        t = 0.0
        while game.state == "play" and t < 300:
            game.step(1 / 60.0, g.autopilot(game))
            t += 1 / 60.0
        wins += game.state == "won"
    assert wins >= 1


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
