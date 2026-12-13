"""Leave the rarities out of a country's bird list? An experiment for engine.ebird.

ONE JOB: eBird's bird list of a country holds every species ever reported there
(the US: 1799, with an escaped marabou stork). Measure how rare each is by how
often it was PHOTOGRAPHED there (iNaturalist, research grade, birds — fetched
once into build/ai_experiments/), and for a few thresholds show:
  - how long the list gets, and which species go (with a few you name: --watch);
  - on your own master pictures of birds of that country (one per species, the
    best-rated): right first names with the full list and with each cut one,
    and which of YOUR species the cut would take away.

INVARIANT: read-only for the master and the app's own lists; only the app-data
AI cache gets boxes and vectors, and build/ai_experiments/ the iNaturalist counts.

  PYTHONPATH=speciesviewer python tools/svr_ai_rarity_check.py --iso US --country "United States,USA"
  PYTHONPATH=speciesviewer python tools/svr_ai_rarity_check.py --iso NL --country "Nederland,Netherlands" \\
      --watch "surnia ulula,circus macrourus"
"""
from __future__ import annotations

import argparse
import ast
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "speciesviewer"))

from engine import ai_measure, ai_models, ai_names, ebird, inat_lists  # noqa: E402
from engine.day_measure import load_upright  # noqa: E402

MASTER = Path(r"E:\Dropbox\naturedb")
OUT = Path(__file__).resolve().parents[1] / "build" / "ai_experiments"
BIRDS = 3                       # iNaturalist's taxon id of Aves
CUTS = [0, 3, 10, 30, 100]      # fewer photographed observations = left out


def inat_birds(iso: str) -> dict:
    """{lower-case sci: observations}, plus English names → sci, of the birds
    photographed in the country (saved after the first fetch)."""
    path = OUT / f"inat_{iso}_birds.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    inat_lists.GROUPS["_birds"] = ("Birds", (BIRDS,), ())
    place = inat_lists.place_id(iso)
    counts = inat_lists._species_counts(place, "_birds", progress=print)
    OUT.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(counts, ensure_ascii=False), encoding="utf-8")
    return counts


def counts_for_ebird(iso: str, inat: dict) -> tuple[dict, int]:
    """{lower-case eBird sci: observations on iNaturalist} for the country's
    eBird list — matched on the scientific name, else on the English name
    (the two follow different taxonomies). → (counts, how many matched by name)."""
    by_sci = {s.lower(): v[0] for s, v in inat.items()}
    by_name = {(v[1] or "").lower(): v[0] for v in inat.values() if v[1]}
    tax = {sci: (v[0] or "").lower() for sci, v in ebird.taxonomy().items()}
    out, by_common = {}, 0
    for sci in ebird.species(iso) or ():
        if sci in by_sci:
            out[sci] = by_sci[sci]
        elif tax.get(sci, "") in by_name:
            out[sci] = by_name[tax[sci]]
            by_common += 1
        else:
            out[sci] = 0
    return out, by_common


def sample(rows, countries, limit):
    by: dict[str, dict] = {}
    for r in rows:
        sci = r["WetSoortNaam"].strip().lower()
        if (r["Country"].strip() not in countries or r["Class"] != "aves"
                or len(sci.split()) != 2):
            continue
        if sci not in by or int(r.get("Rating") or 0) > int(by[sci].get("Rating") or 0):
            by[sci] = r
    out = []
    for sci, r in sorted(by.items()):
        try:
            files = ast.literal_eval(r["Files"]) if r["Files"] else []
        except Exception:
            files = []
        folder = MASTER / r["TargetPath"]
        raw = [folder / f for f in files if not f.lower().endswith((".jpg", ".xmp", ".dop"))]
        jpg = [folder / f for f in files if f.lower().endswith(".jpg")]
        src = next((p for p in raw + jpg if p.exists()), None)
        if src is not None:
            out.append((sci, r["UniquePictureName"], src))
        if len(out) >= limit:
            break
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--iso", default="US")
    ap.add_argument("--country", default="United States,USA")
    ap.add_argument("--watch", default="leptoptilos crumenifer")
    ap.add_argument("--limit", type=int, default=300)
    a = ap.parse_args(argv)
    inat = inat_birds(a.iso)
    counts, by_common = counts_for_ebird(a.iso, inat)
    n_all = len(counts)
    print(f"\neBird's list for {a.iso}: {n_all} species; iNaturalist photographed "
          f"{len(inat)} bird species there; {sum(1 for c in counts.values() if c)} of "
          f"eBird's matched ({by_common} by English name), "
          f"{sum(1 for c in counts.values() if not c)} with no photo on iNaturalist")
    for w in [x.strip().lower() for x in a.watch.split(",") if x.strip()]:
        print(f"  {w}: {'on' if w in counts else 'NOT on'} eBird's list, "
              f"{counts.get(w, 0)} photographed observations")
    for cut in CUTS[1:]:
        print(f"  at least {cut:3}: {sum(1 for c in counts.values() if c >= cut)} species stay")

    # Your pictures, named with the full list and with each cut one.
    with open(MASTER / "metadata" / "active" / "data_pictures.csv",
              encoding="utf-8-sig", errors="replace") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    pics = sample(rows, set(a.country.split(",")), a.limit)
    cache = ai_measure.AiCache()
    vecs, kept = [], []
    t0 = time.time()
    for i, (sci, name, src) in enumerate(pics, 1):
        try:
            im = load_upright(src)
            box = ai_measure.measure(src, im, None, cache=cache, name=False)["box"]
            vecs.append(ai_measure.vector_of(src, im, box, cache=cache))
            kept.append((sci, name))
        except Exception as e:
            print(f"skipped {name}: {e}")
        if i % 50 == 0:
            print(f"{i} of {len(pics)} pictures looked at ({time.time() - t0:.0f} s)")
    cache.close()
    clip = ai_models.bioclip()
    groups = [g for g in inat_lists.chosen_groups(a.iso) if g not in ai_measure.STILL_GROUPS]
    extra = ai_measure._as_bioclip_inat(a.iso, groups) if groups else frozenset()
    n = len(kept)
    print(f"\nYour {n} bird species photographed in {a.iso} (one picture each):")
    base = None
    for cut in CUTS:
        listed = frozenset(s for s, c in counts.items() if c >= cut) if cut else frozenset(counts)
        allowed = ai_measure._as_bioclip(a.iso, listed) | extra
        tops = clip.top_many(vecs, 3, allowed=allowed)
        wides = clip.wide_and_mass(vecs, 3, allowed)
        got = []
        for top, (wide, mass) in zip(tops, wides):
            t = top
            if (wide and clip.group.get(wide[0][0], ("",))[0] != "aves"
                    and wide[0][0].lower() not in allowed
                    and ai_measure._open_wins(clip, wide[0], top[0] if top else None, mass)):
                t = wide
            if not t:
                got.append(("", 0.0))
                continue
            fam = clip.group.get(t[0][0], ("", ""))[1]
            _how, row = ai_names.match(t[0][0], MASTER, fam)
            got.append((((row or {}).get("ScientificName") or t[0][0]).strip().lower(), t[0][2]))
        right = [g[0] == s for (s, _n), g in zip(kept, got)]
        sure = sum(1 for r, g in zip(right, got) if r and g[1] >= 0.45)
        line = (f"  {'full list' if not cut else f'at least {cut:3}':>14}: {len(listed):4} species, "
                f"right first name {sum(right):3} of {n}")
        if base is not None:
            won = [s for (s, _n), r, b in zip(kept, right, base) if r and not b]
            lost = [f"{s} → {g[0] or 'nothing'}" for (s, _n), r, b, g
                    in zip(kept, right, base, got) if b and not r]
            line += f"  — {len(won)} better, {len(lost)} worse than the full list"
            if won:
                line += "\n      better: " + ", ".join(won)
            if lost:
                line += "\n      worse:  " + ", ".join(lost)
        print(line)
        if base is None:
            base = right


if __name__ == "__main__":
    main()
