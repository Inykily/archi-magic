# -*- coding: utf-8 -*-
"""Local store for the design decisions of the architect (issue #431).

A decision record is one JSON object per line. The store lives on this
computer only. It is never committed and never posted. Only `public` output
(scope `general` and `code`, without `project` and `evidence`) may feed a
feedback draft.

Folder (first match wins):
  1. env var ARCHI_MAGIC_DECISIONS_DIR
  2. %LOCALAPPDATA%\\archi-magic\\decisions   (Windows)
  3. ~/.local/share/archi-magic/decisions     (other systems)

Files:
  office.jsonl                 scope office, general and code
  project-<slug>-<hash8>.jsonl scope project, one file for each model title

Commands (all print JSON on stdout; exit 0 = ok, 2 = bad input):
  add, list, match, supersede, touch, stale, public, covered,
  upstream-check

Standard library only. No f-strings. UTF-8 without BOM.
"""

from __future__ import print_function

import argparse
import datetime
import hashlib
import io
import json
import math
import os
import re
import sys

SCOPES = ("general", "code", "office", "project")
CONFIDENCE = ("low", "medium", "high")
STATUSES = ("active", "superseded", "retired")
KEY_NAMES = ("category", "family", "parameter", "task")
ENV_DIR = "ARCHI_MAGIC_DECISIONS_DIR"
OFFICE_FILE = "office.jsonl"

# A number followed by a unit (in, inch, mm, cm, m, ft, feet) or a quote mark.
_VALUE_RE = re.compile(
    u"\\d\\s*(?:″|′|”|[\"'])"
    u"|\\d(?:\\.\\d+)?\\s*(?:inches|inch|in|mm|cm|ft|feet|foot|m)(?![A-Za-z0-9])",
    re.IGNORECASE,
)


class DecisionError(ValueError):
    """Bad input. The CLI turns it into exit code 2."""


# ---------------------------------------------------------------- paths

def store_dir():
    env = os.environ.get(ENV_DIR)
    if env:
        return env
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(
            os.path.expanduser("~"), "AppData", "Local")
        return os.path.join(base, "archi-magic", "decisions")
    return os.path.join(os.path.expanduser("~"), ".local", "share",
                        "archi-magic", "decisions")


def _sha1(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def slug(title):
    """Lowercase title, non-alphanumerics -> '-', trimmed, max 60 chars."""
    s = re.sub(r"[^a-z0-9]+", "-", title.strip().lower()).strip("-")
    return s[:60].strip("-")


def project_file(title, directory=None):
    title = (title or "").strip()
    if not title:
        raise DecisionError("project title is empty")
    parts = ["project"]
    s = slug(title)
    if s:
        parts.append(s)
    parts.append(_sha1(title)[:8])
    return os.path.join(directory or store_dir(), "-".join(parts) + ".jsonl")


def office_file(directory=None):
    return os.path.join(directory or store_dir(), OFFICE_FILE)


def file_for(record, directory=None):
    if record.get("scope") == "project":
        return project_file(record.get("project"), directory)
    return office_file(directory)


# ---------------------------------------------------------------- records

def _utcnow():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def utc_now():
    return _utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean(value):
    if value is None:
        return None
    value = str(value) if not isinstance(value, type(u"")) else value
    value = value.strip()
    return value or None


def make_record(scope, rule, trigger, evidence, confidence, keys=None,
                project=None, clause=None, supersedes=None, created=None,
                upstream=None):
    keys = keys or {}
    clean_keys = {}
    for name in KEY_NAMES:
        v = _clean(keys.get(name))
        if v:
            clean_keys[name] = v
    created = created or utc_now()
    rule = _clean(rule)
    rec = {
        "id": _sha1("|".join([
            scope or "", rule or "",
            json.dumps(clean_keys, sort_keys=True, ensure_ascii=False),
            created]))[:12],
        "created": created,
        "scope": scope,
        "rule": rule,
        "trigger": _clean(trigger),
        "evidence": _clean(evidence),
        "keys": clean_keys,
        "confidence": confidence,
        "project": _clean(project),
        "clause": _clean(clause),
        "status": "active",
        "supersedes": supersedes,
        "last_used": None,
        "upstream": _clean(upstream),
    }
    validate(rec)
    return rec


def validate(rec):
    """Raise DecisionError with every problem found."""
    errors = []
    scope = rec.get("scope")
    if scope not in SCOPES:
        errors.append("scope must be one of " + ", ".join(SCOPES))
    for field in ("rule", "trigger", "evidence"):
        if not rec.get(field):
            errors.append(field + " is required")
    if rec.get("confidence") not in CONFIDENCE:
        errors.append("confidence must be one of " + ", ".join(CONFIDENCE))
    keys = rec.get("keys")
    if not isinstance(keys, dict) or not any(keys.get(k) for k in KEY_NAMES):
        errors.append("at least one key of " + ", ".join(KEY_NAMES) +
                      " is required")
    elif any(k not in KEY_NAMES for k in keys):
        errors.append("unknown key; allowed: " + ", ".join(KEY_NAMES))
    if scope == "project":
        if not rec.get("project"):
            errors.append("project (model title) is required for scope project")
    elif rec.get("project"):
        errors.append("project is allowed only for scope project")
    if scope == "code":
        if not rec.get("clause"):
            errors.append("clause is required for scope code")
        if rec.get("rule") and _VALUE_RE.search(rec["rule"]):
            errors.append("a code rule must not hold a value with a unit; "
                          "the value stays the choice of the user")
    if rec.get("status") not in STATUSES:
        errors.append("status must be one of " + ", ".join(STATUSES))
    if errors:
        raise DecisionError("; ".join(errors))
    return rec


# ---------------------------------------------------------------- files

def load(path):
    """Return the records of one file (empty list if it does not exist)."""
    if not os.path.isfile(path):
        return []
    out = []
    with io.open(path, "r", encoding="utf-8-sig") as fh:
        for n, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                raise DecisionError("%s line %d is not valid JSON" % (path, n))
    return out


def _line(rec):
    return json.dumps(rec, ensure_ascii=False, sort_keys=False)


def append(path, rec):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(_line(rec) + u"\n")
    return rec


def rewrite(path, records):
    """Write all records to a temp file, then replace the file."""
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        for rec in records:
            fh.write(_line(rec) + u"\n")
    os.replace(tmp, path)


def all_files(directory=None):
    d = directory or store_dir()
    if not os.path.isdir(d):
        return []
    return sorted(os.path.join(d, n) for n in os.listdir(d)
                  if n.endswith(".jsonl"))


def find(record_id, directory=None):
    """Return (path, records, index) for an id (or a unique id prefix)."""
    record_id = (record_id or "").strip()
    hits = []
    for path in all_files(directory):
        recs = load(path)
        for i, r in enumerate(recs):
            if r.get("id") == record_id:
                return path, recs, i
            if record_id and r.get("id", "").startswith(record_id):
                hits.append((path, recs, i))
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        raise DecisionError("id prefix is not unique: " + record_id)
    raise DecisionError("no record with id " + record_id)


# ---------------------------------------------------------------- queries

def load_scope(project=None, directory=None):
    """Records of office.jsonl plus the project file (if a title is given)."""
    recs = list(load(office_file(directory)))
    if project:
        recs += load(project_file(project, directory))
    return recs


def match(records, query):
    """Active records that agree with the query keys, best first.

    A record matches when it shares at least one key with the query and no
    key that both name differs (case-insensitive). A key that only the
    record has (for example `task`) does not block a match, because the
    caller often does not know it. More shared keys rank first.
    """
    q = {}
    for name in KEY_NAMES:
        v = _clean(query.get(name))
        if v:
            q[name] = v.lower()
    scored = []
    for idx, rec in enumerate(records):
        if rec.get("status") != "active":
            continue
        rk = dict((k, v) for k, v in (rec.get("keys") or {}).items() if v)
        if not rk:
            continue
        shared = 0
        ok = True
        for k, v in rk.items():
            if k not in q:
                continue
            if q[k] != str(v).lower():
                ok = False
                break
            shared += 1
        if ok and shared:
            scored.append((shared, rec.get("created") or "", idx, rec))
    # more shared keys first, then newest first
    scored.sort(key=lambda t: (-t[0], _neg(t[1]), t[2]))
    return [t[3] for t in scored]


def _neg(text):
    # sort strings descending inside an ascending sort
    return tuple(-ord(c) for c in text)


def supersede(record_id, rule, evidence=None, directory=None, now=None):
    path, recs, i = find(record_id, directory)
    old = recs[i]
    if old.get("status") != "active":
        raise DecisionError("record " + old.get("id", "?") + " is not active")
    new = make_record(
        scope=old.get("scope"), rule=rule, trigger=old.get("trigger"),
        evidence=evidence or old.get("evidence"),
        confidence=old.get("confidence"), keys=old.get("keys"),
        project=old.get("project"), clause=old.get("clause"),
        supersedes=old.get("id"), created=now)
    old["status"] = "superseded"
    recs.append(new)
    rewrite(path, recs)
    return new


def touch(record_id, directory=None, now=None):
    path, recs, i = find(record_id, directory)
    recs[i]["last_used"] = now or utc_now()
    rewrite(path, recs)
    return recs[i]


def covered(record_id, upstream, directory=None):
    """Mark a record as already covered by a skill or a PR."""
    upstream = _clean(upstream)
    if not upstream:
        raise DecisionError("--upstream is empty")
    path, recs, i = find(record_id, directory)
    recs[i]["upstream"] = upstream
    rewrite(path, recs)
    return recs[i]


def _parse_time(text):
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")


def stale(records, days, now=None):
    now = now or _utcnow()
    limit = now - datetime.timedelta(days=days)
    out = []
    for rec in records:
        if rec.get("status") != "active":
            continue
        stamp = rec.get("last_used") or rec.get("created")
        try:
            when = _parse_time(stamp)
        except (TypeError, ValueError):
            continue
        if when < limit:
            out.append(rec)
    return out


def public_view(records, new_only=False):
    """Active general and code records without project and evidence.

    With new_only, a record that has `upstream` set is left out.
    """
    out = []
    for rec in records:
        if new_only and rec.get("upstream"):
            continue
        if rec.get("scope") not in ("general", "code"):
            continue
        if rec.get("status") != "active":
            continue
        view = dict(rec)
        view.pop("project", None)
        view.pop("evidence", None)
        out.append(view)
    return out


_STOPWORDS = frozenset((
    "about", "after", "again", "also", "always", "another", "because",
    "before", "being", "could", "does", "doing", "each", "every", "from",
    "have", "into", "just", "more", "most", "must", "never", "only", "other",
    "should", "since", "some", "such", "than", "that", "their", "them",
    "then", "there", "these", "they", "this", "those", "through", "under",
    "until", "use", "used", "using", "very", "what", "when", "where",
    "which", "while", "will", "with", "without", "would", "your"))
_WORD_RE = re.compile(r"[a-z0-9]+")


def significant_words(text):
    """Distinct lowercase words of 5 letters or more, without stopwords."""
    words = set()
    for w in _WORD_RE.findall((text or "").lower()):
        if len(w) >= 5 and w not in _STOPWORDS:
            words.add(w)
    return sorted(words)


def _md_files(folder):
    out = []
    for root, _dirs, names in os.walk(folder):
        for n in names:
            if n.lower().endswith(".md"):
                out.append(os.path.join(root, n))
    return sorted(out)


def upstream_check(records, skills_dir, top=3):
    """For each record, the skill files that share the most rule words.

    Read only. The score is the sum, over the significant words of the rule
    that the file contains as whole words, of log(files / files with the
    word): a word that few skill files hold counts more.
    """
    if not os.path.isdir(skills_dir):
        raise DecisionError("skills folder not found: " + skills_dir)
    files = []
    for path in _md_files(skills_dir):
        with io.open(path, "r", encoding="utf-8", errors="replace") as fh:
            words = set(_WORD_RE.findall(fh.read().lower()))
        files.append((os.path.relpath(path, skills_dir).replace(os.sep, "/"),
                      words))
    # A rare word says more than a common one: weight each matched word by
    # its inverse document frequency over the skill files.
    df = {}
    for _rel, fwords in files:
        for w in fwords:
            df[w] = df.get(w, 0) + 1
    total = float(len(files) or 1)
    out = []
    for rec in records:
        words = significant_words(rec.get("rule"))
        scored = []
        for rel, fwords in files:
            hit = [w for w in words if w in fwords]
            if hit:
                score = sum(math.log(total / df[w]) for w in hit)
                scored.append((round(score, 2), rel, hit))
        scored.sort(key=lambda t: (-t[0], t[1]))
        out.append({
            "id": rec.get("id"),
            "rule": rec.get("rule"),
            "words": words,
            "top": [{"file": rel, "score": n, "matched": hit}
                    for n, rel, hit in scored[:top]],
        })
    return out


# ---------------------------------------------------------------- CLI

def _emit(obj):
    text = json.dumps(obj, ensure_ascii=False, indent=2) + u"\n"
    data = text.encode("utf-8")
    out = getattr(sys.stdout, "buffer", None)
    if out is not None:
        out.write(data)
        out.flush()
    else:
        sys.stdout.write(text)


def _build_parser():
    p = argparse.ArgumentParser(
        prog="decisions.py",
        description="Local store for design decisions (never committed).")
    sub = p.add_subparsers(dest="cmd")
    sub.required = True

    def keys(sp):
        for k in KEY_NAMES:
            sp.add_argument("--" + k)

    a = sub.add_parser("add", help="append one record")
    a.add_argument("--scope", required=True, choices=SCOPES)
    a.add_argument("--rule", required=True)
    a.add_argument("--trigger", required=True)
    a.add_argument("--evidence", required=True)
    keys(a)
    a.add_argument("--confidence", required=True, choices=CONFIDENCE)
    a.add_argument("--project")
    a.add_argument("--clause")

    ls = sub.add_parser("list", help="list records")
    ls.add_argument("--project")
    ls.add_argument("--status", choices=STATUSES)

    m = sub.add_parser("match", help="active records that match the keys")
    m.add_argument("--project")
    keys(m)

    s = sub.add_parser("supersede", help="replace a rule, keep the history")
    s.add_argument("id")
    s.add_argument("--rule", required=True)
    s.add_argument("--evidence")

    t = sub.add_parser("touch", help="set last_used to now")
    t.add_argument("id")

    st = sub.add_parser("stale", help="active records not used for N days")
    st.add_argument("--days", type=int, required=True)

    pu = sub.add_parser("public",
                        help="general and code records, no private fields")
    pu.add_argument("--new-only", action="store_true",
                    help="skip records marked as covered upstream")

    cv = sub.add_parser("covered",
                        help="mark a record as already covered upstream")
    cv.add_argument("id")
    cv.add_argument("--upstream", required=True,
                    help="skill name or #PR that already holds the rule")

    uc = sub.add_parser("upstream-check",
                        help="find skill files that may already hold a rule")
    uc.add_argument("--skills", required=True, help="skills folder")
    uc.add_argument("--top", type=int, default=3)
    return p


def main(argv=None):
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code not in (0, None) else 0
    try:
        return _run(args)
    except DecisionError as exc:
        _emit({"error": str(exc)})
        return 2
    except OSError as exc:
        _emit({"error": "file error: " + str(exc)})
        return 2


def _run(args):
    d = store_dir()
    if args.cmd == "add":
        rec = make_record(
            args.scope, args.rule, args.trigger, args.evidence,
            args.confidence,
            keys=dict((k, getattr(args, k)) for k in KEY_NAMES),
            project=args.project, clause=args.clause)
        append(file_for(rec, d), rec)
        _emit(rec)
    elif args.cmd == "list":
        recs = load_scope(args.project, d)
        if args.status:
            recs = [r for r in recs if r.get("status") == args.status]
        _emit(recs)
    elif args.cmd == "match":
        q = dict((k, getattr(args, k)) for k in KEY_NAMES)
        if not any(_clean(v) for v in q.values()):
            raise DecisionError("give at least one of --category, --family, "
                                "--parameter, --task")
        _emit(match(load_scope(args.project, d), q))
    elif args.cmd == "supersede":
        _emit(supersede(args.id, args.rule, args.evidence, d))
    elif args.cmd == "touch":
        _emit(touch(args.id, d))
    elif args.cmd == "stale":
        if args.days < 0:
            raise DecisionError("--days must be 0 or more")
        recs = []
        for path in all_files(d):
            recs += load(path)
        _emit(stale(recs, args.days))
    elif args.cmd == "public":
        # Only the office file is read: project files never feed a draft.
        _emit(public_view(load(office_file(d)), args.new_only))
    elif args.cmd == "covered":
        _emit(covered(args.id, args.upstream, d))
    elif args.cmd == "upstream-check":
        if args.top < 1:
            raise DecisionError("--top must be 1 or more")
        _emit(upstream_check(public_view(load(office_file(d)), True),
                             args.skills, args.top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
