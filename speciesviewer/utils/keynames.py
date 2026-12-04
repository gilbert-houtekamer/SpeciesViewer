"""Key names as this computer's keyboard shows them.

ONE JOB: turn a key written the Windows way ("Ctrl+Shift+V") into the words on
this keyboard — "⇧⌘V" on the Mac, unchanged elsewhere — for text shown to the
user.

Why (2026-12-04): Qt already makes Ctrl into ⌘ for the keys themselves, but
messages kept saying "Ctrl+V" on the Mac.

INVARIANT: text only; shortcuts are still set as "Ctrl+…" (Qt maps them).
"""
from __future__ import annotations

import sys

# The Mac's own order and signs for the modifier keys.
_MAC_SIGNS = (("ctrl", "⌘"), ("alt", "⌥"), ("shift", "⇧"), ("meta", "⌃"))
_MAC_ORDER = ("⌃", "⌥", "⇧", "⌘")


def key_text(keys: str, *, mac: bool | None = None) -> str:
    """'Ctrl+Shift+V' → '⇧⌘V' on the Mac; unchanged on Windows and Linux."""
    if mac is None:
        mac = sys.platform == "darwin"
    if not mac:
        return keys
    parts = [p for p in keys.replace("-", "+").split("+") if p]
    signs, rest = [], []
    for p in parts:
        sign = next((s for name, s in _MAC_SIGNS if p.lower() == name), None)
        (signs if sign else rest).append(sign or p)
    signs.sort(key=_MAC_ORDER.index)
    return "".join(signs) + "+".join(rest)
