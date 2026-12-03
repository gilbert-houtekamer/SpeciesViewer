"""Card or drive?

ONE job: tell an SD card from a drive by its size, so a folder ON a drive can
be the place to read pictures from, while a card is read from its top.

The rule is pragmatic (2026-12-03): the largest SD card in use is a slow
512 GB card, the smallest drive (spinning or SSD) is 1 TB. 750 GB sits between.

INVARIANT: never raises. A path that cannot be measured (unplugged, no
permission) is "not a drive" — the card behaviour, which is what SpeciesViewer
did before this module existed.
"""
import os
import shutil
from pathlib import Path

DRIVE_MIN_BYTES = 750 * 10**9


def device_total(path) -> int:
    """Total size in bytes of the device holding *path*; 0 when unknown."""
    if not path:
        return 0
    p = Path(path)
    while not p.exists():               # a folder not made yet: measure its device
        if p.parent == p:
            return 0
        p = p.parent
    try:
        return shutil.disk_usage(p).total
    except OSError:
        return 0


def is_drive(path) -> bool:
    """True when *path* lies on a device of 750 GB or more."""
    return device_total(path) >= DRIVE_MIN_BYTES


def is_device_top(path) -> bool:
    """True when *path* is the top of a device: /Volumes/T7 Shield, E:\\, /."""
    if not path:
        return False
    try:
        return os.path.ismount(path)
    except OSError:
        return False


def is_whole_drive(path) -> bool:
    """The top of a drive: a source that would scan everything on it."""
    return is_device_top(path) and is_drive(path)


def device_name(path) -> str:
    """'T7 Shield' for /Volumes/T7 Shield; 'E:\\' when the top has no name."""
    p = Path(path)
    return p.name or str(p)
