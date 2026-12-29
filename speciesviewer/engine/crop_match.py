"""Where in the RAW a JPG was cut from, found by looking at the pictures.

ONE JOB: give the crop of each JPG as it lies in the whole frame. A JPG does not
say reliably how it was cropped, and the sidecar knows only the crop of today,
so the JPG itself is looked up in the RAW's preview.

INVARIANT: no answer rather than a wrong one. Below SURE there is no crop.
"""
from engine.crop_geometry import cut_pil, same

# Measured on 24 photos, 2026-12-29: wrong places scored 0.85 at most, nearly all
# of them for a crop of 4 % of the frame's width.
SURE = 0.86         # how alike (1 = the same) a JPG and its place in the RAW must be
SMALLEST = 0.06     # narrower than this part of the frame: too little to go by
WHOLE = 0.97        # wider and higher than this part of the frame: not cropped
_COARSE, _FINE = 400, 1200


def _grey(im, longest: int):
    import numpy as np
    from PIL import Image
    f = longest / max(im.size)
    size = (max(8, round(im.size[0] * f)), max(8, round(im.size[1] * f)))
    return np.asarray(im.convert("L").resize(size, Image.Resampling.BOX))


def _best(frame, jpg, widths, ratio, part=None):
    """(match, x, y, width, height) of the JPG in `frame`, tried at each width.
    `part`: (x, y, w, h), the only place to look."""
    import cv2
    x0, y0, pw, ph = part or (0, 0, frame.shape[1], frame.shape[0])
    look = frame[y0:y0 + ph, x0:x0 + pw]
    best = (0.0, 0, 0, 0, 0)
    for w in widths:
        h = round(w * ratio)
        if w < 12 or h < 12 or w > look.shape[1] or h > look.shape[0]:
            continue
        small = cv2.resize(jpg, (w, h), interpolation=cv2.INTER_AREA)
        if small.std() < 2:                    # an even grey fits everywhere
            continue
        _, score, _, (x, y) = cv2.minMaxLoc(
            cv2.matchTemplate(look, small, cv2.TM_CCOEFF_NORMED))
        if score > best[0]:
            best = (float(score), x0 + x, y0 + y, w, h)
    return best


def _likeness(a, b) -> float:
    import cv2
    b = cv2.resize(b, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)
    return float(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0][0])


def find_crop(jpg, frame, now=None) -> dict | None:
    """The crop of a JPG in the whole frame (both Pillow images, upright); {} when
    the JPG shows the whole frame, None when it was not found. `now`: the crop in
    the sidecar, used as it is (with its angle) when the JPG has that crop."""
    ratio = jpg.size[1] / jpg.size[0]
    template = _grey(jpg, 600)
    coarse = _grey(frame, _COARSE)
    top = min(coarse.shape[1], int(coarse.shape[0] / ratio))
    widths, w = [top], float(top)
    while w > 16:                              # 3 % steps: small enough to be recognised
        w /= 1.03
        widths.append(round(w))
    score, x, y, w, h = _best(coarse, template, sorted(set(widths)), ratio)

    fine = _grey(frame, _FINE)
    if score < 0.65:
        score = 0.0
    else:                                      # again, around that place, in more detail
        f = fine.shape[1] / coarse.shape[1]
        margin = max(12, round(w * f * 0.06))
        x0, y0 = max(0, round(x * f) - margin), max(0, round(y * f) - margin)
        part = (x0, y0, min(fine.shape[1] - x0, round(w * f) + 2 * margin),
                min(fine.shape[0] - y0, round(h * f) + 2 * margin))
        mid = round(w * f)
        reach = max(4, round(mid * 0.05))
        score, x, y, w, h = _best(fine, template,
                                  range(mid - reach, mid + reach + 1, max(1, reach // 12)),
                                  ratio, part)
    if now:
        cut = cut_pil(frame, now)
        if abs(cut.size[1] / cut.size[0] / ratio - 1) < 0.03:
            as_now = _likeness(_grey(cut, 300), template)
            if as_now >= SURE and as_now >= score - 0.03:
                return dict(now)
    fh, fw = fine.shape
    if score < SURE or w < SMALLEST * fw:
        return None
    if w >= WHOLE * fw and h >= WHOLE * fh:
        return {}
    return {"left": x / fw, "top": y / fh, "width": w / fw, "height": h / fh}


def group(crops: dict) -> list:
    """[(crop, [names])]: JPGs with (nearly) the same crop together, in the order
    given. JPGs that are not cropped, or not found, are left out."""
    out = []
    for name, crop in crops.items():
        if not crop:
            continue
        for known, names in out:
            if same(known, crop, tol=0.012, angle_tol=0.5):
                names.append(name)
                break
        else:
            out.append((crop, [name]))
    return out
