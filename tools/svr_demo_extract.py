#!/usr/bin/env python3
"""Copy demo weeks out of the master into day folders — material for the Getting Started.

ONE JOB: for each demo week, copy every master picture taken on those days (its RAW,
the RAW's .XMP beside it in the master, its JPGs) into
<target>/<trip>/<YYYY-MM-DD>/, and add the picture's PhotoLab .dop from the original
day folders (the master keeps no .dop). The result reads in as ordinary folders.

INVARIANT: the master and the original folders are only READ. Nothing is written
outside <target>; a file already there with the same size is skipped, so a re-run
after an interruption carries on where it stopped.

    python tools/svr_demo_extract.py --target H:/demo/full [--dry-run] [--trip Gambia]

Only real animals and plants come along: the master holds the pictures that were kept
and named.
"""
from __future__ import annotations

import argparse
import csv
import shutil
import time
from collections import defaultdict
from pathlib import Path

MASTER_FILES = Path("E:/Dropbox/naturedb/metadata/active/data_files.csv")

# trip folder name -> (first day, last day, folders holding the original .dop files)
WEEKS = {
    "2025 Gambia":     ("2025:02:24", "2025:03:02", [Path("//HoutekamerNAS/Photo/2025/gambia")]),
    "2026 Brazil":     ("2026:08:28", "2026:09:03", [Path("D:/CurrentPictures/2026/2026 Brazil")]),
    "2024 Costa Rica": ("2024:11:19", "2024:11:25", [Path("//HoutekamerNAS/Photo/2024/2024 Costa Rica")]),
    "2018 Sri Lanka":  ("2018:11:17", "2018:11:23", [Path("//HoutekamerNAS/Photo/2018/2018 november sri lanka")]),
}


# Where each day's blog text lives: the day folder's blog.ini, or — for a trip whose
# pictures folder is flat (Sri Lanka 2018) — the album's blog_<day>.ini (same format).
BLOGS = {
    "2025 Gambia":     lambda day: Path("//HoutekamerNAS/Photo/2025/gambia") / day / "blog.ini",
    "2026 Brazil":     lambda day: Path("D:/CurrentPictures/2026/2026 Brazil") / day / "blog.ini",
    "2024 Costa Rica": lambda day: Path("//HoutekamerNAS/Photo/2024/2024 Costa Rica") / day / "blog.ini",
    "2018 Sri Lanka":  lambda day: Path("E:/Dropbox/virttrips/srilanka/metadata/blog") / f"blog_{day}.ini",
}


def copy_blogs(target: Path, trip: str, days, dry: bool) -> None:
    """Each day's blog text as <day>/blog.ini; one already there is never replaced."""
    for day in sorted(days):
        src, dst = BLOGS[trip](day), target / trip / day / "blog.ini"
        if dst.exists():
            continue
        if not src.is_file():
            print(f"  ! no blog text for {day}: {src}")
            continue
        if not dry:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        print(f"  blog {day} <- {src}")


def week_rows(master_files: Path) -> dict:
    """{trip: [(day, source Path, file name)]} for every master file in a demo week."""
    out = defaultdict(list)
    with open(master_files, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            d = (r.get("EXIF:DateTimeOriginal") or "")[:10]
            for trip, (first, last, _) in WEEKS.items():
                if first <= d <= last:
                    out[trip].append((d.replace(":", "-"), Path(r["WindowsFileName"]),
                                      r["File:FileName"]))
    return out


def dop_index(roots: list) -> dict:
    """{lower-case .dop name: Path} under the original folders (one listing each)."""
    idx = {}
    for root in roots:
        if root.is_dir():
            for p in root.rglob("*.dop"):
                idx.setdefault(p.name.lower(), p)
        else:
            print(f"  ! original folder not reachable: {root}")
    return idx


def sidecars(src: Path) -> list:
    """The .xmp beside a RAW in the master (either case)."""
    return [p for p in (src.with_suffix(".XMP"), src.with_suffix(".xmp")) if p.is_file()][:1]


def copy(src: Path, dst: Path, dry: bool) -> int:
    """Copy unless dst already has the same size; returns bytes copied."""
    try:
        size = src.stat().st_size
    except OSError:
        print(f"  ! missing in master: {src}")
        return 0
    if dst.exists() and dst.stat().st_size == size:
        return 0
    if not dry:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    return size


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--target", type=Path, required=True)
    ap.add_argument("--master-files", type=Path, default=MASTER_FILES)
    ap.add_argument("--trip", help="only this trip (part of its name)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    t0 = time.time()
    rows = week_rows(a.master_files)
    for trip, items in rows.items():
        if a.trip and a.trip.lower() not in trip.lower():
            continue
        print(f"{trip}: {len(items)} master files", flush=True)
        dops = dop_index(WEEKS[trip][2])
        n = done = no_dop = 0
        for day, src, name in items:
            dst_dir = a.target / trip / day
            done += copy(src, dst_dir / name, a.dry_run)
            for sc in sidecars(src):
                done += copy(sc, dst_dir / sc.name, a.dry_run)
            if src.suffix.lower() != ".jpg":
                dop = dops.get(f"{name}.dop".lower())
                if dop:
                    done += copy(dop, dst_dir / dop.name, a.dry_run)
                else:
                    no_dop += 1
            n += 1
            if n % 100 == 0:
                print(f"  {n}/{len(items)}  {done / 1e9:.1f} GB  "
                      f"{time.time() - t0:.0f} s", flush=True)
        print(f"  done: {n} files, {done / 1e9:.1f} GB copied, "
              f"{no_dop} without a .dop  ({time.time() - t0:.0f} s)", flush=True)
        copy_blogs(a.target, trip, {day for day, _, _ in items}, a.dry_run)
    print("DRY RUN — nothing copied" if a.dry_run else f"Finished in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
