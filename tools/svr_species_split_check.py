"""After a species split (or a re-file): what still names the OLD species?
REPORT ONLY — reads the master, the albums and the trips; writes nothing.

    python tools/svr_species_split_check.py "giraffa camelopardalis" \\
        --new "giraffa giraffa" --new "giraffa tippelskirchi"

A split ("one species becomes two or more, mostly decided by PLACE") touches
far more than the folders the pictures live in. The procedure and the reasons
are in docs/plans/species_split_procedure.md; this is its step C, the safety
net: run it after every split until it says nothing is left to do.

Each section ends in OK or TO DO:
  1 species list    old and new species in speciescollection.csv, with Dutch
                    and English names; species.csv rows (counters)
  2 pictures        where the pictures are now, per country; pictures without
                    a country (placed by hand?); names on the picture rows that
                    are empty or differ from the species list
  3 folders         files left in the old species' folder; sidecars of the moved
                    pictures that still name the old species (and in which XMP
                    field — dc:subject, lr:hierarchicalSubject, …)
  4 other names     aliases (speciesnames.csv) that still point at the old
                    species — a general name ("giraffe") now has two meanings
  5 websites        the master's page folder of the old species; album pages
                    that still name it (→ Master ▸ Rebuild Websites…, blogs too)
  6 trips           trips whose own pictures still carry the old name (a trip's
                    keyword is its truth until it reaches the master)

ONE JOB: report. INVARIANT: no file is opened for writing.
"""

import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

SV = Path(__file__).resolve().parents[1] / "speciesviewer"
sys.path.insert(0, str(SV))
csv.field_size_limit(2 ** 31 - 1)

from utils.config import _config, get_trips_root, get_virttrips_root  # noqa: E402

ACTIVE = Path("metadata") / "active"
XMP_FIELDS = ("dc:subject", "lr:hierarchicalSubject", "lr:weightedFlatSubject",
              "photoshop:", "Iptc4xmpExt:")


def _rows(path: Path):
    try:
        with path.open(encoding="utf-8", newline="") as f:
            yield from csv.DictReader(f, delimiter=";")
    except (OSError, UnicodeDecodeError):
        return


def _low(v) -> str:
    return (v or "").strip().lower()


class Report:
    def __init__(self):
        self.todo = 0

    def section(self, title):
        print(f"\n── {title} ──")

    def ok(self, text):
        print(f"  OK     {text}")

    def todo_(self, text):
        self.todo += 1
        print(f"  TO DO  {text}")

    def note(self, text):
        print(f"         {text}")


def _xmp_fields_naming(text: str, name: str) -> list[str]:
    """Which XMP blocks of a sidecar contain `name` (case-insensitive)."""
    low = text.lower()
    hits = []
    for m in re.finditer(re.escape(name), low):
        before = text[:m.start()]
        opened = [(before.rfind(f"<{f}"), f) for f in XMP_FIELDS]
        pos, field = max(opened)
        hits.append(field.rstrip(":") if pos >= 0 else "elsewhere")
    return sorted(set(hits))


def check(master: Path, old: str, new: list[str], rep: Report,
          trips_root: str = "", albums_root: str = "") -> None:
    sc = {_low(r.get("ScientificName")): r for r in _rows(master / ACTIVE / "speciescollection.csv")}
    sp = {_low(r.get("ScientificName")): r for r in _rows(master / ACTIVE / "species.csv")}
    every = [old] + new

    # ── 1 species list ──
    rep.section("1  Species list")
    for s in every:
        r = sc.get(s)
        if r is None:
            (rep.todo_ if s in new else rep.ok)(
                f"{s}: not in the species list" + ("" if s in new else " (gone)"))
            continue
        nl, en = (r.get("DutchName") or "").strip(), (r.get("EnglishName") or "").strip()
        if s in new and not (nl and en):
            rep.todo_(f"{s}: missing a name — Dutch {nl!r}, English {en!r}")
        else:
            rep.ok(f"{s}: {nl or '—'} / {en or '—'}" + ("   (the old species)" if s == old else ""))
    for s in every:
        r = sp.get(s)
        if s == old:
            if r is not None and any(_low(r.get(c)) not in ("", "0") for c in
                                     ("iPictureCollectionCount", "iSpeciesCollectionCount")):
                rep.todo_(f"species.csv still counts pictures for {old} "
                          f"(pictures {r.get('iPictureCollectionCount')}) → Recount Species Counters")
            continue
        if r is None:
            rep.todo_(f"{s}: not in species.csv (no counters) → Refresh Master Database, then Recount")
        elif not (r.get("DutchName") or "").strip() and (sc.get(s, {}).get("DutchName") or "").strip():
            rep.todo_(f"{s}: species.csv has no Dutch name, the species list does "
                      f"({sc[s]['DutchName']!r}) — the Dutch website shows none")

    # ── 2 pictures ──
    rep.section("2  Pictures in the master")
    per = defaultdict(Counter)
    stale_names = defaultdict(int)
    files_of = defaultdict(list)            # new species → [(TargetPath, files list)]
    for r in _rows(master / ACTIVE / "data_pictures.csv"):
        s = _low(r.get("WetSoortNaam"))
        if s not in every:
            continue
        per[s][(r.get("Country") or "").strip() or "(no country)"] += 1
        if s in new:
            files_of[s].append((r.get("TargetPath") or "", r.get("Files") or ""))
            want = sc.get(s, {})
            for col, src in (("NLSoortNaam", "DutchName"), ("EngSoortNaam", "EnglishName")):
                if _low(r.get(col)) != _low(want.get(src)):
                    stale_names[(s, col)] += 1
    if per.get(old):
        rep.todo_(f"{old} still has {sum(per[old].values())} picture(s): "
                  + ", ".join(f"{c} {n}" for c, n in per[old].most_common()))
    else:
        rep.ok(f"{old}: no pictures left")
    for s in new:
        if not per.get(s):
            rep.todo_(f"{s}: no pictures — not moved yet?")
            continue
        rep.ok(f"{s}: {sum(per[s].values())} picture(s) — "
               + ", ".join(f"{c} {n}" for c, n in per[s].most_common()))
        if per[s].get("(no country)"):
            rep.note(f"{per[s]['(no country)']} without a country: placed by hand? Look at them once.")
    for (s, col), n in sorted(stale_names.items()):
        what = "Dutch" if col == "NLSoortNaam" else "English"
        rep.todo_(f"{s}: the {what} name on {n} picture row(s) is empty or not the "
                  f"species list's — the pages show it")

    # ── 3 folders and sidecars ──
    rep.section("3  Folders and sidecars")
    parents = {(master / tp).parent for s in new for tp, _ in files_of[s] if tp}
    old_dirs = [p / old for p in parents if (p / old).is_dir()]
    left = [f for d in old_dirs for f in d.iterdir() if f.is_file()]
    if left:
        rep.todo_(f"{len(left)} file(s) left in the old folder {old_dirs[0]}: "
                  + ", ".join(f.name for f in left[:5]) + (" …" if len(left) > 5 else ""))
    else:
        rep.ok("nothing left in an old species folder" if old_dirs else "no old species folder")
    by_field, naming, read = Counter(), 0, 0
    for s in new:
        for tp, files in files_of[s]:
            folder = master / tp
            for name in re.findall(r"'([^']+\.xmp)'", files, flags=re.I):
                p = folder / name
                try:
                    text = p.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                read += 1
                fields = _xmp_fields_naming(text, old)
                if fields:
                    naming += 1
                    by_field.update(fields)
    if naming:
        rep.todo_(f"{naming} of {read} sidecar(s) of the moved pictures still name {old}: "
                  + ", ".join(f"{f} {n}" for f, n in by_field.most_common())
                  + " — PhotoLab, Lightroom and Photo Mechanic show those keywords")
    else:
        rep.ok(f"none of the {read} sidecars of the moved pictures names {old}")

    # ── 4 other names ──
    rep.section("4  Other names (speciesnames.csv)")
    pointing = [r for r in _rows(master / ACTIVE / "speciesnames.csv")
                if _low(r.get("PointsTo")) == old and not _low(r.get("Removed"))]
    if not pointing:
        rep.ok(f"no other name points at {old}")
    for r in pointing:
        rep.todo_(f"“{r.get('Name')}” ({r.get('Language')}) still means {old} — a general "
                  f"name may now mean any of them: point it at all of them (two meanings), "
                  f"or remove it (Master ▸ Other Species Names…)")

    # ── 5 websites ──
    rep.section("5  Websites")
    web_old = [master / "web" / p.relative_to(master) / old for p in parents]
    web_old = [p for p in web_old if p.is_dir()]
    if web_old:
        n = sum(1 for _ in web_old[0].rglob("*") if _.is_file())
        rep.todo_(f"the master site still has the old species' page folder ({n} file(s)): "
                  f"{web_old[0]}")
        rep.note("No rebuild removes it (here or on the server); once the family page "
                 "and the blogs are rebuilt nothing links to it. Remove it by hand, here "
                 "and on the server, or leave it.")
    else:
        rep.ok("no page folder of the old species on the master site")
    pat = re.compile(re.escape(old).replace(r"\ ", r"(?:\s|%20|_)"), re.I)
    if albums_root and Path(albums_root).is_dir():
        hits = []
        for d in sorted(Path(albums_root).iterdir()):
            web = d / "web"
            if not web.is_dir():
                continue
            pages = [f for f in web.rglob("*.html")
                     if pat.search(f.read_text(encoding="utf-8", errors="replace"))]
            if pages:
                hits.append((d.name, len(pages)))
        if hits:
            rep.todo_("album pages still name it: "
                      + ", ".join(f"{a} ({n})" for a, n in hits)
                      + " — Master ▸ Rebuild Websites…, albums, with the blogs")
            rep.note("(an album reads the master by date when it is built; its old "
                     "metadata/review/<day> CSVs are leftovers and need nothing)")
        else:
            rep.ok("no album page names it")

    # ── 6 trips ──
    rep.section("6  Trips")
    if trips_root and Path(trips_root).is_dir():
        hits = []
        for d in sorted(Path(trips_root).iterdir()):
            review = d / "metadata" / "review"
            if not review.is_dir():
                continue
            n = sum(1 for f in review.glob("*/data_pictures.csv") for r in _rows(f)
                    if _low(r.get("WetSoortNaam")) == old)
            if n:
                hits.append((d.name, n))
        if hits:
            rep.todo_("trips whose own pictures still say it: "
                      + ", ".join(f"{t} ({n} pictures)" for t, n in hits)
                      + " — change the keyword in the trip before it goes to the master")
        else:
            rep.ok("no trip names it")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("old", help="the scientific name that was split")
    ap.add_argument("--new", action="append", default=[], required=True,
                    help="a species it was split into (repeat)")
    ap.add_argument("--master", help="the master folder (default: from the settings)")
    a = ap.parse_args(argv)
    master = Path(a.master or _config.get("master", "masterbiotadatabase",
                                          fallback="").strip().strip('"'))
    if not (master / ACTIVE / "speciescollection.csv").is_file():
        sys.exit(f"No master species list in {master}")
    old, new = _low(a.old), [_low(n) for n in a.new]
    print(f"Split check: {old} → {', '.join(new)}   (master {master})")
    rep = Report()
    check(master, old, new, rep, get_trips_root() if not a.master else "",
          get_virttrips_root() if not a.master else "")
    print(f"\n{'Nothing left to do.' if not rep.todo else f'{rep.todo} thing(s) to do.'}"
          " Nothing was changed.")
    return 1 if rep.todo else 0


if __name__ == "__main__":
    sys.exit(main())
