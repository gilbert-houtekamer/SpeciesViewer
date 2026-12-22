#!/usr/bin/env python3
"""Pack the demo master into ONE zip that opens the same on a Mac and on Windows.

ONE JOB: write <demo folder> into a zip, leaving out what does not belong in a
download — the files a Mac leaves beside the real ones on a drive that is not
formatted for the Mac (the T7), and the backups our own repair tools made.

    python tools/svr_demo_zip.py "K:/SpeciesViewer Demo"                    # dry run
    python tools/svr_demo_zip.py "K:/SpeciesViewer Demo" --apply            # write the zip
    python tools/svr_demo_zip.py "K:/SpeciesViewer Demo" --out D:/x.zip --apply
    python tools/svr_demo_zip.py "K:/SpeciesViewer Demo" --leave-out "Card Samples"
    python tools/svr_demo_zip.py "K:/SpeciesViewer Demo/Card Samples"   # its own zip

The dry run also says whether the zip fits GitHub: a release file must be
under 2 GiB, and we aim at 1.9 GB (a file of exactly 2 GiB was refused).

The zip holds one top folder with the demo folder's name, so unzipping gives
"SpeciesViewer Demo/Master", "…/Trips", … ready for Master ▸ Masters ▸ Open
Master from Folder…. Unzipped on a Mac's own disk no '._' files appear (they
only exist on drives that are not formatted for the Mac); on Windows never.

LEFT OUT (each reason counted in the dry run, with examples):
  * Mac files: '._<name>', .DS_Store, __MACOSX/, .Spotlight-V100/, .Trashes/,
    .fseventsd/, .TemporaryItems/
  * Windows files: Thumbs.db, desktop.ini, $RECYCLE.BIN/
  * repair backups: *.pre-move-<time>, *.pre-master-fix-<time>,
    metadata/backup-relative-<time>/
  * the website upload cache admin/FTPcache.json: it belongs to a server and
    names this computer's folders.

INVARIANTS
  * Dry run by default; only --apply writes, and only the zip.
  * The demo folder is only READ: nothing in it is changed or deleted (the Mac
    files on the T7 stay — the Mac owns them).
  * The zip is written to <out>.partial, read back (every entry's CRC checked,
    the entry count compared), and only then renamed to <out>. An existing zip
    is never overwritten without --replace.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
GITHUB_LIMIT = 2 * 1024 ** 3                # one release file must be under this
TARGET = 1.9e9                              # what we aim at, with room to spare

# (reason, folder names left out whole, file name patterns left out)
RULES = (
    ("Mac files", {"__MACOSX", ".Spotlight-V100", ".Trashes", ".fseventsd",
                   ".TemporaryItems"}, ("._*", ".DS_Store")),
    ("Windows files", {"$RECYCLE.BIN"}, ("Thumbs.db", "desktop.ini")),
    ("repair backups", set(), ("*.pre-move-*", "*.pre-master-fix-*")),
)
BACKUP_DIR = "backup-relative-*"            # inside a trip's metadata folder

# Already compressed: stored as they are (deflating a RAW costs time, saves ~0).
STORED = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif", ".avif",
          ".mp4", ".mov", ".m4v", ".zip", ".gz", ".orf", ".ori", ".cr2", ".cr3",
          ".nef", ".nrw", ".arw", ".raf", ".rw2", ".dng", ".pef", ".srw"}


def _dir_reason(name: str, parent: Path) -> str:
    """Why a folder is left out whole, or ""."""
    if name.startswith("._"):
        return "Mac files"
    for reason, dirs, _pats in RULES:
        if name in dirs:
            return reason
    if parent.name == "metadata" and fnmatch.fnmatch(name, BACKUP_DIR):
        return "repair backups"
    return ""


def _file_reason(name: str, rel: str) -> str:
    """Why a file is left out, or ""."""
    for reason, _dirs, pats in RULES:
        if any(fnmatch.fnmatch(name, p) for p in pats):
            return reason
    if rel.endswith("/admin/FTPcache.json") or rel == "admin/FTPcache.json":
        return "website upload cache"
    return ""


def plan(source: Path, leave_out=()) -> dict:
    """What goes in ([(path, name in the zip)]) and what is left out, by reason.
    leave_out: folder names directly in the demo folder to leave out whole
    (the Card Samples, as a download of their own)."""
    top = source.name
    keep, skipped = [], defaultdict(list)
    size = 0
    wanted_out = {n.strip("/\\").lower() for n in leave_out}
    for dirpath, dirs, files in os.walk(source):
        here = Path(dirpath)
        if here == source:
            for d in sorted(dirs):
                if d.lower() in wanted_out:
                    skipped["asked to leave out"].append(d + "/")
            dirs[:] = [d for d in dirs if d.lower() not in wanted_out]
        for d in sorted(dirs):
            why = _dir_reason(d, here)
            if why:
                skipped[why].append((here / d).relative_to(source).as_posix() + "/")
        dirs[:] = sorted(d for d in dirs if not _dir_reason(d, here))
        for f in sorted(files):
            path = here / f
            rel = path.relative_to(source).as_posix()
            why = _file_reason(f, rel)
            if why:
                skipped[why].append(rel)
                continue
            keep.append((path, f"{top}/{rel}"))
            size += path.stat().st_size
    return {"source": source, "keep": keep, "skipped": dict(skipped), "size": size}


def _mb(n: int) -> str:
    return f"{n / 1e6:,.1f} MB" if n < 1e9 else f"{n / 1e9:,.2f} GB"


def report(p: dict, out: Path) -> None:
    print(f"Demo folder: {p['source']}")
    by_top = defaultdict(lambda: [0, 0])
    for path, arc in p["keep"]:
        part = arc.split("/")[1] if arc.count("/") > 1 else "(top)"
        by_top[part][0] += 1
        by_top[part][1] += path.stat().st_size
    print(f"Goes in: {len(p['keep'])} files, {_mb(p['size'])}")
    for part, (n, s) in sorted(by_top.items()):
        print(f"  {part:24} {n:6} files  {_mb(s):>10}")
    if p["skipped"]:
        print("Left out:")
        for why, items in sorted(p["skipped"].items()):
            print(f"  {why}: {len(items)}")
            for x in items[:5]:
                print(f"      {x}")
            if len(items) > 5:
                print(f"      … and {len(items) - 5} more")
    else:
        print("Left out: nothing")
    print(f"Zip: {out}")
    # Pictures hardly compress: the zip is about as big as what goes in.
    if p["size"] >= GITHUB_LIMIT:
        print(f"GitHub: TOO BIG for one release file (must be under 2 GiB, "
              f"{_mb(GITHUB_LIMIT)}); {_mb(p['size'] - TARGET)} to go for the target.")
    elif p["size"] > TARGET:
        print(f"GitHub: fits under 2 GiB, but above the {_mb(int(TARGET))} target.")
    else:
        print(f"GitHub: fits ({_mb(p['size'])}, target {_mb(int(TARGET))}).")


def write_zip(p: dict, out: Path) -> None:
    partial = out.with_name(out.name + ".partial")
    out.parent.mkdir(parents=True, exist_ok=True)
    t0, done, last = time.time(), 0, 0.0
    with zipfile.ZipFile(partial, "w", allowZip64=True) as z:
        for i, (path, arc) in enumerate(p["keep"], 1):
            how = (zipfile.ZIP_STORED if path.suffix.lower() in STORED
                   else zipfile.ZIP_DEFLATED)
            z.write(path, arc, compress_type=how)
            done += path.stat().st_size
            if time.time() - last > 5 or i == len(p["keep"]):
                last = time.time()
                print(f"  {i}/{len(p['keep'])} files, {_mb(done)} "
                      f"({time.time() - t0:.0f}s)")
    with zipfile.ZipFile(partial) as z:
        bad = z.testzip()
        n = len(z.infolist())
    if bad or n != len(p["keep"]):
        raise SystemExit(f"The zip did not read back cleanly ({bad or f'{n} entries'}); "
                         f"left as {partial}.")
    os.replace(partial, out)
    print(f"\nDone: {out} ({_mb(out.stat().st_size)}), read back OK, "
          f"{time.time() - t0:.0f}s.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("source", type=Path, help="the demo folder, e.g. 'K:/SpeciesViewer Demo'")
    ap.add_argument("--out", type=Path, help="the zip (default: build/<demo folder>.zip)")
    ap.add_argument("--apply", action="store_true", help="write the zip")
    ap.add_argument("--replace", action="store_true", help="overwrite an existing zip")
    ap.add_argument("--leave-out", action="append", default=[], metavar="FOLDER",
                    help="a folder in the demo folder to leave out (repeatable)")
    a = ap.parse_args(argv)
    source = a.source.resolve()
    out = (a.out or REPO / "build" / f"{source.name}.zip").resolve()
    if not source.is_dir():
        raise SystemExit(f"{source} is not a folder (drive not attached?).")
    if out.is_relative_to(source):
        raise SystemExit("The zip cannot go inside the demo folder itself.")
    missing = [n for n in a.leave_out if not (source / n).is_dir()]
    if missing:
        raise SystemExit(f"Not a folder in {source}: {', '.join(missing)}")
    p = plan(source, a.leave_out)
    report(p, out)
    if out.exists() and not a.replace:
        print(f"\n{out} exists already: add --replace to overwrite it.")
        return 1 if a.apply else 0
    if not a.apply:
        print("\nDRY RUN — nothing was written. Add --apply to write the zip.")
        return 0
    write_zip(p, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
