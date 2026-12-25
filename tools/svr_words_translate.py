#!/usr/bin/env python3
"""A first word list for a new website language, by machine translation.

ONE JOB: write speciesviewer/HTMLtemplates/words/<lang>.ini from the Dutch list
(second-language plan, phase 6). Dutch, not English, is the source: a German page
is a SECOND-language page, so its words mean what the Dutch ones mean (the header
"Soort/Species" puts the page's own language first, and becomes "Art/Species").
The gaps (%%…%%) and HTML tags are kept out of the translator's hands.

    python tools/svr_words_translate.py --lang de            dry run: prints the list
    python tools/svr_words_translate.py --lang de --write    writes words/de.ini
    python tools/svr_words_translate.py --lang de --add      adds the words the list lacks
                                                             (new in nl.ini), marked NOT CHECKED

The file says it is NOT CHECKED until a reader of the language has gone
through it; entries that name a language are listed for that reader.
An existing words/<lang>.ini is never overwritten (remove it first); --add only
appends what it lacks, and leaves every word already in it alone.
"""
from __future__ import annotations

import argparse
import configparser
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORDS = ROOT / "speciesviewer" / "HTMLtemplates" / "words"
sys.path.insert(0, str(ROOT / "speciesviewer"))
from utils import languages as L  # noqa: E402

_KEEP = re.compile(r"(%%[^%]+%%|<[^>]*>|\$\{[^}]*\}|\{[a-z_]+\}|%[a-zA-Z]|'[^']*'\s*[+)]|\(q === ''\) \? '' : \()")
# Words that name the language: the reader must check them (Dutch names Dutch).
_NAMES_A_LANGUAGE = re.compile(r"nederland|engels|dutch|english", re.I)


# Entries a translator gets wrong without context: single rank words ("Orde"
# became "Befehl"), the caption that names the languages, and the two words
# inside the search box's JavaScript (a translator renames its variables).
RANKS = {   # species, family, order, class, phylum, kingdom; orders with photos
    "de": ("Art", "Familie", "Ordnung", "Klasse", "Stamm", "Reich", "Ordnungen mit Fotos"),
    "fr": ("Espèce", "Famille", "Ordre", "Classe", "Embranchement", "Règne", "Ordres avec photos"),
    "es": ("Especie", "Familia", "Orden", "Clase", "Filo", "Reino", "Órdenes con fotos"),
    "it": ("Specie", "Famiglia", "Ordine", "Classe", "Phylum", "Regno", "Ordini con foto"),
    "pt": ("Espécie", "Família", "Ordem", "Classe", "Filo", "Reino", "Ordens com fotos"),
    "ja": ("種", "科", "目", "綱", "門", "界", "写真のある目"),
}
NAMES_CAPTION = {
    "de": "Deutsche, englische und wissenschaftliche Namen.",
    "fr": "Noms français, anglais et scientifiques.",
    "es": "Nombres en español, en inglés y científicos.",
    "it": "Nomi italiani, inglesi e scientifici.",
    "pt": "Nomes em português, em inglês e científicos.",
    "ja": "和名、英名、学名。",
}
RANKS_PLURAL = {   # species … kingdom, as a heading over many
    "de": ("Arten", "Familien", "Ordnungen", "Klassen", "Stämme", "Reiche"),
    "fr": ("Espèces", "Familles", "Ordres", "Classes", "Embranchements", "Règnes"),
    "es": ("Especies", "Familias", "Órdenes", "Clases", "Filos", "Reinos"),
    "it": ("Specie", "Famiglie", "Ordini", "Classi", "Phyla", "Regni"),
    "pt": ("Espécies", "Famílias", "Ordens", "Classes", "Filos", "Reinos"),
    "ja": ("種", "科", "目", "綱", "門", "界"),
}
DATE_FORMAT = {"de": "%d.%m.%Y", "fr": "%d/%m/%Y", "es": "%d/%m/%Y", "it": "%d/%m/%Y",
               "pt": "%d/%m/%Y", "ja": "%Y年%m月%d日"}
LANG_HEADS = {   # the table heads "<own language>", "English"
    "de": ("Deutsch", "Englisch"), "fr": ("Français", "Anglais"), "es": ("Español", "Inglés"),
    "it": ("Italiano", "Inglese"), "pt": ("Português", "Inglês"), "ja": ("和名", "英名"),
}
# Short pieces a translator cannot place without the sentence around them.
SENTENCES = {
    "de": {"photo_taken": "Das Foto wurde{details} aufgenommen.",
           "taken_place": "in {place}", "taken_time": "um {time}", "taken_date": "am {date}",
           "camera_with": "mit", "camera_at": "bei", "camera_distance": "Entfernung",
           "from_to": "{start} bis {end}", "all_species_in": "Alle Arten in {trip}",
           "trip_species": "Reisearten", "trip_biota": "Reise-Biota", "recent": "Neueste",
           "trips": "Reisen", "nature": "Natur"},
}
JS_WORDS = {   # ' of ' and ' species' in the search box's counter
    "de": (" von ", " Arten"), "fr": (" sur ", " espèces"), "es": (" de ", " especies"),
    "it": (" di ", " specie"), "pt": (" de ", " espécies"), "ja": (" / ", " 種"),
}


def glossary(lang, nl):
    """The fixed entries for `lang`, built on the Dutch ones."""
    r = RANKS[lang]
    en = ("Species", "Family", "Order", "Class", "Phylum", "Kingdom")
    out = {k: f"{r[i]}/{en[i]}" for i, k in enumerate(
        ("species_soort", "family_familie", "order_orde", "class_klasse", "phylum_stam", "kingdom_rijk"))}
    out["orders_with_photos"] = r[6]
    out["english_dutch_and_scientific_names"] = NAMES_CAPTION[lang]
    of, species = JS_WORDS[lang]
    for key in ("q_shown_of_cards_length", "q_shown_of_cards_length_species"):
        if key in nl:
            out[key] = nl[key].replace("' van '", f"'{of}'").replace("' soorten'", f"'{species}'")
    keys = ("species", "family", "order", "class", "phylum", "kingdom")
    for i, k in enumerate(keys):
        out["rank_" + k] = r[i]
        out["ranks_" + k] = RANKS_PLURAL[lang][i]
    out["rank_biota"] = "Biota"
    out["date_format"] = DATE_FORMAT[lang]
    out["lang_own"], out["lang_english"] = LANG_HEADS[lang]
    out.update(SENTENCES.get(lang, {}))
    return {k: v for k, v in out.items() if k in nl}


def read(lang):
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(WORDS / f"{lang}.ini", encoding="utf-8")
    return dict(cp["words"])


def protect(text):
    """Text with gaps and tags as numbered markers the translator leaves alone."""
    kept = []

    def mark(m):
        kept.append(m.group(0))
        return f"[[{len(kept) - 1}]]"
    return _KEEP.sub(mark, text), kept


def restore(text, kept):
    for i, k in enumerate(kept):
        text = re.sub(rf"\[\[\s*{i}\s*\]\]", lambda _m, k=k: k, text, count=1)
    return text


_translator = None


def translate(text, target):
    """Through the program's own translator: Google's official API when this
    computer has a key, else Google's page, else MyMemory — paced."""
    global _translator
    import tempfile
    from engine.translatelib import CachedTranslate
    if _translator is None:
        _translator = CachedTranslate(tempfile.mkdtemp(), second=target)
    body, kept = protect(text)
    if not re.search(r"[A-Za-z]", re.sub(r"\[\[\d+\]\]", "", body)):
        return text                                      # nothing to translate
    time.sleep(1.5)
    out = _translator._live_translate(body, "nl", target)
    if not out:
        print(f"  ! not translated ({_translator.last_error}), kept the Dutch: {ascii(text)[:60]}")
        return text
    result = restore(out, kept)
    if (result.count("%%") != text.count("%%") or result.count("{") != text.count("{")
            or len(re.findall(r"<", result)) != len(re.findall(r"<", text))):
        print(f"  ! gaps or tags lost in a translation, kept the Dutch: {ascii(text)[:70]}")
        return text
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", required=True)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--add", action="store_true", help="append the words an existing list lacks")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    lang = L.info(a.lang)
    path = WORDS / f"{a.lang}.ini"
    if a.lang in ("nl", "en"):
        sys.exit(f"{path.name} is a source list: nothing written.")
    if path.exists() and not a.add:
        sys.exit(f"{path.name} exists: nothing written (--add appends what it lacks).")
    if a.add and not path.exists():
        sys.exit(f"{path.name} does not exist yet: use --write.")
    target = lang.wikipedia if a.lang != "pt" else "pt"   # Google's codes: de, fr, es, it, pt, ja
    nl = read("nl")
    if a.add:
        have = read(a.lang)
        nl = {k: v for k, v in nl.items() if k not in have}
        if not nl:
            print(f"{path.name} has every word: nothing to add.")
            return 0
    fixed = glossary(a.lang, nl)
    out, check = {}, []
    for key, text in nl.items():
        if key in fixed:
            out[key] = fixed[key]
        else:
            out[key] = translate(text, target) if text else ""
        if _NAMES_A_LANGUAGE.search(text) and key not in fixed:
            check.append(key)
        print(f"{key:42} {out[key][:80]}")
    if a.add:
        rows = [f"; Added {time.strftime('%Y-%m-%d')}, NOT CHECKED: machine translation from the Dutch list."]
        if check:
            rows.append("; Entries that name a language (check them): " + ", ".join(check))
        rows += [f"{k} = {v}" for k, v in out.items()]
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(rows) + "\n")
        print(f"Added {len(out)} word(s) to {path}")
        return 0
    if not a.write:
        print("Dry run. Add --write to write the list.")
        return 0
    rows = [f"; Words of the website in {lang.name} (HTMLtemplates/<page>.html: %%w:key%%).",
            f"; NOT CHECKED: machine translation from the Dutch list, {time.strftime('%Y-%m-%d')}.",
            "; A reader of the language should go through it, and remove this line when done."]
    if check:
        rows.append(f"; Entries that name a language (check: they should name {lang.name}, not Dutch): "
                    + ", ".join(check))
    rows.append("[words]")
    rows += [f"{k} = {v}" for k, v in out.items()]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"Written: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
