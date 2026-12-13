"""Does the fair comparison cost right names? A check for engine.ai_measure.names_many.

ONE JOB: for master pictures of animals that are NOT birds from one country
(one picture per species, the best-rated), name the animal with the country's
lists by the OLD rule (the open first name wins when it beats the list name's
share WITHIN the list) and the NEW rule (... beats the list name's certainty
among ALL names: share × the list's mass, GH 2026-12-13), and count the right
first names of each. Prints the pictures where the two rules differ.

INVARIANT: read-only for the master; only the app-data AI cache gets boxes and
vectors.

  PYTHONPATH=speciesviewer python tools/svr_ai_fair_check.py [--country Nederland --iso NL]
"""
from __future__ import annotations

import argparse
import ast
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "speciesviewer"))

from engine import ai_measure, ai_models  # noqa: E402
from engine.day_measure import load_upright  # noqa: E402

MASTER = Path(r"E:\Dropbox\naturedb")


def sample(rows, countries, limit):
    by: dict[str, dict] = {}
    for r in rows:
        sci = r["WetSoortNaam"].strip().lower()
        if (r["Country"].strip() not in countries or r["Kingdom"] != "animalia"
                or r["Class"] == "aves" or len(sci.split()) != 2):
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
    ap.add_argument("--country", default="Nederland,Netherlands")
    ap.add_argument("--iso", default="NL")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--verbose", action="store_true", help="list where the rules differ")
    a = ap.parse_args(argv)
    with open(MASTER / "metadata" / "active" / "data_pictures.csv",
              encoding="utf-8-sig", errors="replace") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    pics = sample(rows, set(a.country.split(",")), a.limit)
    cache = ai_measure.AiCache()
    vecs, kept = [], []
    for i, (sci, name, src) in enumerate(pics, 1):
        try:
            im = load_upright(src)
            box = ai_measure.measure(src, im, None, cache=cache, name=False)["box"]
            vecs.append(ai_measure.vector_of(src, im, box, cache=cache))
            kept.append((sci, name))
        except Exception as e:
            print(f"skipped {name}: {e}")
        if i % 25 == 0:
            print(f"{i} of {len(pics)} pictures looked at")
    cache.close()
    clip = ai_models.bioclip()
    allowed, among = ai_measure._allowed(a.iso)
    tops = clip.top_many(vecs, 3, allowed=allowed)
    wides = clip.wide_and_mass(vecs, 3, allowed)
    from engine import ai_names
    def g(sci):
        return clip.group.get(sci, ("", ""))

    # The rules compared: when does the open first name (among ALL names) beat
    # the list's first name? fair = the list name's share × the list's mass.
    rules = {
        "old (share within the list)": lambda w, t, m: w[0][2] > t[0][2],
        "fair": lambda w, t, m: w[0][2] > t[0][2] * m,
        "old, or fair + another class": lambda w, t, m: (
            w[0][2] > t[0][2] or (w[0][2] > t[0][2] * m and g(w[0][0])[0] != g(t[0][0])[0])),
        "old, or fair + another family": lambda w, t, m: (
            w[0][2] > t[0][2] or (w[0][2] > t[0][2] * m and g(w[0][0])[1] != g(t[0][0])[1])),
    }
    right = {r: 0 for r in rules}
    differ = []
    first = next(iter(rules))
    for (sci, name), top, (wide, mass) in zip(kept, tops, wides):
        open_ok = bool(wide and top and g(wide[0][0])[0] != "aves"
                       and wide[0][0].lower() not in allowed)
        said = {}
        for rule, beats in rules.items():
            t = wide if open_ok and beats(wide, top, mass) else top
            fam = g(t[0][0])[1]
            _how, row = ai_names.match(t[0][0], MASTER, fam)
            got = ((row or {}).get("ScientificName") or t[0][0]).strip().lower()
            said[rule] = got
            right[rule] += got == sci
        if len(set(said.values())) > 1:
            differ.append((name, sci, said))
    n = len(kept)
    print(f"\n{n} species ({a.iso}, not birds); lists: {among}")
    for rule, k in right.items():
        print(f"  right first names — {rule}: {k} of {n}")
    if a.verbose:
        for name, sci, said in differ:
            print(f"  {sci:30} " + " | ".join(f"{v}{' ✓' if v == sci else ''}"
                                              for v in said.values()) + f"  [{name}]")


if __name__ == "__main__":
    main()
