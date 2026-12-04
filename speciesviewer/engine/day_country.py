"""The country you gave the AI for a day whose pictures have no place.

ONE JOB: remember, per day folder, the answer to "where were these taken?" —
a country code, or "" for "go on without a country" — and the last country
chosen, to offer first next time.

Why (2026-12-04): without a country the AI names from every species it knows,
which is where wrong names come from; a day without GPS (Eempolder) used to go
on silently. Asked once per day, then remembered.

INVARIANT: only the AI uses this: nothing is written into the pictures. The
answers live in app-data (one JSON file per machine), never beside the pictures.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

_LAST = "_last"
_RECENT = "_recent"
RECENT_MAX = 4


def _path() -> Path:
    from utils.cache_paths import app_data_dir
    return app_data_dir() / "scores" / "day_ai_countries.json"


def _key(folder) -> str:
    return os.path.normcase(os.path.normpath(str(folder)))


def _load(path: Path | None = None) -> dict:
    try:
        d = json.loads((path or _path()).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def get(folder, *, path: Path | None = None) -> str | None:
    """The country code for this day, "" = without a country, None = not asked."""
    v = _load(path).get(_key(folder))
    return v if isinstance(v, str) else None


def put(folder, iso: str, *, path: Path | None = None) -> None:
    p = path or _path()
    d = _load(p)
    d[_key(folder)] = iso or ""
    if iso:
        d[_LAST] = iso
        old = [c for c in d.get(_RECENT, []) if isinstance(c, str) and c != iso]
        d[_RECENT] = ([iso] + old)[:RECENT_MAX]
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def last(*, path: Path | None = None) -> str:
    """The country chosen last time (for any day), or ""."""
    v = _load(path).get(_LAST)
    return v if isinstance(v, str) else ""


def recent(*, path: Path | None = None) -> list[str]:
    """The countries chosen most recently, newest first (at most RECENT_MAX)."""
    d = _load(path)
    out = [c for c in d.get(_RECENT, []) if isinstance(c, str) and c]
    if not out and isinstance(d.get(_LAST), str) and d[_LAST]:
        out = [d[_LAST]]                     # kept before the recent list existed
    return out[:RECENT_MAX]
