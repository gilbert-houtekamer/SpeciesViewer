"""Second-language names for a new master's starter species list.

ONE JOB: give the starter list (copied into a NEW master) the names of the
master's second language, from that language's names pack
(dist/installation files/names/<lang>.csv, built by tools/svr_names_pack.py).
The starter list ships with Dutch names: Dutch needs nothing, English only
empties the column, any other language takes the pack's names — a taxon the
pack has no name for gets none (English is shown), never the Dutch one.

INVARIANTS
- Only the second-language column changes; every row of the species list
  stays (never a list written down to fewer rows); files go through a temp file.
- The Dutch rows of the alias table (old Dutch names) are dropped for another
  language: in that master the slot holds German, and a Dutch alias would
  compete with a German name.
"""
from __future__ import annotations

import csv
import logging
import os
from pathlib import Path

logger = logging.getLogger("speciesviewer")

PACKS = Path(__file__).resolve().parent.parent / "dist" / "installation files" / "names"
NAME_COLUMN = "DutchName"          # the second slot's column (plan D3: names stay)


def pack_path(lang: str) -> Path:
    return PACKS / f"{lang}.csv"


def has_pack(lang: str) -> bool:
    return pack_path(lang).is_file()


def read_pack(lang: str) -> dict:
    """{scientific name lower: name} of one language."""
    with open(pack_path(lang), encoding="utf-8", newline="") as fh:
        return {r["ScientificName"].strip().lower(): r["Name"].strip()
                for r in csv.DictReader(fh, delimiter=";") if (r.get("Name") or "").strip()}


def _rewrite(path: Path, change, allow_empty=False) -> int:
    """Read `path`, let change(header, rows) -> rows, write it back; returns rows written."""
    with open(path, encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh, delimiter=";")
        header, rows = rd.fieldnames, list(rd)
    new = change(header, rows)
    if rows and not new and not allow_empty:
        raise RuntimeError(f"{path}: refusing to write an empty list")
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=header, delimiter=";")
        w.writeheader()
        w.writerows(new)
    os.replace(tmp, path)
    return len(new)


def localise(species_csv, second: str, aliases_csv=None) -> None:
    """Put the names of `second` ('' = English only, 'nl', 'de', …) in the
    second-language column of a freshly copied starter list."""
    if second == "nl":
        return
    names = read_pack(second) if second else {}
    if second and not names:
        logger.warning(f"No names pack for '{second}': the starter list starts without names in it.")
    filled = {"n": 0}

    def names_of(_header, rows):
        for r in rows:
            r[NAME_COLUMN] = names.get(r["ScientificName"].strip().lower(), "")
            filled["n"] += bool(r[NAME_COLUMN])
        return rows

    total = _rewrite(Path(species_csv), names_of)
    logger.info(f"Starter species list: {filled['n']} of {total} names in "
                f"{second or 'no second language'}.")
    if aliases_csv and Path(aliases_csv).is_file():
        _rewrite(Path(aliases_csv), lambda _h, rows: [
            r for r in rows if (r.get("Language") or "").strip().lower() != "nl"], allow_empty=True)
