#!/usr/bin/env python3
"""Trial: what would Wikipedia give the species pages? — read-only, nothing changes.

ONE JOB: for the species of one trip (country + year in the master's picture
list), look up each scientific name in Wikidata (property P225) and report
what a species-page block could show: the English (and Dutch) Wikipedia
article's opening paragraph, a range map (P181), the IUCN conservation status
(P141) and the Observation.org species number (P6105). Backlog 4.4.

INVARIANT: reads the master, writes only into --out. No website change.

    python tools/svr_wiki_trial.py --master E:/Dropbox/naturedb --country Brazil --year 2026 --out D:/code/wiki_trial

Writes <out>/wiki_trial.csv (one row per species), <out>/report.md (the counts)
and <out>/sample.html (the block as it could look, for the first species;
pictures linked from Wikimedia, so the sample needs internet).

Wikipedia text is CC BY-SA 4.0: any real use needs the credit line + a link,
as the sample shows. Wikidata itself is CC0.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

SPARQL = "https://query.wikidata.org/sparql"
AGENT = "SpeciesViewer/0.5 (species pages trial; https://speciesviewer.com)"
MAP_WIDTH = 160      # px on the page: about 45 % of the first sample
SUMMARY = "https://{lang}.wikipedia.org/api/rest_v1/page/summary/{title}"
FIELDS = ["ScientificName", "EnglishName", "Pictures", "Items", "EnTitle", "EnChars",
          "NlTitle", "NlChars", "RangeMap", "Status", "ObservationOrg", "Note"]


def trip_species(master: Path, country: str, year: str) -> list[tuple[str, str, int]]:
    """[(scientific name, English name, pictures)] for pictures from that country and year."""
    n, eng = Counter(), {}
    with open(master / "metadata" / "active" / "data_pictures.csv", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            sci = (r.get("WetSoortNaam") or "").strip()
            if (not sci or (r.get("TargetPath") or "").startswith("topics/")
                    or (r.get("Country") or "").strip().lower() != country.lower()
                    or not (r.get("DateTimeOriginal") or "").startswith(year)):
                continue
            key = sci.lower()
            n[key] += 1
            eng.setdefault(key, (r.get("EngSoortNaam") or "").strip())
    return sorted((s, eng[s], c) for s, c in n.items())


def _get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def wikidata(names: list[str]) -> dict[str, list[dict]]:
    """{scientific name lower: [one dict per Wikidata item with that name]}."""
    found: dict[str, dict[str, dict]] = {}
    for i in range(0, len(names), 100):
        values = " ".join(f'"{n[0].upper() + n[1:]}"' for n in names[i:i + 100])
        q = f"""SELECT ?name ?t ?en ?nl ?map ?statusLabel ?obs WHERE {{
          VALUES ?name {{ {values} }} ?t wdt:P225 ?name .
          OPTIONAL {{ ?ae schema:about ?t; schema:isPartOf <https://en.wikipedia.org/>; schema:name ?en }}
          OPTIONAL {{ ?an schema:about ?t; schema:isPartOf <https://nl.wikipedia.org/>; schema:name ?nl }}
          OPTIONAL {{ ?t wdt:P181 ?map }}
          OPTIONAL {{ ?t wdt:P141 ?status }}
          OPTIONAL {{ ?t wdt:P6105 ?obs }}
          SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""
        data = _get_json(f"{SPARQL}?format=json&query={urllib.parse.quote(q)}")
        for b in data["results"]["bindings"]:
            v = {k: b[k]["value"] for k in b}
            item = found.setdefault(v["name"].lower(), {}).setdefault(v["t"], {})
            for k in ("en", "nl", "map", "statusLabel", "obs"):
                if k in v and k not in item:
                    item[k] = v[k]
        time.sleep(1)                        # be polite to the query service
    return {k: list(v.values()) for k, v in found.items()}


def summary(lang: str, title: str) -> dict:
    """The article's opening paragraph (plain + html) and link; {} when none."""
    try:
        d = _get_json(SUMMARY.format(lang=lang, title=urllib.parse.quote(title.replace(" ", "_"))))
    except Exception as e:
        return {"error": str(e)}
    time.sleep(0.2)
    if d.get("type") != "standard":
        return {"error": d.get("type", "?")}
    return {"text": d.get("extract", ""), "html": d.get("extract_html", ""),
            "url": d.get("content_urls", {}).get("desktop", {}).get("page", ""),
            "title": d.get("title", title)}


def by_name(sci: str) -> dict:
    """Fallback: ask English Wikipedia for the scientific name itself. A genus
    move leaves the new name as a Wikidata item without the article, but
    Wikipedia redirects it. A subspecies tries its species. A redirect that
    lands on the genus (one word) is refused."""
    words = sci.split()
    for name in ([sci, " ".join(words[:2])] if len(words) > 2 else [sci]):
        s = summary("en", name[0].upper() + name[1:])
        if s.get("text") and len(s["title"].split()) > 1:
            s["via"] = name
            return s
    return {}


def best_item(items: list[dict]) -> dict:
    """Several items share a name (a homonym in another kingdom): take the one with most links."""
    return max(items, key=lambda it: sum(k in it for k in ("en", "nl", "map", "obs")))


def sample_block(sci: str, item: dict, en: dict) -> str:
    """One species block, the way a species page could show it: a small map on
    the left (a click opens the Wikipedia article, which shows the map with its
    context), the text on the right, the credits as the last lines under the
    text (the "Range map: …" line links to the map's own Commons page)."""
    map_html, map_credit = "", ""
    if item.get("map"):
        file = urllib.parse.unquote(item["map"].rsplit("/", 1)[1])
        page = f"https://commons.wikimedia.org/wiki/File:{urllib.parse.quote(file)}"
        src = f"https://commons.wikimedia.org/wiki/Special:FilePath/{urllib.parse.quote(file)}?width={MAP_WIDTH * 2}"
        map_html = (f'<a href="{en.get("url", "") or page}" title="Read the full article on Wikipedia" '
                    f'style="flex:0 0 {MAP_WIDTH}px"><img src="{src}" width="{MAP_WIDTH}" '
                    f'style="display:block;border:1px solid #ccc"></a>')
        map_credit = (f'<p style="font-size:11px;color:#555;margin:2px 0">Range map: '
                      f'<a href="{page}">{html.escape(file)}</a>, Wikimedia Commons</p>')
    extras = []
    if item.get("statusLabel"):
        extras.append(f"Conservation status (IUCN): {html.escape(item['statusLabel'])}")
    if item.get("obs"):
        extras.append(f'<a href="https://observation.org/species/{item["obs"]}/">Observation.org</a>')
    return (f'<section style="margin:24px 0;font-family:sans-serif;max-width:900px">'
            f'<h3>{html.escape(sci)}</h3>'
            f'<div style="display:flex;gap:16px;align-items:flex-start">{map_html}<div>'
            f'{en.get("html", "")}'
            f'<p style="font-size:12px;margin:6px 0">{" · ".join(extras)}</p>'
            f'<p style="font-size:11px;color:#555;margin:2px 0">From Wikipedia, the free encyclopedia: '
            f'<a href="{en.get("url", "")}">{html.escape(en.get("title", ""))}</a> · text under '
            f'<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a></p>'
            f'{map_credit}</div></div></section>')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--master", required=True)
    ap.add_argument("--country", required=True)
    ap.add_argument("--year", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sample", type=int, default=15, help="species in sample.html")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    species = trip_species(Path(a.master), a.country, a.year)
    print(f"{len(species)} species from {a.country} {a.year}")
    wd = wikidata([s for s, _e, _n in species])
    rows, blocks, c = [], [], Counter()
    for i, (sci, eng, pics) in enumerate(species, 1):
        items = wd.get(sci, [])
        row = {"ScientificName": sci, "EnglishName": eng, "Pictures": pics, "Items": len(items)}
        notes = []
        if not items:
            c["no Wikidata item"] += 1
            notes.append("not in Wikidata under this name")
        item = best_item(items) if items else {}
        if len(items) > 1:
            notes.append(f"{len(items)} items share this name")
        en = summary("en", item["en"]) if item.get("en") else {}
        if not en.get("text"):
            en = by_name(sci) or en
            if en.get("via"):
                notes.append(f"article found by name ({en['title']})")
                c["found by name"] += 1
        nl = summary("nl", item["nl"]) if item.get("nl") else {}
        row.update(EnTitle=en.get("title", item.get("en", "")), EnChars=len(en.get("text", "")),
                   NlTitle=item.get("nl", ""), NlChars=len(nl.get("text", "")),
                   RangeMap="yes" if item.get("map") else "",
                   Status=item.get("statusLabel", ""), ObservationOrg=item.get("obs", ""))
        if en.get("error"):
            notes.append(f"en: {en['error']}")
        if nl.get("error"):
            notes.append(f"nl: {nl['error']}")
        has_en, has_nl = bool(en.get("text")), bool(nl.get("text"))
        c["English text" if has_en else ("only Dutch text" if has_nl else "no text")] += 1
        c["range map"] += bool(item.get("map"))
        c["IUCN status"] += bool(item.get("statusLabel"))
        c["Observation.org"] += bool(item.get("obs"))
        if has_en and eng and eng.lower() not in en["text"].lower():
            notes.append("article does not use our English name")
            c["article uses another English name"] += 1
        if has_en and len(blocks) < a.sample:
            blocks.append(sample_block(sci, item, en))
        row["Note"] = "; ".join(notes)
        rows.append(row)
        if i % 50 == 0:
            print(f"  {i} of {len(species)} — {time.time() - t0:.0f} s")

    with open(out / "wiki_trial.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    total = len(species) or 1
    lines = [f"# Wikipedia trial — {a.country} {a.year}", "",
             f"{len(species)} species, looked up in {time.time() - t0:.0f} s.", ""]
    for k in ("English text", "found by name", "only Dutch text", "no text", "no Wikidata item", "range map",
              "IUCN status", "Observation.org", "article uses another English name"):
        lines.append(f"- {k}: {c[k]} ({100 * c[k] / total:.0f} %)")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "sample.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>Wikipedia blocks — sample</title>"
        + "".join(blocks), encoding="utf-8")
    print("\n".join(lines))
    print(f"Written: {out / 'wiki_trial.csv'}, report.md, sample.html — {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
