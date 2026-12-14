"""Pictures that are not here yet: an XMP in a day folder whose picture is not.

ONE JOB: split the rows Read & Summarize made of a trip's files into the ones
that belong to a picture that is here, and the XMPs that wait for theirs.

Choose before copying (docs/plans/cull_on_card_plan.md, step 3) puts each RAW's
XMP in the trip's day folder while the RAW stays on the card until it is
copied. Read & Summarize makes a row of every file, XMPs included, and every
later step (Write Pictures, Write Blog, Freeze, Commit) works from those rows —
so this is the one place to keep a picture that is not here out of all of them.

INVARIANT: an XMP alone is never a picture: no row, nothing in the trip's CSVs,
nothing to the master. An XMP is kept when a picture, render or video with the
same picture name is in the SAME folder. A .dop is not judged here (it names its
RAW in full, and choosing before copying never writes one).
"""
from __future__ import annotations


def _key(row) -> tuple[str, str]:
    folder = (row.get("File:Directory") or "").replace("\\", "/").rstrip("/").lower()
    return folder, row.get("UniquePictureName") or ""


def split_waiting(rows) -> tuple[list, list]:
    """(kept, waiting): `waiting` are the .xmp rows with no picture beside them,
    `kept` is everything else, in the order given."""
    here = {_key(r) for r in rows
            if (r.get("WindowsExtension") or "").lower() not in ("xmp", "dop")}
    kept, waiting = [], []
    for r in rows:
        if (r.get("WindowsExtension") or "").lower() == "xmp" and _key(r) not in here:
            waiting.append(r)
        else:
            kept.append(r)
    return kept, waiting


def describe(waiting) -> str:
    """One line for the log, or "" when nothing waits."""
    if not waiting:
        return ""
    names = [r.get("File:FileName", "?") for r in waiting]
    shown = ", ".join(names[:5]) + (", …" if len(names) > 5 else "")
    return (f"{len(waiting)} XMP sidecar(s) have no picture beside them — a picture "
            f"still on its card (choose before copying), or one removed by hand. "
            f"Left out until the picture is here: {shown}")
