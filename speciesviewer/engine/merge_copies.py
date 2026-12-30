"""Remove a merge's working copies once they are in the master (22 Dec 2026).

ONE JOB: a merge into the master (Merge Pictures into Master, Add Pictures to
Master) builds its species pages and picture copies in
<master>/metadata/review/<run>/frozen/biota and the commit copies that tree
into <master>/biota. After that the copies are only a second copy of the
master's own files: 30% of the demo master. Remove every copy whose file is
in the master at the same path with the same size.
The run also keeps copies of the WHOLE master's lists (~160 MB per merge in a
large master). `clear_lists` removes those too, once the master has them
(29 Dec 2026); before, only tools/svr_clear_merge_copies.py --lists did.

INVARIANTS
- Only a file with a same-size twin in <master>/biota goes; anything else
  stays and is counted, never guessed at.
- Direct delete, no trash: the identical file is in the master, so a trash
  copy would take the same space a second time.
- The frozen/biota folder itself stays (empty), so running the commit step
  again finds the folder it copies from.
- Only for the MASTER's runs. A trip's frozen days are what Rebuild
  Websites sends (engine/trip_site_send.py): never call this on a trip.
- A list goes only when the master is seen to have it: the picture and file
  lists must be identical to the master's own, a species list may not name a
  species the master lacks. When in doubt it stays, and the log says so.
- After that this run's commit cannot run again. That is right: a second
  commit would put the master's lists back to how they were at the merge.
  The run's own small lists (review/<run>/*.csv, frozen/species.csv) stay:
  a second merge of the same trip reads them, and the merge window reads the
  date of the step from frozen/species.csv.
- Mac '._' files are never deleted here (utils.mac_files).
"""
from __future__ import annotations

import csv
import filecmp
import logging
import os
from pathlib import Path

from utils.mac_files import is_mac_shadow

logger = logging.getLogger("speciesviewer")

# The copies of the whole master's lists that a merge makes in <run>/frozen.
MASTER_LISTS = ("allspecies.csv", "frozen_data_files.csv", "frozen_data_pictures.csv",
                "speciescollection.csv", "speciescollection.csvold")


def plan(frozen_dir, master_root) -> dict:
    """What clearing `frozen_dir`/biota would do. Reads only.
    → {"remove": [Path], "bytes": int, "kept": int, "kept_examples": [str]}"""
    src = Path(frozen_dir) / "biota"
    dst = Path(master_root) / "biota"
    out = {"remove": [], "bytes": 0, "kept": 0, "kept_examples": []}
    if not src.is_dir():
        return out
    for dirpath, _dirs, files in os.walk(src):
        for name in files:
            if is_mac_shadow(name):
                continue
            p = Path(dirpath) / name
            rel = p.relative_to(src)
            try:
                size = p.stat().st_size
                twin = (dst / rel).stat().st_size
            except OSError:
                twin = None
            if twin is not None and twin == size:
                out["remove"].append(p)
                out["bytes"] += size
            else:
                out["kept"] += 1
                if len(out["kept_examples"]) < 5:
                    out["kept_examples"].append(rel.as_posix())
    return out


def apply(frozen_dir, found: dict) -> tuple[int, int]:
    """Delete the files `plan` found, then the folders left empty (never
    frozen/biota itself). → (files removed, bytes)."""
    removed = size = 0
    for p in found["remove"]:
        try:
            n = p.stat().st_size
            p.unlink()
        except OSError as e:
            logger.warning(f"Merge copies: could not remove {p}: {e}")
            continue
        removed += 1
        size += n
    top = Path(frozen_dir) / "biota"
    for dirpath, _dirs, _files in sorted(os.walk(top), key=lambda t: -len(t[0])):
        d = Path(dirpath)
        if d != top:
            try:
                d.rmdir()                     # only succeeds when empty
            except OSError:
                pass
    return removed, size


def clear(frozen_dir, master_root) -> str:
    """Plan + apply; one plain line for the step's log."""
    found = plan(frozen_dir, master_root)
    removed, size = apply(frozen_dir, found)
    msg = (f"Cleaned up {removed} temporary copies made for the merge "
           f"({size / 1e6:.0f} MB). Your own pictures are untouched.")
    if found["kept"]:
        msg += (f" {found['kept']} stay: the master does not have the same file "
                f"(e.g. {found['kept_examples'][0]}).")
    logger.info(f"Merge copies: {msg} [{frozen_dir}]")
    return msg


def _species_names(path) -> set[str]:
    with open(path, encoding="utf-8", newline="") as fh:
        return {r["ScientificName"] for r in csv.DictReader(fh, delimiter=";")}


def species_in_master(copy, active_dir) -> bool:
    """Does the master's species list name every species this copy names?
    False when either cannot be read: the copy then stays."""
    try:
        return _species_names(copy) <= _species_names(
            Path(active_dir) / "speciescollection.csv")
    except (OSError, KeyError, UnicodeDecodeError, csv.Error):
        return False


def _master_has(copy: Path, active_dir: Path) -> bool:
    if copy.name == "allspecies.csv":
        return True          # not a list of the master: written anew by every merge
    if copy.name.startswith("speciescollection"):
        return species_in_master(copy, active_dir)
    try:
        return filecmp.cmp(copy, active_dir / copy.name.removeprefix("frozen_"),
                           shallow=False)
    except OSError:
        return False


def clear_lists(frozen_dir, active_dir) -> str:
    """Right after the commit: remove the run's copies of the master's lists.
    → one plain line for the step's log ("" when there was nothing)."""
    removed = size = 0
    kept = []
    for name in MASTER_LISTS:
        p = Path(frozen_dir) / name
        if not p.is_file():
            continue
        if not _master_has(p, Path(active_dir)):
            kept.append(name)
            continue
        try:
            n = p.stat().st_size
            p.unlink()
        except OSError as e:
            logger.warning(f"Merge copies: could not remove {p}: {e}")
            continue
        removed += 1
        size += n
    if not removed and not kept:
        return ""
    msg = f"Cleaned up {removed} temporary copies of the master's lists ({size / 1e6:.0f} MB)."
    if kept:
        msg += f" {len(kept)} stay: they differ from the master's own ({', '.join(kept)})."
    logger.info(f"Merge copies: {msg} [{frozen_dir}]")
    return msg
