# utils/paths.py — cross-platform path handling (Windows + macOS).
#
# The rule (see path_portability_plan.md):
#   * Anything STORED in a CSV/.ini or sent over the wire uses ONE canonical form:
#     forward slashes, relative to a known root  (to_stored / relativize_path).
#   * Anything READ back is interpreted host-INDEPENDENTLY and turned into an
#     OS-native path only at the filesystem boundary                (to_fs_path).
#   * Never call Path()/os.path.* directly on a stored value, and never hardcode
#     '\\' or a drive letter in source.
#
# Why host-independent parsing matters: a Windows-authored value like
# "D:\\CurrentPictures\\x\\y.jpg" is a *single filename with backslashes* to macOS
# (Path(...).drive == "", .name == the whole string). Detecting the drive with
# PureWindowsPath makes the same value parse correctly on both OSes.

import os
from functools import lru_cache
from pathlib import Path, PureWindowsPath


def is_windows_absolute(stored: str) -> bool:
    """True if `stored` is an absolute Windows path — a drive letter ('D:\\…' or
    'D:/…') or a UNC share ('\\\\server\\share\\…'). Uses PureWindowsPath so the
    answer is the same on Windows and macOS (the host-native Path would report
    no drive on macOS and mis-classify the value as relative)."""
    if not stored:
        return False
    return bool(PureWindowsPath(stored).drive)


def to_stored(p) -> str:
    """Canonical STORED form for CSV/.ini/wire: forward slashes, no backslashes."""
    return str(p).replace("\\", "/")


def display_path(p) -> str:
    """Native-separator form for logs/UI — avoids the mixed '\\…/…\\' look."""
    return os.path.normpath(str(p))


def to_fs_path(stored: str, root: str | None = None) -> Path:
    """Interpret a STORED path and return an OS-native Path for THIS machine.

    - An absolute Windows path (drive letter / UNC) is returned as-is; it only
      resolves on the machine that actually has that drive (a legacy row — the
      data-probe flags these so they can be relativized).
    - Otherwise the value is treated as relative to `root` (leading '/' or '\\'
      stripped, backslashes normalised), joined and returned as an OS Path. With
      no root, the normalised relative Path is returned."""
    if not stored:
        return Path(stored)
    if is_windows_absolute(stored):
        return Path(stored)
    if is_beyond_root(stored):
        joined = os.path.join(str(root), str(stored).replace("\\", "/")) if root else str(stored)
        return Path(os.path.normpath(joined))
    if root and (_already_under(stored, root) or _full_posix_path(stored, root)):
        return Path(stored)
    rel = str(stored).replace("\\", "/").lstrip("/")
    return (Path(root) / rel) if root else Path(rel)


def relative_to_root(path: str, root) -> str:
    """`path` as stored relative to `root` ("/biota/aves/…"), when it is `root` or
    inside it; otherwise `path` unchanged (a value outside the root, or already
    relative). Works on Windows and on the Mac alike; `handling.relativize_path`
    uses it for paths without a drive letter.
    Compared without regard to case: a master folder spelled with another capital
    (E:/Dropbox vs e:/dropbox) is the same folder."""
    if not path:
        return path
    s = to_stored(path).rstrip("/")
    low = s.casefold()
    for r in _root_forms(str(root)):
        rl = r.casefold()
        if low == rl:
            return "/"
        if low.startswith(rl + "/"):
            return "/" + s[len(r) + 1:]
    return path


def is_beyond_root(stored: str) -> bool:
    """True for the stored form of a path OUTSIDE its list's root:
    "../../CurrentPictures/2026/…" (see relative_beyond_root)."""
    return bool(stored) and to_stored(stored).startswith("../")


def _parts(stored: str):
    """(volume, folders) of a full path, host-independently; None when `stored`
    is not a full path. The volume is what a relative path can never cross: a
    Windows drive or share, or on a Mac /Volumes/<name> (else the system disk)."""
    if is_windows_absolute(stored):
        p = PureWindowsPath(stored)
        return p.drive.casefold(), [x for x in p.parts[1:]]
    s = to_stored(stored)
    if not s.startswith("/"):
        return None
    folders = [x for x in s.split("/") if x]
    if len(folders) >= 2 and folders[0] == "Volumes":
        return "/volumes/" + folders[1].casefold(), folders[2:]
    return "/", folders


def relative_beyond_root(path: str, root) -> str:
    """`path` OUTSIDE `root` but on the same drive, stored relative to `root`
    with "../" steps: root K:/SpeciesViewerData/Trips/madagascardb and path
    K:/SpeciesViewerData/CurrentPictures/2026/x give "../../CurrentPictures/2026/x".
    Otherwise `path` unchanged (another drive, nothing in common, or not full).

    ⚠ WHY. A trip's own file list is relative to the trip folder, but a picture
    that is not copied into the trip (no species yet, no JPG) keeps its place in
    CurrentPictures — outside that folder. Stored full, the row only works on the
    computer that wrote it: a Mac row ("/Volumes/T7 Shield/…") is dead on Windows
    and the other way round. Relative, it works wherever Trips and CurrentPictures
    sit side by side — the same rule the master's description file keeps."""
    if not path or not root:
        return path
    p, r = _parts(str(path)), _parts(str(root))
    if p is None or r is None or p[0] != r[0]:
        return path
    pf, rf = p[1], r[1]
    n = 0
    while n < len(pf) and n < len(rf) and pf[n].casefold() == rf[n].casefold():
        n += 1
    if n == 0 or n == len(rf):          # nothing in common / inside root
        return path
    return "../" * (len(rf) - n) + "/".join(pf[n:])


def to_relative(path: str, root) -> str:
    """The stored form of a full path for a list kept relative to `root`:
    "/biota/…" inside it, "../…" beside it on the same drive, else unchanged."""
    rel = relative_to_root(path, root)
    if rel != path:
        return rel
    return relative_beyond_root(path, root)


def _full_posix_path(stored: str, root) -> bool:
    """True if `stored` is a FULL Mac/Linux path somewhere else than under `root`.

    ⚠ WHY. A trip's file list holds full paths of its pictures folder
    ("/Volumes/T7 Shield/SpeciesViewerData/CurrentPictures/…"), and the trip
    folder is not above it, so _already_under says no — and the path was glued
    onto the trip folder ("…/Trips/gambiadb/Volumes/T7 Shield/…"): Publish Day
    failed on the Mac when it copied a picture of an earlier, published day
    again (Gambia, Brazil, 2026-12-20). A relative
    value's top folder is a folder of the root ("/biota/…", "/topics/…"); a full
    path's top folder is one of the computer's own ("/Volumes", "/Users"). Only
    off Windows, where a full path starts with '/'."""
    if os.name == "nt":
        return False
    s = to_stored(stored)
    if not s.startswith("/"):
        return False
    top = s.lstrip("/").split("/", 1)[0]
    return bool(top) and _top_is_system(top, str(root))


@lru_cache(maxsize=256)
def _top_is_system(top: str, root: str) -> bool:
    """`/<top>` is a folder of this computer and not a folder of `root` — asked
    once per (top folder, root), so a 178k-row list costs two stats."""
    return os.path.isdir("/" + top) and not os.path.isdir(os.path.join(root, top))


def _already_under(stored: str, root) -> bool:
    """True if `stored` is an absolute path that already starts with `root`.

    ⚠ WHY. A root-relative value is stored with a leading '/' ("/biota/aves/…"),
    and on macOS/Linux a FULL path starts with '/' too ("/Users/me/svdata/master/
    biota/…"). Joined onto the root, a full path came out doubled
    (".../master/Users/me/svdata/master/biota/…") — the master moves wrote such
    rows on the Mac (2026-12-02). A relative value never starts with the root
    itself, so this test cannot misread one. Checked against the root as given
    and resolved (/var ↔ /private/var on macOS)."""
    s = to_stored(stored).rstrip("/")
    for r in _root_forms(str(root)):
        if s == r or s.startswith(r + "/"):
            return True
    return False


@lru_cache(maxsize=64)
def _root_forms(root: str) -> tuple:
    """The root as given and resolved, in stored form — worked out ONCE per root.

    ⚠ resolve() asks the disk. Called per row, it made reading the master's
    paths ~22x slower on Windows (2026-12-05: 20,000 paths 0.06 s → 1.34 s).
    A master folder does not move while SpeciesViewer runs, so remembering the
    answer is safe."""
    forms = {to_stored(root).rstrip("/"), to_stored(Path(root).resolve()).rstrip("/")}
    return tuple(r for r in forms if r and r != ".")
