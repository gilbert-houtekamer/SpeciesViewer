#!/usr/bin/env python3
"""Put a master and its folders into ONE folder on the same drive — a test of
moving a master (22 Dec 2026, the Demo master on the T7).

ONE JOB: from
    K:/SpeciesViewerDemo                      (the collection)
    K:/SpeciesViewerData/{Trips,Albums,CurrentPictures,…}
to
    K:/SpeciesViewer Demo/Master
    K:/SpeciesViewer Demo/{Trips,Albums,CurrentPictures,…}
by two folder RENAMES (same drive: nothing is copied, nothing can be half
moved), then re-point this computer's settings of that master and the
master's description file (speciesviewer-master.ini).

    python tools/svr_master_into_one_folder.py Demo "K:/SpeciesViewer Demo"           # dry run
    python tools/svr_master_into_one_folder.py Demo "K:/SpeciesViewer Demo" --apply

Close SpeciesViewer first.

INVARIANTS
  * Dry run by default; --apply moves.
  * Refuses unless Trips, Albums and CurrentPictures sit in one folder (which
    moves whole, so anything else in it — Card Samples — comes along), the
    target does not exist, and both are on the same drive.
  * Settings files are copied to <file>.pre-move-<time> before they change.
  * The picture lists INSIDE the master are not edited: they are relative
    (tools/svr_relativize_trip_paths.py first).
  * The master folder each trip and album names (master_repository_disk in
    trip.ini, virttrip.ini and the master's trip list admin/trip_admin.csv) is
    re-pointed ONLY where it is exactly the old master folder: a value written
    on the other computer (/Volumes/...) is that computer's and stays. Each
    changed file is copied to <file>.pre-move-<time> first.
"""
from __future__ import annotations

import argparse
import configparser
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "speciesviewer"))


def _settings_files(name: str):
    from utils import masters
    from utils.config import CONFIG_FILENAME
    for m in masters.load()["masters"]:
        if m["name"] == name:
            d = masters.folder_of(m)
            return d / "config" / CONFIG_FILENAME, [
                d / "config" / CONFIG_FILENAME, d / "runtime" / "svconfig.ini",
                d / "state" / "sv_gui_cache.json"]
    raise SystemExit(f"No master called {name!r} on this computer.")


def _get(cfg, section, key) -> str:
    return cfg.get(section, key, fallback="").strip().strip('"')


def plan(name: str, target: Path) -> dict:
    from utils.ini_io import read_ini
    config, files = _settings_files(name)
    cfg = configparser.ConfigParser(interpolation=None)
    read_ini(cfg, config)
    collection = Path(_get(cfg, "master", "masterbiotadatabase"))
    roots = {k: Path(_get(cfg, s, key)) for k, s, key in (
        ("trips", "trip", "tripsrootdirectory"),
        ("albums", "virttrip", "virttriprootdirectory"),
        ("pictures", "currentpictures", "rootdirectory"))}
    problems = []
    parents = {os.path.normcase(str(p.parent)) for p in roots.values()}
    data = next(iter(roots.values())).parent
    if len(parents) != 1:
        problems.append("Trips, Albums and CurrentPictures are not in one folder: "
                        + ", ".join(str(p) for p in roots.values()))
    if not collection.is_dir():
        problems.append(f"The master folder {collection} is not there.")
    if target.exists():
        problems.append(f"{target} exists already.")
    if os.path.splitdrive(str(target))[0].lower() != os.path.splitdrive(str(collection))[0].lower() \
            or os.path.splitdrive(str(data))[0].lower() != os.path.splitdrive(str(collection))[0].lower():
        problems.append("Not all on the same drive: a rename cannot do it.")
    if data == collection or collection.is_relative_to(data):
        problems.append("The master folder is already inside the data folder.")
    new_collection = target / "Master"
    return {"name": name, "config": config, "files": [f for f in files if f.is_file()],
            "collection": collection, "data": data, "target": target,
            "new_collection": new_collection, "roots": roots, "problems": problems,
            "swaps": [(str(collection), str(new_collection)), (str(data), str(target))]}


def _swap_text(text: str, swaps) -> tuple[str, int]:
    """Replace each old folder by the new one where it starts a path; also the
    JSON spelling (doubled backslashes). Case-insensitive, as on Windows."""
    n = 0
    for old, new in swaps:
        for o, w in ((old, new), (old.replace("\\", "\\\\"), new.replace("\\", "\\\\"))):
            pat = re.compile(re.escape(o) + r"(?=$|[\\/\"\s])", re.IGNORECASE | re.MULTILINE)
            text, k = pat.subn(lambda _m, w=w: w, text)
            n += k
    return text, n


_INI_LINE = r"^(master_repository_disk[ \t]*=[ \t]*){old}[ \t]*(?=\r?$)"
_CSV_FIELD = r"(^|;){old}(?=;|\r?$)"


def _swap_label(text: str, old: str, new: str, csv_file: bool) -> tuple[str, int]:
    """Re-point master_repository_disk where it is exactly `old` (any case,
    either slash): an ini line, or a whole field of the trip list."""
    old_pat = re.escape(old.rstrip("\\/")).replace(r"\\", r"[\\/]") + r"[\\/]?"
    pat = re.compile((_CSV_FIELD if csv_file else _INI_LINE).format(old=old_pat),
                     re.IGNORECASE | re.MULTILINE)
    return pat.subn(lambda m: m.group(1) + new, text)


def _read_text(f: Path) -> str:
    raw = f.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")             # a legacy file; written back as UTF-8


def label_files(p: dict) -> list:
    """[(file now, file after the move, new text)] for every trip.ini,
    virttrip.ini and the trip list that names the old master folder."""
    old, new = str(p["collection"]), str(p["new_collection"])
    found = []
    candidates = [(p["collection"] / "admin" / "trip_admin.csv", True)]
    for key, ini_name in (("trips", "trip.ini"), ("albums", "virttrip.ini")):
        root = p["roots"][key]
        if root.is_dir():
            candidates += [(d / ini_name, False) for d in sorted(root.iterdir())
                           if (d / ini_name).is_file()]
    for f, is_csv in candidates:
        if not f.is_file():
            continue
        text, n = _swap_label(_read_text(f), old, new, is_csv)
        if n:
            found.append((f, _after_move(f, p), text, n))
    return found


def _after_move(f: Path, p: dict) -> Path:
    """Where file f is once the two folders are renamed."""
    if f.is_relative_to(p["collection"]):
        return p["new_collection"] / f.relative_to(p["collection"])
    return p["target"] / f.relative_to(p["data"])


def report(p: dict) -> None:
    print(f"Master {p['name']!r}")
    print(f"  move  {p['data']}\n    ->  {p['target']}   (with everything in it)")
    print(f"  move  {p['collection']}\n    ->  {p['new_collection']}")
    for f in p["files"]:
        _t, n = _swap_text(f.read_text(encoding="utf-8"), p["swaps"])
        print(f"  settings: {f.name}: {n} path(s) re-pointed")
    print(f"  description file: folders become ../Trips, ../Albums, ../CurrentPictures")
    labels = label_files(p)
    for f, _after, _t, n in labels:
        what = "trip list" if f.suffix == ".csv" else f"{f.parent.name}/{f.name}"
        print(f"  master folder named in {what}: {n} re-pointed")
    if not labels:
        print("  no trip or album names the old master folder")
    for x in p["problems"]:
        print(f"  REFUSED: {x}")


def apply(p: dict) -> None:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    texts = {}
    for f in p["files"]:
        shutil.copy2(f, f.with_name(f"{f.name}.pre-move-{stamp}"))
        texts[f] = _swap_text(f.read_text(encoding="utf-8"), p["swaps"])[0]
    labels = label_files(p)
    for f, _after, _t, _n in labels:
        shutil.copy2(f, f.with_name(f"{f.name}.pre-move-{stamp}"))
    os.rename(p["data"], p["target"])
    try:
        os.rename(p["collection"], p["new_collection"])
    except OSError:
        os.rename(p["target"], p["data"])            # undo the first move
        raise
    for f, t in texts.items():
        f.write_text(t, encoding="utf-8")
    for _f, after, t, _n in labels:
        with open(after, "w", encoding="utf-8", newline="") as fh:
            fh.write(t)
    manifest = p["new_collection"] / "speciesviewer-master.ini"
    if manifest.is_file():
        from utils.ini_io import read_ini
        ini = configparser.ConfigParser(interpolation=None)
        read_ini(ini, manifest)
        if not ini.has_section("folders"):
            ini.add_section("folders")
        for key, root in p["roots"].items():
            ini.set("folders", key, "../" + root.name)
        if ini.has_option("folders", "gpslogs"):
            ini.set("folders", "gpslogs", "../" + p["roots"]["pictures"].name + "/gpslogs")
        head = "".join(l for l in manifest.read_text(encoding="utf-8").splitlines(True)
                       if l.startswith("#"))
        with open(manifest, "w", encoding="utf-8") as fh:
            fh.write(head)
            ini.write(fh)
    print(f"\nDone. Settings backups: *.pre-move-{stamp}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("master", help="the master's name on this computer")
    ap.add_argument("target", type=Path, help="the new folder, e.g. 'K:/SpeciesViewer Demo'")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    p = plan(a.master, a.target)
    report(p)
    if p["problems"]:
        raise SystemExit("\nNothing was changed.")
    if not a.apply:
        print("\nDRY RUN — nothing was changed. Close SpeciesViewer, then add --apply.")
        return
    apply(p)


if __name__ == "__main__":
    main()
