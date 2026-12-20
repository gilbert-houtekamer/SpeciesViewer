"""master_commits.py — the master's record of which trips were merged into it.

ONE JOB: read and write `<master>/admin/master_commits.csv` (columns
picture_directory;committed_at), one row per merged trip, keyed by the trip's
picture folder.

INVARIANT: a row's picture_directory is stored RELATIVE to this machine's
CurrentPictures folder ("2026/Brazil") whenever the trip lives inside it, so the
record still matches when the master and its pictures are opened on another
drive or on the Mac. A trip outside CurrentPictures keeps its full path. Rows
written before this rule (full paths) are still recognised, and are rewritten
relative the next time the file is written.

Lookups compare without regard to case or slash direction.
"""

import csv
import logging
import os

logger = logging.getLogger("speciesviewer")

FIELDS = ["picture_directory", "committed_at"]


def commits_path(master: str) -> str:
    return os.path.join(master, "admin", "master_commits.csv") if master else ""


def stored_form(picture_dir: str, pictures_root: str) -> str:
    """The value to store for `picture_dir`: relative to `pictures_root` when
    inside it ("2026/Brazil"), else the path as it is. A value that is already
    relative is returned with forward slashes."""
    value = (picture_dir or "").strip()
    if not value:
        return ""
    if not os.path.isabs(value) and not _has_drive(value):
        return value.replace("\\", "/").strip("/")
    from utils.trip_identity import to_stored_picture_root
    stored, _relative = to_stored_picture_root(value, pictures_root or "")
    return stored


def _has_drive(value: str) -> bool:
    # "H:\demo\…" is absolute on Windows but not to os.path on the Mac.
    return len(value) > 1 and value[1] == ":"


def _key(value: str, pictures_root: str) -> str:
    return stored_form(value, pictures_root).replace("\\", "/").rstrip("/").casefold()


def read_rows(master: str) -> list:
    path = commits_path(master)
    if not path or not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f, delimiter=";"))
    except (OSError, UnicodeDecodeError) as e:
        logger.warning(f"Could not read {path}: {e}")
        return []


def committed_at(master: str, picture_dir: str, pictures_root: str):
    """When this trip was merged into the master ('YYYY-MM-DD HH:MM:SS'), or
    None when the master has no record of it."""
    target = _key(picture_dir, pictures_root)
    if not target:
        return None
    for r in read_rows(master):
        if _key(r.get("picture_directory", ""), pictures_root) == target:
            return r.get("committed_at", "") or ""
    return None


def record(master: str, picture_dir: str, pictures_root: str, when: str) -> bool:
    """Record (or refresh) this trip's merge. Rewrites every row in its stored
    form, so old full-path rows become relative. True when written."""
    path = commits_path(master)
    value = stored_form(picture_dir, pictures_root)
    if not (path and value):
        return False
    target = _key(value, pictures_root)
    rows = [{"picture_directory": stored_form(r.get("picture_directory", ""), pictures_root),
             "committed_at": r.get("committed_at", "")}
            for r in read_rows(master)
            if _key(r.get("picture_directory", ""), pictures_root) != target]
    rows.append({"picture_directory": value, "committed_at": when})
    return _write(path, rows)


def relativize(master: str, pictures_root: str, apply: bool = False) -> tuple:
    """Rows that would change to relative: returns (changed, total). Writes
    only with apply=True (the conversion tool's dry run → apply)."""
    rows = read_rows(master)
    new = [{"picture_directory": stored_form(r.get("picture_directory", ""), pictures_root),
            "committed_at": r.get("committed_at", "")} for r in rows]
    changed = sum(1 for a, b in zip(rows, new)
                  if (a.get("picture_directory") or "").strip() != b["picture_directory"])
    if apply and changed:
        if not _write(commits_path(master), new):
            raise OSError(f"Could not write {commits_path(master)}")
    return changed, len(rows)


def _write(path: str, rows: list) -> bool:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, delimiter=";")
            w.writeheader()
            w.writerows(rows)
        os.replace(tmp, path)
        return True
    except OSError as e:
        logger.warning(f"Could not write {path}: {e}")
        return False
