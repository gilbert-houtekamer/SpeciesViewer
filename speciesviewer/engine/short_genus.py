"""Expand a scientific name with a shortened genus: "D. jimela" → "damaliscus jimela".

ONE JOB: turn "X. epithet" into a full scientific name from the species list.
INVARIANT: only a name that IS in the list comes back; when two genera could
be meant and the picture's own genus is not one of them, nothing is guessed.

The genus is the picture's own (or the species being split) when its initial
fits and the list has that species — the usual case: "D. jimela" on a picture
of damaliscus lunatus. Otherwise the one genus in the list with that initial
and that epithet.
"""

import re

_PARTIAL = re.compile(r"^\s*([a-z])\.\s*([a-z][a-z -]*)$", re.I)
_SHORT = re.compile(r"^\s*([a-z])\.\s*([a-z][a-z-]*(?:\s+[a-z][a-z-]*)?)\s*$", re.I)


def is_short(typed: str) -> bool:
    return bool(_SHORT.match(typed or ""))


def search_text(typed: str, names, own_genus: str = "") -> str | None:
    """While typing "a. acu": the text a name list should be searched for —
    "anas acu" (the picture's own genus, or the only genus that fits), else
    " acu" (every genus with that initial is shown). None when it is not the
    short form."""
    m = _PARTIAL.match(typed or "")
    if not m:
        return None
    initial, rest = m.group(1).lower(), " ".join(m.group(2).lower().split())
    genera = set()
    for n in names:
        g, _, ep = (n or "").strip().lower().partition(" ")
        if g.startswith(initial) and ep.startswith(rest):
            genera.add(g)
    own = (own_genus or "").strip().lower().split(" ")[0]
    if own in genera:
        return f"{own} {rest}"
    if len(genera) == 1:
        return f"{genera.pop()} {rest}"
    return f" {rest}" if genera else typed


def expand(typed: str, names, own_genus: str = "") -> tuple[str, list[str]]:
    """(the full name, or "" when none or more than one fits; every name that
    fits). names: the scientific names of the list (any case)."""
    m = _SHORT.match(typed or "")
    if not m:
        return "", []
    initial, rest = m.group(1).lower(), " ".join(m.group(2).lower().split())
    fits = sorted({n.strip().lower() for n in names
                   if n and n.strip().lower().startswith(initial)
                   and n.strip().lower().partition(" ")[2] == rest})
    own = (own_genus or "").strip().lower().split(" ")[0]
    if own and own.startswith(initial) and f"{own} {rest}" in fits:
        return f"{own} {rest}", fits
    return (fits[0] if len(fits) == 1 else ""), fits
