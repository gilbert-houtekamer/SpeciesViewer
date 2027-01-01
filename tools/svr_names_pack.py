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

    python tools/svr_names_pack.py build --lang de --ioc "Multiling IOC 15.2.xlsx" --out D:/claude/work/names
        writes D:/claude/work/names/names_de_review.csv (and keeps the Wikidata answers in
        names_de_wikidata.json, so a second build asks Wikidata nothing).
        Changes nothing else.
    review that file: Action "fill" goes into the pack, "check" does not until
    you change it to "fill" (correct the Name column if needed), "skip" never.
    python tools/svr_names_pack.py apply --lang de --review D:/claude/work/names/names_de_review.csv
        writes the pack from the reviewed rows, and keeps the reviewed file as
        docs/names/de_review.csv: the justification of every name (see
        docs/names/README.md). Review again later: edit that copy, apply it.

    python tools/svr_names_pack.py fill --master E:/naturedb --out D:/claude/work/names [--apply]
        an EXISTING master: its second-language names from the pack of its
        language (dry run, review, apply; backups first). A leftover Dutch
        starter name without a name in the pack is cleared. A replaced name stays
        an alias, except a leftover Dutch starter name in a master of another
        language. Close SpeciesViewer before --apply.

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


from utils.name_spelling import accents as _accents, plain as _plain  # noqa: E402


def gbif_pick(found, keep_case):
    """(name, sources, other names) — the name the most separate GBIF sources
    give, case folded together; its most common spelling wins."""
    if not found:
        return None
    groups = {}
    for name, sources in found.items():
        groups.setdefault(_plain(name), {})[name] = set(sources)
    def n_sources(g):
        return len(set().union(*g.values()))
    best = max(groups.values(), key=lambda g: (n_sources(g), -len(next(iter(g)))))
    # "Leao" and "Leão" count as one name, written with its accents: a source
    # without them usually lost them on the way, the accented one is official.
    spelled = max(best, key=lambda x: (_accents(x), len(best[x]), x != x.lower()))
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


FILL_FIELDS = ["Action", "ScientificName", "EnglishName", "Have", "Pack", "Source"]


def fill(a):
    """An EXISTING master: its second-language names from its language's pack.
    Dry run writes a review file; --apply writes the reviewed rows."""
    from engine.names_pack import read_pack
    from utils.atomic_replace import replace_with_retry
    master = Path(a.master)
    active = master / "metadata" / "active"
    lang = L.second(master)
    if not lang:
        sys.exit("This master is English only: it has no second-language names.")
    review_path = Path(a.out) / f"names_fill_{lang}_review.csv"

    if not a.apply:
        pack = read_pack(lang)
        with open(pack_path(lang), encoding="utf-8", newline="") as fh:
            source = {r["ScientificName"]: r["Source"] for r in csv.DictReader(fh, delimiter=";")}
        # A Dutch starter name in a master of another language, with no name in
        # the pack: a leftover, cleared (the English name is shown instead).
        dutch = {r["ScientificName"].strip().lower(): r["DutchName"].strip().lower()
                 for r in read_csv(STARTER)} if lang != "nl" else {}
        rows = []
        for r in read_csv(active / "speciescollection.csv"):
            sci = r["ScientificName"].strip().lower()
            have, new = r["DutchName"].strip(), pack.get(sci, "")
            if not new and have and dutch.get(sci) == have.lower():
                rows.append({"Action": "clear", "ScientificName": sci, "EnglishName": r["EnglishName"],
                             "Have": have, "Pack": "", "Source": "Dutch starter name"})
                continue
            if not new or have == new:
                continue
            rows.append({"Action": "fill" if not have else "replace", "ScientificName": sci,
                         "EnglishName": r["EnglishName"], "Have": have, "Pack": new,
                         "Source": source.get(sci, "")})
        Path(a.out).mkdir(parents=True, exist_ok=True)
        with open(review_path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FILL_FIELDS, delimiter=";")
            w.writeheader()
            w.writerows(sorted(rows, key=lambda x: (x["Action"], x["ScientificName"])))
        counts = {}
        for x in rows:
            counts[x["Action"]] = counts.get(x["Action"], 0) + 1
        print(f"Master: {master} — second language {L.language_name(lang)}.")
        print(f"Review: {review_path}")
        for k, v in sorted(counts.items()):
            print(f"  {k:8} {v}")
        print("Dry run — nothing changed. Set Action to 'skip' for a row to leave as it is, then add --apply "
              "(close SpeciesViewer first).")
        return

    review = [x for x in read_csv(review_path, encoding="utf-8-sig")
              if ((x.get("Action") or "").strip() in ("fill", "replace") and (x.get("Pack") or "").strip())
              or (x.get("Action") or "").strip() == "clear"]
    if not review:
        sys.exit("No rows to write in the review file.")
    new = {x["ScientificName"].strip().lower(): (x.get("Pack") or "").strip() for x in review}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = active / "backup"
    backup.mkdir(parents=True, exist_ok=True)

    def rewrite(path, change):
        with open(path, encoding="utf-8", newline="") as fh:
            rd = csv.DictReader(fh, delimiter=";")
            header, rows = rd.fieldnames, list(rd)
        if not rows:                                   # nothing to change (a new master's species.csv)
            return 0
        n = change(rows)
        shutil.copy2(path, backup / f"pre-names-{lang}-{stamp}_{path.name}")
        tmp = path.with_name(path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=header, delimiter=";")
            w.writeheader()
            w.writerows(rows)
        replace_with_retry(tmp, path)
        return n

    def names(rows):
        n = 0
        for r in rows:
            sci = r["ScientificName"].strip().lower()
            if sci in new:
                r["DutchName"] = new[sci]
                n += 1
        return n

    for name in ("speciescollection.csv", "species.csv"):
        if (active / name).exists():
            print(f"  {name}: {rewrite(active / name, names)} names written")

    # An old name keeps finding its species as an alias — unless it is the
    # starter list's DUTCH name in a master of another language: a leftover,
    # which would compete with the new name.
    dutch = {r["ScientificName"].strip().lower(): r["DutchName"].strip().lower()
             for r in read_csv(STARTER)} if lang != "nl" else {}
    aliases = active / "speciesnames.csv"
    if aliases.exists():
        def add_old(rows):
            keys = {((r.get("Name") or "").lower(), r.get("Language"), (r.get("PointsTo") or "").lower())
                    for r in rows}
            n = 0
            for x in review:
                old, sci = x["Have"].strip(), x["ScientificName"].strip().lower()
                if x["Action"] != "replace" or not old or dutch.get(sci) == old.lower():
                    continue
                key = (old.lower(), L.L2, sci)
                if key not in keys:
                    rows.append({"Name": old.lower(), "Language": L.L2, "PointsTo": sci,
                                 "Kind": "older name", "Source": f"before the {lang} names pack"})
                    keys.add(key)
                    n += 1
            return n
        print(f"  speciesnames.csv: {rewrite(aliases, add_old)} old names kept as aliases")
    print(f"  backups: {backup}/pre-names-{lang}-{stamp}_*")


PICTURED_FIELDS = ["Action", "ScientificName", "Group", "EnglishName", "HeldBack", "Name", "GBIF"]


def pictured_species(master):
    """{scientific name: class} of every species with a picture in the master,
    and of the families, orders, classes, phyla and kingdoms above them."""
    rows = read_csv(Path(master) / "metadata" / "active" / "data_pictures.csv")
    out = {}
    for r in rows:
        sci = (r.get("WetSoortNaam") or "").strip().lower()
        if " " in sci:
            out[sci] = (r.get("Class") or "").strip().lower()
            # the groups above it have a picture too: their pages show it
            for rank in ("Kingdom", "Phylum", "Class", "Order", "Family"):
                group = (r.get(rank) or "").strip().lower()
                if group and " " not in group:
                    out.setdefault(group, group if rank == "Class" else out[sci])
    return out


def pictured(a):
    """Held-back names of species with a picture in a master: GBIF's first name.
    Someone photographed these, so they are not the obscure rodents the review
    holds back; a common species often has a name the review was unsure of
    (the lion: "lion" in French is also the English word). Dry run: a proposal
    file per language to review. --apply: the reviewed proposals go into the
    language's review file (docs/names) and the pack is written from it."""
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    langs = [x.strip() for x in a.lang.split(",") if x.strip()]
    if a.apply:
        for code in langs:
            _pictured_apply(code, out / f"names_{code}_pictured.csv")
        return
    have = pictured_species(a.master)
    print(f"Species and groups with a picture in the master: {len(have)}")
    reviews = {code: read_csv(JUSTIFICATION / f"{code}_review.csv", encoding="utf-8-sig") for code in langs}
    wanted = sorted({r["ScientificName"] for rows in reviews.values() for r in rows
                     if r["ScientificName"] in have and r["Action"].strip().lower() == "check"})
    gbif = gbif_names(wanted, out / "names_gbif_sources.json")
    for code in langs:
        lang = L.info(code)
        rows = []
        for r in reviews[code]:
            sci = r["ScientificName"]
            if sci not in have or r["Action"].strip().lower() != "check":
                continue
            g = gbif_pick(gbif.get(sci, {}).get(lang.gbif, {}), lang.keep_case)
            held = r["Name"].strip()
            # Wikidata's name is the article's title: held back only because the
            # review was unsure of it (lion = the English word). For a species
            # someone photographed it stands; GBIF's first name only where
            # Wikidata had none, or gave the scientific name back.
            wiki = r["Source"] == "Wikidata" and held and _plain(held) != _plain(sci)
            name = held if wiki else (g[0] if g else held)
            rows.append({"Action": "fill" if name and (wiki or g) else "check", "ScientificName": sci,
                         "Group": r["Group"], "EnglishName": r["EnglishName"],
                         "HeldBack": f"{held} ({r['Source']})", "Name": name,
                         "GBIF": "; ".join(([g[0]] + g[2])[:5]) if g else ""})
        path = out / f"names_{code}_pictured.csv"
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=PICTURED_FIELDS, delimiter=";")
            w.writeheader()
            w.writerows(rows)
        print(f"{lang.name}: {len(rows)} held-back names of pictured species, "
              f"{sum(1 for r in rows if r['Action'] == 'fill')} with a GBIF name -> {path}")


def _pictured_apply(code, proposal):
    """The reviewed proposal into docs/names/<code>_review.csv, then the pack."""
    if not proposal.is_file():
        sys.exit(f"No proposal file: {proposal}")
    chosen = {r["ScientificName"]: r for r in read_csv(proposal, encoding="utf-8-sig")
              if r["Action"].strip().lower() == "fill" and r["Name"].strip()}
    review = JUSTIFICATION / f"{code}_review.csv"
    rows = read_csv(review, encoding="utf-8-sig")
    changed = 0
    for r in rows:
        c = chosen.get(r["ScientificName"])
        if c and r["Action"].strip().lower() == "check":
            note = "pictured species: GBIF" if c["Name"].strip() != r["Name"] else "pictured species"
            r["Action"], r["Name"] = "fill", c["Name"].strip()
            r["Note"] = "; ".join(x for x in (r["Note"], note) if x)
            changed += 1
    tmp = review.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(review)
    print(f"{code}: {changed} names accepted in {review}")
    apply(argparse.Namespace(lang=code, review=str(review)))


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
    f = sub.add_parser("fill", help="an existing master: its names from its language's pack")
    f.add_argument("--master", required=True, help="the master's collection folder")
    f.add_argument("--out", default=".", help="folder for the review file")
    f.add_argument("--apply", action="store_true", help="write the reviewed rows (close SpeciesViewer first)")
    q = sub.add_parser("pictured", help="held-back names of species with a picture: GBIF's first name")
    q.add_argument("--master", help="the master's collection folder (dry run)")
    q.add_argument("--lang", required=True, help="one code or several: fr,de,es,it,pt")
    q.add_argument("--out", required=True, help="folder for the proposals and the GBIF answers")
    q.add_argument("--apply", action="store_true", help="the reviewed proposals into the packs")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    {"build": build, "apply": apply, "fill": fill, "pictured": pictured}[a.cmd](a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
