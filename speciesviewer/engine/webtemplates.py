"""The website templates in any language: one template + a word list per language.

ONE JOB: give the lines of a page template for a page language, so the
renderer (engine.websupport) only ever sees a finished template, as before.
A template is found in this order (second-language plan, phase 6, D4):

1. HTMLtemplates/<page>-<real code>.html — a full copy in that language (the
   intro, a story, is kept as a copy per language; any page can be overridden so);
2. HTMLtemplates/<page>.html — ONE template whose language parts are gaps, filled
   from HTMLtemplates/words/<real code>.ini (tools/svr_templates_unify.py);
3. HTMLtemplates/<page>-en.html — an English copy, when the language has no copy
   of a copy-only page yet (logged once).

The gaps:
    %%w:key%%     a whole text from the word list (English when the language lacks it)
    %%page%%      this page's language in file names; %%other%% the other one
    %%slot%%      the second language in file names; %%SLOT%% its button label
    %%t:a:b%%     the renderer's token %%a%% on a second-language page, %%b%% on English
A word may hold the other gaps itself (a sentence with its tokens and links, in
neutral form), so a word list never carries one language's token numbers.
A line that is only a word whose text is empty is left out. A line marked
%%only:slot%% or %%only:en%% is kept on that side's pages only (a structure that
differs per side, e.g. the table that puts the page's own language first; a
second language follows the Dutch structure).

INVARIANT: for a Dutch master every page comes out as the old -nl / -en pair
did (the unify tool checks this before it writes; the golden test after).
"""
from __future__ import annotations

import configparser
import logging
import re
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger("speciesviewer")

TEMPLATES = Path(__file__).resolve().parent.parent / "HTMLtemplates"
_GAP = re.compile(r"%%(w:[a-z0-9_]+|page|other|slot|SLOT|t:\d+:\d+)%%")
_ONLY_WORD = re.compile(r"^\s*%%w:[a-z0-9_]+%%\s*$")
_ONLY_LANG = re.compile(r"^(\s*)%%only:(slot|en)%%")


@lru_cache(maxsize=None)
def words(real: str) -> dict:
    """{key: text} of a language's word list; {} when it has none."""
    path = TEMPLATES / "words" / f"{real}.ini"
    if not path.is_file():
        return {}
    from utils.ini_io import read_ini
    cp = configparser.ConfigParser(interpolation=None)
    read_ini(cp, path)
    return dict(cp["words"]) if cp.has_section("words") else {}


def word(real: str, key: str) -> str:
    """One text of a language's word list, for the texts the page code writes
    itself (engine.websupport, webmap, the breadcrumb). English when the language
    lacks it; the key itself when English lacks it too (visible, not a crash).
    A word may hold {name} gaps; the caller fills them with str.replace."""
    found = words(real).get(key)
    if found is None:
        found = words("en").get(key)
    if found is None:
        logger.warning(f"Website word '{key}' is missing from words/{real}.ini and en.ini.")
        return key
    return found


def render_lines(lines, slot_lang, *, words, page, other, slot, slot_label, fallback=None):
    """Fill the gaps of template `lines` for a page in `slot_lang` ('nl' = the
    second-language slot, or 'en'). Lines keep their own line ends."""
    fallback = fallback or {}
    out = []
    for line in lines:
        body = line.rstrip("\r\n")
        end = line[len(body):]
        only = _ONLY_LANG.match(body)
        if only:                                      # a line of one side's structure only
            if only.group(2) != ("slot" if slot_lang == "nl" else "en"):
                continue
            body = only.group(1) + body[only.end():]

        def fill(m):
            g = m.group(1)
            if g.startswith("w:"):
                key = g[2:]
                return words.get(key, fallback.get(key, ""))
            if g.startswith("t:"):
                _t, a, b = g.split(":")
                return f"%%{a if slot_lang == 'nl' else b}%%"
            return {"page": page, "other": other, "slot": slot, "SLOT": slot_label}[g]

        filled = _GAP.sub(fill, _GAP.sub(fill, body))    # twice: a word may hold gaps itself
        if _ONLY_WORD.match(body) and not filled.strip():
            continue                                  # a line this language does without
        out.append(filled + end)
    return out


def template_lines(name: str, second: str, suffix_of) -> list:
    """The lines of template `name` ('vogelsoortpage-nl.html', '-en.html', or a
    file without a language) for a master whose second language is `second`
    (a real code). `suffix_of(slot)` gives the language part of file names."""
    m = re.fullmatch(r"(.+)-(nl|en)\.html", name)
    if not m:
        return _read(TEMPLATES / name)
    page, slot_lang = m.groups()
    real = "en" if slot_lang == "en" else (second or "nl")
    copy = TEMPLATES / f"{page}-{real}.html"
    if copy.is_file():
        return _copy_lines(_read(copy), real, suffix_of("nl"), second)
    one = TEMPLATES / f"{page}.html"
    if one.is_file():
        other_slot = "nl" if slot_lang == "en" else "en"
        lines = render_lines(_read(one), slot_lang, words=words(real), fallback=words("en"),
                             page=suffix_of(slot_lang), other=suffix_of(other_slot),
                             slot=suffix_of("nl"), slot_label=(second or "nl").upper())
        return _html_lang(lines, real)
    english = TEMPLATES / f"{page}-en.html"
    _warn_once(page, real)
    return _copy_lines(_read(english), "en", suffix_of("nl"), second)


def _html_lang(lines, real):
    """<html lang="…"> says the page's real language (the templates said "en")."""
    return [ln.replace('<html lang="en">', f'<html lang="{real}">', 1) if '<html lang=' in ln else ln
            for ln in lines]


def _copy_lines(lines, real, slot_suffix, second):
    """A full copy written by hand names the second language's pages -nl.html and
    its button NL (the Dutch site it was written for): on a site whose second
    language has another code they become -de.html and DE."""
    lines = _html_lang(lines, real)
    if slot_suffix == "nl":
        return lines
    label = (second or "nl").upper()
    return [ln.replace("-nl.html", f"-{slot_suffix}.html").replace(">NL</a>", f">{label}</a>")
            for ln in lines]


@lru_cache(maxsize=None)
def _warn_once(page, real):
    logger.warning(f"No {real} copy of the page template '{page}': the English one is used.")


def _read(path: Path) -> list:
    with open(path, encoding="utf-8") as f:
        return f.readlines()
