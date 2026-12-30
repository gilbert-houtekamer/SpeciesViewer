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
import re
import shutil
from pathlib import Path

from utils.day_folders import (    # the trash is ours: always YYYY-MM-DD
    day_folders, day_of, day_or_name, format_for, is_day, parse_day)
from utils.mac_files import is_mac_shadow, rmtree as mac_rmtree  # tolerates the Mac's ._ files
from utils.raw_extensions import is_picture, is_video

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


# Older versions put some deletes where the trip's Trash window did not look (until
# 30 Dec 2026): inside the day (<day>/.trash/<picture>), or beside the days without
# saying which day (<pictures>/.trash/<picture>). They are listed with the rest; the
# second kind under the date the picture was taken.
UNKNOWN_DAY = "Day unknown"      # no date in the sidecar or the picture: look or discard
_NOT_PICTURES = {"replaced"}     # .trash/replaced: files a trip import replaced
_XMP_DATE = re.compile(r'exif:DateTimeOriginal\s*(?:=\s*["\']|>)\s*(\d{4})[-:](\d\d)[-:](\d\d)')
_taken: dict = {}                # picture folder -> its day; a trashed picture keeps its date


def _files(folder) -> list:
    """A trashed picture's files; not the Mac's '._' files: one sorted first and
    the trash window showed no image (T7, Mac test of beta 6)."""
    return sorted(f for f in Path(folder).iterdir()
                  if f.is_file() and not is_mac_shadow(f.name))


def _sidecar_day(files) -> str:
    for f in files:
        if f.suffix.lower() == ".xmp":
            try:
                m = _XMP_DATE.search(f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            if m and is_day("-".join(m.groups())):
                return "-".join(m.groups())
    return ""


def _without_a_day(pictures_root) -> dict:
    """{day: [picture folders]} for the deletes beside the days that do not say
    which day. The sidecar's date first (it is the day's own), then ExifTool, once
    for all that are left; each picture is dated once per session."""
    root = trash_root(pictures_root)
    if not root.is_dir():
        return {}
    known = {d for dirs in _dirs_by_day(pictures_root).values() for d in dirs}
    out, ask = {}, {}
    for p in sorted(root.iterdir()):
        if not p.is_dir() or p in known or p.name in _NOT_PICTURES:
            continue
        files = _files(p)
        if not files:
            continue
        if str(p) not in _taken:
            day = _sidecar_day(files)
            pictures = [f for f in files if is_picture(f) or is_video(f)]
            if day or not pictures:
                _taken[str(p)] = day or UNKNOWN_DAY
            else:
                ask[pictures[0]] = p
        out[p] = None
    if ask:
        try:
            from engine.capture_date_write import read_capture_dates
            dates = read_capture_dates(list(ask))
        except Exception as e:
            logger.warning(f"Trash: could not read when {len(ask)} picture(s) were taken: {e}")
            dates = {}
        for f, p in ask.items():
            when = dates.get(os.path.normcase(os.path.normpath(str(f))))
            _taken[str(p)] = when.strftime("%Y-%m-%d") if when else UNKNOWN_DAY
    by_day = {}
    for p in out:
        by_day.setdefault(_taken[str(p)], []).append(p)
    return by_day


def _folders(pictures_root) -> dict:
    """{day: [picture folders]}: everything deleted on this trip's days, wherever
    an older version put it."""
    out = {day: [p for d in dirs for p in d.iterdir() if p.is_dir()]
           for day, dirs in _dirs_by_day(pictures_root).items()}
    for d in day_folders(pictures_root):
        if own_trash_dir(d).is_dir():
            out.setdefault(day_of(d), []).extend(p for p, _f in _inside_the_day(d))
    for day, pictures in _without_a_day(pictures_root).items():
        out.setdefault(day, []).extend(pictures)
    return {day: pictures for day, pictures in sorted(out.items()) if pictures}


def trash_counts(pictures_root) -> dict:
    """{day: how many pictures its trash holds}, oldest day first."""
    return {day: len(pictures) for day, pictures in _folders(pictures_root).items()}


def trash_days(pictures_root) -> list:
    """The days in the trash that hold at least one picture, oldest first."""
    return list(_folders(pictures_root))


def _listed(folders) -> list:
    """[(picture folder, [its files])], by name, without the empty ones."""
    found = ((p, _files(p)) for p in sorted(folders, key=lambda p: p.name.casefold()))
    return [(p, files) for p, files in found if files]


def trash_pictures(pictures_root, day: str) -> list:
    """[(picture folder, [its files])] for one trashed day, by folder name. Two
    folders can carry the same name (one from an older version)."""
    return _listed(_folders(pictures_root).get(day, []))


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


def _size(folders) -> int:
    return sum(f.stat().st_size for p in folders for f in os.scandir(p) if f.is_file())


def trash_size(pictures_root) -> tuple:
    """(pictures, bytes) in the whole trip trash. Walks every file, so on a big
    trash run it off the GUI thread."""
    folders = [p for pictures in _folders(pictures_root).values() for p in pictures]
    return len(folders), _size(folders)


def trash_day_count(pictures_root, day: str) -> int:
    """How many pictures one trashed day holds."""
    return trash_counts(pictures_root).get(day, 0)


def trash_day_size(pictures_root, day: str) -> int:
    """Bytes in one trashed day."""
    return _size(_folders(pictures_root).get(day, []))


def _discard(folders, progress_cb=None) -> int:
    """PERMANENTLY delete these picture folders, and the trash folders that end up
    empty (never one that still holds something)."""
    done = 0
    for i, pic in enumerate(folders):
        mac_rmtree(pic)
        done += 1
        if progress_cb and progress_cb(i + 1, len(folders)) is False:
            break
    for parent in {Path(p).parent for p in folders}:
        for d in (parent, parent.parent):          # .trash/<day>, then .trash
            if TRASH_DIRNAME not in (d.name, d.parent.name):
                break
            try:
                if d.is_dir() and not any(d.iterdir()):
                    d.rmdir()
            except OSError:
                pass
    return done


def discard_day(pictures_root, day: str, progress_cb=None) -> int:
    """PERMANENTLY delete every picture of one trashed day. Returns the number
    of picture folders removed. `progress_cb(done, total)` may return False to
    stop; what is already deleted stays deleted."""
    done = _discard(_folders(pictures_root).get(day, []), progress_cb)
    logger.info(f"Trip trash: {done} picture(s) of {day} permanently deleted from "
                f"{pictures_root}.")
    return done


# ── A Day's own trash (Days / Unfiled lanes) ─────────────────────────────────
# A day outside a trip is culled in a viewer that has no trip around it, so its
# deletes go INSIDE the day folder: <day>/.trash/<picture>/ (some older ones one
# level deeper, <day>/.trash/<day>/<picture>/). Same one-folder-per-picture
# shape, so restore_picture() works unchanged; these list, measure and discard it.

def own_trash_dir(day_folder) -> Path:
    """A Day's own trash: <day>/.trash."""
    return Path(day_folder) / TRASH_DIRNAME


def _inside_the_day(day_folder) -> list:
    """What <day>/.trash holds. A folder holding only folders (the older
    <day>/.trash/<day>/ level) is looked into, not listed."""
    root = own_trash_dir(day_folder)
    if not root.is_dir():
        return []
    folders = []
    for p in root.iterdir():
        if p.is_dir():
            if p.name == day_or_name(day_folder) and not _files(p):
                folders.extend(q for q in p.iterdir() if q.is_dir())
            else:
                folders.append(p)
    return _listed(folders)


def own_trash_pictures(day_folder) -> list:
    """[(picture folder, [its files])] in a Day's own trash, by folder name; also
    this day's pictures from before 30 Dec 2026 that a card read of several days
    put beside the day folders."""
    day = Path(day_folder)
    beside = _without_a_day(day.parent).get(day_or_name(day), [])
    return _inside_the_day(day) + _listed(beside)


def own_trash_size(day_folder) -> tuple:
    """(pictures, bytes) in a Day's own trash."""
    folders = [p for p, _files_ in own_trash_pictures(day_folder)]
    return len(folders), _size(folders)


def discard_own_trash(day_folder, progress_cb=None) -> int:
    """PERMANENTLY delete every picture in a Day's own trash. Same contract as
    discard_day(); the day folder itself always stays."""
    done = _discard([p for p, _files_ in own_trash_pictures(day_folder)], progress_cb)
    logger.info(f"Day trash: {done} picture(s) permanently deleted from {day_folder}.")
    return done
