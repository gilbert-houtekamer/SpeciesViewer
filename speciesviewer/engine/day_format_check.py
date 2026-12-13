"""The day a folder's pictures were taken — to check a folder-naming format.

ONE JOB: for a few day folders, read the capture date of ONE picture in each,
in ONE exiftool run, so utils.day_folders.suggest_formats can tell
03-04-2016 (3 April) from 03-04-2016 (4 March) by the pictures themselves.

INVARIANT: read-only; a folder without a dated picture is left out, never
guessed (a file date is the day it was copied or edited, not taken).
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from utils.raw_extensions import CAMERA_PHOTO

logger = logging.getLogger("speciesviewer")


def _first_picture(folder: Path) -> Path | None:
    try:
        names = sorted(e.name for e in os.scandir(folder) if e.is_file()
                       and Path(e.name).suffix.lower() in CAMERA_PHOTO)
    except OSError:
        return None
    return Path(folder) / names[0] if names else None


def picture_days(folders) -> dict:
    """{folder: 'YYYY-MM-DD'} — the capture day of the first camera picture
    in each folder; folders without one (or without a date in it) are left out."""
    firsts = {}
    for folder in folders:
        pic = _first_picture(Path(folder))
        if pic is not None:
            firsts[str(pic)] = folder
    if not firsts:
        return {}
    try:
        import exiftool
        from engine.capture_time import EXIFTOOL_ARGS, capture_datetime
        from engine.exifcache import COMMON_ARGS
        from utils.exiftool_path import exe
        with exiftool.ExifToolHelper(executable=exe(), common_args=COMMON_ARGS,
                                     encoding="utf-8", check_execute=False) as et:
            rows = et.get_metadata(list(firsts), params=EXIFTOOL_ARGS)
    except Exception as e:
        logger.info(f"Could not read the pictures' dates to check the folder names: {e}")
        return {}
    out = {}
    by_norm = {os.path.normcase(os.path.normpath(k)): v for k, v in firsts.items()}
    for row in rows:
        folder = by_norm.get(os.path.normcase(os.path.normpath(row.get("SourceFile", ""))))
        dt = capture_datetime(row)
        if folder is not None and dt is not None:
            out[folder] = dt.strftime("%Y-%m-%d")
    return out
