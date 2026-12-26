"""Spellings of one common name: 'Löwe', 'Loewe' and 'Lowe' are the same name.

ONE JOB: tell when two common names differ only in accents, umlauts written
out (ae, oe, ue, ss), case, hyphens or spaces, and pick the official spelling
of such a group: the one with its accents. A source without them usually
lost them on the way (GBIF has "Lowe" and "Leao" next to "Leão").

INVARIANT: only spellings of ONE name are merged; different words stay
different names (Lion and Lionne are two).
"""
from __future__ import annotations

import unicodedata

_SPELLED_OUT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def plain(name: str) -> str:
    """The name without accents, case, hyphens and spaces: the key of its spellings."""
    s = name.casefold().translate(_SPELLED_OUT)
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    s = s.replace("ae", "a").replace("oe", "o").replace("ue", "u")
    return s.replace("-", "").replace(" ", "")


def accents(name: str) -> int:
    """How many letters beyond plain ASCII: the official spelling has them."""
    return sum(1 for c in name if ord(c) > 127)


def merge_spellings(counts: dict) -> list:
    """{name: how often} -> names, most often first, each group of spellings
    counted together and written with its accents ("Leão" 2 + "Leao" 1 = Leão, 3)."""
    groups: dict = {}
    for name, n in counts.items():
        groups.setdefault(plain(name), {})[name] = n
    merged = []
    for spellings in groups.values():
        best = max(spellings, key=lambda x: (accents(x), spellings[x], x != x.lower(), x))
        merged.append((best, sum(spellings.values())))
    merged.sort(key=lambda x: (-x[1], x[0]))
    return [name for name, _ in merged]
