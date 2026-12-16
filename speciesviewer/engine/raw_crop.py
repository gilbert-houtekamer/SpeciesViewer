"""The crop a camera maker's own program kept INSIDE the RAW (Canon DPP).

ONE JOB: read that crop and say it the way SpeciesViewer does — fractions
{left, top, width, height} of the upright picture — and hand it to
sidecarlib.suggest_crop for a picture that has no crop yet.

INVARIANTS
  * The RAW is only read, never written.
  * A crop that is there already (.xmp or .dop: ours, PhotoLab's, Lightroom's)
    always stays.
  * What was not measured is not guessed: it is counted and left alone.

Measured 2026-12-16 on DPP 4.22 and its own exported JPGs:
  * CanonDR4 CropX / CropY count from the top left, in full-size pixels
    (R7: the file says 2814,934; the JPG lies at 2816,936 +- 8).
  * A turned picture: the rectangle lies on the canvas AFTER turning
    (CropRotatedOriginalWidth/Height); a positive angle is clockwise
    (7D Mark II, +0.6 degrees, centre within 4 pixels). We place the crop where it
    was but do not turn it: no viewer here shows a turned crop, and how PhotoLab
    and Lightroom store one is untested.
  * A vertical picture: the canvas is the UPRIGHT picture, while
    CropOriginalWidth/Height stay the sensor's (R5 Mark II, Orientation 8,
    Rotation 270, turned 27.58 degrees: centre within 2 pixels).
Not measured, so left alone: a picture rotated by hand in DPP (its Rotation is
not the camera's) and the recipe of the old DPP 3 (CanonVRD).

Sony's Edit also keeps its crop in the ARW, but replaces the built-in JPG with a
cropped one. Reading only the crop would cut the picture twice; not done here yet.
"""

import json
import logging
import math
from collections import namedtuple
from pathlib import Path

logger = logging.getLogger("speciesviewer")

# state: "crop" (crop is set) · "none" · "rotated" · "old" (both: a crop we cannot
# place yet) · "unread" (no answer for this file)
Found = namedtuple("Found", "state crop turned", defaults=(None, False))

_TAGS = ["-CanonDR4:Crop*", "-CanonDR4:Rotation", "-CanonVRD:CropActive",
         "-IFD0:Orientation"]

# The camera's Orientation as DPP's Rotation.
_ROTATION = {1: 0, 3: 180, 6: 90, 8: 270}


def may_hold_crop(path) -> bool:
    """Is this a file whose maker's program keeps its crop inside it?"""
    return Path(str(path)).suffix.lower().startswith(".cr")


def crop_from_tags(d: dict) -> Found:
    """`d`: one ExifTool row read with -n -G1."""
    g = lambda name: d.get(f"CanonDR4:{name}")
    if not g("CropActive"):
        return Found("old" if d.get("CanonVRD:CropActive") else "none")
    rotation = g("Rotation") or 0
    if rotation != _ROTATION.get(d.get("IFD0:Orientation", 1)):
        return Found("rotated")
    try:
        x, y, w, h = (float(g(f"Crop{k}")) for k in ("X", "Y", "Width", "Height"))
        full_w, full_h = float(g("CropOriginalWidth")), float(g("CropOriginalHeight"))
        if rotation in (90, 270):
            full_w, full_h = full_h, full_w
        canvas_w = float(g("CropRotatedOriginalWidth") or full_w)
        canvas_h = float(g("CropRotatedOriginalHeight") or full_h)
        angle = float(g("CropRotation") or 0)
    except (TypeError, ValueError):
        return Found("none")
    if min(w, h, full_w, full_h) <= 0 or x < 0 or y < 0 \
            or x + w > canvas_w + 2 or y + h > canvas_h + 2:
        return Found("none")
    if abs(angle) > 45:             # 9999 = not set
        angle = 0.0
    # The centre, measured from the middle of the canvas, turned back.
    dx, dy, a = x + w / 2 - canvas_w / 2, y + h / 2 - canvas_h / 2, -math.radians(angle)
    cx = full_w / 2 + dx * math.cos(a) - dy * math.sin(a)
    cy = full_h / 2 + dx * math.sin(a) + dy * math.cos(a)
    w, h = min(w, full_w), min(h, full_h)
    left = min(max(cx - w / 2, 0), full_w - w)
    top = min(max(cy - h / 2, 0), full_h - h)
    crop = {"left": left / full_w, "top": top / full_h,
            "width": w / full_w, "height": h / full_h}
    return Found("crop", crop, bool(angle)) if _cuts(crop) else Found("none")


def _cuts(crop) -> bool:
    """False for no crop, and for one that holds the whole picture — which is what
    the crop tool leaves behind when you draw it back to the edges."""
    return bool(crop) and (crop["width"] < 0.995 or crop["height"] < 0.995)


def same_crop(a, b) -> bool:
    return all(abs(a[k] - b[k]) < 0.002 for k in ("left", "top", "width", "height"))


def own_crop(raw_path):
    """The crop the picture has now (.xmp first, else the .dop, as the viewers read
    it), or None."""
    from engine.sidecarlib import existing_xmp, read_dop_overrides, read_xmp_edits
    dop = Path(str(raw_path) + ".dop")
    xmp = existing_xmp(raw_path)
    crop = read_xmp_edits(xmp)["crop"] if xmp else None
    if crop is None and dop.exists():
        crop = read_dop_overrides(str(dop))["crop"]
    return crop if _cuts(crop) else None


def has_crop(raw_path) -> bool:
    """When a sidecar cannot be read the answer is yes: then nothing is written
    over it."""
    try:
        return own_crop(raw_path) is not None
    except Exception as e:
        logger.warning(f"Could not read the crop beside {Path(str(raw_path)).name}: {e}")
        return True


def read(paths) -> dict:
    """{str(path): Found} for the files that may hold a crop; others are left out."""
    from engine.exif_writer import run_exiftool_files_parallel
    files = [str(p) for p in paths if may_hold_crop(p)]
    if not files:
        return {}
    key = lambda p: Path(str(p)).as_posix().lower()
    rows = {}
    for cp in run_exiftool_files_parallel(["-j", "-n", "-G1", *_TAGS], files):
        try:
            for r in json.loads(cp.stdout or "[]"):
                rows[key(r.get("SourceFile", ""))] = r
        except ValueError:
            logger.warning("Could not read the crops of some RAW files")
    return {f: crop_from_tags(rows[key(f)]) if key(f) in rows else Found("unread")
            for f in files}


def fill_missing(raw_paths, log=logger) -> int:
    """Give each RAW without a crop the one inside it. Returns how many got one."""
    from engine.sidecarlib import suggest_crop
    found = read(p for p in raw_paths if may_hold_crop(p) and not has_crop(p))
    done = 0
    for path, f in found.items():
        if f.state == "crop":
            res = suggest_crop(path, f.crop)
            if res["xmp"] or res["dop"]:
                done += 1
            else:
                log.warning(f"The crop of {Path(path).name} could not be written.")
    if done:
        log.info(f"Took over the crop made in Canon's program for {done} picture(s).")
    left = sum(f.state in ("rotated", "old") for f in found.values())
    if left:
        log.info(f"{left} picture(s) have a crop from Canon's program that "
                 f"SpeciesViewer cannot read yet (rotated by hand in DPP, or made in DPP 3).")
    return done
