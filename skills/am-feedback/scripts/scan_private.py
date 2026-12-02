# -*- coding: utf-8 -*-
"""Private-data scan for am-feedback drafts (issue #273).

Scans draft files before they go to the public archi-magic repo. The built-in
patterns live in private-patterns.txt next to this script, so no agent copies a
backslash through a shell. scan-private.ps1 is the same scan for computers
without Python; both read that file.

Usage:
    py -3 -I scan_private.py [--term TEXT ...] [--terms FILE] [--terms-regex FILE]
                             [--no-local-terms] DRAFT [DRAFT ...]
    py -3 -I scan_private.py --self-test

Inputs:
    --term TEXT        a project or client name from the session (fixed text).
    --terms FILE       one fixed term per line (case-insensitive, not a regex).
    --terms-regex FILE one regular expression per line (the local deny list format).
    The local deny list (ARCHI_MAGIC_PRIVATE_TERMS, else
    %LOCALAPPDATA%\\archi-magic\\private-terms.txt) is read as regexes when it
    exists, unless --no-local-terms is given. In all term files, blank lines and
    lines that start with "#" are skipped.

Output and exit code (not the grep convention):
    <file>:<line>: <pattern name>   one line for each hit
    SCAN CLEAN: ...   exit 0  read every file, self-test passed, no hit
    SCAN HITS: ...    exit 1  at least one hit; fix the draft and scan again
    SCAN ERROR: ...   exit 2  a file, a term file or a pattern could not be used
A run that printed SCAN ERROR, or no SCAN line at all, is never clean.
"""

from __future__ import annotations

import argparse
import io
import os
import re
import sys
import unicodedata
from typing import Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
PATTERN_FILE = os.path.join(HERE, "private-patterns.txt")
LINE_SPLIT = re.compile(r"\r\n|\n|\r")
# Text that is not plain text. The scan refuses such a file; it never removes the characters and
# goes on (a detector must not grow a normaliser). Refused:
#   - NUL and the other C0 control characters except tab, line feed, carriage return, and DEL
#     (UTF-16 or UTF-32 without a BOM read as UTF-8 is full of NUL);
#   - any character of Unicode category Cc (so also C1 controls), Cf (soft hyphen, zero-width,
#     direction controls, BOM inside the file, tag characters), Cs, Co, Cn, Zl or Zp;
#   - the invisible characters that are not in those categories: combining grapheme joiner,
#     Hangul fillers, Khmer inherent vowels and the variation selectors.
# U+200D (joiner) and U+FE0F (emoji variation selector) are refused too, so some emoji sequences
# give an error: the reason is named and the draft can drop the emoji. A no-break space (Zs),
# emoji without a joiner, CJK, accented letters and typographic quotes and dashes are fine.
# The class is written from code points, so this source file holds no raw invisible character.
# scan-private.ps1 applies the same rule.
_C0_CONTROLS = re.compile("[" + "".join("\\x%02x" % c for c in [*range(0, 9), 11, 12, *range(14, 32), 127]) + "]")
_INVISIBLE_RANGES = ((0x034F, 0x034F), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x3164, 0x3164),
                     (0xFFA0, 0xFFA0), (0xFE00, 0xFE0F), (0xE0100, 0xE01EF))
_INVISIBLE = re.compile("[" + "".join(re.escape(chr(a)) + "-" + re.escape(chr(b)) for a, b in _INVISIBLE_RANGES) + "]")
_REFUSED_CATEGORIES = frozenset(("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"))


def not_plain_text(text: str) -> bool:
    """True when the text holds a character that the scan refuses (see above)."""
    if _C0_CONTROLS.search(text):
        return True
    if text.isascii():
        return False
    if _INVISIBLE.search(text):
        return True
    return any(unicodedata.category(ch) in _REFUSED_CATEGORIES for ch in text if ord(ch) > 127)

# A draft line longer than this is an error. Patterns cost time for each character, so the limit bounds
# the work; an ordinary line, even a long paragraph, is far shorter. scan-private.ps1 uses the same number.
MAX_LINE = 5000

EXIT_CLEAN = 0
EXIT_HITS = 1
EXIT_ERROR = 2


class ScanError(Exception):
    """A problem that makes the scan result unusable."""


def _utf8_stdout() -> None:
    # Isolated mode (-I) ignores PYTHONIOENCODING; reconfigure the streams here.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def read_text(path: str) -> str:
    """Read a UTF-8 file (a byte-order mark is allowed). Raise ScanError on any problem."""
    if not os.path.isfile(path):
        raise ScanError("not a file: %s" % path)
    try:
        with io.open(path, "rb") as fh:
            raw = fh.read()
    except (IOError, OSError) as exc:
        raise ScanError("cannot read %s (%s)" % (path, exc.__class__.__name__))
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ScanError("not UTF-8 text: %s" % path)
    if not_plain_text(text):
        # Name the file and the reason, never the text.
        raise ScanError("control or invisible characters (not plain text) in %s" % path)
    return text


def split_lines(text: str) -> List[str]:
    return LINE_SPLIT.split(text)


def _term_lines(text: str) -> List[Tuple[int, str]]:
    out = []
    for n, line in enumerate(split_lines(text), 1):
        s = line.strip()
        if s and not s.startswith("#"):
            out.append((n, s))
    return out


def load_patterns(path: str = PATTERN_FILE) -> Dict[str, list]:
    """Read the built-in patterns. Return {"deny": [...], "allow": [...]}, each item (name, regex, canary)."""
    text = read_text(path)
    result = {"deny": [], "allow": []}
    pins = []
    for n, line in enumerate(split_lines(text), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) == 4 and parts[0] == "pin" and parts[1] == "deny":
            pins.append((parts[2], parts[3]))
            continue
        if len(parts) != 4 or parts[0] not in result:
            raise ScanError("pattern file line %d is not 'kind<TAB>name<TAB>regex<TAB>canary'" % n)
        kind, name, rx, canary = parts
        try:
            compiled = re.compile(rx, re.IGNORECASE)
        except re.error as exc:
            raise ScanError("pattern file line %d does not compile (%s)" % (n, exc))
        result[kind].append((name, compiled, canary))
    if not result["deny"]:
        raise ScanError("pattern file has no deny pattern")
    check_pin(pins, [name for name, _rx, _canary in result["deny"]])
    return result


def check_pin(pins: List[Tuple[str, str]], actual: List[str]) -> None:
    """The pin line names every deny rule. A file that lost or gained a rule is an error."""
    if not pins:
        raise ScanError("pattern file has no pin line")
    if len(pins) > 1:
        raise ScanError("pattern file has more than one pin line")
    count, joined = pins[0]
    pinned = [x for x in joined.split(",") if x]
    if not count.isdigit() or int(count) != len(pinned) or len(set(pinned)) != len(pinned):
        raise ScanError("pin count does not match its rule list")
    if len(set(actual)) != len(actual):
        raise ScanError("pattern file has a rule name twice")
    lost = [x for x in pinned if x not in actual]
    if lost:
        raise ScanError("pattern file lost rule(s) named in its pin: %s" % ", ".join(lost))
    extra = [x for x in actual if x not in pinned]
    if extra:
        raise ScanError("pattern file has rule(s) that its pin does not name: %s" % ", ".join(extra))


def load_fixed_terms(path: str) -> List[Tuple[str, str]]:
    """Fixed terms from a file. Return [(label, term)]. A trailing backslash is plain text."""
    return [("term file line %d" % n, s) for n, s in _term_lines(read_text(path))]


def load_regex_terms(path: str, label: str) -> List[Tuple[str, "re.Pattern"]]:
    """Regex terms (local deny list format). A bad line is a ScanError that names the line, not the term."""
    out = []
    for n, s in _term_lines(read_text(path)):
        try:
            out.append(("%s line %d" % (label, n), re.compile(s, re.IGNORECASE)))
        except re.error:
            raise ScanError("%s line %d is not a valid regular expression" % (label, n))
    return out


def scan_line(line: str, patterns: Dict[str, list], fixed: List[Tuple[str, str]], regexes: list) -> List[str]:
    """Return the names of everything that matches one line."""
    hits = []
    masked = line
    for _name, rx, _canary in patterns["allow"]:
        masked = rx.sub(lambda m: " " * len(m.group(0)), masked)
    for name, rx, _canary in patterns["deny"]:
        if rx.search(masked):
            hits.append(name)
    low = line.casefold()
    for label, term in fixed:
        if term.casefold() in low:
            hits.append(label)
    for label, rx in regexes:
        if rx.search(line):
            hits.append(label)
    return hits


def self_test(patterns: Dict[str, list], fixed=None, regexes=None) -> None:
    """Prove that each pattern works on a known line. Raise ScanError when one does not."""
    fixed = fixed or []
    regexes = regexes or []
    for name, _rx, canary in patterns["deny"]:
        if name not in scan_line(canary, patterns, [], []):
            raise ScanError("self-test: pattern '%s' missed its test line" % name)
    for name, _rx, canary in patterns["allow"]:
        found = scan_line(canary, patterns, [], [])
        if found:
            raise ScanError("self-test: allowed text '%s' still gives a hit (%s)" % (name, ", ".join(found)))
    if scan_line("plain text with no private data", patterns, [], []):
        raise ScanError("self-test: a plain line gives a hit")
    for label, term in fixed:
        if label not in scan_line("x " + term + " x", patterns, fixed, []):
            raise ScanError("self-test: %s does not match itself" % label)


def default_local_terms() -> Optional[str]:
    env = os.environ.get("ARCHI_MAGIC_PRIVATE_TERMS")
    if env:
        return env
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return os.path.join(base, "archi-magic", "private-terms.txt")
    return None


def run(argv=None, out=None) -> int:
    """Run the scan. Any failure that is not a plain hit becomes SCAN ERROR (never SCAN CLEAN).

    The error line names only the exception class: its message could hold draft text.
    """
    out = out or sys.stdout
    try:
        return _run(argv, out)
    except SystemExit:
        raise
    except BaseException as exc:  # fail closed: a crash must never read as clean
        try:
            out.write("SCAN ERROR: internal error (%s). This is not a clean scan.\n" % exc.__class__.__name__)
        except Exception:
            pass
        return EXIT_ERROR


def _run(argv, out) -> int:
    ap = argparse.ArgumentParser(description="Scan am-feedback drafts for private data.")
    ap.add_argument("drafts", nargs="*", help="draft files to scan")
    ap.add_argument("--term", action="append", default=[], help="a fixed term, for example a project name")
    ap.add_argument("--terms", action="append", default=[], help="file with one fixed term per line")
    ap.add_argument("--terms-regex", action="append", default=[], help="file with one regex per line")
    ap.add_argument("--no-local-terms", action="store_true", help="do not read the local deny list")
    ap.add_argument("--self-test", action="store_true", help="only prove that the patterns work")
    args = ap.parse_args(argv)

    def say(text):
        out.write(text + "\n")

    try:
        patterns = load_patterns(PATTERN_FILE)
        fixed = [("term %d" % (i + 1), t.strip()) for i, t in enumerate(args.term) if t.strip()]
        for p in args.terms:
            fixed.extend(("%s (%s)" % (label, os.path.basename(p)), t) for label, t in load_fixed_terms(p))
        regexes = []
        for p in args.terms_regex:
            regexes.extend(load_regex_terms(p, "regex file %s" % os.path.basename(p)))
        local_note = "local deny list: not used"
        if not args.no_local_terms:
            local = default_local_terms()
            if local and os.path.isfile(local):
                found = load_regex_terms(local, "local deny list")
                regexes.extend(found)
                local_note = "local deny list: %d pattern(s)" % len(found)
            else:
                local_note = "local deny list: none"
        self_test(patterns, fixed, regexes)
        if args.self_test:
            say("SELF-TEST OK: %d built-in pattern(s), %d allow rule(s)" % (len(patterns["deny"]), len(patterns["allow"])))
            return EXIT_CLEAN
        if not args.drafts:
            raise ScanError("no draft file given")
        texts = []
        for path in args.drafts:
            text = read_text(path)
            if not text.strip():
                raise ScanError("empty file: %s" % path)
            for n, line in enumerate(split_lines(text), 1):
                if len(line) > MAX_LINE:
                    # Never cut the line and scan the rest: the part that is not scanned could hold the secret.
                    raise ScanError("line %d of %s is longer than %d characters" % (n, path, MAX_LINE))
            texts.append((path, text))
    except ScanError as exc:
        say("SCAN ERROR: %s. This is not a clean scan." % exc)
        return EXIT_ERROR

    hits = 0
    for path, text in texts:
        for n, line in enumerate(split_lines(text), 1):
            for name in scan_line(line, patterns, fixed, regexes):
                say("%s:%d: %s" % (path, n, name))
                hits += 1
    summary = "%d file(s), %d built-in pattern(s), %d fixed term(s), %d regex term(s), %s, self-test passed" % (
        len(texts), len(patterns["deny"]), len(fixed), len(regexes), local_note)
    if hits:
        say("SCAN HITS: %d hit(s) in %s. Fix the drafts and scan again." % (hits, summary))
        return EXIT_HITS
    say("SCAN CLEAN: %s" % summary)
    return EXIT_CLEAN


def main(argv=None) -> int:
    _utf8_stdout()
    try:
        return run(argv)
    except SystemExit as exc:  # argparse usage error
        if exc.code not in (0, None):
            sys.stdout.write("SCAN ERROR: bad arguments. This is not a clean scan.\n")
            return EXIT_ERROR
        return EXIT_CLEAN


if __name__ == "__main__":
    sys.exit(main())
