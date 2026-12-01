"""Give master pictures without a country the country of their place or day.

    python tools/svr_fill_country.py --from 2025-11-01 --to 2025-11-25          # dry run
    python tools/svr_fill_country.py --from 2025-11-01 --to 2025-11-25 --apply  # SV closed

For pictures without GPS a country cannot be looked up; it is taken from the
other master pictures in the date range, in this order:
  1. place: other pictures with the same Location text all have one country;
  2. day:   every picture of that day with a country has the same one;
  3. time:  a day that crossed a border — the nearest picture before AND the
            nearest after (within 3 hours) have the same country.
Otherwise the picture is left alone and listed.

Only an EMPTY Country is filled; nothing else changes. Written to the picture's
own truth first (its .xmp, or the file itself; geo_backfill._write_targets),
read back, then the master list (MasterDB.apply_location_fields) for the
pictures whose files carry it.

ONE JOB: fill an empty country from its neighbours. INVARIANT: a country
already there is never changed; a guess two neighbours disagree on is never made.
"""

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

SV = Path(__file__).resolve().parents[1] / "speciesviewer"
sys.path.insert(0, str(SV))

from utils.config import _config  # noqa: E402

ACTIVE = Path("metadata") / "active"
WINDOW_S = 3 * 3600


def _when(r):
    try:
        return datetime.strptime((r.get("DateTimeOriginal") or "")[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def _one(values):
    vals = {v for v in values if v}
    return vals.pop() if len(vals) == 1 else ""


def plan(rows):
    """rows: picture dicts of the date range. ([(upn, country, how)], [(upn, why)])."""
    known = [r for r in rows if (r.get("Country") or "").strip()]
    by_place, by_day = defaultdict(list), defaultdict(list)
    for r in known:
        c = r["Country"].strip()
        if (r.get("Location") or "").strip():
            by_place[r["Location"].strip().lower()].append(c)
        by_day[(r.get("DateTimeOriginal") or "")[:10]].append(c)
    timed = sorted(((t, r["Country"].strip()) for r in known if (t := _when(r))),
                   key=lambda x: x[0])
    todo, held = [], []
    for r in rows:
        if (r.get("Country") or "").strip():
            continue
        upn = r["UniquePictureName"]
        place = (r.get("Location") or "").strip().lower()
        c = _one(by_place.get(place, [])) if place else ""
        if c:
            todo.append((upn, c, "place")); continue
        c = _one(by_day.get((r.get("DateTimeOriginal") or "")[:10], []))
        if c:
            todo.append((upn, c, "day")); continue
        t = _when(r)
        if t:
            before = [x for x in timed if x[0] <= t and (t - x[0]).total_seconds() <= WINDOW_S]
            after = [x for x in timed if x[0] >= t and (x[0] - t).total_seconds() <= WINDOW_S]
            if before and after and before[-1][1] == after[0][1]:
                todo.append((upn, before[-1][1], "time")); continue
        held.append((upn, "no place or day agrees on one country"))
    return todo, held


def _read_rows(master, d0, d1):
    csv.field_size_limit(10_000_000)
    out = []
    with open(master / ACTIVE / "data_pictures.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            d = (r.get("DateTimeOriginal") or "")[:10].replace(":", "-")
            if d0 <= d <= d1:
                out.append(r)
    return out


def apply(db, todo, log=print):
    from engine.exif_writer import run_exiftool_files
    from engine.geo_backfill import _write_targets
    from gui.geolocate import write_location_batch
    by_country = defaultdict(list)
    for upn, c, _ in todo:
        by_country[c].append(upn)
    done, problems = {}, []
    for c, upns in by_country.items():
        files_of = {u: _write_targets(db, [u]) for u in upns}
        files = [f for fs in files_of.values() for f in fs]
        write_location_batch(files, {"Country": c}, overwrite=False)
        got = {}
        for i in range(0, len(files), 400):
            res = run_exiftool_files(["-j", "-XMP-photoshop:Country"], files[i:i + 400])
            for d in json.loads(res.stdout or "[]"):
                got[str(Path(d["SourceFile"])).lower()] = str(d.get("Country", ""))
        for u, fs in files_of.items():
            if not fs:
                problems.append(f"{u}: no sidecar or JPG to write")
            elif all(got.get(str(Path(f)).lower()) == c for f in fs):
                done[u] = {"Country": c}
            else:
                problems.append(f"{u}: the country did not land in "
                                + ", ".join(Path(f).name for f in fs
                                            if got.get(str(Path(f)).lower()) != c))
        log(f"  {c}: {sum(1 for u in upns if u in done)}/{len(upns)}")
    db.apply_location_fields(done)
    return len(done), problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="d0", required=True, help="first day, YYYY-MM-DD")
    ap.add_argument("--to", dest="d1", required=True, help="last day, YYYY-MM-DD")
    ap.add_argument("--master", help="the master folder (default: from the settings)")
    ap.add_argument("--apply", action="store_true", help="write (SpeciesViewer closed)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    master = Path(a.master or _config.get("master", "masterbiotadatabase",
                                          fallback="").strip().strip('"'))
    rows = _read_rows(master, a.d0, a.d1)
    todo, held = plan(rows)
    empty = sum(1 for r in rows if not (r.get("Country") or "").strip())
    print(f"{len(rows)} pictures {a.d0} … {a.d1}; without a country: {empty}")
    summary = defaultdict(int)
    for _, c, how in todo:
        summary[(c, how)] += 1
    for (c, how), n in sorted(summary.items()):
        print(f"  {n:5}  → {c}   (by {how})")
    days = defaultdict(int)
    by_upn = {r["UniquePictureName"]: r for r in rows}
    for upn, _ in held:
        days[(by_upn[upn].get("DateTimeOriginal") or "")[:10]] += 1
    if held:
        print(f"  left alone: {len(held)} — "
              + ", ".join(f"{d} ({n})" for d, n in sorted(days.items())))
    if not a.apply:
        print("\nDry run: nothing changed. Close SpeciesViewer, then run again with --apply.")
        return 0
    from db.master_db import MasterCheckpointWorker, MasterDB
    db = MasterDB(master)
    db.ensure_fresh()
    print(f"\nWriting {len(todo)} countries ...", flush=True)
    n, problems = apply(db, todo)
    MasterCheckpointWorker.get(master).flush()
    print(f"Country written and checked: {n} pictures. Problems: {len(problems)}")
    for p in problems:
        print(f"  PROBLEM {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
