"""Draw plan, SVG preview and verify for the accessibility drawing step. No Revit needed."""
import copy
import json
import re
import sys
import xml.dom.minidom
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parents[1] / "scripts"
FIXTURES = Path(__file__).parent / "fixtures"
sys.path.insert(0, str(SCRIPTS))

import accessibility_checks as chk  # noqa: E402
import draw_plan as dp  # noqa: E402


@pytest.fixture()
def read():
    return json.loads((FIXTURES / "plan_geometry.json").read_text(encoding="utf-8"))


@pytest.fixture()
def checks(read):
    return chk.run_checks(read, chk.load_config(), "Level 1", ["101"])


def choices(**extra):
    base = {"plan_view_id": 500, "level": "Level 1", "parts": ["route", "clearance", "symbols", "legend"],
            "route_line_style": "Route", "clearance_line_style": "Clear", "clearance_fail_line_style": "Clear Fail",
            "symbol_family": "Access Symbol", "symbol_type": "Standard", "symbol_room_regex": "office",
            "legend_view_id": 600, "legend_text_type": "Note", "entrance_doors": ["4"]}
    base.update(extra)
    return base


def kinds(plan):
    return sorted(set(i["kind"] for i in plan["items"]))


def test_checks_json_carries_the_geometry_the_plan_needs(checks):
    row = [r for r in checks["door_clearances"] if r["id"] == 1][0]
    assert len(row["pull"]["corners"]) == 4 and len(row["push"]["corners"]) == 4
    reached = [r for r in checks["routes"] if r["status"] == "REACHABLE"]
    assert reached and all(r["steps"] and r["path_ids"] for r in reached)
    assert reached[0]["steps"][0]["door_id"] is not None


def test_plan_has_every_selected_kind_with_stable_keys(read, checks):
    plan = dp.build_plan(read, checks, choices(draw_fail_boxes=True))
    assert kinds(plan) == ["clearance_box", "legend_entry", "route_line", "symbol"]
    keys = [i["key"] for i in plan["items"]]
    assert len(keys) == len(set(keys))
    assert "route:1-2:1" in keys and "route:entry:4:1" in keys
    assert "clear:1:pull" in keys and "clear:1:push" in keys
    assert "symbol:door:4" in keys and "symbol:room:3" in keys
    assert "legend:route" in keys and "legend:symbol" in keys
    again = dp.build_plan(read, checks, choices(draw_fail_boxes=True))
    assert [i["key"] for i in again["items"]] == keys and again["plan_sha256"] == plan["plan_sha256"]


def test_route_follows_the_path_through_the_door_locations(read, checks):
    plan = dp.build_plan(read, checks, choices(parts=["route"]))
    item = [i for i in plan["items"] if i["key"] == "route:1-2:1"][0]
    assert item["points"][1] == [20.0, 2.0]           # door D1 location
    assert item["style"] == "Route"
    entry = [i for i in plan["items"] if i["key"] == "route:entry:4:1"][0]
    assert entry["points"][0] == [0.0, 6.0]           # entrance door D4, then the start room point


def test_clearance_box_reuses_the_rectangle_of_the_check(read, checks):
    plan = dp.build_plan(read, checks, choices(parts=["clearance"], clearance_doors="all", draw_fail_boxes=True))
    row = [r for r in checks["door_clearances"] if r["id"] == 1][0]
    item = [i for i in plan["items"] if i["key"] == "clear:1:pull"][0]
    assert item["loop"] == row["pull"]["corners"]
    assert item["status"] == row["pull"]["status"]
    a, b = item["loop"][0], item["loop"][1]
    width = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
    cfg = chk.load_config()
    assert abs(width - (36 + cfg["pull_side_latch_extension_in"]) / 12.0) < 0.01


def test_fail_boxes_use_the_fail_style(read, checks):
    plan = dp.build_plan(read, checks, choices(parts=["clearance"], clearance_doors="all", draw_fail_boxes=True))
    fails = [i for i in plan["items"] if i["status"] == "FAIL"]
    passes = [i for i in plan["items"] if i["status"] == "PASS"]
    assert fails and passes
    assert all(i["style"] == "Clear Fail" for i in fails) and all(i["style"] == "Clear" for i in passes)
    assert plan["styles"]["clearance_fail_line"] == "Clear Fail"


def test_fail_boxes_are_skipped_by_default(read, checks):
    plan = dp.build_plan(read, checks, choices(parts=["clearance"], clearance_doors="all"))
    assert plan["items"] and all(i["status"] == "PASS" for i in plan["items"])
    assert set(i["style"] for i in plan["items"]) == {"Clear"}
    every = dp.build_plan(read, checks, choices(parts=["clearance"], clearance_doors="all", draw_fail_boxes=True))
    fails = [i["key"] for i in every["items"] if i["status"] == "FAIL"]
    assert fails
    why = dict((s["what"], s["reason"]) for s in plan["skipped"])
    for key in fails:
        assert why[key] == "FAIL; draw_fail_boxes is false (the report lists it)"
    assert plan["draw_fail_boxes"] is False and plan["styles"]["clearance_fail_line"] is None
    assert len(plan["items"]) + len(fails) == len(every["items"])


def test_fail_boxes_need_their_own_style(read, checks):
    with pytest.raises(dp.DrawError, match="must differ"):
        dp.build_plan(read, checks, choices(parts=["clearance"], draw_fail_boxes=True,
                                            clearance_fail_line_style="Clear"))
    with pytest.raises(dp.DrawError, match="clearance_fail_line_style"):
        dp.build_plan(read, checks, choices(parts=["clearance"], draw_fail_boxes=True,
                                            clearance_fail_line_style=None))
    with pytest.raises(dp.DrawError, match="draw_fail_boxes"):
        dp.build_plan(read, checks, choices(parts=["clearance"], draw_fail_boxes="yes"))
    # not needed when no clearance box is drawn
    dp.build_plan(read, checks, choices(parts=["route"], draw_fail_boxes=True, clearance_fail_line_style=None))


def test_only_selected_parts_are_drawn(read, checks):
    plan = dp.build_plan(read, checks, choices(parts=["symbols"], symbol_room_regex=None))
    assert kinds(plan) == ["symbol"]
    assert [i["key"] for i in plan["items"]] == ["symbol:door:4"]
    only_route = dp.build_plan(read, checks, choices(parts=["route"]))
    assert kinds(only_route) == ["route_line"]
    assert only_route["legend_view"] is None


def test_clearance_doors_route_or_all(read, checks):
    few = copy.deepcopy(checks)
    few["routes"] = [r for r in few["routes"] if r["number"] == "102"]   # only the corridor is reached
    on_route = dp.build_plan(read, few, choices(parts=["clearance"]))
    every = dp.build_plan(read, checks, choices(parts=["clearance"], clearance_doors="all"))
    assert 0 < len(on_route["items"]) < len(every["items"])
    pull_only = dp.build_plan(read, few, choices(parts=["clearance"], clearance_sides=["pull"]))
    assert all(i["side"] == "pull" for i in pull_only["items"])


def test_legend_lists_only_drawn_kinds(read, checks):
    plan = dp.build_plan(read, checks, choices(parts=["route", "legend"]))
    assert [i["key"] for i in plan["items"] if i["kind"] == "legend_entry"] == ["legend:route"]
    both = dp.build_plan(read, checks, choices(parts=["clearance", "legend"], clearance_doors="all",
                                               draw_fail_boxes=True))
    assert {"legend:clear_pass", "legend:clear_fail"} <= set(i["key"] for i in both["items"])
    passes_only = dp.build_plan(read, checks, choices(parts=["clearance", "legend"], clearance_doors="all"))
    legend_keys = [i["key"] for i in passes_only["items"] if i["kind"] == "legend_entry"]
    assert legend_keys == ["legend:clear"]
    lone = dp.build_plan(read, checks, choices(parts=["legend"]))
    assert not lone["items"] and any(s["what"] == "legend" for s in lone["skipped"])


def test_counts_table_by_kind(read, checks):
    plan = dp.build_plan(read, checks, choices())
    text = dp.format_counts(plan)
    assert "| route_line |" in text and "| clearance_box |" in text and "| total |" in text
    assert plan["counts"]["clearance_box"]["elements"] == 4 * plan["counts"]["clearance_box"]["items"]


def test_missing_choices_stop_with_a_message(read, checks):
    with pytest.raises(dp.DrawError, match="route_line_style"):
        dp.build_plan(read, checks, choices(route_line_style=""))
    with pytest.raises(dp.DrawError, match="legend_view_id"):
        dp.build_plan(read, checks, choices(legend_view_id=None))
    with pytest.raises(dp.DrawError, match="unknown part"):
        dp.build_plan(read, checks, choices(parts=["fills"]))
    with pytest.raises(dp.DrawError, match="level"):
        dp.build_plan(read, checks, choices(level="Level 2"))


def test_route_through_a_lift_is_skipped_not_drawn(read):
    both = chk.run_checks(read, chk.load_config(), ["Level 1", "Level 2"], ["101"],
                          user_links=["E1@Level 1=E1@Level 2"])
    plan = dp.build_plan(read, both, choices(parts=["route"], level="Level 1"))
    assert all(i["key"].startswith("route:") for i in plan["items"])
    assert all(len(i["points"]) >= 2 for i in plan["items"])


def test_svg_has_the_expected_elements(read, checks):
    plan = dp.build_plan(read, checks, choices(clearance_doors="all", draw_fail_boxes=True))
    svg = dp.render_svg(plan, read)
    xml.dom.minidom.parseString(svg)
    assert svg.count("data-room=") >= 4
    assert svg.count('stroke="#1f4e9c" stroke-width="3"') == plan["counts"]["route_line"]["items"]
    assert 'data-status="PASS"' in svg and 'data-status="FAIL"' in svg
    assert 'stroke="#c0392b" stroke-width="2" stroke-dasharray="6,3"' in svg   # FAIL boxes are dashed red
    assert svg.count("<circle") == plan["counts"]["symbol"]["items"]
    assert 'id="scalebar"' in svg and " ft</text>" in svg
    default = dp.render_svg(dp.build_plan(read, checks, choices(clearance_doors="all")), read)
    assert 'data-status="FAIL"' not in default and "does not fit" not in default


# ---------------------------------------------------------------------------
# entrance doors: candidates, then the user confirms
# ---------------------------------------------------------------------------

def entrance_items(plan):
    return [i["key"] for i in plan["items"]
            if i["key"].startswith("route:entry:") or i["key"].startswith("symbol:door:")]


def test_candidates_are_listed_and_the_plan_is_unconfirmed(read, checks):
    plan = dp.build_plan(read, checks, choices(entrance_doors=None))
    assert plan["entrance_confirmed"] is False and plan["entrance_doors"] is None
    assert plan["entrance_candidates"] == [{"id": "4", "mark": "D4", "inside_room": "101 ENTRY LOBBY",
                                            "width_status": "PASS"}]
    assert entrance_items(plan) == ["route:entry:4:1", "symbol:door:4"]      # for the preview
    text = dp.format_counts(plan)
    assert "NOT CONFIRMED" in text and "door 4 (mark D4)" in text and "entrance_doors" in text


def test_a_confirmed_list_by_id_or_by_mark(read, checks):
    by_id = dp.build_plan(read, checks, choices(entrance_doors=[4]))
    by_mark = dp.build_plan(read, checks, choices(entrance_doors=["D4"]))
    assert by_id["entrance_confirmed"] is True and by_id["entrance_doors"] == ["4"]
    assert entrance_items(by_id) == entrance_items(by_mark) == ["route:entry:4:1", "symbol:door:4"]
    assert by_id["warnings"] == [] and "NOT CONFIRMED" not in dp.format_counts(by_id)
    assert by_id["plan_sha256"] == by_mark["plan_sha256"]


def test_a_door_that_is_not_a_candidate_is_allowed_with_a_warning(read, checks):
    plan = dp.build_plan(read, checks, choices(entrance_doors=["4", "D1"], parts=["route", "symbols"]))
    assert "route:entry:1:1" in entrance_items(plan) and "symbol:door:1" in entrance_items(plan)
    assert len(plan["warnings"]) == 1 and "Door 1 (D1)" in plan["warnings"][0]
    assert "Warning:" in dp.format_counts(plan)


def test_an_empty_list_means_no_entrance(read, checks):
    plan = dp.build_plan(read, checks, choices(entrance_doors=[]))
    assert plan["entrance_confirmed"] is True and plan["entrance_doors"] == []
    assert entrance_items(plan) == []
    assert "route:1-2:1" in [i["key"] for i in plan["items"]]          # the other routes stay
    assert "NOT CONFIRMED" not in dp.format_counts(plan)


def test_a_bad_entrance_list_stops(read, checks):
    with pytest.raises(dp.DrawError, match="no door with id or mark 99"):
        dp.build_plan(read, checks, choices(entrance_doors=["99"]))
    with pytest.raises(dp.DrawError, match="does not touch a start room"):
        dp.build_plan(read, checks, choices(entrance_doors=["3"]))
    with pytest.raises(dp.DrawError, match="list of door ids or marks"):
        dp.build_plan(read, checks, choices(entrance_doors="4"))
    twin = copy.deepcopy(read)
    twin["doors"][0]["mark"] = "D4"
    with pytest.raises(dp.DrawError, match="matches 2 doors"):
        dp.build_plan(twin, chk.run_checks(twin, chk.load_config(), "Level 1", ["101"]),
                      choices(entrance_doors=["D4"]))


def test_a_door_that_fails_the_width_check_is_refused(read):
    narrow = copy.deepcopy(read)
    narrow["doors"][3]["width_in"] = 20.0
    result = chk.run_checks(narrow, chk.load_config(), "Level 1", ["101"])
    with pytest.raises(dp.DrawError, match=r"door 4 \(D4\) does not pass the width check"):
        dp.build_plan(narrow, result, choices(entrance_doors=["D4"]))
    plan = dp.build_plan(narrow, result, choices(entrance_doors=None))     # no candidate any more
    assert plan["entrance_candidates"] == [] and "no entrance candidate" in dp.format_counts(plan)


def test_command_line_writes_plan_and_svg(read, checks, tmp_path, capsys):
    paths = {}
    for name, data in (("read", read), ("checks", checks), ("choices", choices())):
        paths[name] = tmp_path / (name + ".json")
        paths[name].write_text(json.dumps(data), encoding="utf-8")
    assert dp.main(["plan", "--read", str(paths["read"]), "--checks", str(paths["checks"]),
                    "--choices", str(paths["choices"]), "--out", str(tmp_path / "plan.json")]) == 0
    assert "| total |" in capsys.readouterr().out
    assert dp.main(["svg", "--plan", str(tmp_path / "plan.json"), "--read", str(paths["read"]),
                    "--out", str(tmp_path / "plan.svg")]) == 0
    assert (tmp_path / "plan.svg").read_text(encoding="utf-8").startswith("<svg")
    assert dp.main(["plan", "--read", str(paths["read"]), "--checks", str(paths["checks"]),
                    "--choices", str(tmp_path / "missing.json"), "--out", str(tmp_path / "x.json")]) == 2


# ---------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------

def record(run_id, mode, decision, status="ok", approval=None, added=(), result=None, modified=()):
    return {"run_id": run_id, "mode": mode, "decision": decision, "status": status, "approval": approval,
            "exit_code": 0, "result_truncated": False, "error": None, "failures": [], "dialogs": [],
            "blocked": None, "warnings": [], "unclosed_documents": [],
            "changes": {"other_documents": [], "added_count": len(added), "modified_count": len(modified),
                        "deleted_count": 0, "added_ids": list(added), "modified_ids": list(modified)},
            "result": result}


def made_up(plan, first_id=1000):
    """A receipt and a read-back that match the plan, the way the apply script would write them."""
    created, rows, n = [], [], first_id
    scale = 48.0
    for item in plan["items"]:
        ids = []
        for exp in dp._expected_rows(item, plan, scale):
            n += 1
            ids.append(n)
            rows.append({"id": n, "exists": True, "class": exp["class"], "view_id": exp["view_id"],
                         "key": item["key"], "style": exp["style"], "text": exp.get("text"),
                         "xy": exp["pts"], "uv": exp["pts"]})
        view = item.get("view_id") or plan["view"]["id"]
        created.append({"key": item["key"], "kind": item["kind"], "view_id": view, "ids": ids})
    receipt = {"kind": "accessibility-draw-receipt", "plan_sha256": plan["plan_sha256"],
               "document": plan["document"], "created": created, "activated": [], "legend_scale": scale}
    return receipt, rows


def pack(receipt):
    return {"status": "ok", "receipt_json": json.dumps(receipt)}


def records(plan, receipt, rows, extra_added=(), modified=()):
    ids = [i for c in receipt["created"] for i in c["ids"]]
    dry = record("r1", "dry_run", "rolled_back", added=ids, result=pack(copy.deepcopy(receipt)))
    real = record("r2", "modify", "committed", approval="user", added=ids + list(extra_added),
                  result=pack(receipt), modified=modified)
    fresh = record("r3", "query", "rolled_back", result={
        "status": "ok", "verification_json": json.dumps({"kind": "accessibility-draw-readback", "rows": rows})})
    return dry, real, fresh


@pytest.fixture()
def plan(read, checks):
    return dp.build_plan(read, checks, choices())


def test_verify_passes_on_a_matching_run(plan):
    receipt, rows = made_up(plan)
    result = dp.verify_outcome(plan, *records(plan, receipt, rows))
    assert result["keys"] == len(plan["items"]) and result["checked"] == result["elements"]


def test_verify_catches_a_missing_key(plan):
    receipt, rows = made_up(plan)
    receipt["created"].pop(0)
    with pytest.raises(dp.DrawError, match="misses key"):
        dp.verify_outcome(plan, *records(plan, receipt, rows))


def test_verify_catches_a_double_key(plan):
    receipt, rows = made_up(plan)
    receipt["created"].append(copy.deepcopy(receipt["created"][0]))
    with pytest.raises(dp.DrawError, match="twice"):
        dp.verify_outcome(plan, *records(plan, receipt, rows))


def test_verify_catches_a_wrong_element_count(plan):
    receipt, rows = made_up(plan)
    receipt["created"][0]["ids"].pop()
    with pytest.raises(dp.DrawError, match="expects"):
        dp.verify_outcome(plan, *records(plan, receipt, rows))


def test_verify_catches_an_extra_change(plan):
    receipt, rows = made_up(plan)
    with pytest.raises(dp.DrawError, match="added elements differ"):
        dp.verify_outcome(plan, *records(plan, receipt, rows, extra_added=[999999]))
    with pytest.raises(dp.DrawError, match="existing element was modified"):
        dp.verify_outcome(plan, *records(plan, receipt, rows, modified=[7]))


def test_verify_catches_a_key_that_is_not_in_the_plan(plan):
    receipt, rows = made_up(plan)
    receipt["created"].append({"key": "route:99-98:1", "kind": "route_line", "view_id": 500, "ids": [5]})
    with pytest.raises(dp.DrawError, match="not in the plan"):
        dp.verify_outcome(plan, *records(plan, receipt, rows))


def test_verify_catches_geometry_style_and_missing_elements(plan):
    receipt, rows = made_up(plan)
    bad = copy.deepcopy(rows)
    bad[0]["xy"] = [[p[0] + 1.0, p[1]] for p in bad[0]["xy"]]
    with pytest.raises(dp.DrawError, match="no drawn element matches"):
        dp.verify_outcome(plan, *records(plan, receipt, bad))
    bad = copy.deepcopy(rows)
    bad[1]["style"] = "Other"
    with pytest.raises(dp.DrawError, match="no drawn element matches"):
        dp.verify_outcome(plan, *records(plan, receipt, bad))
    with pytest.raises(dp.DrawError, match="not in the model"):
        dp.verify_outcome(plan, *records(plan, receipt, rows[1:]))


def test_verify_rejects_a_dry_run_response_and_a_changed_plan(plan):
    receipt, rows = made_up(plan)
    dry, real, fresh = records(plan, receipt, rows)
    dry["mode"] = "modify"
    with pytest.raises(dp.DrawError, match="full pyRevit record"):
        dp.verify_outcome(plan, dry, real, fresh)
    dry, real, fresh = records(plan, receipt, rows)
    real["failures"] = [{"severity": "Error"}]
    with pytest.raises(dp.DrawError, match="full pyRevit record"):
        dp.verify_outcome(plan, dry, real, fresh)
    tampered = copy.deepcopy(plan)
    tampered["items"][0]["style"] = "Other"
    with pytest.raises(dp.DrawError, match="digest"):
        dp.verify_outcome(tampered, *records(plan, receipt, rows))


def test_verify_after_discard_needs_an_empty_model(plan):
    receipt, rows = made_up(plan)
    dry, real, fresh = records(plan, receipt, rows)
    real.update(decision="discarded", status="rejected", approval="user")
    gone = [dict(r, exists=False) for r in rows]
    fresh["result"]["verification_json"] = json.dumps({"kind": "accessibility-draw-readback", "rows": gone})
    assert dp.verify_outcome(plan, dry, real, fresh, "discarded")["outcome"] == "discarded"
    fresh["result"]["verification_json"] = json.dumps({"kind": "accessibility-draw-readback", "rows": rows})
    with pytest.raises(dp.DrawError, match="still exist"):
        dp.verify_outcome(plan, dry, real, fresh, "discarded")


def test_scripts_have_no_f_strings_no_bare_open_and_only_ascii():
    for name in ("draw_plan.py", "apply_accessibility_graphics.py", "read_drawn_graphics.py"):
        source = (SCRIPTS / name).read_text(encoding="utf-8")
        assert re.search(r"(?<![A-Za-z0-9_])[fF][rR]?[\"']", source) is None, name
        assert all(ord(c) < 128 for c in source), name
        for line in source.splitlines():
            if re.search(r"(^|[^\w.])((io|codecs)\.)?open\(", line) and not line.strip().startswith(("#", "with")):
                raise AssertionError("%s: open() without with: %s" % (name, line))
