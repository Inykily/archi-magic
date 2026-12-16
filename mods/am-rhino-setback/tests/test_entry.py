# -*- coding: utf-8 -*-
import os
import sys

import pytest

GAME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "game")


def test_load_parts_drops_stale_modules(entry):
    stale = object()
    sys.modules["am_setback_geom"] = stale
    entry.load_parts(GAME)
    assert sys.modules.get("am_setback_geom") is not stale


def test_load_parts_skips_missing_parts(entry, tmp_path):
    assert entry.load_parts(str(tmp_path)) == {}


def test_load_parts_registers_before_exec(entry, tmp_path):
    parts_dir = tmp_path / "parts"
    parts_dir.mkdir()
    (parts_dir / "geom.py").write_text("#! python3\nX = 1\n")
    (parts_dir / "species.py").write_text(
        "#! python3\nimport am_setback_geom as geom\nY = geom.X + 1\n")
    loaded = entry.load_parts(str(tmp_path))
    assert loaded["species"].Y == 2
    assert sys.modules["am_setback_geom"] is loaded["geom"]


def test_game_dir_needs_file(entry):
    with pytest.raises(RuntimeError):
        entry.game_dir({})
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "x.py")
    assert entry.game_dir({"__file__": p}) == os.path.dirname(p)


def test_constants(entry):
    assert entry.TITLE == "SETBACK"
    assert entry.RESULT_PREFIX == "AM_RESULT "
    assert entry.PART_ORDER[0] == "geom" and entry.PART_ORDER[-1] == "game"
    assert entry.INPUTS == {}


def _entry_source():
    path = os.path.join(GAME, "setback.py")
    with open(path, "r") as f:
        lines = f.read().splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


def test_frame_guard_records_error_and_requests_close(entry):
    result = {"ok": True}
    closes = []

    def boom():
        raise ValueError("x")

    guarded = entry.frame_guard(boom, result, lambda: closes.append(1))
    guarded()
    assert result["error"] == "ValueError: x"
    assert result["ok"] is False
    assert closes == [1]
    guarded()                                # a second failing tick does not close again
    assert closes == [1]


def test_frame_guard_passes_through(entry):
    result = {"ok": True}
    guarded = entry.frame_guard(lambda a: a + 1, result, lambda: None)
    assert guarded(1) == 2
    assert result == {"ok": True}


def test_entry_prints_only_through_result_prefix(entry):
    for line in _entry_source().splitlines():
        if "print(" in line:
            assert "print(RESULT_PREFIX +" in line, line


def test_result_keys_cover_the_spec(entry):
    keys = entry.result_keys()
    for key in ("measured_fps", "camera_restore_error", "doc_modified_before",
                "doc_modified_after", "conduit_enabled_after", "sticky_left",
                "timer_running_after", "fps_by_scale", "chunk_rebuilds", "states_seen",
                "auto_switches", "grid_size", "capture"):
        assert key in keys


def test_entry_never_requests_raytraced_or_target_update(entry):
    src = _entry_source()
    assert "Raytraced" not in src
    assert "SetViewProjection(" not in src or "SetViewProjection(saved" not in src
    for line in src.splitlines():
        if "SetViewProjection(" in line:
            assert ", True" not in line, line


def test_headless_main_prints_one_result_line():
    import json
    import subprocess
    import sys
    proc = subprocess.run([sys.executable, os.path.join(GAME, "setback.py")],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    assert len(lines) == 1
    assert lines[0].startswith("AM_RESULT ")
    data = json.loads(lines[0][len("AM_RESULT "):])
    for key in ("ok", "mode", "months", "health", "peak_population", "recruited",
                "scrapped", "states_seen"):
        assert key in data
    assert data["ok"] is True and data["mode"] == "headless"
    assert set(data["states_seen"]) == {"roaming", "attacking", "fleeing", "cornered",
                                        "fighting", "beaten"}
