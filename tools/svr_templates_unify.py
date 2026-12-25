#!/usr/bin/env python3
"""Merge each Dutch/English website template pair into ONE template + word lists.

ONE JOB: turn HTMLtemplates/<page>-nl.html + <page>-en.html into
HTMLtemplates/<page>.html, whose language-dependent parts are gaps, and the
word lists HTMLtemplates/words/nl.ini + en.ini (second-language plan, phase 6,
decision D4). It renders every merged template back in both languages and
compares the result with the original pair: only when both come out the same
(trailing white space aside) is anything written.

    python tools/svr_templates_unify.py            check only: says what it would do
    python tools/svr_templates_unify.py --write    writes the merged templates and word lists

DONE 2026-12-23: the pairs were merged and removed (git history has them), so
this tool has nothing left to read. It stays as the record of how the merged
templates were made, and for a template pair that might come back.

The gaps (filled by engine.webtemplates when a template is read):
    %%w:key%%     a word, sentence or heading from words/<language>.ini (whole texts
                  between tags, never a word glued onto others: word order is free)
    %%page%%      this page's language as it appears in file names ("nl", "en")
    %%other%%     the other language of the pair, in file names
    %%slot%%      the second language in file names; %%SLOT%% its button label ("NL")
    %%t:a:b%%     the token %%a%% on a second-language page, %%b%% on an English one
A line that is only a word whose text is empty in a language is left out there.
Pages that are mostly prose (the intro) are NOT merged: they keep a full copy
per language (see KEEP_COPIES).
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "speciesviewer" / "HTMLtemplates"
sys.path.insert(0, str(ROOT / "speciesviewer"))
from engine.webtemplates import render_lines  # noqa: E402

PAGES = ["allspecies", "blogindex", "blogslider", "blogtext", "intro-link", "oneblogphoto",
         "tripindex", "vogelordepage", "vogelsoortpage"]
KEEP_COPIES = ["intro"]                 # mostly prose: a translated copy per language

_TAGS = re.compile(r"(<[^>]*>)")
_TOKEN = re.compile(r"(%%\d+%%)")


class Words:
    """The word lists being built: key -> {lang: text}; equal pairs share a key."""

    def __init__(self):
        self.by_key, self.by_pair = {}, {}

    def key_for(self, page, nl, en):
        pair = (nl, en)
        if pair in self.by_pair:
            return self.by_pair[pair]
        plain = re.sub(r"%%[^%]*%%|<[^>]*>", " ", en or nl)
        base = re.sub(r"[^a-z0-9]+", "_", plain.lower()).strip("_")[:40] or f"{page}_line"
        key, n = base, 2
        while key in self.by_key:
            key, n = f"{base}_{n}", n + 1
        self.by_key[key] = {"nl": nl, "en": en, "page": page}
        self.by_pair[pair] = key
        return key


def _links(text, lang):
    """Language links in neutral form: this page's language, the other one."""
    own, other = ("nl", "en") if lang == "nl" else ("en", "nl")
    return (text.replace(f"-{own}.html", "-\x00page.html").replace(f"-{other}.html", "-%%other%%.html")
                .replace("-\x00page.html", "-%%page%%.html"))


def _neutral(nl, en):
    """A Dutch and an English text in language-neutral form: links as gaps, and
    token pairs that differ (%%150%% / %%151%%) as %%t:150:151%% in BOTH, so a
    word list never carries a language's own token numbers."""
    nl, en = _links(nl, "nl"), _links(en, "en")
    pn, pe = _TOKEN.split(nl), _TOKEN.split(en)
    if len(pn) != len(pe):
        return nl, en
    for i in range(1, len(pn), 2):              # the tokens sit at the odd places
        if pn[i] != pe[i]:
            pn[i] = pe[i] = f"%%t:{pn[i].strip('%')}:{pe[i].strip('%')}%%"
    return "".join(pn), "".join(pe)


def _slot_links(line):
    """Fixed links to the second-language page (the NL button), as slot gaps."""
    return line.replace("-nl.html", "-%%slot%%.html").replace(">NL<", ">%%SLOT%%<")


def merge_line(page, nl, en, words):
    """One template line for a differing Dutch/English pair, or None when the
    two differ in their tags (then the whole line becomes one word)."""
    nl, en = _neutral(nl, en)
    if nl.split() == en.split():
        return _slot_links(nl)                   # only links and tokens differed
    pn, pe = _TAGS.split(nl), _TAGS.split(en)
    if len(pn) != len(pe) or any(pn[i] != pe[i] for i in range(1, len(pn), 2)):
        return None
    differing = sum(1 for i, (a, b) in enumerate(zip(pn, pe)) if not i % 2 and a.split() != b.split())
    if differing > 1:
        # A sentence around a link: ONE word with the link inside, so another
        # language can put the link where its own word order wants it.
        lead = nl[:len(nl) - len(nl.lstrip())]
        return lead + f"%%w:{words.key_for(page, nl.strip(), en.strip())}%%"
    out = []
    for i, (a, b) in enumerate(zip(pn, pe)):
        if i % 2 or a.split() == b.split():
            out.append(a)                        # a tag, or the same text
        else:                                    # a text (with its tokens): ONE whole word
            lead, trail = a[:len(a) - len(a.lstrip())], a[len(a.rstrip()):]
            out.append(f"{lead}%%w:{words.key_for(page, a.strip(), b.strip())}%%{trail}")
    return _slot_links("".join(out))


def merge_page(page, words):
    nl_lines = (TEMPLATES / f"{page}-nl.html").read_text(encoding="utf-8").splitlines()
    en_lines = (TEMPLATES / f"{page}-en.html").read_text(encoding="utf-8").splitlines()
    out = []
    # Indentation is not a difference: HTML ignores it.
    sm = difflib.SequenceMatcher(None, [x.strip() for x in nl_lines], [x.strip() for x in en_lines],
                                 autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            out += [_slot_links(x) for x in nl_lines[i1:i2]]
            continue
        out += _merge_block(page, nl_lines[i1:i2], en_lines[j1:j2], words)
    return out


def _skeleton(line, lang):
    """A line's structure: its tags and links in neutral form, tokens as T, and
    whether it holds text — so lines pair by what they are, not where they are."""
    line = _TOKEN.sub("T", _links(line.strip(), lang))
    parts = _TAGS.split(line)
    return "".join(p if i % 2 else ("t" if p.strip() else "") for i, p in enumerate(parts))


def _only(line, slot_lang):
    """A line that exists on one side only: kept for that side's pages (a
    second-language page follows the Dutch structure, e.g. its own name first)."""
    if not line.strip():
        return ""
    lead = line[:len(line) - len(line.lstrip())]
    visible = re.sub(r"<!--.*?-->|<[^>]*>|%%\d+%%", "", line).strip()
    if visible:
        print(f"    note: {'Dutch' if slot_lang == 'slot' else 'English'}-only line with text: {ascii(visible)[:70]}")
    body = _links(line.strip(), "nl" if slot_lang == "slot" else "en")
    return f"{lead}%%only:{slot_lang}%%{_slot_links(body)}"


def _merge_block(page, a, b, words):
    """A run of differing lines: pair Dutch and English lines by structure;
    a line without a partner is kept for its own language only."""
    out = []
    sm = difflib.SequenceMatcher(None, [_skeleton(x, "nl") for x in a], [_skeleton(y, "en") for y in b],
                                 autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            for x, y in zip(a[i1:i2], b[j1:j2]):
                merged = merge_line(page, x, y, words)
                if merged is None and not x.strip() and not y.strip():
                    out.append("")
                elif merged is None:              # same place, different structure: one word
                    xn, yn = _neutral(x, y)
                    out.append(x[:len(x) - len(x.lstrip())] + f"%%w:{words.key_for(page, xn.strip(), yn.strip())}%%")
                else:
                    out.append(merged)
        else:
            out += [_only(x, "slot") for x in a[i1:i2]]
            out += [_only(y, "en") for y in b[j1:j2]]
    return out


def _same(rendered, original):
    """The same page, white space at line ends and blank lines aside."""
    strip = lambda lines: [" ".join(x.split()) for x in lines if x.strip()]
    return strip(rendered) == strip(original)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    words = Words()
    merged, ok = {}, True
    for page in PAGES:
        lines = merge_page(page, words)
        merged[page] = lines
        word_lists = {lang: {k: v[lang] for k, v in words.by_key.items()} for lang in ("nl", "en")}
        for lang in ("nl", "en"):
            got = render_lines(lines, "nl" if lang == "nl" else "en",
                               words=word_lists[lang], page="nl" if lang == "nl" else "en",
                               other="en" if lang == "nl" else "nl", slot="nl", slot_label="NL")
            want = (TEMPLATES / f"{page}-{lang}.html").read_text(encoding="utf-8").splitlines()
            same = _same(got, want)
            ok &= same
            if not same:
                for d in list(difflib.unified_diff([x.strip() for x in want if x.strip()],
                                                   [x.strip() for x in got if x.strip()],
                                                   lineterm="", n=0))[:12]:
                    print("   ", ascii(d)[:160])
            print(f"{page:15} {lang}: {'same' if same else 'DIFFERENT'}")
    print(f"{len(words.by_key)} words")
    if not ok:
        print("Not written: a merged template does not give back its original.")
        return 1
    if not a.write:
        print("Check only. Add --write to write the merged templates and word lists.")
        return 0
    for page, lines in merged.items():
        (TEMPLATES / f"{page}.html").write_text("\n".join(lines) + "\n", encoding="utf-8")
    wdir = TEMPLATES / "words"
    wdir.mkdir(exist_ok=True)
    for lang in ("nl", "en"):
        rows = [f"; Words of the website in {'Dutch' if lang == 'nl' else 'English'} (HTMLtemplates/<page>.html: %%w:key%%).",
                "; A whole text per entry; empty = the line is left out in this language.",
                "[words]"]
        for key in sorted(words.by_key):
            rows.append(f"{key} = {words.by_key[key][lang]}")
        (wdir / f"{lang}.ini").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"Written: {len(merged)} templates and words/nl.ini, words/en.ini in {TEMPLATES}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
