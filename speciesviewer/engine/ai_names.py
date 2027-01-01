"""BioCLIP's names in YOUR words — a species of your own species list.

ONE JOB: turn the AI's scientific name (BioCLIP 2's taxonomy, sometimes an older
genus) into the species of your species list (speciescollection.csv of the
master): its Dutch / English name and scientific name, and how sure the match is:
  "exact"  — the same scientific name;
  "renamed" — the same species epithet under another genus of the SAME family
              that is in your list (Musophaga violacea → Tauraco violaceus): very
              likely the same bird;
  ""       — not in your list (shown with the AI's own English name).
And the other way (from_subject): the species you set on a picture, as a name
the AI can give the other frames of that animal (engine.day_ai.decide).

INVARIANT: read-only; the list is read once per master, and again only when
it changed on disk.
"""
from __future__ import annotations

import threading
from pathlib import Path

_lock = threading.Lock()
_ENDINGS = ("us", "um", "is", "a", "e")


def _stem(epithet: str) -> str:
    """The epithet without its Latin gender ending: violaceus / violacea /
    violaceum → violace (the ending follows the genus, which may have changed)."""
    for end in _ENDINGS:
        if epithet.endswith(end) and len(epithet) - len(end) >= 4:
            return epithet[: -len(end)]
    return epithet
_lists: dict[str, tuple[dict, dict, dict]] = {}


def _list_key(master_root) -> str:
    """The master and the moment its species list last changed."""
    if not master_root:
        return ""
    p = Path(master_root) / "metadata" / "active" / "speciescollection.csv"
    try:
        return f"{master_root}|{p.stat().st_mtime_ns}"
    except OSError:
        return str(master_root)


def _species_list(master_root) -> tuple[dict, dict, dict]:
    """({sci: row}, {epithet: [sci]}, {sci: family}) of the species-level names.
    Read again when the list changed on disk (a species added with Set species)."""
    key = _list_key(master_root)
    with _lock:
        if key not in _lists:
            from db.master_mutate import _read_collection
            allrows = _read_collection(Path(master_root)) if master_root else {}
            rows = {s: r for s, r in allrows.items()
                    if (r.get("Level") or "") == "Level.SPECIES"}
            by_epithet: dict[str, list[str]] = {}
            family: dict[str, str] = {}
            for s, r in rows.items():
                parts = s.split()
                if len(parts) == 2:
                    by_epithet.setdefault(_stem(parts[1]), []).append(s)
                # In the list a species usually hangs under its FAMILY; when there
                # is a genus level in between, its parent is the family.
                up = (r.get("Up") or "").strip().lower()
                above = allrows.get(up, {})
                if (above.get("Level") or "") == "Level.GENUS":
                    up = (above.get("Up") or "").strip().lower()
                family[s] = up
            _lists[key] = (rows, by_epithet, family)
        return _lists[key]


def match(sci: str, master_root, family: str = "") -> tuple[str, dict | None]:
    """(how, your row) for the AI's scientific name; ("", None) when not in
    your list. `family` = the AI's family for that name (needed for "renamed")."""
    rows, by_epithet, fam = _species_list(master_root)
    s = (sci or "").strip().lower()
    if s in rows:
        return "exact", rows[s]
    parts = s.split()
    family = (family or "").strip().lower()
    if len(parts) == 2 and family:
        same = [o for o in by_epithet.get(_stem(parts[1]), [])
                if o.split()[0] != parts[0] and fam.get(o) == family]
        exact_ep = [o for o in same if o.split()[1] == parts[1]]
        if len(exact_ep) == 1:           # the same ending too: that one
            return "renamed", rows[exact_ep[0]]
        if len(same) == 1:
            return "renamed", rows[same[0]]
    return "", None


def your_row(sci: str, master_root) -> dict | None:
    """Your species-list row of a scientific name as shown (DutchName,
    EnglishName, ...); None when it is not in your list."""
    return _species_list(master_root)[0].get((sci or "").strip().lower())


def display(sci: str, common: str, master_root, profile: str | None = None,
            family: str = "") -> dict:
    """{"name", "sci", "how"} to show: your own name when the species is in your
    list (in your Preferred names, Global Settings), else the AI's English name."""
    # The AI's own English names mostly start with a capital ("Pygmy cormorant");
    # yours are lower case. Shown only — a click passes the scientific name on.
    common = (common or "").lower()
    how, row = match(sci, master_root, family)
    if row is None:
        return {"name": common, "sci": sci, "how": ""}
    from utils.name_profile import effective_profile, name_lines
    sci_yours = (row.get("ScientificName") or sci).strip()
    sci_yours = sci_yours[:1].upper() + sci_yours[1:]
    lines = name_lines({"nl": row.get("DutchName") or "", "en": row.get("EnglishName") or "",
                        "sci": sci_yours}, profile or effective_profile())
    name = next((t for t, is_sci in lines if not is_sci), "") or common or ""
    return {"name": name, "sci": sci_yours, "how": how}


def shown_name(n: dict, master_root) -> str:
    """The name to SHOW for an AI name. One you set keeps in "name" the word as
    stored on the picture, for mammals often the scientific name (that is what
    Accept writes); shown is your own name for it, like the AI's names."""
    own = n.get("name") or n.get("sci") or ""
    if not n.get("yours") or not n.get("sci"):
        return own
    return display(n["sci"], "", master_root)["name"] or own


_by_word: dict[str, dict] = {}


def _species_name(subject: str) -> str:
    """The species in a stored subject, without its qualifiers: "blauwborst,
    female" and the list form "['fuut', 'juv']" → the first part."""
    s = (subject or "").strip()
    if s.startswith("["):
        import ast
        try:
            parts = ast.literal_eval(s)
            if isinstance(parts, list) and parts:
                s = str(parts[0])
        except Exception:
            pass
    return s.split(",")[0].strip()


def from_subject(subject: str, master_root) -> dict | None:
    """The species YOU set on a picture as an AI name: {"name", "sci", "how",
    "prob": 1.0, "yours": True}; None when there is none or it is not a
    species of your list (a landscape, a group name). "name" is the species as
    stored (without sex / age): what Accept writes on the other frames."""
    name = _species_name(subject)
    if not name:
        return None
    key = _list_key(master_root)
    with _lock:
        index = _by_word.get(key)
    if index is None:
        index = {}
        for s, r in _species_list(master_root)[0].items():
            for col in ("EnglishName", "DutchName", "ScientificName"):
                w = (r.get(col) or "").strip().lower()
                if w:
                    index.setdefault(w, r)
        with _lock:
            _by_word[key] = index
    row = index.get(name.lower())
    if row is None:
        return None
    sci = (row.get("ScientificName") or "").strip()
    return {"name": name, "sci": sci[:1].upper() + sci[1:], "how": "exact",
            "prob": 1.0, "yours": True}
