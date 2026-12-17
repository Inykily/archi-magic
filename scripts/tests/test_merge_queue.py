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


# ---------------------------------------------------------------------------
# Comment check. A fake gh answers from files in $FAKE_GH_DIR. The files hold the
# text that the real gh prints AFTER its --jq filter, so these tests cover the shell
# logic (linked-issue regex, work start, --ack, exit codes), not the jq filters.
#   pr<N>.<fields>      output of: gh pr view N --json <fields> (commas become _)
#   api_<path>          output of: gh api <path> (slashes become _)
#   <file>.fail         the call exits with 1 (a failed GitHub read)
# A file that does not exist prints nothing and succeeds.
# ---------------------------------------------------------------------------
FAKE_CHECK_GH = r'''#!/usr/bin/env bash
d=$FAKE_GH_DIR
if [ "$1 $2" = "repo view" ]; then echo WRITE; exit 0; fi
if [ "$1 $2" = "pr view" ]; then
  key="pr$3."
  while [ $# -gt 0 ]; do [ "$1" = "--json" ] && key="$key$(printf '%s' "$2" | tr ',' '_')"; shift; done
elif [ "$1" = "api" ]; then
  key="api_$(printf '%s' "$2" | tr '/' '_')"
else
  exit 0
fi
[ -e "$d/$key.fail" ] && exit 1
[ -e "$d/$key" ] && cat "$d/$key"
exit 0
'''


class Fake(object):
    def __init__(self, tmp_path):
        self.dir = tmp_path / "fake"
        self.dir.mkdir()
        bindir = tmp_path / "fakebin"
        bindir.mkdir()
        gh = bindir / "gh"
        gh.write_text(FAKE_CHECK_GH, newline="\n")
        gh.chmod(0o755)
        self.env = dict(os.environ, FAKE_GH_DIR=str(self.dir), MERGE_QUEUE_POLL="1",
                        MERGE_QUEUE_LOCK=str(tmp_path / "c.lock"),
                        PATH=str(bindir) + os.pathsep + os.environ["PATH"])

    def put(self, name, text=""):
        (self.dir / name).write_text(text, newline="\n")

    def pr(self, n, since=("2026-01-10T10:00:00Z",), body="", comments="", lines="", issues=None):
        self.put("pr%s.createdAt_commits" % n, "\n".join(since) + "\n")
        self.put("pr%s.body" % n, body)
        self.put("pr%s.comments_reviews" % n, comments)
        self.put("api_repos_zsenarchitect_archi-magic_pulls_%s_comments" % n, lines)
        for num, text in (issues or {}).items():
            self.put("api_repos_zsenarchitect_archi-magic_issues_%s_comments" % num, text)

    def run(self, *args):
        return subprocess.run(["bash", SCRIPT] + list(args), env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True, timeout=60)


ISSUE_NEW = "2026-01-20T00:00:00Z\t  issue #7 comment by someone at 2026-01-20T00:00:00Z: please read\n"
ISSUE_OLD = "2026-01-01T00:00:00Z\t  issue #7 comment by someone at 2026-01-01T00:00:00Z: old\n"


@pytest.mark.parametrize("body,expect", [
    ("Closes #1", "1"),
    ("fixes: #2", "2"),
    ("Refs #3", "3"),
    ("RESOLVED   #8\nand Fix: #9, Ref #3", "3 8 9"),
    ("see #4", "none"),
    ("issue #5", "none"),
    ("prefix #6 and Disclose #6", "none"),
])
def test_linked_issue_regex(tmp_path, body, expect):
    f = Fake(tmp_path)
    nums = [x for x in expect.split() if x != "none"] or [str(n) for n in range(1, 10)]
    f.pr(10, body=body, issues=dict((x, "") for x in nums))
    r = f.run("--check-only", "10")
    assert r.returncode == 0, r.stdout
    assert "linked issues (%s) since" % expect in r.stdout or "linked issues: %s)" % expect in r.stdout, r.stdout


def test_clean_pr_passes(tmp_path):
    f = Fake(tmp_path)
    f.pr(1)
    r = f.run("--check-only", "1")
    assert r.returncode == 0 and "no PR comments or reviews" in r.stdout


def test_pr_comment_review_and_line_comment_stop(tmp_path):
    f = Fake(tmp_path)
    f.pr(1, comments="  PR #1 comment by alice at 2026-01-11T00:00:00Z: hello\n")
    f.pr(2, comments="  PR #2 review CHANGES_REQUESTED by bob at 2026-01-11T00:00:00Z: fix\n")
    f.pr(3, lines="  PR #3 line comment by carol at 2026-01-11T00:00:00Z on a/b.py: nit\n")
    for n, who in (("1", "alice"), ("2", "bob"), ("3", "carol")):
        r = f.run("--check-only", n)
        assert r.returncode == 1 and who in r.stdout, r.stdout


def test_linked_issue_comment_only_after_work_start(tmp_path):
    f = Fake(tmp_path)
    f.pr(1, body="Closes #7", issues={"7": ISSUE_OLD + ISSUE_NEW})
    r = f.run("--check-only", "1")
    assert r.returncode == 1 and "please read" in r.stdout and "old" not in r.stdout, r.stdout
    f.pr(2, body="Closes #7", issues={"7": ISSUE_OLD})
    assert f.run("--check-only", "2").returncode == 0


def test_work_start_is_the_earlier_time(tmp_path):
    f = Fake(tmp_path)
    # PR created 2026-01-10; first commit 2026-01-05. The issue comment of 2026-01-08
    # is before the PR creation but after the first commit, so it counts.
    comment = "2026-01-08T00:00:00Z\t  issue #7 comment by someone at 2026-01-08T00:00:00Z: between\n"
    f.pr(1, since=("2026-01-10T10:00:00Z", "2026-01-05T09:00:00Z", "2026-01-06T09:00:00Z"),
         body="Fixes #7", issues={"7": comment})
    r = f.run("--check-only", "1")
    assert r.returncode == 1 and "work started 2026-01-05T09:00:00Z" in r.stdout, r.stdout
    # A PR created before its commits: the creation time is the work start.
    f.pr(2, since=("2026-01-03T09:00:00Z", "2026-01-12T09:00:00Z"), body="Fixes #7", issues={"7": comment})
    r = f.run("--check-only", "2")
    assert r.returncode == 1 and "work started 2026-01-03T09:00:00Z" in r.stdout, r.stdout


def test_ack_skips_only_that_pr(tmp_path):
    f = Fake(tmp_path)
    c = "  PR #1 comment by alice at 2026-01-11T00:00:00Z: hello\n"
    f.pr(1, comments=c)
    f.pr(2, comments=c.replace("#1", "#2"))
    r = f.run("--ack", "1", "--check-only", "1", "2")
    assert r.returncode == 1
    assert "--ack given for #1" in r.stdout and "PR #2 comment" in r.stdout
    assert f.run("--ack", "1", "--ack", "2", "--check-only", "1", "2").returncode == 0


def test_ack_needs_a_number(tmp_path):
    f = Fake(tmp_path)
    assert f.run("--ack", "abc", "1").returncode == 2
    assert f.run("1", "--ack").returncode == 2


@pytest.mark.parametrize("broken", [
    "pr1.createdAt_commits",
    "pr1.comments_reviews",
    "pr1.body",
    "api_repos_zsenarchitect_archi-magic_pulls_1_comments",
    "api_repos_zsenarchitect_archi-magic_issues_7_comments",
])
def test_read_failure_is_exit_2(tmp_path, broken):
    f = Fake(tmp_path)
    f.pr(1, body="Closes #7", issues={"7": ""})
    f.put(broken + ".fail")
    r = f.run("--check-only", "1")
    assert r.returncode == 2 and "cannot read" in r.stdout, r.stdout
    assert "no PR comments" not in r.stdout


def test_check_only_exit_codes_and_any_state(tmp_path):
    f = Fake(tmp_path)
    f.pr(1)
    f.put("pr1.state", "MERGED\n")      # any state is checked
    assert f.run("--check-only", "1").returncode == 0
    f.pr(2, comments="  PR #2 comment by alice at 2026-01-11T00:00:00Z: hi\n")
    assert f.run("--check-only", "1", "2").returncode == 1
    f.put("pr3.body.fail")
    assert f.run("--check-only", "2", "3").returncode == 2    # a read failure wins
    assert not (tmp_path / "c.lock").exists()                 # no lock was taken


def test_comments_stop_a_real_run_before_any_change(tmp_path):
    f = Fake(tmp_path)
    f.put("pr1.state", "OPEN\n")
    f.pr(1, comments="  PR #1 comment by alice at 2026-01-11T00:00:00Z: hello\n")
    r = f.run("1")
    assert r.returncode == 1 and "--ack 1" in r.stdout and "update-branch" not in r.stdout, r.stdout
    f.pr(2)
    f.put("pr2.state", "OPEN\n")
    f.put("pr2.comments_reviews.fail")
    r = f.run("2")
    assert r.returncode == 1 and "could not read GitHub" in r.stdout, r.stdout


def test_dry_run_shows_the_check(tmp_path):
    f = Fake(tmp_path)
    f.pr(1, comments="  PR #1 comment by alice at 2026-01-11T00:00:00Z: hello\n")
    r = f.run("--dry-run", "1")
    assert r.returncode == 0 and "comment check on #1" in r.stdout and "alice" in r.stdout, r.stdout


def test_help_lists_comment_check():
    p = subprocess.run(["bash", SCRIPT, "--help"], stdout=subprocess.PIPE, universal_newlines=True)
    assert "--ack" in p.stdout and "--check-only" in p.stdout
