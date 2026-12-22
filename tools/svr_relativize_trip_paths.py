#!/usr/bin/env python3
"""Make a trip's file lists relative, so the trip works on the Mac and on Windows.

ONE JOB: rewrite the two path columns (WindowsFileName, File:Directory) of a
trip's file lists from full paths to relative ones. Nothing else in the files
changes, and no picture is touched.

    python tools/svr_relativize_trip_paths.py                     # the open trip, dry run
    python tools/svr_relativize_trip_paths.py <trip folder> ...   # these trips, dry run
    python tools/svr_relativize_trip_paths.py --all               # every trip of the master
    ... --apply                                                   # really write

Close SpeciesViewer first.

Which lists, and relative to what:
  * metadata/active/data_files.csv and metadata/review/<day>/frozen/
    frozen_data_files.csv — relative to the TRIP folder: "/biota/…" inside it,
    "../../CurrentPictures/…" for a picture still in the pictures folder
    (utils.paths.relative_beyond_root, 22 Dec 2026).
  * metadata/review/<day>/data_files.csv — the day lists, relative to the
    trip's PICTURES folder ("/2026-10-30/…"), as Read & Summarize writes them.

A full path written on the OTHER computer ("/Volumes/T7 Shield/…" on Windows,
"K:\\…" on the Mac) is translated when the same folders exist here: the
deepest folder name it shares with this trip's folder is the anchor
("SpeciesViewerData"), and the rest is kept. Only when the file (or folder)
is really there; otherwise the row is left and reported.

INVARIANTS
  * Dry run by default: per list, how many rows change, examples, and rows
    whose file is not there. --apply writes; nothing else does.
  * Before writing: every list that changes is copied to
    <trip>/metadata/backup-relative-<time>/ (same sub-folders). Each list is
    written to a temporary file, then put in place, then read back: same
    number of rows, and every path names the same file as before — else the
    copy is put back and the run stops.
  * A path on another drive than the list's root stays full (nothing relative
    can reach it).
"""
from __future__ import annotations

import argparse
import csv
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "speciesviewer"))

from utils.paths import (is_beyond_root, is_windows_absolute, to_fs_path,   # noqa: E402
                         to_relative, _parts)

COLUMNS = ("WindowsFileName", "File:Directory")
SYSTEM_TOPS = {"volumes", "users", "home", "media", "mnt", "private", "var", "tmp"}
EXAMPLES = 3
ON_WINDOWS = os.name == "nt"


# ── one stored value ───────────────────────────────────────────────────────
def classify(value: str, root: Path) -> str:
    """empty | relative | here (full, this computer) | foreign (full, the other one)."""
    v = (value or "").strip()
    if not v:
        return "empty"
    if is_beyond_root(v):
        return "relative"
    if is_windows_absolute(v):
        return "here" if ON_WINDOWS else "foreign"
    s = v.replace("\\", "/")
    if not s.startswith("/"):
        return "relative"
    top = s.lstrip("/").split("/", 1)[0]
    if top and (root / top).exists():
        return "relative"                       # "/biota/…", "/2026-10-30/…"
    if top.casefold() in SYSTEM_TOPS:
        return "foreign" if ON_WINDOWS else "here"
    return "relative"                           # unknown: leave it alone


def translate(value: str, root: Path, want_dir: bool) -> str | None:
    """A full path from the other computer, as a full path HERE — or None.
    Anchored on the deepest folder name it shares with `root`'s own path."""
    p = _parts(value)
    if p is None:
        return None
    pf = [x.casefold() for x in p[1]]
    anc = [root] + list(root.parents)
    for a in anc:                               # deepest ancestor first
        name = a.name.casefold()
        if not name or name not in pf:
            continue
        i = len(pf) - 1 - pf[::-1].index(name)  # last occurrence
        cand = Path(a, *p[1][i + 1:])
        if (cand.is_dir() if want_dir else cand.exists()):
            return str(cand)
    return None


def convert(value: str, root: Path, col: str):
    """(new value, what) — what: same | relative | translated | other-drive | not-found."""
    k = classify(value, root)
    if k in ("empty", "relative"):
        return value, "same"
    full = value
    if k == "foreign":
        full = translate(value, root, want_dir=(col == "File:Directory"))
        if full is None:
            return value, "not-found"
    new = to_relative(full, str(root))
    if new == full:
        return value, "other-drive"
    return new, ("translated" if k == "foreign" else "relative")


# ── one list ───────────────────────────────────────────────────────────────
def plan_list(path: Path, root: Path):
    with open(path, encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh, delimiter=";")
        header = next(reader, None)
        rows = list(reader)
    if not header:
        return None
    idx = {c: header.index(c) for c in COLUMNS if c in header}
    counts, examples, missing = {}, [], []
    changed_rows = 0
    for row in rows:
        changed = False
        for c, i in idx.items():
            if i >= len(row):
                continue
            new, what = convert(row[i], root, c)
            counts[what] = counts.get(what, 0) + 1
            if new != row[i]:
                if len(examples) < EXAMPLES:
                    examples.append((row[i], new))
                row[i] = new
                changed = True
            elif what in ("not-found", "other-drive") and len(missing) < EXAMPLES:
                missing.append((what, row[i]))
        if changed:
            changed_rows += 1
            wi = idx.get("WindowsFileName")
            if wi is not None and row[wi] and not to_fs_path(row[wi], str(root)).exists():
                counts["file-gone"] = counts.get("file-gone", 0) + 1
    return {"path": path, "root": root, "header": header, "rows": rows,
            "counts": counts, "examples": examples, "missing": missing,
            "changed": changed_rows}


def write_list(p: dict, backup_dir: Path, trip: Path) -> None:
    src: Path = p["path"]
    dest = backup_dir / src.relative_to(trip / "metadata")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    tmp = src.with_suffix(".csv.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=";", quoting=csv.QUOTE_MINIMAL)
        w.writerow(p["header"])
        w.writerows(p["rows"])
    from utils.atomic_replace import replace_with_retry
    replace_with_retry(tmp, src)
    problems = verify(src, dest, p["root"])
    if problems:
        shutil.copy2(dest, src)
        raise SystemExit(f"Read-back of {src} found differences; the original was put "
                         f"back. Nothing more was changed:\n  " + "\n  ".join(problems))


def _resolved(value: str, root: Path) -> str:
    """What a stored value points at, for comparing before and after."""
    k = classify(value, root)
    if k == "foreign":
        t = translate(value, root, want_dir=False) or translate(value, root, want_dir=True)
        if t:
            value = t
    return os.path.normcase(os.path.normpath(str(to_fs_path(value, str(root)))))


def verify(new_path: Path, old_path: Path, root: Path) -> list:
    def read(p):
        with open(p, encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh, delimiter=";"))
    old, new = read(old_path), read(new_path)
    if len(new) != len(old):
        return [f"{len(new)} rows now, {len(old)} before"]
    problems = []
    for a, b in zip(old, new):
        for c in COLUMNS:
            if a.get(c) and _resolved(a[c], root) != _resolved(b.get(c, ""), root):
                problems.append(f"{a.get('File:FileName')}: {a[c]} -> {b.get(c)}")
                break
        if len(problems) >= 10:
            break
    return problems


# ── one trip ───────────────────────────────────────────────────────────────
def trip_lists(trip: Path):
    """[(list, root)] for one trip; plus a note when the pictures folder is unknown."""
    meta = trip / "metadata"
    out = []
    active = meta / "active" / "data_files.csv"
    if active.is_file():
        out.append((active, trip))
    review = meta / "review"
    out += [(f, trip) for f in sorted(review.glob("*/frozen/frozen_data_files.csv"))]
    from utils.trip_identity import resolve_trip_picture_root
    pics = resolve_trip_picture_root(str(trip), "trip", active_picturedirectory="")
    days = sorted(review.glob("*/data_files.csv"))
    note = ""
    if pics:
        out += [(f, Path(pics)) for f in days]
    elif days:
        note = (f"{len(days)} day list(s) skipped: this trip's pictures folder is not "
                f"known here (trip.ini picture_root and the CurrentPictures setting).")
    return out, note


def report(p: dict, trip: Path) -> None:
    c = p["counts"]
    rel = p["path"].relative_to(trip)
    if not p["changed"] and not p["missing"]:
        return
    print(f"  {rel}: {len(p['rows'])} rows, {p['changed']} change"
          + "".join(f", {c[k]} {k}" for k in ("relative", "translated") if c.get(k))
          + (f"  — {c['file-gone']} of them name a file that is not there now"
             if c.get("file-gone") else ""))
    for old, new in p["examples"]:
        print(f"      {old}\n   -> {new}")
    for what, v in p["missing"]:
        why = ("on another drive: stays full" if what == "other-drive"
               else "written on the other computer, not found here: left as it is")
        print(f"      {why}: {v}")


def do_trip(trip: Path, apply: bool, stamp: str) -> tuple[int, int]:
    print(f"\n{trip}")
    lists, note = trip_lists(trip)
    if note:
        print(f"  {note}")
    plans = [p for p in (plan_list(f, r) for f, r in lists) if p]
    for p in plans:
        report(p, trip)
    todo = [p for p in plans if p["changed"]]
    rows = sum(p["changed"] for p in todo)
    if not todo:
        print("  Nothing to do: every path is relative already.")
        return 0, 0
    if apply:
        backup = trip / "metadata" / f"backup-relative-{stamp}"
        for p in todo:
            write_list(p, backup, trip)
        print(f"  Done: {rows} rows in {len(todo)} list(s). Backup: {backup}")
    return len(todo), rows


def trips_from_settings(all_trips: bool) -> list[Path]:
    from utils.config import _config
    if all_trips:
        base = _config.get("trip", "tripsrootdirectory", fallback="").strip().strip('"')
        if not base or not Path(base).is_dir():
            raise SystemExit("No trips folder in the settings of the open master.")
        return sorted(d for d in Path(base).iterdir() if (d / "trip.ini").is_file())
    t = _config.get("trip", "tripbiotadatabase", fallback="").strip().strip('"')
    if not t:
        raise SystemExit("No trip is open; give a trip folder or --all.")
    return [Path(t)]


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("trips", nargs="*", type=Path, help="trip folder(s); default: the open trip")
    ap.add_argument("--all", action="store_true", help="every trip of the open master")
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    a = ap.parse_args(argv)
    trips = a.trips or trips_from_settings(a.all)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    lists = rows = 0
    for t in trips:
        if not (t / "trip.ini").is_file():
            print(f"\n{t}\n  Not a trip folder (no trip.ini): skipped.")
            continue
        n, r = do_trip(t, a.apply, stamp)
        lists += n
        rows += r
    if not a.apply:
        print(f"\nDRY RUN — nothing was changed. {rows} rows in {lists} list(s) would "
              f"change. Close SpeciesViewer, then add --apply.")


if __name__ == "__main__":
    main()
