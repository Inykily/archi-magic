"""Offline tests for marketplace.json pinned-version labels and scripts/check-upstream.ps1.

Run: python3 -m pytest -q scripts/tests/test_pinned_versions.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
CHECK_UPSTREAM = ROOT / "scripts" / "check-upstream.ps1"
PINNED_LIB = ROOT / "scripts" / "lib" / "pinned-version.ps1"

PIN_RE = re.compile(r"\bPinned\s+to(?:\s+([^\s,;()]+))?", re.IGNORECASE)
SEMVER_RE = re.compile(r"^v([0-9]+(?:\.[0-9]+)*(?:-[0-9A-Za-z.-]+)?)$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def find_ps():
    if sys.platform == "win32":
        return shutil.which("powershell") or shutil.which("pwsh")
    return shutil.which("pwsh")


def ps_cmd(exe):
    if Path(exe).stem.lower() == "powershell":
        return [exe, "-NoProfile", "-ExecutionPolicy", "Bypass"]
    return [exe, "-NoProfile"]


# --- offline marketplace.json invariants --------------------------------------

def test_marketplace_external_pins_are_well_formed():
    data = json.loads(MARKETPLACE.read_text(encoding="utf-8"))
    external = 0
    labeled = {}
    for entry in data["plugins"]:
        src = entry["source"]
        desc = entry.get("description", "")
        m = PIN_RE.search(desc)
        if isinstance(src, str):
            assert m is None, f"local plugin {entry['name']} must not carry a 'Pinned to' label"
            continue
        external += 1
        sha = src.get("sha", "")
        assert SHA_RE.match(sha), f"external plugin {entry['name']} sha is not 40-char lowercase hex: {sha!r}"
        assert str(src.get("url", "")).startswith("https://github.com/"), (
            f"external plugin {entry['name']} must use an https://github.com/ url"
        )
        if m:
            raw = (m.group(1) or "").rstrip(".")
            vm = SEMVER_RE.match(raw)
            assert vm, f"external plugin {entry['name']} has invalid pinned label: {raw!r}"
            labeled[entry["name"]] = vm.group(1)
    assert external >= 2
    assert "superpowers" in labeled and "frontend-design" in labeled


# --- PowerShell helper & check-upstream.ps1 end-to-end (stubbed gh) -----------

def make_fake_gh(tmp_path, responses):
    """Create a cross-platform gh shim backed by a JSON response table (no network)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    resp_file = tmp_path / "gh_responses.json"
    resp_file.write_text(json.dumps(responses), encoding="utf-8")

    stub_py = tmp_path / "gh_stub.py"
    stub_py.write_text(
        "import json, sys\n"
        "data = json.load(open(sys.argv[1], encoding='utf-8'))\n"
        "args = sys.argv[2:]\n"
        "if len(args) >= 2 and args[0] == 'api':\n"
        "    endpoint = args[1]\n"
        "    jq = args[args.index('--jq') + 1] if '--jq' in args else None\n"
        "    fields = [args[i + 1] for i, a in enumerate(args) if a in ('-f', '-F')]\n"
        "    if fields:\n"
        "        endpoint += '?' + '&'.join(fields)\n"
        "    entry = data.get(endpoint)\n"
        "    if entry is None:\n"
        "        sys.exit(1)\n"
        "    if jq == '.sha' and isinstance(entry, dict) and 'sha' in entry:\n"
        "        print(entry['sha'])\n"
        "    elif isinstance(entry, str):\n"
        "        print(entry)\n"
        "    else:\n"
        "        print(json.dumps(entry))\n"
        "    sys.exit(0)\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )

    if sys.platform == "win32":
        shim = bin_dir / "gh.cmd"
        shim.write_text(
            f'@echo off\r\n"{sys.executable}" "{stub_py}" "{resp_file}" %*\r\n',
            encoding="ascii",
        )
    else:
        shim = bin_dir / "gh"
        shim.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" "{stub_py}" "{resp_file}" "$@"\n',
            encoding="ascii",
        )
        shim.chmod(0o755)
    return str(bin_dir)


def make_fixture_root(tmp_path, plugins):
    root = tmp_path / "repo"
    (root / ".claude-plugin").mkdir(parents=True)
    (root / "scripts").mkdir(parents=True)
    (root / ".claude-plugin" / "marketplace.json").write_text(
        json.dumps({"name": "fixture", "plugins": plugins}), encoding="utf-8"
    )
    (root / "scripts" / "check-skills.ps1").write_text("exit 0\n", encoding="ascii")
    return root


def run_check_upstream(tmp_path, plugins, responses):
    ps = find_ps()
    if not ps:
        pytest.skip("PowerShell is not installed")
    root = make_fixture_root(tmp_path, plugins)
    bin_dir = make_fake_gh(tmp_path, responses)
    att_file = tmp_path / "attention.txt"
    env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ.get("PATH", ""))
    p = subprocess.run(
        ps_cmd(ps) + ["-File", str(CHECK_UPSTREAM), "-Root", str(root), "-AttentionFile", str(att_file)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert p.returncode == 0, p.stderr
    return p.stdout, int(att_file.read_text(encoding="ascii").strip())


SHA1 = "1111111111111111111111111111111111111111"
SHA2 = "2222222222222222222222222222222222222222"
SHA3 = "3333333333333333333333333333333333333333"
OTHER_SHA = "9999999999999999999999999999999999999999"

BASE_PLUGINS = [
    {
        "name": "whole-repo-plugin",
        "source": {"source": "url", "url": "https://github.com/org/whole.git", "sha": SHA1},
        "description": "Whole repo plugin. Pinned to v7.0.2.",
    },
    {
        "name": "subdir-plugin",
        "source": {
            "source": "git-subdir",
            "url": "https://github.com/org/mono.git",
            "path": "plugins/sub",
            "sha": SHA2,
        },
        "description": "Subdir plugin. Pinned to v1.1.0.",
    },
    {
        "name": "unlabeled-plugin",
        "source": {
            "source": "git-subdir",
            "url": "https://github.com/org/other.git",
            "path": "cc-plugin",
            "sha": SHA3,
        },
        "description": "No version label in description.",
    },
]


def base_responses():
    return {
        "repos/org/whole/commits?per_page=1": [{"sha": SHA1}],
        f"repos/org/whole/contents/.claude-plugin/plugin.json?ref={SHA1}": {"name": "whole", "version": "7.0.2"},
        "repos/org/whole/commits/v7.0.2": {"sha": SHA1},
        "repos/org/mono/commits?per_page=1&path=plugins/sub": [{"sha": SHA2}],
        f"repos/org/mono/contents/plugins/sub/.claude-plugin/plugin.json?ref={SHA2}": {
            "name": "sub",
            "version": "1.1.0",
        },
        "repos/org/other/commits?per_page=1&path=cc-plugin": [{"sha": SHA3}],
        "repos/pyrevitlabs/pyRevit/releases/latest": {
            "tag_name": "v7.1.0",
            "published_at": "2026-12-01T00:00:00Z",
        },
    }


def test_upstream_all_labels_match(tmp_path):
    out, attention = run_check_upstream(tmp_path, BASE_PLUGINS, base_responses())
    assert attention == 0, out
    assert "| whole-repo-plugin | 1111111 | v7.0.2 (ok) | 1111111 | up to date |" in out
    assert "| subdir-plugin | 2222222 | v1.1.0 (ok) | 2222222 | up to date |" in out
    assert "| unlabeled-plugin | 3333333 | - | 3333333 | up to date |" in out


def test_upstream_detects_manifest_version_drift(tmp_path):
    resp = base_responses()
    resp[f"repos/org/mono/contents/plugins/sub/.claude-plugin/plugin.json?ref={SHA2}"] = {
        "name": "sub",
        "version": "1.2.0",
    }
    out, attention = run_check_upstream(tmp_path, BASE_PLUGINS, resp)
    assert attention == 1, out
    assert "**MISMATCH**" in out and "says v1.1.0" in out and "says v1.2.0" in out


def test_upstream_detects_tag_sha_drift(tmp_path):
    resp = base_responses()
    resp["repos/org/whole/commits/v7.0.2"] = {"sha": OTHER_SHA}
    out, attention = run_check_upstream(tmp_path, BASE_PLUGINS, resp)
    assert attention == 1, out
    assert "**MISMATCH**" in out and "9999999" in out and "1111111" in out


def test_upstream_flags_unverified_when_no_manifest_or_tag(tmp_path):
    resp = base_responses()
    del resp[f"repos/org/whole/contents/.claude-plugin/plugin.json?ref={SHA1}"]
    del resp["repos/org/whole/commits/v7.0.2"]
    out, attention = run_check_upstream(tmp_path, BASE_PLUGINS, resp)
    assert attention == 1, out
    assert "UNVERIFIED: could not confirm v7.0.2" in out
