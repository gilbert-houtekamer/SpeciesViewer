"""Picture score (Rate) — one camera click's score from its files.

ONE JOB: compute the Rate of one picture (UPN) from its row and its files'
rows, and change nothing. The pipeline (projectlib.computeRating), the
Rating Editor and the viewers all call this one function, so they cannot
drift apart (a hand-made copy once scaled every ORF/XMP/HEIC score down ~10×).

  stars      15 × (1 + stars) of the file with the most stars (XMP, JPG, or a
             HEIC without either); a
             colour without stars counts as stars: Red 4, Yellow 2, Green 1
  size       × (longest JPG side / 1500, at most 1), × 1.5 for a cropped JPG
  AI         + 0..14 for what the AI saw: the animal's size in the camera
             frame and its sharpness (engine/ai_points.py); 7 when not
             measured or for a plant or fungus, 3 when no animal was
             found. Below one star (15) on purpose.
  extras     + 8 for a PhotoLab edit (.dop/.dng), + 15 for a description

INVARIANT: read-only. The website's per-FILE score (projectlib.
computeRatingFile, which picks the best JPG of a species) is a different
measure on purpose and stays separate.
"""
from __future__ import annotations

import re

from engine.ai_points import ai_points


def picture_rate(upn_row: dict, files_dict: dict) -> int:
    """The Rate of one picture: its row (Files, ImageSize, Description) and
    {file name: file row} with XMP:Rating, XMP:Label, WindowsExtension, ImageSize."""
    files = upn_row.get("Files", [])
    if not isinstance(files, list):
        files = []

    computation = 0
    dxo_used = False

    # HEIC-only pictures carry their rating in the HEIC itself; score them like
    # an XMP, but only when no XMP/JPG sidecar already drives the score.
    has_sidecar = any(
        files_dict.get(f, {}).get("WindowsExtension", "").lower() in ("xmp", "jpg", "jpeg")
        for f in files)

    for fname in files:
        if fname not in files_dict:
            continue
        frow = files_dict[fname]
        ext = frow.get("WindowsExtension", "").lower()
        rating_str = str(frow.get("XMP:Rating", ""))
        label = frow.get("XMP:Label", "")

        # a colour without stars counts as stars
        if rating_str in ("0", "") and label:
            if label == "Red":
                rating_str = "4"
            elif label == "Yellow":
                rating_str = "2"
            elif label == "Green":
                rating_str = "1"

        # The file with the most stars counts, wherever it is in the list: a
        # JPG without stars no longer overrules a rated XMP (it used to be
        # the LAST file that counted, so a 2-star picture could drop to 5).
        stars = 5 if not rating_str else 15 * (1 + int(rating_str))
        if ext == "xmp":
            computation = max(computation, stars)
        elif ext in ("dop", "dng"):
            dxo_used = True
        elif ext in ("jpg", "jpeg"):
            if len(files) != 1:
                computation = max(computation, stars)
            elif rating_str in ("0", "") and not label:
                computation = max(computation, 3)
        elif ext == "heic" and not has_sidecar:
            computation = max(computation, stars)

    # Small-picture penalty: multiplier starts
    # at 1 and is only recomputed from a JPG's pixel size, so a picture with no
    # JPG (ORF/XMP, HEIC) keeps multiplier 1. saved_multiplier is the running
    # max, floored at 0.1. (The earlier reimplementation left the floor at 0.1
    # for JPG-less pictures, which scaled every ORF/XMP/HEIC Rate down ~10×.)
    saved_multiplier = 0.1
    multiplier = 1.0
    for fname in files:
        frow = files_dict.get(fname)
        if frow is None:
            continue
        if frow.get("WindowsExtension", "").lower() in ("jpg", "jpeg") and frow.get("ImageSize", ""):
            try:
                parts = re.split(r"[x ]", frow["ImageSize"])
                w, h = int(parts[0]), int(parts[1])
                multiplier = float(min(1500, max(w, h))) / 1500.0
                upn_size = upn_row.get("ImageSize", "")
                if upn_size:
                    up = re.split(r"[x ]", upn_size)
                    uw, uh = int(up[0]), int(up[1])
                    if uw >= 1.5 * w or uh >= 1.5 * h:
                        multiplier *= 1.5
            except Exception:
                pass
        saved_multiplier = max(saved_multiplier, multiplier)

    computation = int(float(computation) * saved_multiplier)
    computation += ai_points(upn_row)
    if dxo_used:
        computation += 8
    if upn_row.get("Description", ""):
        computation += 15
    return computation
