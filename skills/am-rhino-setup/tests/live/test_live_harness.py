"""Offline tests for the opt-in live Rhino harness (issue #381). No Rhino needed; run on Linux too."""
import importlib.util
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("run_live", os.path.join(HERE, "run_live.py"))
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)


def run_cli(*args, **env):
    e = {k: v for k, v in os.environ.items() if k not in ("AM_RHINO_LIVE", "RHINO_EXE")}
    e.update(env)
    return subprocess.run([sys.executable, os.path.join(HERE, "run_live.py")] + list(args),
                          capture_output=True, text=True, env=e)


def test_not_opted_in_skips_with_exit_0():
    r = run_cli()
    assert r.returncode == 0
    assert r.stdout.startswith("skipped:") and "opt-in" in r.stdout


def test_opted_in_but_no_rhino_skips_with_exit_0():
    with tempfile.TemporaryDirectory() as empty:
        r = run_cli("--run", ProgramFiles=empty, ProgramW6432=empty, RHINO_EXE=os.path.join(empty, "none.exe"))
    assert r.returncode == 0
    assert "skipped: Rhino not found" in r.stdout


def test_env_var_opts_in():
    assert live.opted_in([], {"AM_RHINO_LIVE": "1"})
    assert live.opted_in(["--run"], {})
    assert not live.opted_in([], {"AM_RHINO_LIVE": "0"})


def test_find_rhino_prefers_9_then_8():
    with tempfile.TemporaryDirectory() as root:
        for v in ("Rhino 8", "Rhino 9"):
            d = os.path.join(root, v, "System")
            os.makedirs(d)
            open(os.path.join(d, "Rhino.exe"), "w").close()
        assert "Rhino 9" in live.find_rhino_exe({"ProgramFiles": root})
        os.remove(os.path.join(root, "Rhino 9", "System", "Rhino.exe"))
        assert "Rhino 8" in live.find_rhino_exe({"ProgramFiles": root})
        os.remove(os.path.join(root, "Rhino 8", "System", "Rhino.exe"))
        assert live.find_rhino_exe({"ProgramFiles": root}) is None


def test_make_script_sets_out_base_for_probe_and_template():
    with tempfile.TemporaryDirectory() as d:
        for src in (live.PROBE, live.TEMPLATE):
            dest = live.make_script(src, os.path.join(d, "x"), os.path.join(d, "x.py"))
            with open(dest, encoding="utf-8") as f:
                assert 'OUT_BASE = r"%s"' % os.path.join(d, "x") in f.read()


def test_command_runs_both_scripts_and_exits():
    cmd = live.build_command(r"C:\R\Rhino.exe", [r"C:\w\a.py", r"C:\w\b.py"])
    assert "/notemplate" in cmd and cmd.endswith('_-Exit"')
    assert cmd.count("-_RunPythonScript") == 2


def test_evaluate_rows():
    ok = {"checks": [{"name": "a", "ok": True, "detail": "x"}]}
    rows = live.evaluate(ok, {"document": "(unsaved)", "objects": 0})
    assert [r[1] for r in rows] == ["PASS", "PASS"]
    rows = live.evaluate({"checks": [{"name": "a", "ok": False, "detail": "x"}]}, {"document": "d", "objects": 5})
    assert [r[1] for r in rows] == ["FAIL", "FAIL"]
    assert [r[1] for r in live.evaluate(None, None)] == ["FAIL", "FAIL"]


def test_probe_checks_with_fake_rhino():
    pspec = importlib.util.spec_from_file_location("probe_checks", live.PROBE)
    probe = importlib.util.module_from_spec(pspec)
    pspec.loader.exec_module(probe)

    class Fake(object):
        pass

    rhino = Fake()
    rhino.RhinoApp = Fake()
    rhino.RhinoApp.Version = "8.12.0.0"
    doc = Fake()
    doc.Path = None
    doc.Objects = Fake()
    doc.Objects.Count = 0
    doc.Layers = Fake()
    doc.Layers.Count = 1
    doc.ModelUnitSystem = "Millimeters"
    assert all(c["ok"] for c in probe.run_checks(rhino, doc))
    doc.Path = "C:/x/user.3dm"
    doc.Objects.Count = 2
    bad = {c["name"] for c in probe.run_checks(rhino, doc) if not c["ok"]}
    assert bad == {"document_is_new_and_unsaved", "document_is_empty"}
