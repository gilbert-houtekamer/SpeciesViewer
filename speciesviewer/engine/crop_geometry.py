"""Where a crop lies when the picture is turned as well (horizon correction).

ONE JOB: the arithmetic between a picture, the angle it is turned by, and the crop
cut from it. No files, no Qt.

A crop is {left, top, width, height}, fractions of the upright picture, plus an
optional "angle": degrees the picture is turned, clockwise positive. A straight crop
has no "angle" key and means what it always meant.

INVARIANT: for a turned crop the fractions are of the CANVAS, the box that just holds
the turned picture (W cos + H sin by H cos + W sin). PhotoLab's .dop and Canon's DPP
both store it so. Measured on their own JPGs, 2026-12-16/17: centre within 5 pixels.

Lightroom stores something else, in the .xmp: the top left and bottom right corner of
the turned rectangle, as places in the picture BEFORE turning and before the camera's
own rotation, with the angle the other way round. Measured on two turned and one
vertical export of 2016: the same centre to within 2 pixels. See to_adobe / from_adobe.
"""

import math

KEYS = ("left", "top", "width", "height")


def angle_of(crop) -> float:
    """Degrees clockwise; 0.0 for a straight crop or none."""
    return float((crop or {}).get("angle") or 0.0)


def with_angle(crop: dict, angle: float) -> dict:
    """The same rectangle under `angle`; no "angle" key when it is nothing."""
    out = {k: crop[k] for k in KEYS}
    if abs(angle or 0.0) >= 0.005:
        out["angle"] = angle
    return out


def same(a, b, tol: float = 1e-4, angle_tol: float = 0.01) -> bool:
    if not a or not b:
        return not a and not b
    return (all(abs(float(a[k]) - float(b[k])) <= tol for k in KEYS)
            and abs(angle_of(a) - angle_of(b)) <= angle_tol)


def canvas(w: float, h: float, angle: float) -> tuple[float, float]:
    """The size of the box that just holds a w x h picture turned by `angle`."""
    a = math.radians(angle)
    c, s = abs(math.cos(a)), abs(math.sin(a))
    return w * c + h * s, h * c + w * s


def turn(dx: float, dy: float, angle: float) -> tuple[float, float]:
    """A step in the picture -> the same step on the canvas. With -angle: back."""
    a = math.radians(angle)
    return (dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a))


def in_picture(crop: dict, w: float, h: float) -> tuple[float, float, float, float]:
    """(centre x, centre y, width, height) of the crop in pixels of a w x h picture;
    the centre as a place in the picture before turning."""
    a = angle_of(crop)
    cw, ch = canvas(w, h, a)
    dx, dy = turn((crop["left"] + crop["width"] / 2 - 0.5) * cw,
                  (crop["top"] + crop["height"] / 2 - 0.5) * ch, -a)
    return w / 2 + dx, h / 2 + dy, crop["width"] * cw, crop["height"] * ch


def from_picture(cx, cy, cw, ch, w: float, h: float, angle: float) -> dict:
    """The reverse of in_picture."""
    full_w, full_h = canvas(w, h, angle)
    dx, dy = turn(cx - w / 2, cy - h / 2, angle)
    return with_angle({"left": 0.5 + (dx - cw / 2) / full_w,
                       "top": 0.5 + (dy - ch / 2) / full_h,
                       "width": cw / full_w, "height": ch / full_h}, angle)


def pixel_size(crop: dict, w: int, h: int) -> tuple[int, int]:
    """The crop's size in pixels of a w x h picture."""
    cw, ch = canvas(w, h, angle_of(crop))
    return round(crop["width"] * cw), round(crop["height"] * ch)


def half_reach(cw: float, ch: float, angle: float) -> tuple[float, float]:
    """How far a cw x ch crop reaches left/right and up/down of its centre, seen in
    the picture: it lies inside the picture when its centre stays this far from the
    edges."""
    w, h = canvas(cw, ch, angle)
    return w / 2, h / 2


def fit_inside(cx, cy, cw, ch, w: float, h: float, angle: float):
    """The crop made small enough, and moved, to hold no empty corner."""
    rx, ry = half_reach(cw, ch, angle)
    if rx <= 0 or ry <= 0:
        return cx, cy, cw, ch
    f = min(1.0, w / (2 * rx), h / (2 * ry))
    rx, ry = rx * f, ry * f
    return (min(max(cx, rx), w - rx), min(max(cy, ry), h - ry), cw * f, ch * f)


# ── Lightroom's way (crs:Crop… in the .xmp) ──────────────────────────────────
# Upright <-> as the sensor has it, for fractions x, y; by EXIF Orientation.
_TO_SENSOR = {3: lambda x, y: (1 - x, 1 - y),
              6: lambda x, y: (y, 1 - x),
              8: lambda x, y: (1 - y, x)}
_TO_UPRIGHT = {3: lambda x, y: (1 - x, 1 - y),
               6: lambda x, y: (1 - y, x),
               8: lambda x, y: (y, 1 - x)}
_SAME = lambda x, y: (x, y)
# The corner that is top left on the sensor, seen on the upright crop, as signs.
_CORNER = {3: (1, 1), 6: (1, -1), 8: (-1, 1)}


def to_adobe(crop: dict, w: float, h: float, orientation: int = 1) -> dict:
    """{left, top, right, bottom, angle} for a turned crop of an upright w x h
    picture."""
    a = angle_of(crop)
    cx, cy, cw, ch = in_picture(crop, w, h)
    sx, sy = _CORNER.get(orientation, (-1, -1))
    place = _TO_SENSOR.get(orientation, _SAME)
    dx, dy = turn(sx * cw / 2, sy * ch / 2, -a)
    left, top = place((cx + dx) / w, (cy + dy) / h)
    right, bottom = place((cx - dx) / w, (cy - dy) / h)
    return {"left": left, "top": top, "right": right, "bottom": bottom, "angle": -a}


def from_adobe(left, top, right, bottom, adobe_angle,
               w: float, h: float, orientation: int = 1):
    """The reverse of to_adobe; None when the corners make no rectangle."""
    place = _TO_UPRIGHT.get(orientation, _SAME)
    (x1, y1), (x2, y2) = place(left, top), place(right, bottom)
    a = -adobe_angle
    cw, ch = turn((x2 - x1) * w, (y2 - y1) * h, a)
    sx, sy = _CORNER.get(orientation, (-1, -1))
    cw, ch = -sx * cw, -sy * ch
    if cw <= 0 or ch <= 0:
        return None
    return from_picture((x1 + x2) / 2 * w, (y1 + y2) / 2 * h, cw, ch, w, h, a)


# ── cutting a picture ────────────────────────────────────────────────────────
def cut_pil(im, crop):
    """A Pillow image turned and cut; `im` itself when there is no crop."""
    if not crop:
        return im
    w, h = im.size
    a = angle_of(crop)
    if not a:
        x = max(0, min(w - 1, round(crop.get("left", 0.0) * w)))
        y = max(0, min(h - 1, round(crop.get("top", 0.0) * h)))
        cw = max(1, min(w - x, round(crop.get("width", 1.0) * w)))
        ch = max(1, min(h - y, round(crop.get("height", 1.0) * h)))
        return im.crop((x, y, x + cw, y + ch))
    from PIL import Image
    cx, cy, cw, ch = in_picture(crop, w, h)
    cw, ch = max(1, round(cw)), max(1, round(ch))
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return im.transform(
        (cw, ch), Image.Transform.AFFINE,
        (c, s, cx - cw / 2 * c - ch / 2 * s, -s, c, cy + cw / 2 * s - ch / 2 * c),
        resample=Image.Resampling.BICUBIC)
