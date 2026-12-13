"""AF point — where the camera says it focused (OM System ORF, Nikon NEF,
Canon CR2/CR3, Sony ARW).

ONE JOB: read the camera's selected AF point and its subject-detection state for
a batch of pictures, as a box in fractions of the UPRIGHT frame. Read-only.

INVARIANT: a picture without a usable AF record gets None — never a guess.

  - OM System / Olympus ORF: `AFPointSelected` is a position (it moves with
    subject tracking; `AFAreas` is the fixed target frame — useless), and
    `AISubjectTrackingMode` says whether the camera found a subject. Exact.
  - Nikon NEF (D7100, D7500, D500): only the NAME of the point in the AF grid
    (`PrimaryAFPoint` "D6"; the D500 also `AFPointsInFocus`). NIKON_GRIDS
    places the grid on the frame: the centre point in the middle of the frame,
    the spacing MEASURED from the master (the median sharpest spot of ~1600
    pictures per named point, 2026-11-22) — so the position is an ESTIMATE
    (`estimated`), and the true spacing is probably a little wider. The D90's
    11 named points were too noisy to place; it is left out.
  - Canon CR2 / CR3: the EXACT areas — `AFAreaX/YPositions` in pixels from
    the frame centre, `AFAreaWidths/Heights`, on an `AFImageWidth/Height`
    frame — and `AFPointsInFocus`, which exiftool turns into the point
    numbers ("33,34") from Canon's bitmask. Y points UP:
    measured 2026-12-13 on off-centre R5 / R5 II / R7 files, where Y-up lands
    on the sharp subject and Y-down on blur. DSLRs list every point of their
    grid; the mirrorless bodies list one area that follows the subject.
  - Sony ARW: `FocusLocation` "W H x y" — the focus area's centre on a W×H
    frame, Y DOWN (measured 2026-12-13 on Ralph's A1 II / A7C II / A7R V /
    A7 V files: 4–10× sharper there than with Y up) — and `FocusFrameSize`
    "w h flag", the area's size. Flag 0 means the camera kept no AF area
    (manual focus, the landscapes: the centre default); shown all the same,
    as `no_area` — his call (2026-12-13): a weird point is still worth seeing,
    and the legend says what it is. `FocalPlaneAFPointLocation*`
    (the phase-detect points used) is NOT drawn: on the A7C II its grid did
    not land on the subject, and a wrong box is worse than none.

Shown, not counted: in the OM-1 pictures the AF point often sits on a twig or
in the sky beside the bird, so it is drawn for you to judge, while the score
looks at the sharpest tiles (2026-11-22).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

_BOX = re.compile(r"\((\d+),(\d+)\)-\((\d+),(\d+)\)")
_PCT = re.compile(r"\((\d+)%,(\d+)%\)")


def _upright(box, orientation):
    """AF coordinates are on the sensor (landscape); the preview is turned upright."""
    x0, y0, x1, y1 = box
    if orientation == 6:                     # turned 90 degrees clockwise to view
        return (1 - y1, x0, 1 - y0, x1)
    if orientation == 8:                     # turned 270 degrees clockwise
        return (y0, 1 - x1, y1, 1 - x0)
    if orientation == 3:
        return (1 - x1, 1 - y1, 1 - x0, 1 - y0)
    return box


# model -> (centre column, centre row (0 = A), column step, row step) as
# fractions of the frame width / height.
NIKON_GRIDS = {
    "NIKON D7100": (6, 2, 0.040, 0.062),      # 51 points, A–E × 1–11, centre C6
    "NIKON D7500": (6, 2, 0.040, 0.062),      # same module; too few pictures to measure
    "NIKON D500": (9, 4, 0.030, 0.037),       # 153 points, A–I × 1–17, centre E9
}
_NAMED = re.compile(r"([A-I])(\d{1,2})")


def nikon_box(model: str, name: str):
    """The estimated box of a named Nikon AF point (sensor frame), or None."""
    grid = NIKON_GRIDS.get((model or "").strip())
    m = _NAMED.fullmatch((name or "").split(" (")[0].strip())
    if grid is None or m is None:
        return None
    c0, r0, dx, dy = grid
    x = 0.5 + (int(m.group(2)) - c0) * dx
    y = 0.5 + (ord(m.group(1)) - ord("A") - r0) * dy
    return (x - dx * 0.45, y - dy * 0.45, x + dx * 0.45, y + dy * 0.45)


def _ints(v) -> list[int]:
    try:
        return [int(float(x)) for x in str(v if v is not None else "").split()]
    except ValueError:
        return []


def canon_boxes(row: dict) -> list:
    """The in-focus AF areas of a Canon row as boxes (sensor frame, fractions),
    in the camera's order; [] when the file has no usable AF record. Falls back
    to the SELECTED points when none is marked in focus, but not when that is
    the whole grid (the 7D Mark II in zone mode lists all 65): no answer."""
    try:
        W, H = int(row.get("AFImageWidth") or 0), int(row.get("AFImageHeight") or 0)
    except (TypeError, ValueError):
        return []
    xs, ys = _ints(row.get("AFAreaXPositions")), _ints(row.get("AFAreaYPositions"))
    ws, hs = _ints(row.get("AFAreaWidths")), _ints(row.get("AFAreaHeights"))
    if not (W and H and xs and len(xs) == len(ys) == len(ws) == len(hs)):
        return []
    usable = [i for i in range(len(xs)) if ws[i] > 0 and hs[i] > 0]
    points = []
    for tag in ("AFPointsInFocus", "AFPointsSelected"):
        v = row.get(tag)                       # point 0 comes as the number 0
        listed = [int(n) for n in re.findall(r"\d+", "" if v is None else str(v))]
        points = [i for i in listed if i in usable]
        if points and not (tag == "AFPointsSelected" and len(points) == len(usable) > 1):
            break
        points = []
    out = []
    for i in points:
        cx, cy = W / 2 + xs[i], H / 2 - ys[i]          # Y points up
        out.append((max(0.0, (cx - ws[i] / 2) / W), max(0.0, (cy - hs[i] / 2) / H),
                    min(1.0, (cx + ws[i] / 2) / W), min(1.0, (cy + hs[i] / 2) / H)))
    return out


def sony_no_area(row: dict) -> bool:
    """The camera kept no AF area (FocusFrameSize flag 0)."""
    size = _ints(row.get("FocusFrameSize"))
    return len(size) >= 3 and size[2] == 0


def sony_box(row: dict):
    """The focus area of a Sony row (sensor frame, fractions), or None. Also
    with no AF area (sony_no_area): then where the camera says it was."""
    loc = _ints(row.get("FocusLocation"))
    if len(loc) != 4 or not loc[0] or not loc[1]:
        return None
    W, H, x, y = loc
    size = _ints(row.get("FocusFrameSize"))
    w, h = (size[0], size[1]) if len(size) >= 2 and size[0] and size[1] \
        else (W * 0.03, W * 0.03)      # older bodies give only the centre
    return (max(0.0, (x - w / 2) / W), max(0.0, (y - h / 2) / H),
            min(1.0, (x + w / 2) / W), min(1.0, (y + h / 2) / H))


def _key(p) -> str:
    return os.path.normcase(os.path.normpath(str(p)))


def parse_info(row: dict) -> dict:
    """Everything about the AF point of one exiftool -j row: box (upright
    frame) | None, found (subject detected) | None, in_focus [boxes] (D500),
    name (the camera's name for the point), estimated (a Nikon grid guess)."""
    model = str(row.get("Model", ""))
    orient = 1
    try:
        orient = int(row.get("Orientation") or 1)
    except (TypeError, ValueError):
        pass
    if model in NIKON_GRIDS:
        name = str(row.get("PrimaryAFPoint", "")).split(" (")[0].strip()
        box = nikon_box(model, name)
        focus = []
        for n in re.split(r"[,\s]+", str(row.get("AFPointsInFocus", ""))):
            b = nikon_box(model, n)
            if b and n != name:
                focus.append(_upright(b, orient))
        return {"box": _upright(box, orient) if box else None, "found": None,
                "in_focus": focus, "name": name if box else "", "estimated": True,
                "model": model}
    if model.startswith("Canon"):
        boxes = [_upright(b, orient) for b in canon_boxes(row)]
        return {"box": boxes[0] if boxes else None, "found": None,
                "in_focus": boxes[1:], "name": "", "estimated": False, "model": model}
    if str(row.get("Make", "")).upper().startswith("SONY"):
        box = sony_box(row)
        mode = f"{row.get('AFAreaMode', '')} {row.get('AFTracking', '')}"
        found = True if box and re.search(r"Eye|Face|Animal|Bird", mode) else None
        no_area = bool(box) and sony_no_area(row)
        if no_area:
            found = None
        return {"box": _upright(box, orient) if box else None, "found": found,
                "in_focus": [], "name": "", "estimated": False, "model": model,
                "no_area": no_area}
    box, found = parse(row)
    return {"box": box, "found": found, "in_focus": [], "name": "", "estimated": False,
            "model": model}


def parse(row: dict):
    """(box | None, found | None) from one exiftool -j row (OM System)."""
    box = None
    m = _PCT.search(str(row.get("AFPointSelected", "")))
    if m:
        x, y = int(m.group(1)) / 100, int(m.group(2)) / 100
        box = (x - 0.02, y - 0.02, x + 0.02, y + 0.02)
    else:
        boxes = [tuple(int(v) / 255 for v in b)
                 for b in _BOX.findall(str(row.get("AFAreas", "")))]
        if boxes:
            box = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                   max(b[2] for b in boxes), max(b[3] for b in boxes))
    if box:
        try:
            box = _upright(box, int(row.get("Orientation") or 1))
        except (TypeError, ValueError):
            pass
    track = str(row.get("AISubjectTrackingMode", ""))
    return box, (("Object Found" in track) if track else None)


_AF_RAWS = (".orf", ".nef", ".cr2", ".cr3", ".arw")


def read(paths) -> dict[str, dict]:
    """{normalised path: parse_info(...)} for the ORFs, NEFs, CR2/CR3s and ARWs among `paths`,
    in ONE batched exiftool run. Other files are left out."""
    from engine.exif_writer import run_exiftool_files_parallel
    raws = [Path(p) for p in paths if str(p).lower().endswith(_AF_RAWS)]
    if not raws:
        return {}
    out = {}
    res = run_exiftool_files_parallel(
        ["-j", "-Model", "-AFAreas", "-AFPointSelected", "-AISubjectTrackingMode",
         "-PrimaryAFPoint", "-AFPointsInFocus", "-Orientation#", "-ImageWidth#",
         "-ImageHeight#",
         # Canon: the numbers, not exiftool's words (# = as stored)
         "-AFImageWidth#", "-AFImageHeight#", "-AFAreaXPositions#",
         "-AFAreaYPositions#", "-AFAreaWidths#", "-AFAreaHeights#",
         "-AFPointsSelected",
         # Sony
         "-Make", "-FocusLocation#", "-FocusFrameSize#", "-AFAreaMode",
         "-AFTracking"], raws)
    for cp in res:
        try:
            rows = json.loads(cp.stdout or "[]")
        except ValueError:
            continue
        for r in rows:
            info = parse_info(r)
            try:      # the picture's own size (the sensor), for the animal's size in px
                info["native"] = max(int(r.get("ImageWidth") or 0), int(r.get("ImageHeight") or 0))
            except (TypeError, ValueError):
                info["native"] = 0
            out[_key(r.get("SourceFile", ""))] = info
    return out


def lookup(found: dict, path) -> tuple:
    """(box, found) — what the score tool uses."""
    info = found.get(_key(path))
    return (info["box"], info["found"]) if info else (None, None)


def lookup_info(found: dict, path) -> dict:
    return found.get(_key(path)) or {"box": None, "found": None, "in_focus": [],
                                     "name": "", "estimated": False, "model": "",
                                     "native": 0}
