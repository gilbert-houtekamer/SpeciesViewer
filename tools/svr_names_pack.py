#!/usr/bin/env python3
"""Species names in a second language — the names pack: build, review, apply.

ONE JOB: make the list of names in ONE language (German, French, …) for every
taxon of the starter species list, so a new master in that language starts
with names (second-language plan, phase 4). The pack is plain, reviewable data:

    speciesviewer/dist/installation files/names/<lang>.csv
        ScientificName;Name;Source

Sources, in this order:
- birds: the IOC multilingual list (CC BY 4.0, worldbirdnames.org,
  "Multiling IOC <version>.xlsx"), the column named in assets/languages.csv;
- everything else, and birds IOC lacks: the Wikidata label of the item with
  that scientific name (property P225; Wikidata is CC0);
- what Wikidata lacks: the name most GBIF sources give (GBIF vernacular names;
  one call per species brings every language, kept in names_gbif_sources.json, so the
  next language asks GBIF nothing). Counted per separate source; where two
  or more GBIF sources disagree with Wikidata the row is marked "check".

    python tools/svr_names_pack.py build --lang de --ioc "Multiling IOC 15.2.xlsx" --out D:/names
        writes D:/names/names_de_review.csv (and keeps the Wikidata answers in
        names_de_wikidata.json, so a second build asks Wikidata nothing).
        Changes nothing else.
    review that file: Action "fill" goes into the pack, "check" does not until
    you change it to "fill" (correct the Name column if needed), "skip" never.
    python tools/svr_names_pack.py apply --lang de --review D:/names/names_de_review.csv
        writes the pack from the reviewed rows, and keeps the reviewed file as
        docs/names/de_review.csv: the justification of every name (see
        docs/names/README.md). Review again later: edit that copy, apply it.

Names keep their capitals for a language marked case = keep (German), else
they are stored in lower case, as the program keeps names.
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "speciesviewer"))
from utils import languages as L  # noqa: E402

INSTALL = ROOT / "speciesviewer" / "dist" / "installation files"
STARTER = INSTALL / "initial_speciescollection.csv"
PACKS = INSTALL / "names"
JUSTIFICATION = ROOT / "docs" / "names"            # the reviewed files: why each name is there
SPARQL = "https://query.wikidata.org/sparql"
AGENT = "SpeciesViewer/0.6 (species name lookup; https://speciesviewer.com)"
FIELDS = ["Action", "ScientificName", "Level", "Group", "EnglishName", "Name", "Source", "Note"]
PACK_FIELDS = ["ScientificName", "Name", "Source"]


def pack_path(lang: str) -> Path:
    return PACKS / f"{lang}.csv"


def read_csv(path, encoding="utf-8"):
    with open(path, encoding=encoding, newline="") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def starter_taxa():
    """[(scientific name, level, class, English name)] — every taxon below the root."""
    rows = read_csv(STARTER)
    by = {r["ScientificName"]: r for r in rows}

    def group(r):
        for _ in range(30):
            if r is None:
                return ""
            if r["Level"] == "Level.CLASS":
                return r["ScientificName"]
            r = by.get(r["Up"])
        return ""

    return [(r["ScientificName"].strip().lower(), r["Level"].replace("Level.", "").lower(),
             group(r), r["EnglishName"].strip())
            for r in rows if r["Level"] != "Level.BIOTA"]


def load_ioc(xlsx, column):
    """{scientific name lower: name} from the IOC multilingual sheet, as written there."""
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    rows = wb.worksheets[0].iter_rows(values_only=True)
    header = [str(h or "").strip() for h in next(rows)]
    sci_col = next(i for i, h in enumerate(header) if h.startswith("IOC_"))
    version = header[sci_col].replace("IOC_", "IOC ")
    col = header.index(column)
    out = {}
    for r in rows:
        sci, name = r[sci_col], r[col]
        if sci and name and str(name).strip():
            out[str(sci).strip().lower()] = str(name).strip()
    return out, version


def wikidata_labels(names, wiki_lang, cache_path):
    """{scientific name lower: [labels]} — one SPARQL query per 100 names; the
    answers are kept in `cache_path`, so a rebuild asks only for new names."""
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    todo = [n for n in names if n not in cache]
    started = time.time()
    for i in range(0, len(todo), 100):
        chunk = todo[i:i + 100]
        values = " ".join(json.dumps(n[0].upper() + n[1:]) for n in chunk)
        q = (f"SELECT ?name ?label WHERE {{ VALUES ?name {{ {values} }} ?t wdt:P225 ?name . "
             f"?t rdfs:label ?label FILTER(lang(?label)={json.dumps(wiki_lang)}) }}")
        req = urllib.request.Request(SPARQL, data=urllib.parse.urlencode({"query": q, "format": "json"}).encode(),
                                     headers={"User-Agent": AGENT, "Accept": "application/sparql-results+json"})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=90) as resp:
                    data = json.load(resp)
                break
            except Exception as e:                    # busy service: wait and try again
                if attempt == 3:
                    raise
                print(f"  Wikidata: {e} — trying again in {10 * (attempt + 1)} s")
                time.sleep(10 * (attempt + 1))
        for n in chunk:
            cache[n] = []
        for b in data["results"]["bindings"]:
            label = b["label"]["value"].strip()
            names_ = cache.setdefault(b["name"]["value"].lower(), [])
            if label not in names_:
                names_.append(label)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
        done = min(i + 100, len(todo))
        if done % 1000 == 0 or done == len(todo):
            print(f"  Wikidata: {done} of {len(todo)} names ({time.time() - started:.0f} s)")
        time.sleep(1)                                 # be polite to the query service
    return cache


GBIF = "https://api.gbif.org/v1/species"


# A GBIF source named after a taxon ("Thylacomyidae", "Macroscelididae") is a
# text taken from a scanned book: its German names came out garbled ("Grof",
# "Russelhiindchen") and reach GBIF twice (also via the Catalogue of Life), so
# they could outvote the real name. Those sources are not counted.
def _book_scan(source: str) -> bool:
    word = source.strip()
    return " " not in word and word.endswith(("idae", "inae", "iformes"))


def _gbif_one(sci):
    """{language (ISO 639-3): {name: [the GBIF sources that give it]}} for one name."""
    def get(url):
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": AGENT})
                with urllib.request.urlopen(req, timeout=60) as resp:
                    return json.load(resp)
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(5 * (attempt + 1))
    m = get(f"{GBIF}/match?strict=true&name={urllib.parse.quote(sci)}")
    key = m.get("acceptedUsageKey") or m.get("usageKey")
    if not key or m.get("matchType") not in ("EXACT",):
        return {}
    out = {}
    for v in get(f"{GBIF}/{key}/vernacularNames?limit=1000").get("results", []):
        name = (v.get("vernacularName") or "").strip()
        source = (v.get("source") or "").strip()
        if name and not _book_scan(source):
            sources = out.setdefault(v.get("language") or "", {}).setdefault(name, [])
            if source not in sources:
                sources.append(source)
    return out


def gbif_names(names, cache_path):
    """{scientific name lower: {language: {name: count}}} — EVERY language from
    one call per species, kept in `cache_path` (shared by all languages: the
    second language costs no calls)."""
    from concurrent.futures import ThreadPoolExecutor
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    todo = [n for n in names if n not in cache]
    started = time.time()
    with ThreadPoolExecutor(4) as pool:                 # four at a time: quick, and polite
        for i in range(0, len(todo), 200):
            chunk = todo[i:i + 200]
            for sci, found in zip(chunk, pool.map(_gbif_one, chunk)):
                cache[sci] = found
            cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
            done = i + len(chunk)
            if done % 1000 < 200 or done == len(todo):
                print(f"  GBIF: {done} of {len(todo)} names ({time.time() - started:.0f} s)")
    return cache


def gbif_pick(found, keep_case):
    """(name, sources, other names) — the name the most separate GBIF sources
    give, case folded together; its most common spelling wins."""
    if not found:
        return None
    groups = {}
    for name, sources in found.items():
        groups.setdefault(name.casefold(), {})[name] = set(sources)
    def n_sources(g):
        return len(set().union(*g.values()))
    best = max(groups.values(), key=lambda g: (n_sources(g), -len(next(iter(g)))))
    spelled = max(best, key=lambda x: (len(best[x]), x != x.lower()))
    others = [max(g, key=lambda x: len(g[x])) for g in groups.values() if g is not best]
    return (spelled if keep_case else spelled.lower()), n_sources(best), others


def notes_for(sci, english, name):
    """What makes a name worth a look."""
    notes = []
    if english and name.lower() == english.lower():
        notes.append("same as the English name")
    first = sci.split()[0]
    if name.lower().split()[0] == first or (len(first) >= 5 and name.lower().startswith(first[:5])):
        notes.append("starts like the scientific name")
    if any(c in name for c in ",;()/"):
        notes.append("more than one name?")
    return notes


def judge(sci, english, labels, keep_case):
    """(action, name, note) for one Wikidata answer, or None when it has no real name."""
    norm = (lambda s: s) if keep_case else str.lower
    real = []
    for x in labels:
        if x.lower() != sci and norm(x) not in real:
            real.append(norm(x))
    if not real:
        return None
    name, notes = real[0], []
    if len(real) > 1:
        notes.append(f"Wikidata has {len(real)}: {', '.join(real)}")
    notes += notes_for(sci, english, name)
    return ("check" if notes else "fill"), name, "; ".join(notes)


def build(a):
    lang = L.info(a.lang)
    if a.lang == L.EN:
        sys.exit("English is always the first language; it needs no pack.")
    keep = lang.keep_case
    norm = (lambda s: s) if keep else str.lower
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    taxa = starter_taxa()
    print(f"Starter list: {len(taxa)} taxa. Language: {lang.name}"
          f" ({'capitals kept' if keep else 'lower case'}).")

    ioc, version = load_ioc(a.ioc, lang.ioc) if a.ioc else ({}, "")
    rows, rest = [], []
    for sci, level, grp, eng in taxa:
        if grp == "aves" and sci in ioc:
            rows.append({"Action": "fill", "ScientificName": sci, "Level": level, "Group": grp,
                         "EnglishName": eng, "Name": norm(ioc[sci]), "Source": version, "Note": ""})
        else:
            rest.append((sci, level, grp, eng))
    print(f"IOC ({lang.ioc}): {len(rows)} bird names.")

    labels = {} if a.no_wikidata else wikidata_labels(
        [t[0] for t in rest], lang.wikipedia, out / f"names_{a.lang}_wikidata.json")
    gbif = {} if a.no_gbif else gbif_names([t[0] for t in rest], out / "names_gbif_sources.json")
    none = 0
    for sci, level, grp, eng in rest:
        j = judge(sci, eng, labels.get(sci, []), keep)
        g = gbif_pick(gbif.get(sci, {}).get(lang.gbif, {}), keep)
        if j is not None:
            action, name, note = j
            if g and g[1] >= 2 and g[0].casefold() != name.casefold():   # one source does not outvote Wikidata
                action, note = "check", "; ".join(x for x in (note, f"GBIF: {g[0]} ({g[1]}x)") if x)
            rows.append({"Action": action, "ScientificName": sci, "Level": level, "Group": grp,
                         "EnglishName": eng, "Name": name, "Source": "Wikidata", "Note": note})
        elif g:
            name, n, others = g
            notes = notes_for(sci, eng, name)
            if n < 2:
                notes.append("one GBIF source")
            if others:
                notes.append("GBIF also: " + ", ".join(others[:4]))
            rows.append({"Action": "fill" if n >= 2 and not notes else "check", "ScientificName": sci,
                         "Level": level, "Group": grp, "EnglishName": eng, "Name": name,
                         "Source": f"GBIF ({n}x)" if n > 1 else "GBIF", "Note": "; ".join(notes)})
        else:
            none += 1

    review = out / f"names_{a.lang}_review.csv"
    with open(review, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, delimiter=";")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["Action"] != "check", r["Group"], r["ScientificName"])))
    counts = {}
    for r in rows:
        src = r["Source"].split(" (")[0]
        counts[(src, r["Action"])] = counts.get((src, r["Action"]), 0) + 1
    print(f"Review: {review}")
    for (src, act), n in sorted(counts.items()):
        print(f"  {src:10} {act:6} {n}")
    print(f"  no name    {none}  (the name stays empty; English is shown)")
    print("Nothing else changed. Review the file, then: apply --lang "
          f"{a.lang} --review \"{review}\"")


def apply(a):
    L.info(a.lang)                                    # an unknown code stops here
    rows = read_csv(a.review, encoding="utf-8-sig")
    keep = [r for r in rows if (r.get("Action") or "").strip().lower() == "fill" and (r.get("Name") or "").strip()]
    if not keep:
        sys.exit("No rows with Action 'fill' — nothing written.")
    seen, pack = set(), []
    for r in keep:
        sci = r["ScientificName"].strip().lower()
        if sci not in seen:
            seen.add(sci)
            pack.append({"ScientificName": sci, "Name": r["Name"].strip(), "Source": r["Source"].strip()})
    path = pack_path(a.lang)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=PACK_FIELDS, delimiter=";")
        w.writeheader()
        w.writerows(sorted(pack, key=lambda r: r["ScientificName"]))
    tmp.replace(path)
    skipped = len(rows) - len(keep)
    print(f"Pack written: {path} — {len(pack)} names ({skipped} rows not 'fill' left out).")
    # The justification goes with it: every row, its source and why it was
    # checked, kept in ONE place (docs/names/), next to the README on the rules.
    kept = JUSTIFICATION / f"{a.lang}_review.csv"
    kept.parent.mkdir(parents=True, exist_ok=True)
    if Path(a.review).resolve() != kept.resolve():
        shutil.copyfile(a.review, kept)
    print(f"Review kept as the justification: {kept}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="dry run: write the review file")
    b.add_argument("--lang", required=True, help="a code from assets/languages.csv: de, fr, …")
    b.add_argument("--ioc", help="the IOC multilingual .xlsx (birds)")
    b.add_argument("--out", required=True, help="folder for the review file")
    b.add_argument("--no-wikidata", action="store_true", help="ask Wikidata nothing")
    b.add_argument("--no-gbif", action="store_true", help="ask GBIF nothing")
    p = sub.add_parser("apply", help="write the pack from the reviewed file")
    p.add_argument("--lang", required=True)
    p.add_argument("--review", required=True)
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    build(a) if a.cmd == "build" else apply(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
