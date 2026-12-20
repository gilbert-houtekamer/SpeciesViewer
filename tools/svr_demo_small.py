#!/usr/bin/env python3
"""A small demo set out of the master: 20 pictures a day, RAWs on each trip's first day only.

ONE JOB: for the same demo weeks as svr_demo_extract.py, choose per day at most
--per-day pictures and copy them into <target>/<trip>/<YYYY-MM-DD>/:
  * the trip's FIRST day: the RAW, its .XMP, its PhotoLab .dop and its JPGs — so a
    reader sees RAW + sidecar + PhotoLab working;
  * every later day: the full-size JPGs only. A JPG carries its species name,
    colour, stars and GPS inside itself (DxO writes them in), so no sidecar is
    needed or made.
Each day's blog.ini comes along. Small enough to carry around and to build a
master from on another computer (the master-move test of a Mac-made master).

Choice per day: pictures that have a JPG first (they show on the website and in
the blogs), one per species before a second of the same species, best rated first.

INVARIANT: the master and the original folders are only READ. Nothing is written
outside <target>; nothing is invented (no .dop, no .xmp that the master lacks).
A file already there with the same size is skipped, so a re-run carries on.

    python tools/svr_demo_small.py --target D:/demo-small [--per-day 20] [--dry-run]
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import svr_demo_extract as big  # noqa: E402  (same weeks, blogs and copy rules)

MASTER_PICTURES = big.MASTER_FILES.with_name("data_pictures.csv")


def _rating(v) -> float:
    try:
        return float(v or 0)
    except ValueError:
        return 0.0


def week_pictures(master_files: Path, master_pictures: Path) -> dict:
    """{trip: {day: {picture: {"files": [(Path, name)], "species": str, "rate": float}}}}"""
    info = {}
    with open(master_pictures, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            info[r["UniquePictureName"].lower()] = (
                (r.get("WetSoortNaam") or "").strip().lower(),
                _rating(r.get("Rate")) * 10 + _rating(r.get("Rating")))
    out = defaultdict(lambda: defaultdict(dict))
    with open(master_files, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            d = (r.get("EXIF:DateTimeOriginal") or "")[:10]
            for trip, (first, last, _) in big.WEEKS.items():
                if not first <= d <= last:
                    continue
                name = r["File:FileName"]
                if "-small." in name.lower():
                    continue                    # website copy, made again by the app
                key = (r.get("UniquePictureName") or Path(name).stem).lower()
                pic = out[trip][d.replace(":", "-")].setdefault(
                    key, {"files": [], "species": "", "rate": 0.0})
                pic["files"].append((Path(r["WindowsFileName"]), name))
                pic["species"], pic["rate"] = info.get(key, ("", 0.0))
    return out


def has_jpg(pic) -> bool:
    return any(n.lower().endswith((".jpg", ".jpeg")) for _, n in pic["files"])


def choose(pictures: dict, n: int, need_jpg: bool) -> list:
    """At most n picture keys: with a JPG first, one per species per round, best first."""
    pool = [k for k, p in pictures.items() if has_jpg(p) or not need_jpg]
    pool.sort(key=lambda k: (not has_jpg(pictures[k]), -pictures[k]["rate"], k))
    chosen, seen = [], set()
    while pool and len(chosen) < n:
        rest = []
        for k in pool:
            sp = pictures[k]["species"]
            if len(chosen) < n and sp not in seen:
                chosen.append(k)
                seen.add(sp)
            else:
                rest.append(k)
        if len(rest) == len(pool):              # every species had its turn: next round
            seen.clear()
        pool = rest
    return chosen


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--target", type=Path, required=True)
    ap.add_argument("--per-day", type=int, default=20)
    ap.add_argument("--master-files", type=Path, default=big.MASTER_FILES)
    ap.add_argument("--master-pictures", type=Path, default=MASTER_PICTURES)
    ap.add_argument("--trip", help="only this trip (part of its name)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    t0 = time.time()
    weeks = week_pictures(a.master_files, a.master_pictures)
    total = 0
    for trip, days in weeks.items():
        if a.trip and a.trip.lower() not in trip.lower():
            continue
        dops = big.dop_index(big.WEEKS[trip][2])
        first_day = min(days)
        print(f"{trip}: {len(days)} days", flush=True)
        for day in sorted(days):
            raw_day = day == first_day
            keys = choose(days[day], a.per_day, need_jpg=not raw_day)
            dst_dir = a.target / trip / day
            nbytes = nfiles = no_dop = 0
            for k in keys:
                for src, name in days[day][k]["files"]:
                    is_jpg = name.lower().endswith((".jpg", ".jpeg"))
                    if not raw_day and not is_jpg:
                        continue
                    nbytes += big.copy(src, dst_dir / name, a.dry_run)
                    nfiles += 1
                    if is_jpg:
                        continue
                    for sc in big.sidecars(src):
                        nbytes += big.copy(sc, dst_dir / sc.name, a.dry_run)
                        nfiles += 1
                    dop = dops.get(f"{name}.dop".lower())
                    if dop:
                        nbytes += big.copy(dop, dst_dir / dop.name, a.dry_run)
                        nfiles += 1
                    else:
                        no_dop += 1
            species = len({days[day][k]["species"] for k in keys})
            kind = "RAW + JPG" if raw_day else "JPG only"
            print(f"  {day}  {len(keys):2d} pictures ({species} species, {kind}), "
                  f"{nfiles} files, {nbytes / 1e6:.0f} MB"
                  + (f", {no_dop} RAW(s) without a .dop" if no_dop else ""), flush=True)
            total += nbytes
        big.copy_blogs(a.target, trip, set(days), a.dry_run)
    print(("DRY RUN — nothing copied" if a.dry_run else f"{total / 1e6:.0f} MB copied")
          + f"  ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
