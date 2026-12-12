"""Offline tests for scripts/maintainer_plan.py (temp git repo, no network).

Run: python -m pytest -q scripts/tests/test_maintainer_plan.py
"""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import maintainer_plan as mp  # noqa: E402

ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")


def git(cwd, *args):
    p = subprocess.run(["git"] + list(args), cwd=str(cwd), env=ENV, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, universal_newlines=True)
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


def commit_file(cwd, name, text, msg):
    path = os.path.join(str(cwd), name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n") as fh:
        fh.write(text)
    git(cwd, "add", "-A")
    git(cwd, "commit", "-q", "-m", msg)
    return git(cwd, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    base_lines = "".join("line %d\n" % i for i in range(1, 11))
    base = commit_file(tmp_path, "a.txt", base_lines, "base")
    commit_file(tmp_path, "b.txt", "b\n", "b")
    base = git(tmp_path, "rev-parse", "HEAD")
    shas = {}

    def branch(name, edits):
        git(tmp_path, "checkout", "-q", "-b", name, base)
        for fname, text in edits:
            commit_file(tmp_path, fname, text, name)
        shas[name] = git(tmp_path, "rev-parse", "HEAD")
        git(tmp_path, "checkout", "-q", "main")

    lines = base_lines.split("\n")
    one = "\n".join(["line 1 ONE"] + lines[1:])
    two = "\n".join(["line 1 TWO"] + lines[1:])
    branch("p1", [("a.txt", one)])          # conflicts with p2 on a.txt
    branch("p2", [("a.txt", two)])
    branch("p3", [("c.txt", "c\n")])        # independent
    branch("p4", [("d/x.txt", "x\n"), ("d/y.txt", "y\n")])
    return tmp_path, base, shas


def prs_for(shas, files):
    return [{"number": int(k[1:]), "sha": v, "files": files[k]} for k, v in sorted(shas.items())]


FILES = {"p1": ["a.txt"], "p2": ["a.txt"], "p3": ["c.txt"], "p4": ["d/x.txt", "d/y.txt"]}


def test_alone_and_blockers(repo):
    cwd, base, shas = repo
    res = mp.plan_merges(prs_for(shas, FILES), base, str(cwd))
    assert all(res["alone"][n]["clean"] for n in (1, 2, 3, 4))
    assert res["blockers"][1] == [{"after": 2, "files": ["a.txt"]}]
    assert res["blockers"][2] == [{"after": 1, "files": ["a.txt"]}]
    assert res["blockers"][3] == []


def test_greedy_order_merges_most(repo):
    cwd, base, shas = repo
    res = mp.plan_merges(prs_for(shas, FILES), base, str(cwd))
    assert res["order"][0] == 1 or res["order"][0] == 3
    assert sorted(res["order"]) == [1, 3, 4]       # one of p1/p2 is dropped
    assert len(res["skipped"]) == 1
    assert res["skipped"][0]["number"] == 2
    assert res["skipped"][0]["files"] == ["a.txt"]


def test_keep_order(repo):
    cwd, base, shas = repo
    prs = prs_for(shas, FILES)
    by = {p["number"]: p for p in prs}
    prs = [by[2], by[1], by[3]]
    res = mp.plan_merges(prs, base, str(cwd), keep_order=True)
    assert res["order"] == [2, 3]
    assert res["skipped"][0]["number"] == 1


def test_direct_conflict_alone(repo, tmp_path_factory):
    cwd, base, shas = repo
    # main moves on: a.txt line 1 changed, so p1 conflicts alone against the new main
    git(cwd, "checkout", "-q", "main")
    new = commit_file(cwd, "a.txt", "line 1 MAIN\n" + "".join("line %d\n" % i for i in range(2, 11)), "main edit")
    res = mp.plan_merges(prs_for(shas, FILES), new, str(cwd))
    assert not res["alone"][1]["clean"]
    assert res["alone"][1]["conflicts"] == ["a.txt"]
    assert res["alone"][3]["clean"]
    assert sorted(res["order"]) == [3, 4]


def test_overlaps(repo):
    cwd, base, shas = repo
    res = mp.plan_merges(prs_for(shas, FILES), base, str(cwd))
    assert res["overlaps"] == [{"a": 1, "b": 2, "files": ["a.txt"]}]


def test_merge_queue_command():
    prs = [{"number": 5, "sha": "a" * 40, "files": []}, {"number": 7, "sha": "b" * 40, "files": []}]
    assert mp.merge_queue_command([7, 5], prs, mp.DEFAULT_REPO) == \
        "scripts/merge-queue.sh 7:%s 5:%s" % ("b" * 12, "a" * 12)
    assert mp.merge_queue_command([5], prs, "o/r").startswith("REPO=o/r scripts/merge-queue.sh")


# ------------------------------------------------------------------- batches

SHARED = ["README.md", "CONTRIBUTING.md"]


def test_globs_overlap():
    assert mp.globs_overlap("skills/a/*.py", "skills/a/x.py")
    assert not mp.globs_overlap("skills/a/*.py", "skills/b/x.py")
    assert mp.globs_overlap("skills/a/**", "skills/a/b/c.md")
    assert mp.globs_overlap("skills/a/", "skills/a/b.md")
    assert mp.globs_overlap("skills/*/SKILL.md", "skills/a/*")
    assert not mp.globs_overlap("skills/a/*.py", "skills/a/*.md")
    assert not mp.globs_overlap("x.txt", "y.txt")


def test_batches_no_overlap_and_max():
    groups = {"g1": ["skills/a/**"], "g2": ["skills/b/**"], "g3": ["skills/a/x.py"],
              "g4": ["skills/c/**"], "g5": ["skills/d/**"]}
    b = mp.make_batches(groups, 2, SHARED)
    names = [x["groups"] for x in b]
    assert names == [["g1", "g2"], ["g3", "g4"], ["g5"]]
    for x in b:
        assert len(x["groups"]) <= 2


def test_batches_shared_alone():
    groups = {"g1": ["skills/a/**"], "docs": ["README.md"], "g2": ["skills/b/**"], "g3": ["CONTRIBUTING.md"]}
    b = mp.make_batches(groups, 5, SHARED)
    assert b == [{"groups": ["g1", "g2"], "shared_file_batch": False},
                 {"groups": ["docs"], "shared_file_batch": True},
                 {"groups": ["g3"], "shared_file_batch": True}]


def test_shared_files_reads_script_list():
    s = mp.shared_files()
    assert "README.md" in s and "HOUSE-RULES.md" in s
    assert "scripts/lib/am-json.ps1" in s


# -------------------------------------------------------------- issue status

def test_parse_refs():
    body = "Closes #1, #2 and fixes #3.\nRefs #4\nSee other/repo#5\n```\nCloses #9\n```"
    r = mp.parse_refs(body, "zsenarchitect/archi-magic")
    assert r == {1: "closes", 2: "closes", 3: "closes", 4: "refs"}
    assert mp.parse_refs("Refs zsenarchitect/archi-magic#8", "zsenarchitect/archi-magic") == {8: "refs"}
    assert mp.parse_refs("Closes #7 and Refs #7") == {7: "closes"}
    assert mp.parse_refs(None) == {}


def test_issue_status_flags():
    issues = [{"number": n, "title": "t%d" % n, "comments": [1, 2]} for n in range(1, 6)]
    prs = [
        {"number": 10, "state": "OPEN", "body": "Closes #1"},
        {"number": 11, "state": "MERGED", "body": "Closes #2"},
        {"number": 12, "state": "MERGED", "body": "Refs #3"},
        {"number": 13, "state": "MERGED", "body": "Refs #4"},
        {"number": 14, "state": "OPEN", "body": "Refs #4"},
        {"number": 15, "state": "CLOSED", "body": "Closes #5"},
    ]
    r = {x["number"]: x for x in mp.issue_status(issues, prs)}
    assert r[1]["flags"][0].startswith("CLOSES_PR_OPEN")
    assert r[2]["flags"][0].startswith("ALL_MERGED_ISSUE_OPEN")
    assert r[3]["flags"][0].startswith("REFS_ONLY_ALL_MERGED")
    assert r[4]["flags"] == []
    assert r[5]["flags"] == []
    assert r[1]["comments"] == 2
