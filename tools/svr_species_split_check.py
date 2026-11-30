"""After a species split (or a re-file): what still names the OLD species?
REPORT ONLY — reads the master, the albums and the trips; writes nothing.

    python tools/svr_species_split_check.py "giraffa camelopardalis" \\
        --new "giraffa giraffa" --new "giraffa tippelskirchi"

The same check is step 1 and 6 of Master ▸ Split a Species…; the work is in
engine/species_split.check. The procedure: docs/plans/species_split_procedure.md.
Each line is OK or TO DO: species list and names, where the pictures are per
country, stray files in the old folder, sidecars still naming the old species
(per XMP field), other names, the master's old page folder, album pages, trips.
"""

import argparse
import sys
from pathlib import Path

SV = Path(__file__).resolve().parents[1] / "speciesviewer"
sys.path.insert(0, str(SV))

from utils.config import _config, get_trips_root, get_virttrips_root  # noqa: E402
from engine import species_split as ss  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("old", help="the scientific name that was split")
    ap.add_argument("--new", action="append", default=[], required=True,
                    help="a species it was split into (repeat)")
    ap.add_argument("--master", help="the master folder (default: from the settings)")
    a = ap.parse_args(argv)
    try:                                   # a piped Windows console is cp1252
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    master = Path(a.master or _config.get("master", "masterbiotadatabase",
                                          fallback="").strip().strip('"'))
    if not (master / ss.ACTIVE / "speciescollection.csv").is_file():
        sys.exit(f"No master species list in {master}")
    print(f"Split check: {a.old.lower()} → {', '.join(n.lower() for n in a.new)}   "
          f"(master {master})\n")
    lines = ss.check(master, a.old, a.new,
                     get_trips_root() if not a.master else "",
                     get_virttrips_root() if not a.master else "")
    print(ss.check_text(lines) + " Nothing was changed.")
    return 1 if any(level == ss.TODO for _, level, _ in lines) else 0


if __name__ == "__main__":
    sys.exit(main())
