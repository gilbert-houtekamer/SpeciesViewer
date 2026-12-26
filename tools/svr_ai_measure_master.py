"""Measure the master's pictures with the AI, so their score gets AI points.

    python tools/svr_ai_measure_master.py --master E:/Dropbox/naturedb             # measure (dry run)
    python tools/svr_ai_measure_master.py --master E:/Dropbox/naturedb --apply     # SV closed

Step 5 of docs/plans/ai_rating_points_plan.md. Pictures that reach the master
through a trip bring their measurement along (the day folder's .sv_ai.csv);
the pictures already in it were never measured and count as neutral (7).

Plants and fungi are skipped: the AI does not rank them (they keep 7).

DRY RUN = the measuring. It looks at each picture's camera frame (the RAW's
embedded JPEG; a JPG only for pictures without a RAW), in parts of 500, and
writes every result to a report in app-data (reports/ai_master_<name>.csv).
It changes nothing in the master. Stopped half-way? Run it again: the AI's own
cache makes the pictures already measured go fast.

--apply (only for the master that is active in SpeciesViewer, whose pending
writes it uses) reads that report and writes, for each picture in it, the three AI
columns and its Rate recomputed with the AI points (with the formula of the day it is
applied, not the report's) (MasterDB.
apply_ai_measurement, one journal entry per 2,000 pictures), after a copy of
data_pictures.csv in metadata/active/backup. Only those four columns change.

ONE JOB: fill AIBox / AISharpPct / AIMeasured (and Rate) for master pictures.
INVARIANT: the master is written only with --apply, only from a finished
report of the same master, never a picture or sidecar, and the picture count
before and after is the same.
"""

import argparse
import ast
import csv
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

SV = Path(__file__).resolve().parents[1] / "speciesviewer"
sys.path.insert(0, str(SV))

ACTIVE = Path("metadata") / "active"
PART = 500
APPLY_BATCH = 2000
REPORT_FIELDS = ["Picture", "AIBox", "AISharpPct", "AIMeasured", "RateBefore", "RateAfter", "Source"]
RAW_FIRST = ("orf", "nef", "nrw", "cr2", "cr3", "arw", "rw2", "raf", "pef", "dng", "heic", "heif")

csv.field_size_limit(10**9)


def _rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def _files_of(p: dict) -> list[str]:
    try:
        v = ast.literal_eval(p.get("Files") or "[]")
        return v if isinstance(v, list) else []
    except (ValueError, SyntaxError):
        return []


def active_master() -> str:
    from utils.config import _config
    return _config.get("master", "masterbiotadatabase", fallback="").strip().strip('"')


def report_path(master: Path) -> Path:
    from utils.cache_paths import app_data_dir
    safe = "".join(c if c.isalnum() else "_" for c in str(master))[-60:]
    return app_data_dir() / "reports" / f"ai_master_{safe}.csv"


def source_of(files: list[str], files_rows: dict, master: Path) -> Path | None:
    """The picture's camera frame: its RAW/HEIC, else its largest JPG (not -small)."""
    from engine.handling import resolve_path
    best, best_rank, best_area = None, 99, -1
    for f in files:
        r = files_rows.get(f)
        if not r:
            continue
        ext = (r.get("WindowsExtension") or "").lower()
        if ext in RAW_FIRST:
            rank, area = 0, 0
        elif ext in ("jpg", "jpeg") and "-small" not in f.lower():
            rank = 1
            try:
                w, h = (int(v) for v in (r.get("ImageSize") or "0x0").replace(" ", "x").split("x")[:2])
                area = w * h
            except ValueError:
                area = 0
        else:
            continue
        if rank < best_rank or (rank == best_rank and area > best_area):
            p = Path(resolve_path(r.get("WindowsFileName", ""), str(master)))
            if p.is_file():
                best, best_rank, best_area = p, rank, area
    return best


def todo(pictures: list[dict], redo: bool) -> list[dict]:
    from engine.ai_saved import measured_by
    now = measured_by()
    return [p for p in pictures
            if (redo or (p.get("AIMeasured") or "") != now) and not not_ranked(p)]


def not_ranked(p: dict) -> bool:
    """A plant or a fungus: the AI does not rank it (engine/ai_points.py), so
    measuring it would only cost time."""
    k = (p.get("Kingdom") or "").strip().lower()
    return bool(k) and k != "animalia"


def measure(master: Path, pictures: list[dict], files_rows: dict, limit: int | None,
            fresh: bool = False) -> Path:
    """Measure and write the report; returns its path."""
    from engine.ai_saved import measured_by, row_of
    from engine.day_measure import card_batch, measure_day
    from engine.picture_rate import picture_rate
    version = measured_by()
    pics = pictures[:limit] if limit else pictures
    report = report_path(master)
    report.parent.mkdir(parents=True, exist_ok=True)
    done_before = {}
    if report.exists() and not fresh:
        done_before = {r["Picture"]: r for r in _rows(report) if r.get("AIMeasured") == version}
    by_upn = {p["UniquePictureName"]: p for p in pics}
    srcs, missing = {}, 0
    for p in pics:
        if p["UniquePictureName"] in done_before:
            continue
        s = source_of(_files_of(p), files_rows, master)
        if s is None:
            missing += 1
        else:
            srcs[p["UniquePictureName"]] = s
    print(f"{len(pics)} pictures to measure: {len(done_before)} already in the report, "
          f"{len(srcs)} now, {missing} without a file to look at.", flush=True)
    upn_of = {str(s).lower(): u for u, s in srcs.items()}
    t0 = time.time()
    order = list(srcs.items())
    new = open(report, "a" if done_before else "w", encoding="utf-8", newline="")
    with new:
        w = csv.DictWriter(new, fieldnames=REPORT_FIELDS, delimiter=";")
        if not done_before:
            w.writeheader()
        done = 0
        for i in range(0, len(order), PART):
            part = card_batch([s for _, s in order[i:i + PART]])
            measure_day(part, "", str(master), names=False)
            for b in part:
                r = row_of(b, version)
                upn = upn_of.get(str(b["src"]).lower())
                if not r or not upn:
                    continue
                p = by_upn[upn]
                fd = {f: dict(files_rows[f]) for f in _files_of(p) if f in files_rows}
                before = picture_rate({**p, "Files": _files_of(p), "AIMeasured": ""}, fd)
                after = picture_rate({**p, "Files": _files_of(p), **{k: r[k] for k in ("AIBox", "AISharpPct", "AIMeasured")}}, fd)
                w.writerow({**r, "Picture": upn, "RateBefore": before, "RateAfter": after,
                            "Source": b["src"].suffix.lower().lstrip(".")})
            new.flush()
            done += len(part)
            el = time.time() - t0
            left = (len(order) - done) * el / done if done else 0
            print(f"  {done}/{len(order)} measured, {el / 60:.1f} min, about {left / 60:.0f} min to go",
                  flush=True)
    return report


def summary(report: Path) -> None:
    from collections import Counter
    rows = _rows(report)
    from engine.ai_points import ai_points
    pts = Counter(ai_points(r) for r in rows)
    found = sum(1 for r in rows if r.get("AIBox"))
    src = Counter(r.get("Source", "") for r in rows)
    print(f"\nReport: {report}\n  {len(rows)} pictures measured, animal found in {found}; "
          f"looked at: " + ", ".join(f"{n} {s}" for s, n in src.most_common()))
    print("  AI points: " + ", ".join(f"{k}:{v}" for k, v in sorted(pts.items())))
    print(f"  distinct Rates before {len({r['RateBefore'] for r in rows})}, "
          f"after {len({r['RateAfter'] for r in rows})}")


def apply(master: Path, report: Path) -> int:
    from db.master_db import MasterCheckpointWorker, MasterDB
    rows = _rows(report)
    if not rows:
        print("The report is empty: nothing to write.")
        return 1
    from engine.picture_rate import picture_rate
    pics_csv = master / ACTIVE / "data_pictures.csv"
    pictures = {p["UniquePictureName"]: p for p in _rows(pics_csv)}
    n_before = len(pictures)
    files_rows = {r["File:FileName"]: r for r in _rows(master / ACTIVE / "data_files.csv")}

    def rate(r):
        """The Rate with today's formula (the report's may be older)."""
        p = pictures.get(r["Picture"])
        if p is None:
            return r["RateAfter"]
        fl = _files_of(p)
        return picture_rate({**p, "Files": fl, **{k: r[k] for k in ("AIBox", "AISharpPct", "AIMeasured")}},
                            {f: dict(files_rows[f]) for f in fl if f in files_rows})
    backup = master / ACTIVE / "backup" / f"data_pictures.before-ai-{datetime.now():%Y%m%d-%H%M%S}.csv"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pics_csv, backup)
    print(f"Copy of the picture list: {backup}")
    db = MasterDB(str(master))
    db.ensure_fresh()
    written = 0
    for i in range(0, len(rows), APPLY_BATCH):
        part = {r["Picture"]: {"AIBox": r["AIBox"], "AISharpPct": r["AISharpPct"],
                               "AIMeasured": r["AIMeasured"], "Rate": rate(r)}
                for r in rows[i:i + APPLY_BATCH]}
        written += db.apply_ai_measurement(part)
        print(f"  {min(i + APPLY_BATCH, len(rows))}/{len(rows)}", flush=True)
    db.checkpoint()                          # the CSV now, before it is counted
    MasterCheckpointWorker.get(str(master)).flush()
    db.close()
    after = _rows(pics_csv)
    filled = sum(1 for r in after if r.get("AIMeasured"))
    print(f"Written: {written} pictures. The master has {len(after)} pictures "
          f"(was {n_before}); {filled} carry an AI measurement.")
    if len(after) != n_before:
        print(f"PROBLEM: the picture count changed. The copy is {backup}")
        return 1
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--master", required=True, help="the master folder")
    ap.add_argument("--apply", action="store_true",
                    help="write the report into the master (SpeciesViewer closed)")
    ap.add_argument("--limit", type=int, help="measure only the first N pictures (a trial)")
    ap.add_argument("--redo", action="store_true",
                    help="measure again pictures that already carry this version's measurement")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    master = Path(a.master)
    if not (master / ACTIVE / "data_pictures.csv").is_file():
        from utils.drives import missing_drive
        drive = missing_drive(master)
        print(f"No master at {master}" + (f": the drive {drive} is not attached. Nothing is lost."
                                           if drive else "."))
        return 1
    report = report_path(master)
    if a.apply:
        active = active_master()
        if not active or Path(active).resolve() != master.resolve():
            print(f"{master} is not the active master in SpeciesViewer (that is {active or 'none'}).\n"
                  "Its pending writes belong to the active master: switch to this master in "
                  "SpeciesViewer, close it, and run again.")
            return 1
        if not report.exists():
            print("No report yet: run without --apply first (that is the measuring).")
            return 1
        summary(report)
        return apply(master, report)
    pictures = _rows(master / ACTIVE / "data_pictures.csv")
    files_rows = {r["File:FileName"]: r for r in _rows(master / ACTIVE / "data_files.csv")}
    work = todo(pictures, a.redo)
    print(f"Master {master}: {len(pictures)} pictures, {len(work)} without this AI version's measurement.")
    measure(master, work, files_rows, a.limit, fresh=a.redo)
    summary(report)
    print("\nDry run: nothing changed in the master. Close SpeciesViewer, then run again with --apply.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
