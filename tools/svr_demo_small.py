#!/usr/bin/env python3
"""A small demo set out of the master: 20 pictures a day, RAWs on each trip's first day only.

ONE JOB: for the same demo weeks as svr_demo_extract.py, choose per day at most
--per-day pictures and copy them into <target>/<trip>/<YYYY-MM-DD>/:
  * the trip's FIRST day: the RAW, its .XMP, its PhotoLab .dop and its JPGs — so a
    reader sees RAW + sidecar + PhotoLab working;
  * every later day: the full-size JPGs, each with its picture's .xmp from the
    master beside it (the RAW's own sidecar, under its own name: the day's
    picture grid reads name, colour and stars from a sidecar only, never from
    inside a JPG — see backlog).
Each day's blog.ini comes along. Then (--fill, on by default) every copied JPG gets
the species name, colour, stars, place names and GPS of its picture as the
master's sidecar has them: the JPGs were often exported before the picture was
named or placed (Brazil: 17 of 114 had GPS). Only the COPIES are written. Small enough to carry around and to build a
master from on another computer (the master-move test of a Mac-made master).

A trip that is not in the master yet (Madagascar 2026) comes from its own trip:
FROM_TRIP names the trip folder and its pictures folder; names and stars come
from the trip's day lists, sidecars and .dop files from the day folders, and the
first --days days that hold pictures are used. On its first day only pictures
with a RAW are chosen.

Choice per day: pictures that have a JPG first (they show on the website and in
the blogs), one per species before a second of the same species, best rated first.

INVARIANT: the master and the original folders are only READ. Nothing is written
outside <target>; nothing is invented (no .dop, no .xmp that the master lacks; a JPG-only day
gets the master's own .xmp of the picture, under its own name).
A file already there with the same size is skipped, so a re-run carries on.

    python tools/svr_demo_small.py --target D:/claude/work/demo-small [--per-day 20] [--dry-run]
    python tools/svr_demo_small.py --target D:/claude/work/demo-v2 --per-day 15 \
        --raws "Sri Lanka=5,Brazil=5" --dry-run

--raws (demo v2, 22 Dec 2026): RAWs only for the trips named, and only that many
pictures of the first day; every other day, and every other trip, is JPG only.
The RAW pictures are chosen among the day's chosen pictures. Without --raws:
the first day's pictures all come with their RAW, as before.
"""
from __future__ import annotations

import argparse
import csv
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import svr_demo_extract as big  # noqa: E402  (same weeks, blogs and copy rules)
import svr_demo_jpg_crops as jpg_crops  # noqa: E402

MASTER_PICTURES = big.MASTER_FILES.with_name("data_pictures.csv")

# trip folder name -> (trip folder, its pictures folder, number of days)
FROM_TRIP = {
    "2026 Madagascar": (Path("E:/Dropbox/trips/madagascardb"),
                        Path("D:/CurrentPictures/2026/2026 Madagascar"), 7),
}
# rows of a trip's file list that are not pictures (the tool adds sidecars itself)
NOT_PICTURES = (".xmp", ".dop", ".ini", ".mov", ".mp4", ".png", ".txt")


def trip_pictures(trip_db: Path, pictures_root: Path, ndays: int) -> dict:
    """{day: {picture: {"files", "species", "rate"}}} from a trip's own day lists
    (metadata/review/<day>/data_files.csv + data_pictures.csv): the first `ndays`
    days that hold pictures. Paths in the list are relative to the pictures folder."""
    out = {}
    review = trip_db / "metadata" / "review"
    for day_dir in sorted(p for p in review.iterdir() if p.is_dir()):
        if len(out) >= ndays:
            break
        files_csv, pics_csv = day_dir / "data_files.csv", day_dir / "data_pictures.csv"
        if not files_csv.is_file():
            continue
        info = {}
        if pics_csv.is_file():
            with open(pics_csv, encoding="utf-8", newline="") as fh:
                for r in csv.DictReader(fh, delimiter=";"):
                    info[r["UniquePictureName"].lower()] = (
                        (r.get("WetSoortNaam") or "").strip().lower(),
                        _rating(r.get("Rate")) * 10 + _rating(r.get("Rating")))
        day = {}
        with open(files_csv, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh, delimiter=";"):
                name = r["File:FileName"]
                low = name.lower()
                if low.endswith(NOT_PICTURES) or "-small." in low or low.startswith("._"):
                    continue
                stored = (r.get("WindowsFileName") or "").replace("\\", "/")
                src = Path(stored) if Path(stored).drive else pictures_root / stored.lstrip("/")
                key = (r.get("UniquePictureName") or Path(name).stem).lower()
                pic = day.setdefault(key, {"files": [], "species": "", "rate": 0.0})
                pic["files"].append((src, name))
                pic["species"], pic["rate"] = info.get(key, ("", 0.0))
        if day:
            out[day_dir.name] = day
    return out


def has_raw(pic) -> bool:
    return any(not n.lower().endswith((".jpg", ".jpeg", ".heic", ".heif"))
               for _, n in pic["files"])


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


def choose(pictures: dict, n: int, need_jpg: bool, need_raw: bool = False) -> list:
    """At most n picture keys: with a JPG first, one per species per round, best first."""
    pool = [k for k, p in pictures.items()
            if (has_jpg(p) or not need_jpg) and (has_raw(p) or not need_raw)]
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


# What a finished JPG should carry, from the master's sidecar of its picture.
FILL_TAGS = ["-XMP-dc:Subject", "-XMP-lr:HierarchicalSubject", "-XMP-xmp:Label",
             "-XMP-xmp:Rating", "-XMP-photoshop:Headline", "-XMP-photoshop:City",
             "-XMP-photoshop:State", "-XMP-photoshop:Country",
             "-XMP-iptcCore:Location", "-XMP-iptcCore:CountryCode",
             "-XMP-exif:GPS*",
             # the JPG's own GPS block, WITH its hemisphere: "-gps:all<xmp-exif:all"
             # left GPSLatitudeRef/GPSLongitudeRef out, so Brazil read as north/east
             "-GPS:GPSLatitude<XMP-exif:GPSLatitude", "-GPS:GPSLatitudeRef<XMP-exif:GPSLatitude",
             "-GPS:GPSLongitude<XMP-exif:GPSLongitude", "-GPS:GPSLongitudeRef<XMP-exif:GPSLongitude",
             "-GPS:GPSAltitude<XMP-exif:GPSAltitude", "-GPS:GPSAltitudeRef<XMP-exif:GPSAltitudeRef"]


def picture_sidecar(pic) -> Path | None:
    """The master's .xmp of this picture (beside its RAW), if it has one."""
    for src, name in pic["files"]:
        if not name.lower().endswith((".jpg", ".jpeg")):
            found = big.sidecars(src)
            if found:
                return found[0]
    return None


def fill_jpgs(target: Path, weeks: dict, only_trip: str | None, dry: bool) -> None:
    """Write each copied JPG's name/colour/stars/place/GPS from the master's sidecar,
    in one ExifTool run; then read back and report what the JPGs carry."""
    jobs, no_sidecar = [], 0
    for trip, days in weeks.items():
        if only_trip and only_trip.lower() not in trip.lower():
            continue
        for day, pics in days.items():
            for pic in pics.values():
                jpgs = [target / trip / day / n for _, n in pic["files"]
                        if n.lower().endswith((".jpg", ".jpeg"))]
                jpgs = [j for j in jpgs if j.is_file()]
                if not jpgs:
                    continue
                xmp = picture_sidecar(pic)
                if xmp is None:
                    no_sidecar += len(jpgs)
                    continue
                jobs += [(xmp, j) for j in jpgs]
    print(f"Filling {len(jobs)} JPG(s) from their pictures' sidecars"
          + (f"; {no_sidecar} JPG(s) have no sidecar and keep what they have" if no_sidecar else ""))
    if dry or not jobs:
        return
    with tempfile.NamedTemporaryFile("w", suffix=".args", delete=False, encoding="utf-8") as fh:
        for xmp, jpg in jobs:
            fh.write("\n".join(["-charset", "filename=utf8", "-overwrite_original",
                                "-tagsFromFile", str(xmp), *FILL_TAGS, str(jpg), "-execute", ""]))
        argfile = fh.name
    r = subprocess.run(["exiftool", "-q", "-q", "-charset", "filename=utf8", "-@", argfile],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    Path(argfile).unlink(missing_ok=True)
    if r.stderr.strip():
        print("ExifTool said:\n" + r.stderr.strip()[:2000])
    report(target, only_trip)


def drop_raw_crops(target: Path, dry: bool) -> None:
    """A JPG-only picture's .xmp holds the crop of a RAW that is not here: take it
    out of the COPY, or an older SpeciesViewer crops the JPG a second time."""
    if dry:
        return
    lone = jpg_crops.find(target)
    with tempfile.TemporaryDirectory() as tmp:
        bad = jpg_crops.strip(lone, target, Path(tmp))
    print(f"RAW's crop taken out of {len(lone) - len(bad)} .xmp file(s) of JPG-only pictures"
          + (f"; NOT out of {len(bad)}: {bad}" if bad else ""))


def report(target: Path, only_trip: str | None) -> None:
    """Per trip: JPGs, with a name, with GPS (counted only with its hemisphere) —
    read back from the files themselves."""
    for trip_dir in sorted(p for p in target.iterdir() if p.is_dir()):
        if only_trip and only_trip.lower() not in trip_dir.name.lower():
            continue
        r = subprocess.run(["exiftool", "-q", "-r", "-ext", "jpg", "-T", "-charset",
                            "filename=utf8", "-XMP:Subject", "-GPS:GPSLatitudeRef", str(trip_dir)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        lines = [l.split("\t") for l in r.stdout.splitlines() if l.strip()]
        named = sum(1 for l in lines if l[0] != "-")
        gps = sum(1 for l in lines if len(l) > 1 and l[1] != "-")
        print(f"  {trip_dir.name}: {len(lines)} JPGs, {named} with a name, {gps} with GPS")


def parse_raws(text: str | None) -> dict | None:
    """"Sri Lanka=5,Brazil=5" -> {"sri lanka": 5, "brazil": 5}; None = not given."""
    if text is None:
        return None
    out = {}
    for part in filter(None, (x.strip() for x in text.split(","))):
        name, _, n = part.partition("=")
        out[name.strip().lower()] = int(n or 0)
    return out


def raws_for(trip: str, raws: dict | None) -> int | None:
    """How many first-day RAW pictures `trip` gets; None = the old rule (all)."""
    if raws is None:
        return None
    return next((n for name, n in raws.items() if name in trip.lower()), 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--target", type=Path, required=True)
    ap.add_argument("--per-day", type=int, default=20)
    ap.add_argument("--master-files", type=Path, default=big.MASTER_FILES)
    ap.add_argument("--master-pictures", type=Path, default=MASTER_PICTURES)
    ap.add_argument("--trip", help="only this trip (part of its name)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--raws", help='RAWs only for these trips, so many of the first '
                    'day: "Sri Lanka=5,Brazil=5" (part of the trip name)')
    ap.add_argument("--no-fill", action="store_true",
                    help="leave the copied JPGs as they are")
    ap.add_argument("--fill-only", action="store_true",
                    help="copy nothing; only fill the JPGs already in --target")
    a = ap.parse_args()
    raws = parse_raws(a.raws)

    t0 = time.time()
    weeks = week_pictures(a.master_files, a.master_pictures)
    for trip, (trip_db, pictures_root, ndays) in FROM_TRIP.items():
        if a.trip and a.trip.lower() not in trip.lower():
            continue
        weeks[trip] = trip_pictures(trip_db, pictures_root, ndays)
        big.BLOGS[trip] = lambda day, root=pictures_root: root / day / "blog.ini"
    if a.fill_only:
        fill_jpgs(a.target, weeks, a.trip, a.dry_run)
        drop_raw_crops(a.target, a.dry_run)
        print(f"({time.time() - t0:.0f} s)")
        return
    total = 0
    for trip, days in weeks.items():
        if a.trip and a.trip.lower() not in trip.lower():
            continue
        dops = big.dop_index([FROM_TRIP[trip][1]] if trip in FROM_TRIP else big.WEEKS[trip][2])
        first_day = min(days)
        print(f"{trip}: {len(days)} days", flush=True)
        raw_n = raws_for(trip, raws)
        for day in sorted(days):
            raw_day = day == first_day
            if raw_n is None:                       # the old rule
                keys = choose(days[day], a.per_day, need_jpg=not raw_day,
                              need_raw=raw_day and trip in FROM_TRIP)
                with_raw = set(keys) if raw_day else set()
            else:
                keys = choose(days[day], a.per_day, need_jpg=True)
                with_raw = set()
                if raw_day and raw_n:
                    have = {k: days[day][k] for k in keys if has_raw(days[day][k])}
                    with_raw = set(choose(have, raw_n, need_jpg=False))
            dst_dir = a.target / trip / day
            nbytes = nfiles = no_dop = 0
            for k in keys:
                raw_pic = k in with_raw
                for src, name in days[day][k]["files"]:
                    is_jpg = name.lower().endswith((".jpg", ".jpeg"))
                    if not raw_pic and not is_jpg:
                        continue
                    if not raw_pic:             # the JPG's names for the picture grid
                        sc = picture_sidecar(days[day][k])
                        if sc is not None:
                            nbytes += big.copy(sc, dst_dir / sc.name, a.dry_run)
                            nfiles += 1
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
            kind = (f"{len(with_raw)} with RAW" if with_raw else "JPG only")
            print(f"  {day}  {len(keys):2d} pictures ({species} species, {kind}), "
                  f"{nfiles} files, {nbytes / 1e6:.0f} MB"
                  + (f", {no_dop} RAW(s) without a .dop" if no_dop else ""), flush=True)
            total += nbytes
        big.copy_blogs(a.target, trip, set(days), a.dry_run)
    if not a.no_fill:
        fill_jpgs(a.target, weeks, a.trip, a.dry_run)
        drop_raw_crops(a.target, a.dry_run)
    print(("DRY RUN — nothing copied" if a.dry_run else f"{total / 1e6:.0f} MB copied")
          + f"  ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
