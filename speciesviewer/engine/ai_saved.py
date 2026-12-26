"""The AI's view of a picture, saved next to the picture so it travels.

ONE JOB: write what the AI measured (the animal's box, its sharpness) to a
small file in the DAY FOLDER, and read it back. The AI often runs on the
laptop while the pipeline step that writes data_pictures.csv runs on another
computer: the app-data cache stays behind, the day folder moves with the
pictures. Project.UpdatePicture copies a picture's row into its columns
AIBox / AISharpPct / AIMeasured, and from there it goes into the master
(docs/plans/ai_rating_points_plan.md, step 2).

    <day folder>/.sv_ai.csv      Picture;AIBox;AISharpPct;AIMeasured
        Picture     the picture's name (handling.deriveUniquePictureName)
        AIBox       "x0 y0 x1 y1", fractions of the upright camera frame;
                    empty = the AI looked and found no animal
        AISharpPct  sharpness on the animal, percentile 0–100 (empty = unknown)
        AIMeasured  the animal finder and score version, e.g. "MDV5A/4"

INVARIANT: only this file is written, never a picture or its sidecar; rows
are merged (a picture measured again replaces its row, others stay) and the
file is replaced in one step through a temp file. Pictures still on their
card (measured on a preview elsewhere) are not saved here.
"""
from __future__ import annotations

import csv
import logging
import os
from pathlib import Path

logger = logging.getLogger("speciesviewer")

DAY_FILE = ".sv_ai.csv"
FIELDS = ["Picture", "AIBox", "AISharpPct", "AIMeasured"]
COLUMNS = ["AIBox", "AISharpPct", "AIMeasured"]


def measured_by() -> str:
    """What made the measurement: a later model makes older rows recognisable."""
    from engine.ai_measure import _DET_MODEL
    from engine.picture_score import SCORE_VERSION
    return f"{_DET_MODEL}/{SCORE_VERSION}"


def row_of(p: dict, version: str) -> dict | None:
    """The saved row of one measured picture dict (engine.day_measure); None
    when the AI did not get to it."""
    if "box" not in p or p.get("ai_failed") or p.get("src") is None:
        return None
    from engine.handling import deriveUniquePictureName
    box = p.get("box")
    pct = p.get("sharp_pct")
    return {"Picture": deriveUniquePictureName(Path(p["src"]).name),
            "AIBox": " ".join(f"{v:.4f}" for v in box) if box else "",
            "AISharpPct": "" if pct is None or not box else f"{float(pct):.1f}",
            "AIMeasured": version}


def save(pics: list[dict]) -> int:
    """Save the measured pictures into their day folders' files; returns how
    many rows were written. A failure is logged, never raised: the AI's own
    work (the names, the colours) does not depend on it."""
    version = measured_by()
    by_day: dict[Path, dict] = {}
    for p in pics:
        if "card_raw" in p:                  # still on its card: a preview elsewhere
            continue
        row = row_of(p, version)
        if row:
            by_day.setdefault(Path(p["src"]).parent, {})[row["Picture"]] = row
    written = 0
    for day, rows in by_day.items():
        try:
            merged = load(day)
            merged.update(rows)
            _write(day / DAY_FILE, merged)
            written += len(rows)
        except OSError as e:
            logger.warning(f"The AI's measurements could not be saved in {day}: {e}")
    return written


def load(day) -> dict[str, dict]:
    """{picture name: row} of a day folder; {} when it has no file."""
    path = Path(day) / DAY_FILE
    if not path.is_file():
        return {}
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            return {r["Picture"]: r for r in csv.DictReader(fh, delimiter=";") if r.get("Picture")}
    except (OSError, csv.Error, KeyError) as e:
        logger.warning(f"The AI's measurements in {path} could not be read: {e}")
        return {}


def _write(path: Path, rows: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, delimiter=";")
        w.writeheader()
        w.writerows(rows[k] for k in sorted(rows))
    os.replace(tmp, path)


class DayFiles:
    """Reads each day folder's file once while a batch of pictures is updated."""

    def __init__(self):
        self._days: dict[str, dict] = {}

    def row(self, directory: str, picture: str) -> dict | None:
        if not directory:
            return None
        if directory not in self._days:
            self._days[directory] = load(directory)
        return self._days[directory].get(picture)
