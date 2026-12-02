"""Tests for Part 1 (CORE) of rhino/buildlings.py. They run without Rhino."""
import importlib.util
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location(
    "buildlings", os.path.join(HERE, "..", "rhino", "buildlings.py"))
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
    with open(os.path.join(HERE, "..", "rhino", "buildlings.py"), "rb") as f:
        f.read().decode("ascii")
