"""Where a picture deleted on a trip day goes.

ONE job: name the trash folder for a day of pictures.

Invariant: the trash sits on the SAME disk as the day's pictures —
<pictures folder>/.trash/<day>/<picture>/ — so a delete is a rename: instant,
and it never moves anything into the trip repository. Until 2026-10-07 a trip-day
delete went to <trip repository>/.trash/<day>, i.e. from D:\\CurrentPictures into
Dropbox: deleting a picture ADDED it to Dropbox (212 GB of Brazil deletes) and
cost a full cross-disk copy each time. Old trash in that legacy place is still
read (legacy_day_trash_dir) by whatever looks for deleted pictures.
"""
import logging
import os
import shutil
from pathlib import Path

from utils.day_folders import (    # the trash is ours: always YYYY-MM-DD
    day_or_name, format_for, is_day, parse_day)
from utils.mac_files import is_mac_shadow, rmtree as mac_rmtree  # tolerates the Mac's ._ files

logger = logging.getLogger("speciesviewer")

TRASH_DIRNAME = ".trash"


def day_trash_dir(day_folder) -> Path:
    """The trash for one day folder: `.trash/<YYYY-MM-DD>` beside it, also when
    the trip names its day folders another way (2016_03_17)."""
    day = Path(day_folder)
    return day.parent / TRASH_DIRNAME / day_or_name(day)


def day_trash_dirs(day_folder) -> list:
    """Every folder in the trip's trash that may hold this day's pictures: until
    30 Dec 2026 it carried the day folder's own name (2016_03_17)."""
    day = Path(day_folder)
    dirs = [day_trash_dir(day)]
    if day.name != dirs[0].name:
        dirs.append(day.parent / TRASH_DIRNAME / day.name)
    return dirs


def legacy_day_trash_dir(trip_root, day_name: str) -> Path:
    """Where trip-day deletes went before 2026-10-07 (inside the trip repository)."""
    return Path(trip_root) / TRASH_DIRNAME / day_name


# ── The trash as a list of pictures: look, restore, discard ──────────────────
# One picture = one folder <pictures>/.trash/<day>/<picture>/ holding all its
# files (RAW, .xmp, .dop, ...). Restoring moves those files back into the day
# folder; it NEVER overwrites a file already there. Discarding deletes for good.



def trash_root(pictures_root) -> Path:
    """The trip's trash: <pictures root>/.trash (one folder per day inside)."""
    return Path(pictures_root) / TRASH_DIRNAME


def _dirs_by_day(pictures_root) -> dict:
    """{day: [its folders in the trash]}: named by the day or, from before 30 Dec
    2026, by the trip's own day-folder name (see day_trash_dirs)."""
    root = trash_root(pictures_root)
    if not root.is_dir():
        return {}
    fmt = format_for(pictures_root)
    out = {}
    for d in sorted(root.iterdir()):
        if d.is_dir():
            day = d.name if is_day(d.name) else (parse_day(d.name, fmt) if fmt else "")
            if day:
                out.setdefault(day, []).append(d)
    return out


def trash_days(pictures_root) -> list:
    """The days in the trash that hold at least one picture, oldest first."""
    return sorted(day for day, dirs in _dirs_by_day(pictures_root).items()
                  if any(p.is_dir() for d in dirs for p in d.iterdir()))


def trash_pictures(pictures_root, day: str) -> list:
    """[(picture folder, [its files])] for one trashed day, by folder name."""
    dirs = _dirs_by_day(pictures_root).get(day, [])
    out = []
    for p in sorted((p for d in dirs for p in d.iterdir()), key=lambda x: x.name.casefold()):
        if p.is_dir():
            # The Mac's '._' files are no pictures: one sorted first and the
            # trash window showed no image (T7, Mac test of beta 6).
            files = sorted(f for f in p.iterdir()
                           if f.is_file() and not is_mac_shadow(f.name))
            if files:
                out.append((p, files))
    return out


def trash_files(files, trash_dir, picture: str) -> list:
    """Move some files of a picture that STAYS (one JPG and what belongs to it)
    to <trash_dir>/<picture>/, where the trash window can restore them.

    All or nothing: raises OSError, with every file back in place, when one does
    not move. Never overwrites: when the trash holds one of these names already,
    a folder "<picture> (2)" is used, so each file keeps its own name."""
    from utils.safe_move import move_file
    files = [Path(f) for f in files]
    dest, n = Path(trash_dir) / picture, 1
    while any((dest / f.name).exists() for f in files):
        n += 1
        dest = Path(trash_dir) / f"{picture} ({n})"
    moved = []
    try:
        for f in files:
            moved.append((f, move_file(f, dest / f.name)))
    except OSError:
        for src, there in reversed(moved):
            move_file(there, src)
        if dest.is_dir() and not any(dest.iterdir()):
            dest.rmdir()                  # an empty folder would read as a deleted picture
        raise
    logger.info(f"Moved to the trash: {', '.join(f.name for f in files)} ({dest}).")
    return [there for _src, there in moved]


def restore_picture(picture_dir, day_folder) -> tuple:
    """Move one trashed picture's files back into its day folder.

    Returns (moved names, conflicting names). All or nothing: when ANY of its
    files already exists in the day folder, nothing moves (never overwrite, and
    never split a picture between the day and the trash) and the conflicting
    names are returned. On success the empty picture folder is removed."""
    picture_dir, day_folder = Path(picture_dir), Path(day_folder)
    files = sorted(f for f in picture_dir.iterdir() if f.is_file())
    conflicts = [f.name for f in files if (day_folder / f.name).exists()]
    if conflicts:
        return [], conflicts
    day_folder.mkdir(parents=True, exist_ok=True)
    moved = []
    for f in files:
        shutil.move(str(f), str(day_folder / f.name))
        moved.append(f.name)
    if not any(picture_dir.iterdir()):
        picture_dir.rmdir()
    return moved, []


def trash_size(pictures_root) -> tuple:
    """(pictures, bytes) in the whole trip trash. Walks every file, so on a big
    trash run it off the GUI thread."""
    pictures = total = 0
    for day_dir in (d for dirs in _dirs_by_day(pictures_root).values() for d in dirs):
        for pic in os.scandir(day_dir):
            if not pic.is_dir():
                continue
            pictures += 1
            for f in os.scandir(pic.path):
                if f.is_file():
                    total += f.stat().st_size
    return pictures, total


def trash_day_count(pictures_root, day: str) -> int:
    """How many pictures one trashed day holds — folders only, no file listing."""
    return sum(1 for d in _dirs_by_day(pictures_root).get(day, [])
               for p in os.scandir(d) if p.is_dir())


def trash_day_size(pictures_root, day: str) -> int:
    """Bytes in one trashed day."""
    total = 0
    for day_dir in _dirs_by_day(pictures_root).get(day, []):
        for pic in os.scandir(day_dir):
            if pic.is_dir():
                total += sum(f.stat().st_size for f in os.scandir(pic.path) if f.is_file())
    return total


def discard_day(pictures_root, day: str, progress_cb=None) -> int:
    """PERMANENTLY delete every picture of one trashed day. Returns the number
    of picture folders removed. `progress_cb(done, total)` may return False to
    stop; what is already deleted stays deleted. The day folder goes when it
    ends up empty."""
    dirs = _dirs_by_day(pictures_root).get(day, [])
    folders = [Path(p.path) for d in dirs for p in os.scandir(d) if p.is_dir()]
    done = 0
    for i, pic in enumerate(folders):
        mac_rmtree(pic)
        done += 1
        if progress_cb and progress_cb(i + 1, len(folders)) is False:
            break
    for d in dirs:
        if not any(os.scandir(d)):
            os.rmdir(d)
    logger.info(f"Trip trash: {done} picture(s) of {day} permanently deleted from "
                f"{trash_root(pictures_root)}.")
    return done


# ── A Day's own trash (Days / Unfiled lanes) ─────────────────────────────────
# A day outside a trip is culled in a viewer that has no trip around it, so its
# deletes go INSIDE the day folder: <day>/.trash/<picture>/ (some older ones one
# level deeper, <day>/.trash/<day>/<picture>/). Same one-folder-per-picture
# shape, so restore_picture() works unchanged; these list, measure and discard it.

def own_trash_dir(day_folder) -> Path:
    """A Day's own trash: <day>/.trash."""
    return Path(day_folder) / TRASH_DIRNAME


def own_trash_pictures(day_folder) -> list:
    """[(picture folder, [its files])] in a Day's own trash, by folder name.
    A folder holding only folders (the older <day>/.trash/<day>/ level) is
    looked into, not listed."""
    root = own_trash_dir(day_folder)
    if not root.is_dir():
        return []
    out = []
    for p in sorted(root.iterdir(), key=lambda x: x.name.casefold()):
        if not p.is_dir():
            continue
        files = sorted(f for f in p.iterdir() if f.is_file())
        if files:
            out.append((p, files))
        elif p.name == day_or_name(day_folder):
            for q in sorted(p.iterdir(), key=lambda x: x.name.casefold()):
                if q.is_dir():
                    qf = sorted(f for f in q.iterdir() if f.is_file())
                    if qf:
                        out.append((q, qf))
    return sorted(out, key=lambda pf: pf[0].name.casefold())


def own_trash_size(day_folder) -> tuple:
    """(pictures, bytes) in a Day's own trash."""
    pics = own_trash_pictures(day_folder)
    return len(pics), sum(f.stat().st_size for _p, files in pics for f in files)


def discard_own_trash(day_folder, progress_cb=None) -> int:
    """PERMANENTLY delete every picture in a Day's own trash. Same contract as
    discard_day(); empty folders left behind go too, the day folder never."""
    pics = [p for p, _f in own_trash_pictures(day_folder)]
    done = 0
    for i, pic in enumerate(pics):
        mac_rmtree(pic)
        done += 1
        if progress_cb and progress_cb(i + 1, len(pics)) is False:
            break
    root = own_trash_dir(day_folder)
    for sub in (root / day_or_name(day_folder), root):
        try:
            if sub.is_dir() and not any(sub.iterdir()):
                sub.rmdir()
        except OSError:
            pass
    logger.info(f"Day trash: {done} picture(s) permanently deleted from {root}.")
    return done
