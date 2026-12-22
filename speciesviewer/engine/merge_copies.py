"""Remove a merge's working copies once they are in the master (22 Dec 2026).

ONE JOB: a merge into the master (Merge Pictures into Master, Add Pictures to
Master) builds its species pages and picture copies in
<master>/metadata/review/<run>/frozen/biota and the commit copies that tree
into <master>/biota. After that the copies are only a second copy of the
master's own files: 30% of the demo master. Remove every copy whose file is
in the master at the same path with the same size.

INVARIANTS
- Only a file with a same-size twin in <master>/biota goes; anything else
  stays and is counted, never guessed at.
- Direct delete, no trash: the identical file is in the master, so a trash
  copy would take the same space a second time.
- The frozen/biota folder itself stays (empty), so running the commit step
  again finds the folder it copies from.
- Only for the MASTER's runs. A trip's frozen days are what Rebuild
  Websites sends (engine/trip_site_send.py): never call this on a trip.
- The run's lists (frozen/*.csv, review/<run>/species.csv) are not touched:
  the commit step needs them to run again.
- Mac '._' files are never deleted here (utils.mac_files).
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from utils.mac_files import is_mac_shadow

logger = logging.getLogger("speciesviewer")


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
    msg = (f"Removed {removed} working copies ({size / 1e6:.0f} MB) that are now "
           f"in the master.")
    if found["kept"]:
        msg += (f" {found['kept']} stay: the master does not have the same file "
                f"(e.g. {found['kept_examples'][0]}).")
    logger.info(f"Merge copies: {msg} [{frozen_dir}]")
    return msg
