"""Tests for Part 1 (CORE) of game/buildlings.py. They run without Rhino."""
import importlib.util
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location(
    "buildlings", os.path.join(HERE, "..", "game", "buildlings.py"))
B = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(B)


def test_cycle_is_one_ring_over_all_materials():
    seen, m = [], "steel"
    for _ in B.MATERIALS:
        seen.append(m)
        m = B.BEATS[m]
    assert m == "steel"
    assert sorted(seen) == sorted(B.MATERIALS)


@pytest.mark.parametrize("a,d,want", [
    ("steel", "timber", B.STRONG), ("timber", "steel", B.WEAK),
    ("concrete", "steel", B.STRONG), ("steel", "glass", 1.0), ("glass", "glass", 1.0),
])
def test_multiplier(a, d, want):
    assert B.multiplier(a, d) == want


def test_every_species_is_complete_and_drawable():
    assert len(B.SPECIES) >= 6
    used = set()
    for name, sp in B.SPECIES.items():
        assert len(sp["moves"]) == 2
        for mv in sp["moves"]:
            assert mv in B.MOVES
        used.add(sp["material"])
        lines, eyes = B.creature_wire(name)
        assert len(lines) >= 6 and len(eyes) == 2
        sl, se = B.screen_wire(name, 100, 50, 200, 150)
        for pl in sl:
            for x, y in pl:
                assert 95 <= x <= 305 and 45 <= y <= 205
    assert used == set(B.MATERIALS)


def test_option_keys_are_valid_rhino_option_names():
    g = B.Game(1)
    for a in g.actions():
        assert a.key.isalnum() and a.key[0].isalpha()
    assert B.key_for("Moment Slam") == "MomentSlam"


def test_strong_hit_beats_weak_hit():
    att = B.Mon("Cantilevix")
    timber, concrete = B.Mon("Glulamb"), B.Mon("Slabbit")
    concrete.df = timber.df
    assert B.damage(att, timber, "Moment Slam", 1.0) > B.damage(att, concrete, "Moment Slam", 1.0)


def test_brace_reduces_damage():
    att, d = B.Mon("Cantilevix"), B.Mon("Brickard")
    base = B.damage(att, d, "Moment Slam", 1.0)
    d.brace = 2
    assert B.damage(att, d, "Moment Slam", 1.0) < base


def test_commission_chance_rises_as_hp_falls():
    m = B.Mon("Trussel")
    full = B.commission_chance(m)
    m.hp = 1
    assert B.commission_chance(m) > full


def test_rival_needs_a_full_portfolio():
    g = B.Game(3)
    g.apply("starter:Brickard")
    g.pos = (B.SITE[1].index("R") - 1, 1)
    g.apply("go:east")
    assert g.mode == "map" and g.pos != g._find("R")
    assert "portfolio of 3" in g.log[-1]


def test_walls_block():
    g = B.Game(3)
    g.apply("starter:Brickard")
    x, y = g.pos
    g.pos = (1, 1)
    g.apply("go:north")
    assert g.pos == (1, 1)


def test_capture_into_full_party_asks_to_replace():
    g = B.Game(5)
    g.apply("starter:Glulamb")
    g.party += [B.Mon("Slabbit"), B.Mon("Joistle")]
    g._start_battle("wild", [B.Mon("Trussel")])
    g._caught(g.enemy)
    assert g.mode == "replace"
    g.apply("replace:1")
    assert [m.species for m in g.party] == ["Glulamb", "Trussel", "Joistle"]
    assert g.mode == "map"


def test_full_defeat_sends_you_to_the_office_healed():
    g = B.Game(5)
    g.apply("starter:Glulamb")
    g._start_battle("wild", [B.Mon("Cantilevix")])
    g.me.hp = 0
    g._after_exchange()
    assert g.mode == "map" and g.pos == g.office and g.me.hp == g.me.max_hp


@pytest.mark.parametrize("seed", range(12))
def test_autoplay_finishes_without_errors(seed):
    g = B.autoplay(seed)
    assert len(g.party) >= 1
    assert g.mode in ("end", "map", "battle", "faint_swap", "swap", "replace")


def test_autoplay_can_win():
    assert any(B.autoplay(s).won for s in range(12))


def test_core_has_no_rhino_import_at_module_level():
    assert "Rhino" not in B.__dict__ and "scriptcontext" not in B.__dict__


def test_file_is_ascii():
    with open(os.path.join(HERE, "..", "game", "buildlings.py"), "rb") as f:
        f.read().decode("ascii")


# ---- panel layout: nothing is cut off in a narrow view ----------------------------------------

VIEWS = [(w, h) for w in range(600, 1921, 40) for h in (int(w * 0.6), int(w * 0.75), 1080)]


@pytest.mark.parametrize("w,h", VIEWS + [(615, 360), (615, 420), (1920, 1080)])
def test_panel_fits_inside_the_view(w, h):
    left, top, s = B.panel_layout(w, h)
    assert 0 < s <= 1.0
    assert left >= B.PANEL_MARGIN - 1e-9 and top >= B.PANEL_MARGIN - 1e-9
    assert left + B.PANEL_W * s <= w - B.PANEL_MARGIN + 1e-9
    assert top + B.PANEL_H * s <= h - B.PANEL_MARGIN + 1e-9


def test_panel_keeps_full_size_and_centres_in_a_big_view():
    left, top, s = B.panel_layout(1920, 1080)
    assert s == 1.0
    assert (left, top) == ((1920 - B.PANEL_W) / 2.0, (1080 - B.PANEL_H) / 2.0)


def test_panel_scales_down_at_the_reported_615_px_width():
    left, top, s = B.panel_layout(615, 420)
    assert s < 1.0
    assert left + B.PANEL_W * s <= 615 - B.PANEL_MARGIN


def _battle_texts(seeds=range(20)):
    """Play random games and collect every battle option label and log line."""
    options, logs = set(), set()
    for seed in seeds:
        g = B.Game(seed)
        g.apply("starter:Glulamb")
        for _ in range(3000):
            if g.over:
                break
            acts = [a for a in g.actions() if a.id != "quit"]
            if g.mode in ("battle", "swap", "faint_swap"):
                options.update("%s   %s" % (a.key, a.label.split("  ", 1)[-1]) for a in acts)
            logs.update(g.log[-4:])
            g.apply(g.rng.choice([a.id for a in acts]))
    return options, logs


OPTIONS, LOGS = _battle_texts()


@pytest.mark.parametrize("w", range(600, 1921, 40))
def test_scaled_option_list_stays_inside_the_panel(w):
    left, top, s = B.panel_layout(w, int(w * 0.6))
    px = B.text_px(11, s)
    assert px <= 11 * s  # text never grows out of its scaled place
    right = (B.PANEL_W - 18) * s
    for label in OPTIONS:
        assert B.OPTIONS_X * s + B.text_width(label, px) <= right, label


def test_battle_log_wraps_left_of_the_option_list():
    assert OPTIONS and LOGS
    longest = max(LOGS, key=len)
    assert B.LOG_X + B.text_width(longest, 12) > B.OPTIONS_X  # the case that overlapped
    for mode in ("battle", "map"):
        rows, top = B.log_rows(mode, [longest, longest, longest, longest])
        limit = B.OPTIONS_X - 20 if mode == "battle" else B.PANEL_W - 18
        assert rows
        for line, _ in rows:
            assert B.LOG_X + B.text_width(line, 12) <= limit, line
        assert top + 20 * (len(rows) - 1) + 12 < B.PANEL_H - 30  # above the footer line


def test_wrap_lines_keeps_every_word_and_marks_the_newest_message():
    rows = B.wrap_lines(["one two three", "four five six seven"], 9, 10)
    assert " ".join(r[0] for r in rows).split() == "one two three four five six seven".split()
    assert [r[1] for r in rows] == [False, False, True, True]
    assert all(len(r[0]) <= 9 for r in rows)
    assert B.wrap_lines(["abcdefghij"], 4, 10) == [("abcd", True), ("efgh", True), ("ij", True)]
    assert len(B.wrap_lines(["a b c d e f"], 1, 3)) == 3
