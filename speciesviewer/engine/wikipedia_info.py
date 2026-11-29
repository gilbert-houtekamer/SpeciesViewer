"""The master's Wikipedia store: what a species page shows about the species.

ONE JOB: keep, per scientific name, the English Wikipedia article's opening
paragraph and link, a small range map, the IUCN conservation status and the
Observation.org species number — fetched once, read by every website build.

INVARIANTS
  * Lives IN the master, `<master>/metadata/wikipedia/` (wikipedia.csv + maps/),
    so it travels with the Small Master and a build never needs the internet.
    Never inside biota/: a picture folder must hold pictures only.
  * A build only READS it (`entry`). Only `fetch` writes, and it writes the CSV
    whole, atomically, never with fewer rows than it read.
  * A species without an article is remembered too (Found = "no"), so it is not
    asked again on every run.

Sources: Wikidata by scientific name (P225) for the article link, range map
(P181), IUCN status (P141) and Observation.org id (P6105); the article's
summary from Wikipedia's page-summary service. When Wikidata has the name
without an article (a genus move), Wikipedia is asked for the name itself; a
subspecies falls back to its species; a redirect onto the genus is refused.
Text is CC BY-SA 4.0 — the page shows the credit and the link. Backlog 4.4.
"""
from __future__ import annotations

import csv
import json
import logging
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

logger = logging.getLogger("speciesviewer")

FOLDER = Path("metadata") / "wikipedia"
CSV_NAME = "wikipedia.csv"
FIELDS = ["ScientificName", "Found", "Fetched", "Title", "Url", "Html",
          "MapFile", "MapPage", "IUCN", "ObservationOrg"]
MAP_PIXELS = 320            # stored width: sharp at 160 px on a high-dpi screen
WEB_MAP_DIR = "includes web/wikimaps/"   # on the master site

SPARQL = "https://query.wikidata.org/sparql"
SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/{title}"
FILEPATH = "https://commons.wikimedia.org/wiki/Special:FilePath/{file}?width={w}"
AGENT = "SpeciesViewer (species pages; https://speciesviewer.com)"


# ── reading (every build) ─────────────────────────────────────────────────────
_cache: dict = {}           # csv path → (mtime, {sci lower: row})


def store_dir(master_root) -> Path:
    return Path(master_root) / FOLDER


def load(master_root) -> dict:
    """{scientific name lower: row}; {} when the master has no store yet."""
    path = store_dir(master_root) / CSV_NAME
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return {}
    hit = _cache.get(str(path))
    if hit and hit[0] == mtime:
        return hit[1]
    with open(path, encoding="utf-8", newline="") as fh:
        rows = {r["ScientificName"].strip().lower(): r
                for r in csv.DictReader(fh, delimiter=";") if r.get("ScientificName")}
    _cache[str(path)] = (mtime, rows)
    return rows


def entry(master_root, sci: str) -> dict | None:
    """The stored row for a species with an article, else None. A subspecies
    without its own row uses its species' row."""
    rows = load(master_root)
    words = (sci or "").strip().lower().split()
    for name in ([" ".join(words)] + ([" ".join(words[:2])] if len(words) > 2 else [])):
        r = rows.get(name)
        if r and r.get("Found") == "yes" and r.get("Html"):
            return r
    return None


def map_path(master_root, row: dict) -> Path | None:
    name = (row or {}).get("MapFile") or ""
    p = store_dir(master_root) / "maps" / name
    return p if name and p.is_file() else None


# ── fetching (its own step) ───────────────────────────────────────────────────
RETRY_PAUSES = (5, 20, 60)   # seconds between tries of a temporary failure
# Gentle on purpose (he: "as important as translate" — never get blocked):
# one request at a time, at least MIN_INTERVAL apart. A "too many requests"
# (429) waits at least TOO_MANY_PAUSE and doubles the interval for the rest of
# the run; if it keeps coming, the run stops (and continues at the next Start).
MIN_INTERVAL = 1.0
TOO_MANY_PAUSE = 120
WIKIDATA_BATCH = 50          # names per Wikidata query
WIKIDATA_PAUSE = 5           # seconds after each Wikidata query
_pace = {"interval": MIN_INTERVAL, "last": 0.0}


def _wait_turn() -> None:
    gap = _pace["last"] + _pace["interval"] - time.monotonic()
    if gap > 0:
        time.sleep(gap)
    _pace["last"] = time.monotonic()


class NotThere(Exception):
    """The server answered: no such page (404). Not a failure — a fact."""


def _get(url: str, *, raw: bool = False):
    """GET with retries. A temporary failure (429, 5xx, timeout, connection) is
    tried again after RETRY_PAUSES; a 404 raises NotThere; anything else, or a
    failure that persists, raises — the caller must NOT take it for "no article"."""
    import urllib.error
    for attempt in range(len(RETRY_PAUSES) + 1):
        _wait_turn()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            return data if raw else json.loads(data)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotThere(url) from e
            if e.code not in (429, 500, 502, 503, 504) or attempt == len(RETRY_PAUSES):
                raise
            wait = RETRY_PAUSES[attempt]
            if e.code == 429:                 # asked to slow down: do, for good
                wait = TOO_MANY_PAUSE
                _pace["interval"] = min(_pace["interval"] * 2, 30.0)
                logger.warning(f"  Wikipedia asks to slow down — now one request per "
                               f"{_pace['interval']:.0f} s")
            try:
                wait = max(wait, int(e.headers.get("Retry-After") or 0))
            except (ValueError, AttributeError):
                pass
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == len(RETRY_PAUSES):
                raise
            wait = RETRY_PAUSES[attempt]
        logger.info(f"  Wikipedia/Wikidata did not answer — trying again in {wait} s")
        time.sleep(wait)


def _wikidata(names: list[str]) -> dict[str, dict]:
    """{sci lower: {"en", "map", "iucn", "obs"}} — one query per 50 names; the
    item with most links wins when several share a name."""
    out: dict[str, dict] = {}
    for i in range(0, len(names), WIKIDATA_BATCH):
        values = " ".join(json.dumps(n[0].upper() + n[1:]) for n in names[i:i + WIKIDATA_BATCH])
        q = f"""SELECT ?name ?t ?en ?map ?statusLabel ?obs WHERE {{
          VALUES ?name {{ {values} }} ?t wdt:P225 ?name .
          OPTIONAL {{ ?a schema:about ?t; schema:isPartOf <https://en.wikipedia.org/>; schema:name ?en }}
          OPTIONAL {{ ?t wdt:P181 ?map }}
          OPTIONAL {{ ?t wdt:P141 ?status }}
          OPTIONAL {{ ?t wdt:P6105 ?obs }}
          SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""
        data = _get(f"{SPARQL}?format=json&query={urllib.parse.quote(q)}")
        items: dict[tuple, dict] = {}
        for b in data["results"]["bindings"]:
            v = {k: b[k]["value"] for k in b}
            it = items.setdefault((v["name"].lower(), v["t"]), {})
            for src, dst in (("en", "en"), ("map", "map"), ("statusLabel", "iucn"), ("obs", "obs")):
                if src in v and dst not in it:
                    it[dst] = v[src]
        for (name, _t), it in items.items():
            best = out.get(name)
            if best is None or len(it) > len(best):
                out[name] = it
        time.sleep(WIKIDATA_PAUSE)           # the query service is the fragile one
    return out


def _summary(title: str) -> dict:
    """The article's opening paragraph, or {} (no article, a list page, …).
    A failure that is not "no such page" raises: it must not be remembered as
    "no article"."""
    try:
        d = _get(SUMMARY.format(title=urllib.parse.quote(title.replace(" ", "_"))))
    except NotThere:
        return {}
    if d.get("type") != "standard" or not d.get("extract_html"):
        return {}
    return {"title": d.get("title", title), "html": d["extract_html"].replace("\n", " "),
            "url": d.get("content_urls", {}).get("desktop", {}).get("page", "")}


def _by_name(sci: str) -> dict:
    words = sci.split()
    for name in ([sci, " ".join(words[:2])] if len(words) > 2 else [sci]):
        s = _summary(name[0].upper() + name[1:])
        if s and len(s["title"].split()) > 1:        # not the genus page
            return s
    return {}


def _safe_name(sci: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", sci.lower()).strip("-") + ".png"


def _download_map(map_url: str, folder: Path, sci: str) -> tuple[str, str]:
    """(stored file name, Commons page) — ("", "") when it fails."""
    file = urllib.parse.unquote(map_url.rsplit("/", 1)[1])
    page = "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(file.replace(" ", "_"))
    try:
        data = _get(FILEPATH.format(file=urllib.parse.quote(file), w=MAP_PIXELS), raw=True)
    except NotThere:
        return "", ""                    # the map named in Wikidata is gone
    # any other failure raises: the species is then looked up again next run
    name = _safe_name(sci)
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / (name + ".tmp")
    try:
        # A map has few colours: 64 look the same and take a fifth of the space
        # (~10 KB instead of ~45 KB; it is in Dropbox and on every site).
        # Whatever Commons sends (PNG, JPG), a PNG is stored.
        from io import BytesIO
        from PIL import Image
        im = Image.open(BytesIO(data)).convert("RGBA")
        im.quantize(colors=64, method=Image.Quantize.FASTOCTREE).save(tmp, "PNG", optimize=True)
    except Exception as e:
        tmp.unlink(missing_ok=True)
        logger.info(f"  range map for {sci} could not be read: {e}")
        return "", ""
    os.replace(tmp, folder / name)
    return name, page


def lookup(names: list[str], maps_folder: Path) -> dict[str, dict]:
    """Fetch the given scientific names (lower case). {sci: row}. A species
    whose article could not be fetched is LEFT OUT (not marked "no"), so the
    next run asks again. Raises when Wikidata itself keeps failing."""
    wd = _wikidata(names)
    today = date.today().isoformat()
    rows = {}
    for sci in names:
        it = wd.get(sci, {})
        try:
            s = _summary(it["en"]) if it.get("en") else {}
            if not s:
                s = _by_name(sci)
        except Exception as e:          # left out: looked up again next run
            logger.info(f"  {sci}: Wikipedia did not answer ({e}) — skipped, next run tries again")
            continue
        row = {"ScientificName": sci, "Found": "yes" if s else "no", "Fetched": today,
               "Title": s.get("title", ""), "Url": s.get("url", ""), "Html": s.get("html", ""),
               "MapFile": "", "MapPage": "", "IUCN": it.get("iucn", ""),
               "ObservationOrg": it.get("obs", "")}
        if s and it.get("map"):
            try:
                row["MapFile"], row["MapPage"] = _download_map(it["map"], maps_folder, sci)
            except Exception as e:      # left out: looked up again next run
                logger.info(f"  {sci}: range map did not download ({e}) — skipped, next run tries again")
                continue
        rows[sci] = row
    return rows


def save(master_root, rows: dict) -> Path:
    """Write the whole store (atomic). Refuses to write fewer rows than are there."""
    from utils.atomic_replace import replace_with_retry
    folder = store_dir(master_root)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / CSV_NAME
    before = len(load(master_root))
    if len(rows) < before:
        raise ValueError(f"{CSV_NAME} would shrink from {before} to {len(rows)} rows — not written")
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for k in sorted(rows):
            w.writerow(rows[k])
    replace_with_retry(tmp, path)
    _cache.pop(str(path), None)
    return path


def due(master_root, names: list[str], *, older_than_days: int = 365) -> list[str]:
    """The names never fetched, or fetched longer ago than `older_than_days`."""
    rows = load(master_root)
    today = date.today()
    out = []
    for n in names:
        r = rows.get(n)
        try:
            age = (today - date.fromisoformat(r["Fetched"])).days if r else None
        except (ValueError, KeyError):
            age = None
        if age is None or age > older_than_days:
            out.append(n)
    return out
