#!/usr/bin/env python3
"""Remove the working copies of EARLIER merges from a master (22 Dec 2026).

ONE JOB: for every finished merge run in <master>/metadata/review/<run>,
remove the copies in frozen/biota that the master has at the same path with
the same size — what the commit step now does itself after each merge
(engine/merge_copies.py), for runs made before that.

    python tools/svr_clear_merge_copies.py "K:/SV Demo"            # dry run
    python tools/svr_clear_merge_copies.py "K:/SV Demo" --apply
    python tools/svr_clear_merge_copies.py "K:/SV Demo" --lists    # also the lists

--lists also removes each finished run's copies of the WHOLE master's lists
(frozen/allspecies.csv, frozen_data_files.csv, frozen_data_pictures.csv,
speciescollection.csv[old]): the commit copied them into the master's own
lists and nothing reads them after that. They hold the full paths of the
computer that made them, and are ~160 MB per run in a large master. The
run's own small lists (review/<run>/species.csv, data_*.csv,
statemachine.ini, frozen/species.csv) stay: a second merge of the same trip
reads them.

Close SpeciesViewer first.

INVARIANTS
  * Dry run by default.
  * A run whose commit did not finish is skipped: its copies are what the
    commit copies from. Rebuild Websites' own folders and Add Pictures'
    temporary folders are skipped too.
  * Files without a same-size twin in the master stay (counted).
  * Only for a MASTER folder: refuses a folder with a trip.ini or virttrip.ini.
  * After --lists a run's commit cannot be run again (its lists are gone):
    only finished runs are touched, and their commit is done.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "speciesviewer"))

# The copies of the whole master's lists a merge run kept after its commit.
# Since 29 Dec 2026 the commit removes them itself; this is for earlier runs.
from engine.merge_copies import MASTER_LISTS, species_in_master  # noqa: E402


def runs(master: Path):
    from engine.leftover_cleanup import _commit_unfinished
    review = master / "metadata" / "review"
    if not review.is_dir():
        return
    for run in sorted(p for p in review.iterdir() if p.is_dir()):
        low = run.name.lower()
        # Rebuild Websites' own work folders (svMasterRebuildWeb) and Add
        # Pictures' temporary ones are not merge runs.
        if low in ("master_rebuild", "master_partial") or low.startswith("sv_droppool_"):
            continue
        if not (run / "frozen").is_dir():
            continue
        if _commit_unfinished(run):
            print(f"  {run.name}: skipped, its commit did not finish")
            continue
        yield run


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("master", type=Path)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--lists", action="store_true",
                    help="also remove the run's copies of the whole master's lists")
    a = ap.parse_args(argv)
    from engine import merge_copies
    m = a.master
    if (m / "trip.ini").exists() or (m / "virttrip.ini").exists():
        print(f"{m} is a trip or album, not a master: its copies are its website.")
        return 2
    if not (m / "biota").is_dir():
        print(f"{m} has no biota folder: not a master.")
        return 2
    total_n = total_b = kept = lists_n = lists_b = 0
    for run in runs(m):
        found = merge_copies.plan(run / "frozen", m)
        n, b = len(found["remove"]), found["bytes"]
        line = f"  {run.name}: {n} copies, {b / 1e6:.0f} MB"
        if found["kept"]:
            line += f"; {found['kept']} stay (e.g. {found['kept_examples'][0]})"
        lists = [run / "frozen" / x for x in MASTER_LISTS
                 if (run / "frozen" / x).is_file()] if a.lists else []
        # A species list naming a species the master lacks stays, and is named.
        for f in [f for f in lists if f.name.startswith("speciescollection")
                  and not species_in_master(f, m / "metadata" / "active")]:
            lists.remove(f)
            line += f"; {f.name} stays, the master's species list does not cover it"
        if lists:
            lb = sum(f.stat().st_size for f in lists)
            line += f"; {len(lists)} lists, {lb / 1e6:.0f} MB"
            lists_n += len(lists)
            lists_b += lb
        print(line)
        if a.apply and n:
            merge_copies.apply(run / "frozen", found)
        if a.apply:
            for f in lists:
                f.unlink()
        total_n += n
        total_b += b
        kept += found["kept"]
    verb = "Removed" if a.apply else "Would remove"
    print(f"{verb} {total_n} copies, {total_b / 1e6:.0f} MB; {kept} stay.")
    if a.lists:
        print(f"{verb} {lists_n} lists, {lists_b / 1e6:.0f} MB.")
    if not a.apply:
        print("DRY RUN — nothing was changed. Close SpeciesViewer, then add --apply.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
