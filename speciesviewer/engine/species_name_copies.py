"""The Dutch and English names that are COPIED from the species list.

ONE JOB: find the copies of the species names that differ from the species list
(speciescollection.csv), and set them to the list's names.

Where the copies are: each master picture row (data_pictures.csv NLSoortNaam,
EngSoortNaam) and each species row (species.csv DutchName, EnglishName). They
are copied when a picture is filed — and never again: a name changed in Edit
Species List did not reach them, so the pages kept the old name (2026-11-30:
the Dutch giraffe names; 2,065 pictures in 83 species from the October list).

INVARIANTS
  - The species list is the truth; only the four name columns are written,
    through MasterDB.apply_species_names (one journal entry, the usual
    checkpoint) — never a species, a counter or anything else.
  - A copy is only changed where the list HAS a name: an empty name in the list
    never blanks a picture's name.
  - plan() only reads.
"""
from __future__ import annotations

import csv
from pathlib import Path

LIST = Path("metadata") / "active" / "speciescollection.csv"


def _low(v) -> str:
    return (v or "").strip().lower()


def list_names(master_root) -> dict[str, tuple[str, str]]:
    """{scientific name (lower): (Dutch, English)} from the master's list; a
    later row wins, as on every read of the list."""
    out = {}
    with open(Path(master_root) / LIST, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            sci = _low(r.get("ScientificName"))
            if sci:
                out[sci] = ((r.get("DutchName") or "").strip(),
                            (r.get("EnglishName") or "").strip())
    return out


def plan(db, master_root, only=None) -> dict:
    """What would change: {"pictures": {upn: {col: name}}, "species": {sci:
    {col: name}}, "changes": [(sci, column, old, new, n_pictures)]}. `only` = a
    set of scientific names (the ones just edited); None = every species."""
    names = list_names(master_root)
    only = {_low(s) for s in only} if only is not None else None
    pictures, species = {}, {}
    count: dict[tuple, int] = {}
    con = db._connect()
    for upn, wet, nl, en in con.execute(
            'SELECT "UniquePictureName", "WetSoortNaam", "NLSoortNaam", "EngSoortNaam" '
            'FROM pictures'):
        sci = _low(wet)
        if not sci or (only is not None and sci not in only) or sci not in names:
            continue
        want_nl, want_en = names[sci]
        for col, have, want in (("NLSoortNaam", nl, want_nl), ("EngSoortNaam", en, want_en)):
            if want and (have or "").strip() != want:
                pictures.setdefault(upn, {})[col] = want
                key = (sci, col, (have or "").strip(), want)
                count[key] = count.get(key, 0) + 1
    try:
        rows = list(con.execute(
            'SELECT "ScientificName", "DutchName", "EnglishName" FROM species'))
    except Exception:                       # a master without species.csv
        rows = []
    for sci_raw, nl, en in rows:
        sci = _low(sci_raw)
        if not sci or (only is not None and sci not in only) or sci not in names:
            continue
        want_nl, want_en = names[sci]
        for col, have, want in (("DutchName", nl, want_nl), ("EnglishName", en, want_en)):
            if want and (have or "").strip() != want:
                species.setdefault(sci_raw, {})[col] = want
                key = (sci, col, (have or "").strip(), want)
                count.setdefault(key, 0)
    changes = sorted(((s, c, o, n, k) for (s, c, o, n), k in count.items()),
                     key=lambda t: (-t[4], t[0], t[1]))
    return {"pictures": pictures, "species": species, "changes": changes}


def apply(db, p: dict) -> tuple[int, int]:
    """Write the plan (MasterDB.apply_species_names). (pictures, species) set."""
    return db.apply_species_names(p.get("pictures") or {}, p.get("species") or {})


def summary(p: dict) -> str:
    n_pic, n_sp = len(p.get("pictures") or {}), len(p.get("species") or {})
    species = {c[0] for c in p.get("changes") or []}
    return (f"{n_pic:,} picture(s) and {n_sp:,} species row(s) in "
            f"{len(species):,} species")
