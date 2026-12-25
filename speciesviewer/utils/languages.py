"""Content languages: English, and the one language that fills the second slot.

ONE JOB: say which language fills a master's second slot, and what the program
needs to know about that language (its name, its codes at outside services).
The program's own window stays English; this is about the CONTENT: species
names, trip and album texts, translations, and the second half of the website.
See docs/plans/second_language_plan.md.

THE SLOT. The second language has always been Dutch, and the data says so:
DutchName, NLSoortNaam, title_nl, the names profile "en_nl", the page language
"nl". Those names stay (plan D3): in data and code, "nl" (= L2) is the NAME OF
THE SLOT, whatever language fills it. Only where the language leaves the
program — a page file name, a translation request, language detection, a
lookup at GBIF, Wikipedia or eBird, a word the reader sees — does code ask
code(lang) for the real language.

THE SETTING lives with the master, in <collection>/speciesviewer-language.ini,
so it travels with the master's folder (export, another computer, a copy):

    [language]
    second = de          ; a code from assets/languages.csv, or "none" = English only

It is chosen when the master is made and not changed afterwards (plan D6).

INVARIANTS
- A master without the file is Dutch: second() == "nl". So every master and
  trip made before this module existed reads exactly as before.
- An unknown code is never guessed at: it is logged once, and the slot falls
  back to Dutch.
"""

from __future__ import annotations

import csv
import configparser
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger("speciesviewer")

EN = "en"            # the first language, always (plan D8)
L2 = "nl"            # the NAME of the second slot in data and code — never a real language
NONE = "none"        # the setting value for "English only"

SETTING_FILE = "speciesviewer-language.ini"
_SECTION, _KEY = "language", "second"
_TABLE = Path(__file__).resolve().parent.parent / "assets" / "languages.csv"


@dataclass(frozen=True)
class Language:
    code: str            # ISO 639-1: "de"
    name: str            # in English, for the window: "German"
    native: str          # "Deutsch"
    gbif: str            # GBIF vernacular-name language (ISO 639-3): "deu"
    ioc: str             # column in the IOC multilingual list: "German"
    ebird: str           # eBird taxonomy locale: "de", "pt_BR"
    wikipedia: str       # Wikipedia subdomain: "de"
    mymemory: str        # MyMemory translation region: "de-DE"
    script: str          # latin / cjk
    rtl: bool            # written right to left
    keep_case: bool      # names keep their capitals (German nouns); else stored lower case
    min_letters: int     # letters to type before a name search starts


@lru_cache(maxsize=1)
def table() -> dict[str, Language]:
    """{code: Language} for every language the program knows, in file order."""
    out = {}
    with _TABLE.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            out[r["code"]] = Language(
                code=r["code"], name=r["name"], native=r["native"], gbif=r["gbif"],
                ioc=r["ioc"], ebird=r["ebird"], wikipedia=r["wikipedia"],
                mymemory=r["mymemory"], script=r["script"], rtl=r["rtl"] == "yes",
                keep_case=r["case"] == "keep", min_letters=int(r["min_letters"] or 3))
    return out


# Languages in other scripts wait for a first user who can check them (plan
# phase 7): their names pack exists, but Create Master does not offer them.
ON_REQUEST = {"ja"}


def choices() -> list[Language]:
    """The languages that can fill the second slot (all but English)."""
    return [lang for code, lang in table().items() if code != EN]


def offered() -> list[tuple[str, str]]:
    """The Create Master choice: (setting value, label), Dutch first, English
    only last. A language is offered once its names pack exists (plan phase 4,
    engine/names_pack.py): without it a new master would start without names.
    ON_REQUEST languages have a pack but are not offered (plan phase 7)."""
    from engine.names_pack import has_pack
    langs = [lang.code for lang in choices()
             if lang.code not in ON_REQUEST and (lang.code == "nl" or has_pack(lang.code))]
    return [(c, language_name(c)) for c in langs] + [(NONE, "English only")]


def info(code: str) -> Language:
    """The table row of a REAL language code ('de'). KeyError for an unknown one."""
    return table()[code]


def language_name(code: str) -> str:
    """'German' for 'de' — the name the (English) window uses. Unknown: the code."""
    lang = table().get(code)
    return lang.name if lang else code


# ── the setting ───────────────────────────────────────────────────────────────

def setting_path(master_dir) -> Path:
    return Path(master_dir) / SETTING_FILE


def _active_master() -> str:
    from utils.config import _config
    return (_config.get("master", "masterbiotadatabase", fallback="") or "").strip()


@lru_cache(maxsize=16)
def _read(path: str, _stamp: tuple) -> str:
    """The stored value: a known code, NONE, or L2's default for an unknown one."""
    from utils.ini_io import read_ini
    ini = configparser.ConfigParser(interpolation=None)
    read_ini(ini, path)
    value = (ini.get(_SECTION, _KEY, fallback="") or "").strip().lower()
    if not value:
        return "nl"
    if value == NONE or value in table() and value != EN:
        return value
    logger.warning(f"{path}: second language '{value}' is not one SpeciesViewer knows; "
                   f"Dutch is used instead.")
    return "nl"


def second(master_dir=None) -> str:
    """The real code in the second slot of `master_dir` (default: the open
    master): 'nl', 'de', … or '' for English only."""
    folder = master_dir if master_dir is not None else _active_master()
    if not folder:
        return "nl"
    path = setting_path(folder)
    try:
        st = path.stat()
    except OSError:
        return "nl"                       # no file: a master from before the setting
    value = _read(str(path), (st.st_mtime_ns, st.st_size))   # re-read when it changes
    return "" if value == NONE else value


def write_setting(master_dir, code: str) -> Path:
    """Write the choice for a NEW master. `code` is a slot language or NONE."""
    if code != NONE and (code not in table() or code == EN):
        raise ValueError(f"not a second language: {code!r}")
    path = setting_path(master_dir)
    with open(path, "w", encoding="utf-8") as f:
        f.write(setting_text(code))
    return path


def setting_text(code: str) -> str:
    """The setting file's text for `code` (a slot language or NONE). Also what a
    SmallMaster ZIP carries, so the laptop's copy has the master's language."""
    return ("# The second language of this master's names, texts and website, beside\n"
            "# English. Chosen when the master was made; changing it afterwards is\n"
            "# not supported (old names and pages would stay in the old language).\n"
            f"[{_SECTION}]\n{_KEY} = {code}\n")


def has_second(master_dir=None) -> bool:
    """False for an English-only master: its second-language fields are hidden."""
    return bool(second(master_dir))


def typed_names(master_dir=None) -> str:
    """The names a search box takes, for its hint: 'a German, English or
    scientific name', or 'an English or scientific name' when English only."""
    code_ = second(master_dir)
    return (f"a {language_name(code_)}, English or scientific name" if code_
            else "an English or scientific name")


def shown_columns(columns, master_dir=None) -> list:
    """A window's (key, header) column list as shown: when English only, a
    second-language title column ('title_nl') shows the English title."""
    if has_second(master_dir):
        return list(columns)
    return [("title_en", "Title (EN)") if key == "title_nl" else (key, head)
            for key, head in columns]


# The fields that hold a name in the second slot (species list / trip rows / slot key).
_SLOT_FIELDS = (L2, "DutchName", "NLSoortNaam")


def display_name(text: str, field: str = L2, master_dir=None) -> str:
    """A name as printed: first letter upper case. Names are stored in lower
    case and printed with str.capitalize(), which also lowers the rest — wrong
    for a language that keeps its capitals ("Großer Brachvogel", case = keep in
    the table): there only the first letter is raised. `field` says which name
    it is (a column name, or a slot key); every other name prints as before."""
    if field in _SLOT_FIELDS and keeps_case(master_dir):
        return text[:1].upper() + text[1:]
    return text.capitalize()


def gbif_code(master_dir=None) -> str:
    """GBIF's language code for the second slot ('nld', 'deu'), '' for English only."""
    code_ = second(master_dir)
    return table()[code_].gbif if code_ else ""


def keeps_case(master_dir=None) -> bool:
    """True when the second language keeps its capitals (case = keep: German, Japanese)."""
    code_ = second(master_dir)
    return bool(code_) and table()[code_].keep_case


def stored_name(text: str, master_dir=None) -> str:
    """A second-language name as stored: lower case, as the program has always
    kept names, unless the language keeps its capitals."""
    text = (text or "").strip()
    return text if keeps_case(master_dir) else text.lower()


def second_name(master_dir=None) -> str:
    """The window's name for the second slot: 'Dutch', 'German', … For an
    English-only master (whose second-language fields are hidden) a neutral
    'Second language', so a label that is still shown never reads empty."""
    code_ = second(master_dir)
    return language_name(code_) if code_ else "Second language"


def words(text: str, master_dir=None) -> str:
    """Fill the second language into a label kept as data (a class-level column
    list, an option list): "{L2}" → 'Dutch', "{L2S}" → 'NL'. Used where the label
    is SHOWN, so the language is read when the window opens, not at import."""
    if "{L2" not in text:
        return text
    return (text.replace("{L2S}", slot_short(L2, master_dir))
                .replace("{L2}", second_name(master_dir)))


def slot_name(lang: str, master_dir=None) -> str:
    """The window's name of a slot language or 'sci': English / German / Scientific."""
    return {EN: "English", "sci": "Scientific"}.get(lang) or second_name(master_dir)


def slot_short(lang: str, master_dir=None) -> str:
    """Two letters for a compact combo: EN, DE, Sci."""
    if lang == EN:
        return "EN"
    if lang == "sci":
        return "Sci"
    return (second(master_dir) or "L2").upper()


# ── slot ↔ real language ──────────────────────────────────────────────────────

def site_languages(master_dir=None) -> list[str]:
    """The SLOT languages content is made in, in the program's usual order:
    [L2, EN], or [EN] for an English-only master."""
    return [L2, EN] if second(master_dir) else [EN]


def first_suffix(master_dir=None) -> str:
    """The language part of the file name of the page that opens first."""
    return page_suffix(first_page(master_dir), master_dir)


def site_suffixes(master_dir=None) -> list[str]:
    """The language parts of the site's page file names, in site_languages order:
    ['nl', 'en'] for a Dutch master, ['de', 'en'] for a German one, ['en']."""
    return [page_suffix(lang, master_dir) for lang in site_languages(master_dir)]


def first_page(master_dir=None) -> str:
    """The SLOT language of the page that opens first (a blog after Write Blog, a
    built-or-not check): L2 as always, EN for an English-only master."""
    return L2 if second(master_dir) else EN


def page_suffix(lang: str, master_dir=None) -> str:
    """The language part of a page's file name: 'turdus merula-<this>.html'.
    `lang` is a slot ('nl' = the second language, 'en'): the second language's
    pages carry its real code, so a German site has -de.html (plan D9) and a
    Dutch one keeps -nl.html. English only: 'nl' (such pages are never made)."""
    if lang == EN:
        return EN
    return second(master_dir) or L2


def code(lang: str, master_dir=None) -> str:
    """The real language behind a slot language: EN → 'en', L2 → the master's
    second language ('nl', 'de', …; '' for English only)."""
    if lang == EN:
        return EN
    if lang == L2:
        return second(master_dir)
    raise ValueError(f"not a slot language: {lang!r}")
