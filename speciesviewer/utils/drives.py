"""Is the drive a folder lives on attached?

ONE JOB: tell "this folder is gone" apart from "the drive it is on is not
attached" (an external drive or a NAS share that is not connected now).

INVARIANT: never raises, and never answers "missing" for a drive that is there.
A folder on a missing drive says nothing about the folder: nothing may treat it
as empty, free or deleted. A master on a T7 that is not plugged in opened the
Setup Checklist as if there were no master, offering to create one in its
place (2026-12-21).

    Windows   K:\\…  and  \\\\NAS\\share\\…   → the drive letter or the share
    macOS     /Volumes/T7 Shield/…            → the volume, which must be mounted
    Linux     /media/<user>/NAME, /run/media/<user>/NAME
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def volume_root(p) -> Path:
    """The root of the volume `p` is on: the drive (Windows), /Volumes/NAME
    (macOS), /media/<user>/NAME or /run/media/<user>/NAME (Linux);
    else its anchor ("/")."""
    p = Path(p)
    if sys.platform.startswith("win"):
        return Path(p.anchor or str(p))
    parts = p.parts
    for i, part in enumerate(parts):
        if part == "Volumes" and i + 1 < len(parts):
            return Path(*parts[:i + 2])
        if part == "media" and i + 2 < len(parts):
            return Path(*parts[:i + 3])
    return Path(p.anchor or str(p))


def missing_drive(path) -> str:
    """The name of the drive `path` is on when that drive is NOT attached
    ("K:", "\\\\NAS\\Photo", "T7 Shield"); "" when it is there, or when that cannot
    be told (an empty or relative path, a folder on the computer's own disk)."""
    try:
        if not path or not Path(path).is_absolute():
            return ""
        root = volume_root(path)
        if sys.platform.startswith("win"):
            if os.path.exists(str(root)):
                return ""
            return str(root).rstrip("\\/") or str(root)
        if str(root) == root.anchor:          # the computer's own disk
            return ""
        # A volume is only there when it is mounted: macOS can leave an empty
        # folder of that name behind in /Volumes. The Mac's own disk is a link
        # there ("/Volumes/Macintosh HD" -> "/"), and a link is never a mount.
        if os.path.ismount(os.path.realpath(root)):
            return ""
        return root.name
    except (OSError, ValueError):
        return ""
