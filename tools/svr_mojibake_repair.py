"""Repair garbled accented text ("feeã«nhoningzuiger" → "feeënhoningzuiger") in
ONE trip or album folder: its species-list copies, its day CSVs and its saved
website pages.

    python tools/svr_mojibake_repair.py <trip or album folder>            # dry run
    python tools/svr_mojibake_repair.py <trip or album folder> --apply

The garble is UTF-8 that was once read as Latin-1, saved, and then lower-cased
(Ã → ã) — it came in with an old starter species list (memory: 2026-10-07), and
a trip or album keeps the copy it was made with. The master was repaired then;
older trips and albums still carry it, some onto their pictures' names.

What is repaired, only where it decodes as valid UTF-8:
  ã/Ã + one byte 80–BF        → the 2-byte letter   (ã« → ë, ã­ → í, ã³ → ó)
  â/Â + two bytes 80–BF        → the 3-byte sign     (thin space, quotes)
  â/Â + one byte 80–BF         → the 2-byte sign     (â´ → ´, â  → no-break space)
A byte 80–9F may also show as its Windows-1252 sign ("â€™" → ’).
A real "ã" ("são") is followed by a plain letter and is never touched.

ONE JOB: that repair, in that one folder. INVARIANTS
  - Dry run by default: it lists every file and every distinct change.
  - --apply first zips every file it will change, as it is, into
    <folder>/.trash/mojibake_repair_<when>.zip; only then writes, each file via
    a temp file in the same folder (never half-written). Line endings kept.
  - After writing it reads each file back: same number of lines, no garble left.
  - .ini files, .trash and backup folders are left alone.
"""

import argparse
import datetime
import os
import re
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

SUFFIXES = {".csv", ".html", ".htm", ".js", ".json", ".txt"}
SKIP_DIRS = {".trash", "backup", "backups"}

# A continuation byte 80–BF as Latin-1 shows it, or as Windows-1252 does
# (80–9F are signs there: "â€™" is ’).
_CP1252 = "€‚ƒ„…†‡ˆ‰Š‹ŒŽ‘’“”•–—˜™š›œžŸ"
_CONT = "\x80-\xbf" + _CP1252
_PAT = re.compile(f"[âÂ][{_CONT}][{_CONT}]|[âÂãÃ][{_CONT}]")


def _byte(c: str) -> int:
    return ord(c) if "\x80" <= c <= "\xbf" else c.encode("cp1252")[0]


def _one(m: re.Match) -> str:
    s = m.group(0)
    if len(s) == 3:
        raw = bytes([0xE2, _byte(s[1]), _byte(s[2])])
    elif s[0] in "âÂ":
        raw = bytes([0xC2, _byte(s[1])])
    else:
        raw = bytes([0xC3, _byte(s[1])])
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return s                          # not a garble after all: leave it


def repair(text: str) -> str:
    """The text with every garbled sequence decoded; the rest unchanged."""
    return _PAT.sub(_one, text)


def garbled(text: str) -> int:
    """How many sequences `repair` would still change."""
    return sum(1 for m in _PAT.finditer(text) if _one(m) != m.group(0))


def _files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIRS]
        for f in filenames:
            p = Path(dirpath) / f
            if p.suffix.lower() in SUFFIXES:
                yield p


def _read(p: Path) -> str | None:
    try:
        with p.open(encoding="utf-8", newline="") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def _write(p: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(suffix=p.suffix, dir=p.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, p)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", help="a trip or album folder (e.g. …/virttrips/gambiadb)")
    ap.add_argument("--apply", action="store_true", help="write (after a zip of the originals)")
    a = ap.parse_args(argv)
    root = Path(a.folder)
    if not (root / "metadata").is_dir():
        sys.exit(f"Not a trip or album folder (no metadata/): {root}")

    plan, words, unreadable = [], Counter(), []
    for p in _files(root):
        text = _read(p)
        if text is None:
            unreadable.append(p)
            continue
        new = repair(text)
        if new != text:
            plan.append((p, text, new))
            for m in re.finditer(r"[^\s;,<>\"]*(?:[âÂãÃ][" + _CONT + r"])[^\s;,<>\"]*", text):
                words[(m.group(0), repair(m.group(0)))] += 1

    print(f"{root}: {len(plan)} file(s) to repair")
    for p, text, _ in plan:
        print(f"  {garbled(text):5}  {p.relative_to(root)}")
    print(f"\n{len(words)} distinct garbled words:")
    for (old, new), n in sorted(words.items(), key=lambda kv: -kv[1]):
        print(f"  {n:4}  {old!r:45} → {new!r}")
    for p in unreadable:
        print(f"  ! not read as UTF-8, left alone: {p.relative_to(root)}")

    if not a.apply or not plan:
        print("\nDry run: nothing was changed." if plan else "\nNothing to repair.")
        return 0

    when = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    zpath = root / ".trash" / f"mojibake_repair_{when}.zip"
    zpath.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p, _, _ in plan:
            z.write(p, p.relative_to(root).as_posix())
    with zipfile.ZipFile(zpath) as z:
        if z.testzip() is not None or len(z.namelist()) != len(plan):
            sys.exit(f"The backup zip did not check out; nothing was changed: {zpath}")
    print(f"\nOriginals saved: {zpath}")

    failed = 0
    for p, text, new in plan:
        _write(p, new)
        back = _read(p)
        if back != new or back.count("\n") != text.count("\n") or garbled(back):
            print(f"  ! did not read back as written: {p.relative_to(root)}")
            failed += 1
    print(f"Repaired {len(plan) - failed} file(s)" + (f", {failed} FAILED" if failed else "") + ".")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
