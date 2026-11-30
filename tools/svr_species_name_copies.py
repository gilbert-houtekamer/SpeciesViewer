"""Bring the Dutch and English names on the master's pictures and species rows
in line with the species list. Dry run by default.

    python tools/svr_species_name_copies.py              # what would change
    python tools/svr_species_name_copies.py --apply      # SpeciesViewer CLOSED

The names are COPIED from the species list when a picture is filed, and never
again; Edit Species List brings its own edits along since 2026-11-30, this
repairs everything from before (the October list's new Dutch names; the giraffe
split). engine/species_name_copies.py does the work; only the four name
columns change, through the master's journal and checkpoint; a name is only
changed where the list HAS one. The website shows the new names after
Master ▸ Rebuild Websites….
"""
import argparse
import sys
from pathlib import Path

SV = Path(__file__).resolve().parents[1] / "speciesviewer"
sys.path.insert(0, str(SV))

from utils.config import _config  # noqa: E402
from db.master_db import MasterDB  # noqa: E402
from engine import species_name_copies as snc  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="write (SpeciesViewer closed)")
    ap.add_argument("--only", action="append", help="only this scientific name (repeat)")
    ap.add_argument("--master", help="the master folder (default: from the settings)")
    a = ap.parse_args(argv)
    master = a.master or _config.get("master", "masterbiotadatabase", fallback="").strip().strip('"')
    db = MasterDB(master)
    try:
        db.ensure_fresh()
        p = snc.plan(db, master, only=set(a.only) if a.only else None)
        print(f"{master}: {snc.summary(p)} differ from the species list\n")
        for sci, col, old, new, n in p["changes"]:
            where = f"{n:5} pictures" if n else "  species.csv"
            print(f"  {where}  {sci:32} {col:12} “{old or '—'}” → “{new}”")
        if not a.apply or not (p["pictures"] or p["species"]):
            print("\nDry run: nothing was changed." if p["changes"] else "\nNothing to do.")
            return 0
        n_pic, n_sp = snc.apply(db, p)
        flushed = db.checkpoint()
        again = snc.plan(db, master, only=set(a.only) if a.only else None)
        left = len(again["pictures"]) + len(again["species"])
        print(f"\nChanged: {n_pic:,} picture(s), {n_sp:,} species row(s) "
              f"({flushed} write(s) to the CSVs). Left over: {left}.")
        print("The website shows the new names after Master ▸ Rebuild Websites….")
        return 1 if left else 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
