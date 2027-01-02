#!/usr/bin/env python3
"""Showcase: one small trip and one album, built as a website in every language.

ONE JOB: turn a recipe (pictures + English texts) into a complete SpeciesViewer
website per language, with no hands on the GUI: new master, trip, blogs,
publish, pictures added to the master, album. The same steps the windows run,
called directly.

    python tools/svr_showcase.py bootstrap showcase.toml
        reads the short recipe (English texts, the two picture folders, the
        languages), reads what the pictures already carry (date, GPS, species
        keyword, place) and writes showcase.full.toml: one entry per picture and
        every text in every language (machine-translated; fix by hand).
    python tools/svr_showcase.py build showcase.full.toml --work D:/claude/work/sv-showcase
        builds every language (or --language fr …): copies the pictures, writes
        the recipe's metadata into the COPIES, and runs the pipeline in a sealed
        child process per language. Result: <work>/sites/<code>/ — a local
        website per language — and <work>/sites/index.html linking them.

The short recipe (TOML):

    languages = ["en", "nl", "de", "fr", "es", "it", "pt"]   # "en" = English only

    [trip]
    name = "kenya"                          # folder and web address
    title = "Kenya, February 2025"
    text = "Ten days in the Rift Valley …"
    pictures = "D:/showcase/kenya"          # the JPGs, one or more days
    banner = "IMG_1234.jpg"                 # also the trip's picture
    [[trip.day]]                            # optional, a blog text per day
    date = "2025-02-10"
    title = "Lake Nakuru"
    text = "Flamingos …"

    [album]                                 # the same keys
    …

The full recipe adds, per picture, `species` (English name), `extra` (facts
SpeciesViewer reads from keywords: female, juvenile, breeding …), `date`, `gps`
and the place (`location`, `city`, `state`, `country` — only the country is
translated on the website), and turns every text into a table per language.

INVARIANTS
  * The pictures you name are only READ; metadata is written into copies under
    <work>/pictures.
  * Only <work> is written; your own settings, masters and website are never
    touched (each language builds with its own settings folder, like
    tools/svr_site_golden.py). The network is off while building: nothing is
    uploaded, nothing is looked up.
  * A step that fails stops that language with the step's name; nothing is
    reported as built that was not.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SV = REPO / "speciesviewer"
# Keywords SpeciesViewer reads as a fact about the animal, not as a species
# (engine.specieslib.getBirdInfo, engine.species_count): kept beside the species.
QUALIFIERS = {"male": "male", "man": "male", "female": "female", "vrouw": "female",
              "couple": "couple", "paar": "couple", "paartje": "couple",
              "juvenile": "juvenile", "juv.": "juvenile", "jong": "juvenile",
              "immature": "immature", "onvolwassen": "immature",
              "breeding": "breeding", "summer": "breeding", "zomer": "breeding",
              "non-breeding": "non-breeding", "winter": "non-breeding",
              "probable": "probable", "waarschijnlijk": "probable",
              "possible": "possible", "mogelijk": "possible"}
NAMES = {"en": "English", "nl": "Nederlands", "de": "Deutsch", "fr": "Français",
         "es": "Español", "it": "Italiano", "pt": "Português"}


# ── recipe file writing (tomllib only reads) ──────────────────────────────────

def _q(value) -> str:
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, list):
        return "[" + ", ".join(_q(v) for v in value) + "]"
    text = str(value)
    if "\n" in text:
        return '"""' + text.replace("\\", "\\\\").replace('"""', '\\"""') + '"""'
    return json.dumps(text, ensure_ascii=False)


def _texts(table: dict, languages: list[str]) -> str:
    """A text in every language as an inline-free sub-table."""
    return "\n".join(f"{code} = {_q(table.get(code, ''))}" for code in ["en"] + [
        c for c in languages if c != "en"])


# ── bootstrap ─────────────────────────────────────────────────────────────────

def _sv_path():
    if str(SV) not in sys.path:
        sys.path[:0] = [str(SV), str(REPO)]


def _english_names() -> dict:
    """{any known name (lower case): English name} from the starter list: a
    keyword in Dutch, English or Latin becomes the English name (the
    scientific name when the list has no English one)."""
    import csv
    out = {}
    path = SV / "dist" / "installation files" / "initial_speciescollection.csv"
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter=";"):
            if row["Level"] != "Level.SPECIES":
                continue
            # No English name (some insects, plants): the scientific name,
            # which every language's master recognises too.
            english = row["EnglishName"] or row["ScientificName"]
            english = english[:1].upper() + english[1:]
            for key in (row["ScientificName"], row["DutchName"], row["EnglishName"]):
                if key:
                    out.setdefault(key.strip().lower(), english)
    return out


def _read_pictures(folder: Path) -> list[dict]:
    _sv_path()
    from engine.exif_writer import exiftool_read_json
    files = sorted(p for p in folder.iterdir()
                   if p.suffix.lower() in (".jpg", ".jpeg") and not p.name.startswith("."))
    tags = ["-n", "-G0", "-DateTimeOriginal", "-GPSLatitude", "-GPSLongitude",
            "-XMP:Subject", "-IPTC:Keywords", "-XMP:Location", "-XMP:City",
            "-XMP:State", "-XMP:Country"]
    rows = {Path(r["SourceFile"]).name: r for r in exiftool_read_json(tags, files)}
    names = _english_names()
    out = []
    for p in files:
        r = rows.get(p.name, {})
        kw = r.get("XMP:Subject") or r.get("IPTC:Keywords") or ""
        kws = kw if isinstance(kw, list) else [kw]
        species = next((names[k.strip().lower()] for k in kws
                        if str(k).strip().lower() in names), "")
        extra = sorted({QUALIFIERS[str(k).strip().lower()] for k in kws
                        if str(k).strip().lower() in QUALIFIERS})
        gps = ([round(float(r["Composite:GPSLatitude"] if "Composite:GPSLatitude" in r
                            else r["EXIF:GPSLatitude"]), 6),
                round(float(r["Composite:GPSLongitude"] if "Composite:GPSLongitude" in r
                            else r["EXIF:GPSLongitude"]), 6)]
               if ("EXIF:GPSLatitude" in r or "Composite:GPSLatitude" in r) else [])
        out.append({
            "file": p.name,
            "species": species,
            "extra": extra,
            "keyword_was": ", ".join(str(k) for k in kws if k),
            "date": str(r.get("EXIF:DateTimeOriginal", "")),
            "gps": gps,
            "location": str(r.get("XMP:Location", "")),
            "city": str(r.get("XMP:City", "")),
            "state": str(r.get("XMP:State", "")),
            "country": str(r.get("XMP:Country", "")),
        })
    return out


def _translate(text: str, code: str) -> str:
    """English → code with the program's own translator; '' when it fails."""
    if not text or code == "en":
        return text
    _sv_path()
    try:
        from engine.translatelib import CachedTranslate
        tr = CachedTranslate.__new__(CachedTranslate)   # no cache, no trip: services only
        tr.last_error = None
        tr.patient = True
        out = tr._paced_translate(text, "en", code)
        return out or ""
    except Exception as e:
        print(f"  translation to {code} failed: {e}")
        return ""


def _bootstrap(short: Path, force: bool) -> int:
    recipe = tomllib.loads(short.read_text(encoding="utf-8"))
    languages = recipe.get("languages") or ["en"]
    full = short.with_suffix(".full.toml")
    if full.exists() and not force:
        print(f"{full} exists already; it may hold your fixes. Use --force to replace it.")
        return 1
    out = [f"# Made by svr_showcase.py bootstrap from {short.name}, "
           f"{datetime.now():%Y-%m-%d %H:%M}. Fix by hand, then build.",
           f"languages = {_q(languages)}", ""]
    for part in ("trip", "album"):
        spec = recipe.get(part)
        if not spec:
            continue
        folder = Path(spec["pictures"])
        if not folder.is_absolute():
            folder = (short.parent / folder).resolve()
        print(f"{part}: reading {folder} …")
        pictures = _read_pictures(folder)
        out += [f"[{part}]", f"name = {_q(spec['name'])}", f"pictures = {_q(str(folder))}",
                f"banner = {_q(spec.get('banner') or pictures[0]['file'])}"]
        for key in ("banner_focus", "trip_picture", "file_prefix"):
            if key in spec:
                out.append(f"{key} = {_q(spec[key])}")
        out.append("")
        for key in ("title", "text"):
            print(f"  translating the {part} {key} …")
            out += [f"[{part}.{key}]", _texts(
                {c: _translate(spec.get(key, ""), c) for c in languages}
                | {"en": spec.get(key, "")}, languages), ""]
        days = sorted({p["date"][:10].replace(":", "-") for p in pictures if p["date"]})
        given = {d["date"]: d for d in spec.get("day", [])}
        for day in days:
            d = given.get(day, {})
            out += [f"[[{part}.day]]", f"date = {_q(day)}"]
            for key in ("title", "text"):
                print(f"  translating day {day} {key} …")
                en = d.get(key, "")
                out += [f"[{part}.day.{key}]", _texts(
                    {c: _translate(en, c) for c in languages} | {"en": en}, languages)]
            out.append("")
        for p in pictures:
            out.append(f"[[{part}.picture]]")
            for key in ("file", "species", "extra", "date", "gps", "location", "city",
                        "state", "country"):
                out.append(f"{key} = {_q(p[key])}")
            if not p["species"]:
                out.append(f"# species not recognised; the keyword was: {p['keyword_was']}")
            if not p["gps"]:
                out.append("# no GPS: add gps = [latitude, longitude]")
            if not p["country"]:
                out.append("# no place: fill in location, city, state and country (English)")
            if not p["date"]:
                out.append('# no date: add date = "YYYY:MM:DD HH:MM:SS"')
            out.append("")
    full.write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {full}")
    return 0


# ── build: the parent ─────────────────────────────────────────────────────────

def _prepare(recipe: dict, work: Path) -> int:
    """Copy the pictures into <work>/pictures/<part>/ and write the recipe's
    metadata into the copies; read it back to check it arrived."""
    _sv_path()
    from engine.exif_writer import exiftool_read_json, exiftool_write_batch
    problems = 0
    for part in ("trip", "album"):
        spec = recipe.get(part)
        if not spec:
            continue
        src, dst = Path(spec["pictures"]), work / "pictures" / part
        shutil.rmtree(dst, ignore_errors=True)
        dst.mkdir(parents=True)
        items = []
        for p in spec["picture"]:
            target = dst / _named(spec, p["file"])
            shutil.copy2(src / p["file"], target)
            args = ["-XMP-dc:Subject=", "-IPTC:Keywords=", "-XMP-lr:HierarchicalSubject=",
                    *[a for k in [p["species"], *p.get("extra", [])]
                      for a in (f"-XMP-dc:Subject={k}", f"-IPTC:Keywords={k}")],
                    f"-XMP-iptcCore:Location={p.get('location', '')}",
                    f"-XMP-photoshop:City={p.get('city', '')}",
                    f"-XMP-photoshop:State={p.get('state', '')}",
                    f"-XMP-photoshop:Country={p.get('country', '')}",
                    f"-XMP-crs:RawFileName={target.name}"]
            if p.get("date"):
                args.append(f"-DateTimeOriginal={p['date']}")
            if p.get("gps"):
                lat, lon = p["gps"]
                args += [f"-GPSLatitude={abs(lat)}", f"-GPSLatitudeRef={'N' if lat >= 0 else 'S'}",
                         f"-GPSLongitude={abs(lon)}", f"-GPSLongitudeRef={'E' if lon >= 0 else 'W'}"]
            items.append((target, args))
        exiftool_write_batch(items)
        back = {Path(r["SourceFile"]).name: r for r in exiftool_read_json(
            ["-G0", "-XMP:Subject", "-XMP:Country", "-EXIF:DateTimeOriginal"],
            [t for t, _ in items])}
        for p in spec["picture"]:
            r = back.get(_named(spec, p["file"]), {})
            got = r.get("XMP:Subject", "")
            got = got[0] if isinstance(got, list) else got
            if str(got) != p["species"] or not r.get("EXIF:DateTimeOriginal"):
                print(f"  ✗ {part}/{p['file']}: metadata did not arrive ({r})")
                problems += 1
        print(f"{part}: {len(items)} pictures prepared in {dst}")
    return problems


def _build(full: Path, work: Path, only: list[str], online: bool) -> int:
    recipe = tomllib.loads(full.read_text(encoding="utf-8"))
    languages = [c for c in recipe["languages"] if not only or c in only]
    work.mkdir(parents=True, exist_ok=True)
    if _prepare(recipe, work):
        print("Stopped: fix the pictures first.")
        return 1
    _sv_path()
    from utils.exiftool_path import exe
    exiftool = exe()
    results = {}
    for code in languages:
        lang_dir = work / code
        shutil.rmtree(lang_dir, ignore_errors=True)
        lang_dir.mkdir(parents=True)
        appdata = lang_dir / "appdata"
        env = {**os.environ, "LOCALAPPDATA": str(appdata), "USERPROFILE": str(appdata),
               "HOME": str(appdata), "XDG_DATA_HOME": str(appdata),
               "QT_QPA_PLATFORM": "offscreen", "PYTHONIOENCODING": "utf-8"}
        env.pop("SV_MASTER", None)
        t0 = time.time()
        print(f"── {code}: building (log: {lang_dir / 'build.log'}) …", flush=True)
        cmd = [sys.executable, str(Path(__file__).resolve()), "_child", str(full),
               "--work", str(work), "--language", code, "--exiftool", exiftool]
        if online:
            cmd.append("--online")
        rc = subprocess.run(cmd, env=env).returncode
        results[code] = rc
        print(f"── {code}: {'done' if rc == 0 else 'FAILED'} in {time.time() - t0:.0f}s")
    _index(work, recipe)
    failed = [c for c, rc in results.items() if rc]
    print("all built" if not failed else f"failed: {', '.join(failed)}")
    return 1 if failed else 0


_FRONT_STYLE = """
  :root { --bg:#F4EDE1; --card:#FBF7F0; --ink:#2E2A24; --muted:#6B6257; --accent:#B4532A; --line:#DCCFBA; }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#23201C; --card:#2E2924; --ink:#EEE6D8; --muted:#B3A795; --accent:#E58A55; --line:#4A4239; }
  }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--ink);
         font:17px/1.6 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  main { max-width:960px; margin:0 auto; padding:48px 16px 64px; }
  header { text-align:center; margin-bottom:36px; }
  header img { width:112px; height:112px; }
  h1 { font-size:2.6rem; margin:12px 0 4px; letter-spacing:-0.01em; }
  .motto { color:var(--muted); font-size:1.15rem; margin:0; }
  .intro { max-width:680px; margin:0 auto 32px; }
  .two { display:grid; grid-template-columns:1fr 1fr; gap:32px; align-items:start; }
  @media (max-width:720px) { .two { grid-template-columns:1fr; } }
  .card { background:var(--card); border:1px solid var(--line); border-radius:8px; overflow:hidden; }
  .card img { width:100%; height:auto; display:block; }
  .card div { padding:14px 18px 18px; }
  .card h2 { font-size:1.25rem; margin:0 0 2px; }
  .kind { color:var(--muted); font-size:.9rem; margin:0 0 8px; }
  .card p { margin:0; font-size:.95rem; }
  h2.languages { font-size:1.4rem; margin:48px 0 12px; }
  table { width:100%; border-collapse:collapse; }
  td { padding:10px 8px; border-bottom:1px solid var(--line); }
  td:first-child { font-weight:600; }
  a { color:var(--accent); }
  footer { margin-top:56px; padding-top:20px; border-top:1px solid var(--line);
           color:var(--muted); font-size:.9rem; text-align:center; }
"""


def _first_page(site: Path, folder: str, code: str) -> str:
    """The trip's blog list in this language (it shows the trip at once), else
    its intro page, which only explains how the site is organised."""
    for rel in (f"{folder}/biotablog/blog index-{code}.html", f"{folder}/intro-{code}.html"):
        if (site / rel).is_file():
            return rel
    return ""


def _word(code: str, key: str) -> str:
    """A text from the app's word list for this language; English, else the key."""
    import configparser
    words = Path(__file__).resolve().parent.parent / "speciesviewer" / "HTMLtemplates" / "words"
    for c in (code, "en"):
        cp = configparser.ConfigParser(interpolation=None)
        cp.read(words / f"{c}.ini", encoding="utf-8")
        if cp.has_option("words", key):
            return cp.get("words", key)
    return key


def _index(work: Path, recipe: dict) -> None:
    """The showcase's front page (in the style of speciesviewer.com): a card for
    the trip and the album, and a row per language with its links."""
    import html
    sites = work / "sites"
    if not sites.is_dir():
        return
    icons = Path(__file__).resolve().parent.parent / "speciesviewer" / "assets" / "icon"
    for src, name in (("speciesviewer_256.png", "icon.png"), ("speciesviewer_32.png", "favicon.png")):
        if (icons / src).is_file():
            shutil.copy2(icons / src, sites / name)
    trip, album = recipe.get("trip", {}), recipe.get("album", {})
    first = next((c for c in recipe["languages"] if (sites / c).is_dir()), "en")
    esc = html.escape

    def card(part, kind):
        name = part.get("name", "")
        if not name:
            return ""
        folder = f"{first}/trips/{name}"
        link = _first_page(sites / first, f"trips/{name}", first)
        img = f'<img src="{folder}/picture_{name}.jpg" alt="">' if (sites / folder / f"picture_{name}.jpg").is_file() else ""
        if link:
            img = f'<a href="{first}/{link}">{img}</a>'
        title = esc(part.get("title", {}).get("en", name))
        text = esc(part.get("text", {}).get("en", ""))
        return (f'<section class="card">{img}<div><h2>{title}</h2><p class="kind">{kind}</p>'
                f'<p>{text}</p></div></section>')

    rows = []
    for code in recipe["languages"]:
        site = sites / code
        page = f"nature/tripindex-{code}.html"
        if not (site / page).is_file():
            continue
        cells = [f'<td>{NAMES.get(code, code)}</td>', f'<td><a href="{code}/{page}">{esc(_word(code, "trips"))}</a></td>']
        for part in (trip, album):
            name = part.get("name", "")
            link = _first_page(site, f"trips/{name}", code) if name else ""
            label = esc(part.get("title", {}).get(code) or part.get("title", {}).get("en", name))
            cells.append(f'<td><a href="{code}/{link}">{label}</a></td>' if link else "<td></td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SpeciesViewer demo</title>
<link rel="icon" href="favicon.png">
<style>{_FRONT_STYLE}</style>
</head>
<body>
<main>
  <header>
    <img src="icon.png" alt="SpeciesViewer icon: an African Pygmy-goose">
    <h1>SpeciesViewer demo</h1>
    <p class="motto">Two small nature websites, made by SpeciesViewer, in seven languages.</p>
  </header>
  <p class="intro">A trip and an album of three days each, published straight from the pictures.
  SpeciesViewer wrote every page: a story per day, a slide show of the day's pictures,
  and a page for every species, sorted from kingdom down to species.
  The pictures are the same in every language; the texts and species names follow the language.</p>
  <div class="two">
    {card(trip, "A trip: the pictures of one journey")}
    {card(album, "An album: pictures from the collection, chosen by date")}
  </div>
  <h2 class="languages">Choose a language</h2>
  <table>
{chr(10).join("    " + r for r in rows)}
  </table>
  <footer><a href="https://speciesviewer.com/">speciesviewer.com</a></footer>
</main>
</body>
</html>
"""
    (sites / "index.html").write_text(page, encoding="utf-8")


# ── build: the child (one language, sealed settings) ─────────────────────────

def _offline():
    import socket

    def refuse(*_a, **_k):
        raise OSError("offline: showcase build")
    socket.create_connection = refuse
    socket.socket.connect = refuse
    socket.getaddrinfo = refuse


class StepFailed(RuntimeError):
    pass


def _child(full: Path, work: Path, code: str, exiftool: str, online: bool) -> int:
    recipe = tomllib.loads(full.read_text(encoding="utf-8"))
    lang_dir = work / code
    sys.path[:0] = [str(SV), str(REPO)]
    os.chdir(SV)
    if not online:
        _offline()
    import logging
    logging.basicConfig(filename=str(lang_dir / "build.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    log = logging.getLogger("speciesviewer")
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])    # noqa: F841 — some steps expect one

    from utils.config import _config, persist_config
    _config.set("Global", "exiftool_path", exiftool)
    if not _config.has_section("websettings"):
        _config.add_section("websettings")
    _config.set("websettings", "publish_target", "local")
    persist_config()

    def say(text):
        print(f"   {code}: {text}", flush=True)
        log.info(f"SHOWCASE: {text}")

    try:
        _make_master(recipe, lang_dir, code, say)
        if recipe.get("trip"):
            _make_trip(recipe, recipe["trip"], work, lang_dir, code, say)
        if recipe.get("album"):
            _make_album(recipe, recipe["album"], work, lang_dir, code, say)
    except StepFailed as e:
        say(f"✗ {e}")
        return 1
    from utils import site_config
    _export(site_config.local_root(), work / "sites" / code, code)
    say(f"website copied to {work / 'sites' / code}")
    return 0


def _export(site: Path, dest: Path, code: str) -> None:
    """Copy the local website to <work>/sites/<code>/. Its links start at the
    top of the site (/nature/…, /trips/…, Home = "/"); in the copy they become
    relative ("../../nature/…", Home = the showcase's front page), so the
    folder opens straight from disk, without a web server, and can be handed
    on as it is. Only the copy is changed."""
    import os
    import re
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(site, dest)
    sites = dest.parent
    # &quot; too: the slider keeps each caption, links and all, inside an
    # attribute, so its quotes are written as &quot;.
    pattern = re.compile(r"""(["'(]|&quot;)/(nature|trips)/+""")
    home = re.compile(r"""href=(["']|&quot;)/\1""")
    for p in dest.rglob("*"):
        if p.suffix.lower() in (".html", ".js", ".css"):
            text = p.read_text(encoding="utf-8")
            up = Path(os.path.relpath(sites, p.parent)).as_posix() + "/"
            new = pattern.sub(lambda m: f"{m.group(1)}{up}{code}/{m.group(2)}/", text)
            new = home.sub(lambda m: f"href={m.group(1)}{up}index.html{m.group(1)}", new)
            if new != text:
                p.write_text(new, encoding="utf-8")


def _make_master(recipe, lang_dir, code, say):
    from engine.master_create import create_master_collection, sibling_folders
    from utils.config import _config, persist_config
    folder = lang_dir / "nature"
    say(f"new master in {folder}")
    create_master_collection(folder, "none" if code == "en" else code)
    for (section, key), path in sibling_folders(folder).items():
        Path(path).mkdir(parents=True, exist_ok=True)
        if not _config.has_section(section):
            _config.add_section(section)
        _config.set(section, key, str(path))
    persist_config()


def _text(table, code, slot):
    """The recipe's text for a page: slot 'en' = English, slot 'nl' = the
    master's second language (English for an English-only master)."""
    table = table or {}
    if slot == "en" or code == "en":
        return table.get("en", "")
    return table.get(code) or table.get("en", "")


def _named(spec, file: str) -> str:
    """The copy's file name: with `file_prefix` the part before the first "-"
    is replaced ("2025 Tanzania-NB1.jpg" → "2025 Kenya-NB1.jpg"). The
    originals keep their names."""
    prefix = spec.get("file_prefix")
    if not prefix:
        return file
    return f"{prefix}-{file.split('-', 1)[1].strip() if '-' in file else file}"


def _source(spec, pictures: Path, file: str) -> Path:
    """A recipe picture: one of the trip's pictures (renamed copy), or a
    file of its own (an absolute path, or a name in the pictures folder)."""
    copy = pictures / _named(spec, file)
    if copy.exists():
        return copy
    own = Path(file)
    return own if own.is_absolute() else Path(spec["pictures"]) / file


def _cut(src, w: int, h: int, focus: float):
    """Fill w×h: scale, then cut; `focus` (0 top … 1 bottom) says where."""
    from PIL import Image
    scale = max(w / src.width, h / src.height)
    im = src.resize((round(src.width * scale), round(src.height * scale)), Image.LANCZOS)
    left = (im.width - w) // 2
    top = round((im.height - h) * min(max(focus, 0.0), 1.0))
    return im.crop((left, top, left + w, top + h))


def _images(spec, pictures: Path, root: Path, name: str) -> tuple[str, str]:
    """Banner (2000×270) and trip picture (600×450), saved in `root`.
    The banner is cut from `banner` at `banner_focus` (default the middle);
    a ready-made wide banner is only resized. The picture is `trip_picture`
    (default the banner's photo), cut around its middle."""
    from PIL import Image
    banner_src = Image.open(_source(spec, pictures, spec["banner"])).convert("RGB")
    pic_src = Image.open(_source(spec, pictures, spec.get("trip_picture") or spec["banner"])).convert("RGB")
    fb, fp = f"banner_{name}.jpg", f"picture_{name}.jpg"
    focus = float(spec.get("banner_focus", 0.5))
    if banner_src.width / banner_src.height > 5:
        focus = 0.5
    _cut(banner_src, 2000, 270, focus).save(root / fb, quality=88)
    _cut(pic_src, 600, 450, 0.5).save(root / fp, quality=88)
    return fb, fp


def _days(spec):
    days = {}
    for p in spec["picture"]:
        days.setdefault(p["date"][:10].replace(":", "-"), []).append(_named(spec, p["file"]))
    return dict(sorted(days.items()))


def _run(step, fn, args=None, cfg=None, state=True):
    """One pipeline step, as gui.batch.BatchModuleRunner runs it: fresh batch
    settings, the step's state checked before and recorded after."""
    import configparser
    from engine.statemachine import StateMachine
    from utils.batch_config import generate_svconfig_ini
    from utils.ini_io import read_ini
    from utils.runtime_files import svconfig_path
    if cfg is None:
        generate_svconfig_ini()
        cfg = configparser.ConfigParser()
        read_ini(cfg, svconfig_path())
    sm = None
    if state:
        sm = StateMachine(cfg.get("repository", "BiotaDatabase"),
                          cfg.get("project", "PictureDirectory"), readState=True)
        if not sm.stateOKtorun(step):
            raise StepFailed(f"{step} may not run: {sm.explainAbort(step, raiseSV=False)}")
    try:
        result = fn(args, cfg)
    except Exception as e:
        if sm:
            sm.updateState(step, False, str(e))
        raise StepFailed(f"{step} failed: {e}") from e
    if sm:
        sm.updateState(step, True, str(result or "ok"))
    return result


def _blog_ini(path: Path, title_slot, text_slot, title_en, text_en):
    path.write_text(
        "[blog_config]\nonly_new=False\nminimum_score=0\ncolumn_width=300\n"
        "max_per_species=1\n[blog_selection]\nspecies=biota\n[blog_text]\n"
        f"titel_nl={title_slot}\nmessage_nl={text_slot}\n"
        f"titel_en={title_en}\nmessage_en={text_en}\n", encoding="utf-8")


def _make_trip(recipe, spec, work, lang_dir, code, say):
    import logging
    import batch.sv1MakeReposity as sv1
    import batch.sv2ReadDirExif as sv2
    import batch.sv3WritePictures as sv3
    import batch.sv4WriteBlog as sv4
    import batch.sv6Freeze as sv6
    import batch.sv7WriteCommit as sv7
    from gui.trip_process import generate_trip_ini
    from utils.config import _config, set_trip_settings, persist_config

    name = spec["name"]
    days = _days(spec)
    year = next(iter(days))[:4]
    pictures = work / "pictures" / "trip"
    trip_root = Path(_config.get("trip", "tripsrootdirectory")) / f"{name}db"
    picture_root = Path(_config.get("currentpictures", "rootdirectory")) / year / name
    trip_root.mkdir(parents=True)
    for day, files in days.items():
        (picture_root / day).mkdir(parents=True)
        for f in files:
            shutil.copy2(pictures / f, picture_root / day / f)
    banner, picture = _images(spec, pictures, trip_root, name)
    web = f"/trips/{name}"
    say(f"trip {name}: {len(days)} day(s)")
    generate_trip_ini(str(trip_root), web, banner, picture, min(days), max(days),
                      _text(spec.get("title"), code, "nl"), _text(spec.get("text"), code, "nl"),
                      _text(spec.get("title"), code, "en"), _text(spec.get("text"), code, "en"),
                      logging.getLogger("speciesviewer"), picture_root_abs=str(picture_root))
    first = picture_root / min(days)
    set_trip_settings(str(trip_root), web, str(first))
    _run("MakeRepository", sv1.main, state=False)
    given = {d["date"]: d for d in spec.get("day", [])}
    for day in days:
        say(f"day {day}: read, blog, publish")
        set_trip_settings(str(trip_root), web, str(picture_root / day))
        _run("ReadDirExif", sv2.main)
        _run("WritePictures", sv3.main)
        d = given.get(day, {})
        _blog_ini(picture_root / day / "blog.ini",
                  _text(d.get("title"), code, "nl"), _text(d.get("text"), code, "nl"),
                  _text(d.get("title"), code, "en"), _text(d.get("text"), code, "en"))
        _run("WriteBlog", sv4.main)
        _run("Freeze", sv6.main)
        _run("WriteCommit", sv7.main)
    _to_master(trip_root, web, picture_root / min(days), say)
    persist_config()


def _to_master(trip_root, web, day_dir, say):
    """To Master ▸ the trip's pictures into the master, the four steps of
    gui.menuspec's master pipeline: the species verdict (trip mode), then read,
    build and commit in master mode (which reads every day of the trip)."""
    import configparser
    import batch.svr2CountSpecies as svr2
    import batch.svr7ArchiveVerdict as svr7
    import batch.sv2ReadDirExif as sv2
    import batch.sv3WritePictures as sv3
    import batch.sv5BuildWebsite as sv5
    import batch.sv6Freeze as sv6
    import batch.sv7WriteCommit as sv7
    from utils.batch_config import generate_svconfig_ini
    from utils.config import set_trip_settings
    from utils.ini_io import read_ini
    from utils.runtime_files import svconfig_path
    say("trip to the master")
    set_trip_settings(str(trip_root), web, str(day_dir))
    _run("To Master: count species", svr2.main, state=False)
    _run("To Master: archive verdict", svr7.main, state=False)
    generate_svconfig_ini(master_mode=True)
    cfg = configparser.ConfigParser()
    read_ini(cfg, svconfig_path())
    for step, fn in (("read", sv2.main), ("summary", sv3.main), ("website", sv5.main),
                     ("freeze", sv6.main), ("commit", sv7.main)):
        _run(f"To Master: {step}", fn, cfg=cfg, state=False)


def _make_album(recipe, spec, work, lang_dir, code, say):
    import argparse as _ap
    import configparser
    import logging
    import batch.sv2ReadDirExif as sv2
    import batch.sv3WritePictures as sv3
    import batch.sv5BuildWebsite as sv5
    import batch.sv6Freeze as sv6
    import batch.sv7WriteCommit as sv7
    import batch.svv1MakeVirtualRepository as svv1
    import batch.svv3WriteBlog as svv3
    import batch.svv4BuildWebsite as svv4
    import batch.svv5AddToMaster as svv5
    import batch.svv6RedoBlog as svv6
    from gui.virttrip_process import generate_virttrip_ini
    from utils.batch_config import generate_svconfig_ini
    from utils.config import _config, set_setting
    from utils.ini_io import read_ini
    from utils.runtime_files import svconfig_path

    name = spec["name"]
    days = _days(spec)
    year = next(iter(days))[:4]
    pictures = work / "pictures" / "album"

    # 1. The pictures go into the master as Add to Master does it.
    picture_root = Path(_config.get("currentpictures", "rootdirectory")) / year / name
    for day, files in days.items():
        (picture_root / day).mkdir(parents=True)
        for f in files:
            shutil.copy2(pictures / f, picture_root / day / f)
    say(f"album pictures: add {sum(map(len, days.values()))} to the master")
    tmp = lang_dir / "addmaster_svconfig.ini"
    generate_svconfig_ini(svconfig_path=str(tmp), master_mode=True,
                          single_dir=str(picture_root), recurse=True)
    cfg = configparser.ConfigParser()
    read_ini(cfg, tmp)
    for step, fn in (("Read", sv2.main), ("Summary", sv3.main), ("Website", sv5.main),
                     ("Freeze", sv6.main), ("Commit", sv7.main)):
        _run(f"Add to Master: {step}", fn, cfg=cfg, state=False)

    # 2. The album: a date range over the master.
    root = Path(_config.get("virttrip", "virttriprootdirectory")) / name
    root.mkdir(parents=True)
    web = f"/trips/{name}/"
    set_setting("virttrip", "virttripbiotadatabase", str(root))
    set_setting("virttrip", "virttripbiotawebroot", web)
    banner, picture = _images(spec, pictures, root, name)
    say(f"album {name}: {min(days)} – {max(days)}")
    generate_virttrip_ini(str(root), web.rstrip("/"), banner, picture, min(days), max(days),
                          _text(spec.get("title"), code, "nl"), _text(spec.get("text"), code, "nl"),
                          _text(spec.get("title"), code, "en"), _text(spec.get("text"), code, "en"),
                          logging.getLogger("speciesviewer"))
    generate_svconfig_ini(virttrip_mode=True)
    vcfg = configparser.ConfigParser()
    read_ini(vcfg, svconfig_path())
    args = _ap.Namespace(config=str(svconfig_path()), dir="")
    _run("Album: create", svv1.main, args, vcfg, state=False)
    blog_dir = root / "metadata" / "blog"
    blog_dir.mkdir(parents=True, exist_ok=True)
    given = {d["date"]: d for d in spec.get("day", [])}
    for day in days:
        d = given.get(day, {})
        _blog_ini(blog_dir / f"blog_{day}.ini",
                  _text(d.get("title"), code, "nl"), _text(d.get("text"), code, "nl"),
                  _text(d.get("title"), code, "en"), _text(d.get("text"), code, "en"))
    for step, fn in (("blogs", svv3.main), ("website", svv4.main),
                     ("blog links", svv6.main), ("trip index", svv5.main)):
        _run(f"Album: {step}", fn, args, vcfg, state=False)


# ── command line ──────────────────────────────────────────────────────────────

def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bootstrap")
    b.add_argument("recipe", type=Path)
    b.add_argument("--force", action="store_true")
    bl = sub.add_parser("build")
    bl.add_argument("recipe", type=Path)
    bl.add_argument("--work", type=Path, required=True)
    bl.add_argument("--language", action="append", default=[])
    bl.add_argument("--online", action="store_true",
                    help="allow the network (default: off)")
    c = sub.add_parser("_child")
    c.add_argument("recipe", type=Path)
    c.add_argument("--work", type=Path, required=True)
    c.add_argument("--language", required=True)
    c.add_argument("--exiftool", required=True)
    c.add_argument("--online", action="store_true")
    a = ap.parse_args()
    if a.cmd == "bootstrap":
        return _bootstrap(a.recipe.resolve(), a.force)
    if a.cmd == "build":
        return _build(a.recipe.resolve(), a.work.resolve(), a.language, a.online)
    return _child(a.recipe, a.work, a.language, a.exiftool, a.online)


if __name__ == "__main__":
    sys.exit(main())
