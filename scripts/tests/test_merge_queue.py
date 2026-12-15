"""Offline tests for the lock handling of scripts/merge-queue.sh (fake gh, no network).

Run: python -m pytest -q scripts/tests/test_merge_queue.py
"""
import os
import shutil
import subprocess
import sys
import time

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
SCRIPT = os.path.join(ROOT, "scripts", "merge-queue.sh")

# merge-queue.sh is a POSIX shell tool. On Windows, "bash" is usually the WSL
# launcher stub (no distro installed: it prints an install prompt and exits 1),
# and the lock/pid semantics under test are POSIX ones, so skip there; the
# Linux check job runs these tests.
pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="merge-queue.sh needs a POSIX bash (not Windows/WSL stub)",
)


def fake_gh(tmp_path):
    """A gh stub: WRITE permission, every pull request is MERGED (so the run skips it)."""
    d = tmp_path / "bin"
    d.mkdir()
    gh = d / "gh"
    gh.write_text(
        '#!/usr/bin/env bash\n'
        'case "$1 $2" in\n'
        '  "repo view") echo WRITE ;;\n'
        '  "pr view") echo MERGED ;;\n'
        'esac\n', newline="\n")
    gh.chmod(0o755)
    return str(d)


def run(tmp_path, lock, *args, timeout=60):
    env = dict(os.environ, MERGE_QUEUE_LOCK=str(lock), MERGE_QUEUE_POLL="1",
               PATH=fake_gh(tmp_path) + os.pathsep + os.environ["PATH"])
    return subprocess.run(["bash", SCRIPT] + list(args), env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, universal_newlines=True, timeout=timeout)


def hold(lock):
    """Make a lock directory owned by a live process (its own shell pid); return the process."""
    p = subprocess.Popen(["bash", "-c", 'mkdir "$1" && echo $$ > "$1/pid"; exec sleep 30', "bash", str(lock)])
    for _ in range(100):
        if os.path.exists(os.path.join(str(lock), "pid")) and os.path.getsize(os.path.join(str(lock), "pid")) > 0:
            return p
        time.sleep(0.1)
    p.kill()
    raise AssertionError("lock holder did not start")


def test_help_lists_wait():
    p = subprocess.run(["bash", SCRIPT, "--help"], stdout=subprocess.PIPE, universal_newlines=True)
    assert p.returncode == 0
    assert "--wait" in p.stdout and "--wait-timeout" in p.stdout and "3600" in p.stdout


def test_bad_timeout_is_refused(tmp_path):
    r = run(tmp_path, tmp_path / "l.lock", "--wait", "--wait-timeout", "abc", "1")
    assert r.returncode == 2


def test_free_lock_runs(tmp_path):
    r = run(tmp_path, tmp_path / "l.lock", "1")
    assert r.returncode == 0 and "DONE" in r.stdout
    assert not (tmp_path / "l.lock").exists()


def test_active_lock_stops_without_wait(tmp_path):
    lock = tmp_path / "l.lock"
    p = hold(lock)
    try:
        r = run(tmp_path, lock, "1")
        assert r.returncode == 1 and "another merge-queue run is active" in r.stdout
    finally:
        p.kill()
        p.wait()


def test_stale_lock_is_removed(tmp_path):
    lock = tmp_path / "l.lock"
    p = hold(lock)
    p.kill()
    p.wait()
    r = run(tmp_path, lock, "--wait", "1")
    assert r.returncode == 0 and "removing stale lock" in r.stdout


def test_wait_times_out(tmp_path):
    lock = tmp_path / "l.lock"
    p = hold(lock)
    try:
        r = run(tmp_path, lock, "--wait", "--wait-timeout", "2", "1")
        assert r.returncode == 1
        assert r.stdout.count("waiting:") == 1 and "timeout after" in r.stdout
    finally:
        p.kill()
        p.wait()


def test_wait_takes_lock_when_released(tmp_path):
    lock = tmp_path / "l.lock"
    p = hold(lock)
    env = dict(os.environ, MERGE_QUEUE_LOCK=str(lock), MERGE_QUEUE_POLL="1",
               PATH=fake_gh(tmp_path) + os.pathsep + os.environ["PATH"])
    q = subprocess.Popen(["bash", SCRIPT, "--wait", "--wait-timeout", "30", "1"], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    time.sleep(2)
    p.kill()
    p.wait()
    out, _ = q.communicate(timeout=60)
    assert q.returncode == 0 and "waiting:" in out and "DONE" in out
