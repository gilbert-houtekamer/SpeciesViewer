"""AI points — what the AI's view of a picture adds to its score (Rate).

ONE JOB: turn the AI measurement saved with a picture into 0–14 points.
No Qt, no files: a row in, a number out (docs/plans/ai_rating_points_plan.md).

  size       0–9   the animal's share of the camera frame, f = max(box width,
                   box height) as fractions of the frame: 10 × f up to 90 %
                   (9 points); above 90 % one point less per 1.5 % more, so a
                   frame filled to its edges gives about 2 (cut off or cramped:
                   the owl or elephant that does not fit). Tuned on the
                   Madagascar trip, 2026-12-26.
  sharpness  0–5   5 × the sharpness percentile on the animal (against your
                   own pictures from the same camera)
  neutral    7     not measured, or not an animal: a plant or a fungus (its
                   Kingdom known and not Animalia) is never ranked by the AI
  no animal  3     an animal (or a picture not named yet) where the finder saw
                   nothing: most likely a below-average picture (hidden, blurred,
                   too small), and a miss should not beat a found dragonfly
                   (median 6 on the master's first 500; Gilbert, 2026-12-26)

INVARIANT: never more than 14, so the AI orders pictures WITHIN a star level
(a star is 15 points) and never lifts one past a picture with a star more.
The row's columns: AIBox ("x0 y0 x1 y1", fractions of the upright frame,
empty = no animal), AISharpPct (0–100), AIMeasured (model/version, empty =
never measured).
"""
from __future__ import annotations

MAX_POINTS = 14
NEUTRAL = 7
NO_ANIMAL = 3
SIZE_FULL_AT = 0.90         # 9 points at 90 % of the frame …
SIZE_PENALTY_STEP = 0.015   # … then one point less per 1.5 % more
SHARP_MAX = 5
SHARP_UNKNOWN = 2.5         # an animal found, but no yardstick to judge its sharpness


def _box(text) -> tuple | None:
    try:
        x0, y0, x1, y1 = (float(v) for v in str(text).split())
    except (TypeError, ValueError):
        return None
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        return None
    return x0, y0, x1, y1


def size_points(share: float) -> float:
    """0–9 for the animal's share of the frame along its longer side."""
    share = max(0.0, min(1.0, share))
    if share <= SIZE_FULL_AT:
        return 10.0 * share
    return 10.0 * SIZE_FULL_AT - (share - SIZE_FULL_AT) / SIZE_PENALTY_STEP


def sharp_points(pct) -> float:
    """0–5 for the sharpness percentile; the middle when it is unknown."""
    try:
        pct = float(pct)
    except (TypeError, ValueError):
        return SHARP_UNKNOWN
    return SHARP_MAX * max(0.0, min(100.0, pct)) / 100.0


def ai_points(row: dict) -> int:
    """The AI's points for one picture row (0–14)."""
    if not str(row.get("AIMeasured", "") or "").strip():
        return NEUTRAL
    kingdom = str(row.get("Kingdom", "") or "").strip().lower()
    if kingdom and kingdom != "animalia":
        return NEUTRAL                       # plants and fungi: the AI does not rank them
    box = _box(row.get("AIBox", ""))
    if box is None:
        return NO_ANIMAL
    x0, y0, x1, y1 = box
    share = max(x1 - x0, y1 - y0)
    points = size_points(share) + sharp_points(row.get("AISharpPct"))
    return int(max(0.0, min(MAX_POINTS, points)) + 0.5)      # 6.5 -> 7, not to even
