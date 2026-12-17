"""The crop a camera maker's own program kept INSIDE the RAW (Canon DPP, Sony Edit).

ONE JOB: read that crop and say it the way SpeciesViewer does — fractions
{left, top, width, height}, with an angle for a turned picture — and hand it to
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
    (7D Mark II, +0.6 degrees, centre within 4 pixels). That is also how we keep
    a turned crop (engine.crop_geometry), so it is taken over as it is.
  * A vertical picture: the canvas is the UPRIGHT picture, while
    CropOriginalWidth/Height stay the sensor's (R5 Mark II, Orientation 8,
    Rotation 270, turned 27.58 degrees: centre within 2 pixels).
Not measured, so left alone: a picture rotated by hand in DPP (its Rotation is
not the camera's) and the recipe of the old DPP 3 (CanonVRD).

Sony's Edit (Imaging Edge Desktop, measured 2026-12-16 on Edit 4.1, A1 II and A9 III):
  * Save (not Output) adds a SonyIDC block with one Version per save; CurrentVersion
    names the one that counts. Its CropArea is left, top, right, bottom in pixels of
    the full picture (DefaultCropSize).
  * It also REPLACES the built-in JPG by the cropped picture, so cutting that one
    would cut twice. gui.preview_extract therefore decodes the RAW for such a file.
    Where that is impossible (LibRaw does not know the A7 V) the crop is left alone:
    the picture shows as Edit cropped it, and we have no full frame to place it on.
  * A vertical picture: the CropArea stays on the sensor's frame, lying on its side
    (A7 III, Orientation 8, 2026-12-17: matches the rectangle in Edit to 0.1 %).
Not measured, so left alone: Edit's inclination correction.
"""

import json
import logging
from collections import namedtuple
from pathlib import Path

from engine.crop_geometry import angle_of, from_adobe, same, with_angle

logger = logging.getLogger("speciesviewer")

# state: "crop" (crop is set) · "none" · "rotated" · "old" (both: a crop we cannot
# place yet) · "closed" (this computer cannot decode the RAW, see Sony above) ·
# "unread" (no answer for this file)
Found = namedtuple("Found", "state crop turned", defaults=(None, False))

SONY_TAGS = ["-SonyIDC:CurrentVersion", "-Cropping", "-CropArea",
             "-InclinationCorrection", "-SubIFD:DefaultCropSize", "-IFD0:Orientation"]
_TAGS = ["-CanonDR4:Crop*", "-CanonDR4:Rotation", "-CanonVRD:CropActive", *SONY_TAGS]

# The camera's Orientation as DPP's Rotation.
_ROTATION = {1: 0, 3: 180, 6: 90, 8: 270}


def may_hold_crop(path) -> bool:
    """Is this a file whose maker's program keeps its crop inside it?"""
    ext = Path(str(path)).suffix.lower()
    return ext.startswith(".cr") or ext == ".arw"


def _sony_crop(d: dict) -> Found:
    g = lambda name: d.get(f"Version{d['SonyIDC:CurrentVersion']}:{name}")
    try:
        l, t, r, b = (float(v) for v in str(g("CropArea")).split())
        w, h = (float(v) for v in str(d["SubIFD:DefaultCropSize"]).split())
    except (KeyError, ValueError):
        return Found("none")
    if not g("Cropping") or not (0 <= l < r <= w + 2 and 0 <= t < b <= h + 2):
        return Found("none")
    orientation = d.get("IFD0:Orientation", 1)
    if orientation not in _ROTATION or g("InclinationCorrection"):
        return Found("rotated")
    up_w, up_h = (h, w) if orientation in (6, 8) else (w, h)
    crop = from_adobe(l / w, t / h, min(r, w) / w, min(b, h) / h, 0, up_w, up_h, orientation)
    return Found("crop", crop) if _cuts(crop) else Found("none")


def can_decode(path) -> bool:
    """Can this computer show the full frame of a RAW without its built-in JPG?"""
    import sys
    if sys.platform == "darwin":
        return True
    try:
        import rawpy
        with rawpy.imread(str(path)):
            return True
    except Exception as e:
        logger.debug(f"{Path(str(path)).name} cannot be decoded: {e}")
        return False


def crop_from_tags(d: dict) -> Found:
    """`d`: one ExifTool row read with -n -G1."""
    if "SonyIDC:CurrentVersion" in d:
        return _sony_crop(d)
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
    w, h = min(w, canvas_w - x), min(h, canvas_h - y)
    crop = with_angle({"left": x / canvas_w, "top": y / canvas_h,
                       "width": w / canvas_w, "height": h / canvas_h}, angle)
    return Found("crop", crop, bool(angle_of(crop))) if _cuts(crop) else Found("none")


def _cuts(crop) -> bool:
    """False for no crop, and for one that holds the whole picture — which is what
    the crop tool leaves behind when you draw it back to the edges."""
    return bool(crop) and bool(crop["width"] < 0.995 or crop["height"] < 0.995
                               or angle_of(crop))


def same_crop(a, b) -> bool:
    return same(a, b, 0.002, 0.05)


def own_crop(raw_path):
    """The crop the picture has now, as the viewers read it, or None. Raises when a
    sidecar cannot be read."""
    from engine.sidecarlib import current_edits
    crop = current_edits(raw_path, strict=True)["crop"]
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
    out = {f: crop_from_tags(rows[key(f)]) if key(f) in rows else Found("unread")
           for f in files}
    for f, found in out.items():
        if found.state == "crop" and f.lower().endswith(".arw") and not can_decode(f):
            out[f] = Found("closed")
    return out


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
        log.info(f"Took over the crop made in the camera maker's program for {done} picture(s).")
    left = sum(f.state in ("rotated", "old", "closed") for f in found.values())
    if left:
        log.info(f"{left} picture(s) have a crop from the camera maker's program that "
                 f"SpeciesViewer cannot take over. Select them in the culling viewer and "
                 f"choose Get crop from the RAW file to see why.")
    return done
