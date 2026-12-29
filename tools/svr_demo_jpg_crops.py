#!/usr/bin/env python3
"""Take the RAW's crop out of the .xmp of pictures that ship as JPG only.

ONE JOB: in a demo folder, find every .xmp that holds a crop while its picture has a
JPG but no RAW or HEIC beside it, and remove that crop. The JPG was already cut with it; a
SpeciesViewer up to 0.6.4 crops the JPG a second time (GH, 2026-12-29). Names, stars,
colour, place and everything else in the .xmp stay.

    python tools/svr_demo_jpg_crops.py "K:/SpeciesViewer Demo v2"            # dry run
    python tools/svr_demo_jpg_crops.py "K:/SpeciesViewer Demo v2" --apply --backup D:/demo-xmp-backup

INVARIANT: dry run by default. Only for a demo folder: in real collections the RAW may
simply be on another drive. --apply first copies each .xmp to --backup, and afterwards
reads every file again: one that still has its crop, or lost anything else, is put back
from the backup and reported.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "speciesviewer"))

LEAVE = {"_backup", ".trash"}


def _exiftool(options, files) -> list:
    from engine.exif_writer import run_exiftool_files_parallel
    return run_exiftool_files_parallel(options, files) if files else []


def crop_of(xmp: Path):
    from engine.sidecarlib import read_xmp_edits
    return read_xmp_edits(str(xmp))["crop"]


def find(root: Path) -> list:
    """The .xmp files with a crop whose picture is here as JPG only."""
    from utils.raw_extensions import is_jpeg, is_raw_or_heic
    folders: dict = {}
    for p in root.rglob("*"):
        if not p.name.startswith("._") and not LEAVE & set(p.relative_to(root).parts):
            folders.setdefault(p.parent, []).append(p)
    out = []
    for files in folders.values():
        raws = {p.stem.lower() for p in files if is_raw_or_heic(p)}
        jpgs = {p.stem.lower() for p in files if is_jpeg(p)}
        for p in files:
            if p.suffix.lower() != ".xmp" or p.stem.lower() not in jpgs:
                continue
            # "X_DxO.xmp" belongs to X.ORF as much as "X.xmp" does
            own = p.stem.lower()
            if own in raws or own.removesuffix("_dxo") in raws:
                continue
            try:
                if crop_of(p):
                    out.append(p)
            except Exception as e:
                print(f"  cannot read {p}: {e}")
    return sorted(out)


def _rest(files) -> dict:
    """{file: every tag but the crop}, to see that nothing else changed."""
    out = {}
    for r in _exiftool(["-j", "-G1", "-a", "-XMP:all"], files):
        for d in json.loads(r.stdout or "[]"):
            out[Path(d.pop("SourceFile"))] = {
                k: v for k, v in d.items()
                if "crop" not in k.lower() and not k.endswith("XMPToolkit")}
    return out


def strip(files, root: Path, backup: Path) -> list:
    """Remove the crop from `files`; the ones that had to be put back."""
    saved = {}
    for f in files:
        to = saved[f] = backup / f.relative_to(root)
        if to.exists():
            raise SystemExit(f"{to} exists already: give an empty --backup folder.")
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, to)
    before = _rest(files)
    _exiftool(["-overwrite_original", "-XMP-crs:HasCrop=", "-XMP-crs:Crop*="], files)
    after, bad = _rest(files), []
    for f in files:
        try:
            ok = crop_of(f) is None and f in before and after.get(f) == before[f]
        except Exception:
            ok = False
        if not ok:
            shutil.copy2(saved[f], f)
            bad.append(f)
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--backup", type=Path, help="folder for the .xmp files as they were")
    a = ap.parse_args(argv)
    if not a.folder.is_dir():
        ap.error(f"{a.folder} is not here (is its drive attached?)")
    if a.apply and not a.backup:
        ap.error("--apply needs --backup")
    files = find(a.folder)
    for top, n in sorted(Counter(f.relative_to(a.folder).parts[0] for f in files).items()):
        print(f"  {n:4}  {top}")
    print(f"{len(files)} .xmp file(s) hold a crop of a RAW that is not here.")
    if not a.apply:
        print("Dry run: nothing changed.")
        return 0
    bad = strip(files, a.folder, a.backup)
    for f in bad:
        print(f"  PUT BACK, not changed: {f}")
    print(f"{len(files) - len(bad)} cleaned, {len(bad)} put back. "
          f"As they were: {a.backup}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
