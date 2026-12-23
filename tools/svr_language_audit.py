#!/usr/bin/env python3
"""Where the program still names Dutch — and the rules the second-language work already made.

ONE JOB: count, per kind, the places in speciesviewer/ that spell out Dutch or
the language pair (docs/plans/second_language_plan.md), and fail on a kind that
a finished phase has brought to zero. The counts are the progress report; the
RULES are the invariant that keeps them at zero.

    python tools/svr_language_audit.py            # counts, and the rules
    python tools/svr_language_audit.py --where loop --where nld   # list those lines

Exit 1 when a rule is broken (also run by tests/test_language_audit.py).

The slot itself is called "nl" in data and code (utils/languages.py): a 'nl' as
a dict key or a DutchName column is fine. What a rule forbids is code that
decides the LANGUAGES by itself instead of asking utils.languages.
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "speciesviewer"
SKIP_DIRS = {"one-off", "batch-future", "__pycache__"}
HOME = "utils/languages.py"          # the one module that may say anything

KINDS = {
    # kind: (pattern, what it means, enforced?)
    "loop":       (r"""\bfor\s+\w+\s+in\s*[\(\[]\s*(['"])(nl|en)\1\s*,\s*(['"])(nl|en)\3\s*[\)\]]""",
                   "a loop over a hard-coded (nl, en): use site_languages()", True),
    "pair":       (r"""(?<!for )\b\w+\s+(?:not\s+)?in\s*[\(\[]\s*(['"])(nl|en)\1\s*,\s*(['"])(nl|en)\3\s*[\)\]]""",
                   "a test against the pair (nl, en) (translation: phase 5)", False),
    "nl":         (r"""(['"])nl\1""", "the string 'nl' (slot key or real language)", False),
    "dutch-text": (r"""(['"])[^'"\n]*\bDutch\b[^'"\n]*\1""",
                   "'Dutch' on screen: use languages.second_name() / words()", True),
    "nld":        (r"""(['"])nld\1""", "GBIF's code for Dutch", False),
    "page-nl":    (r"""-nl\.html""", "a page file name ending in -nl.html", False),
    "capitalize": (r"""\.capitalize\(\)""", "str.capitalize() (lowers German capitals)", False),
}


# Files a later phase still has to do, per enforced kind.
LATER = {"dutch-text": {"engine/websupport.py"}}      # website words: phase 6
OK_MARK = "lang-ok"                                   # "# lang-ok: why" = Dutch on purpose


def _docstring_lines(text: str) -> set:
    """Line numbers inside docstrings: what they say is not on screen."""
    out = set()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return out
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                    and isinstance(body[0].value.value, str):
                out.update(range(body[0].lineno, body[0].end_lineno + 1))
    return out


def _files():
    for p in sorted(ROOT.rglob("*.py")):
        rel = p.relative_to(ROOT).as_posix()
        if set(Path(rel).parts) & SKIP_DIRS or rel == HOME:
            continue
        yield rel, p


def scan():
    """{kind: [(file, line number, text)]}, comment lines left out."""
    found = {k: [] for k in KINDS}
    rx = {k: re.compile(v[0]) for k, v in KINDS.items()}
    for rel, p in _files():
        text = p.read_text(encoding="utf-8", errors="replace")
        doc = _docstring_lines(text)
        for n, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("#") or n in doc or OK_MARK in line:
                continue
            for k, r in rx.items():
                if r.search(line):
                    found[k].append((rel, n, line.strip()))
    return found


def broken(found) -> list[str]:
    return [k for k, (_p, _w, enforced) in KINDS.items()
            if enforced and any(f not in LATER.get(k, ()) for f, _n, _t in found[k])]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")   # a Windows console is not UTF-8
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--where", action="append", default=[], choices=list(KINDS),
                    help="list the lines of this kind")
    a = ap.parse_args()
    found = scan()
    print(f"{'kind':12} {'lines':>6} {'files':>6}  meaning")
    for k, (_p, what, enforced) in KINDS.items():
        files = len({f for f, _n, _t in found[k]})
        later = LATER.get(k)
        rule = ("  [RULE: must be 0" + (f", except {', '.join(sorted(later))}" if later else "") + "]"
                if enforced else "")
        print(f"{k:12} {len(found[k]):6} {files:6}  {what}{rule}")
    for k in a.where:
        print(f"\n== {k}")
        per = Counter(f for f, _n, _t in found[k])
        for f, n, t in found[k]:
            print(f"  {f}:{n}: {t[:140]}")
        print("  per file: " + ", ".join(f"{f} {c}" for f, c in per.most_common(10)))
    bad = broken(found)
    if bad:
        print(f"\nRULE BROKEN: {', '.join(bad)} - see --where {bad[0]}")
        return 1
    print("\nAll rules hold.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
