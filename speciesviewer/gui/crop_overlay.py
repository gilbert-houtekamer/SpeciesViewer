"""Interactive crop overlay for the large image viewer.

Drawn on top of the UNCROPPED frame, it lets the user rough out a crop the way
PhotoLab/Lightroom do — left-drag a rectangle, then drag it around or grab a
corner to resize — with the aspect ratio locked to the frame's own proportion
(so 4:3 bodies stay 4:3, 3:2 stay 3:2), or to a shape chosen in the CROP
section (gui.crop_panel), or free (aspect None). Enter applies (the host writes it to the
sidecars as a suggestion for PL/LR); Esc cancels.

The overlay is a transparent child sized to exactly cover the displayed pixmap,
so its own width/height ARE the frame — a crop rectangle maps to a normalised
{left,top,width,height} (0-1) by simple division.

Horizon correction: the host shows the picture turned, on the canvas that just holds
it (engine.crop_geometry), and tells the overlay with set_frame(). The rectangle stays
upright. INVARIANT: it never holds one of the empty corners; every change goes through
_place / _clamp_move / _rect_from_anchor, which see to that.
"""

import math

from PyQt6.QtCore import Qt, QRectF, QPointF, QTimer, pyqtSignal
from PyQt6.QtGui import QPainter, QColor, QPen, QFont
from PyQt6.QtWidgets import QWidget

from engine.crop_geometry import canvas, fit_inside, turn, with_angle

_HANDLE_HIT = 12    # px — how close to a corner counts as grabbing it
_MIN_FRAC = 0.05    # smallest crop, as a fraction of the frame

# Standard long-side sizes (RAW px) the crop can snap to, and the tolerance:
# accept a preset when the current long side is < preset × 1.05 (so a size just
# above a preset rounds DOWN to it), otherwise ceiling up to the next one.
_SIZE_PRESETS = (1000, 1200, 1500, 2000)
_SNAP_TOL = 1.05

# The hint line before / after a rectangle is drawn, when cropping.
LEVEL_HINT = ("Draw a line along the horizon, or along something upright  ·  "
              "Esc to cancel")
CROP_HINTS = ("Drag to draw a crop  ·  Esc to cancel",
              "Enter to apply  ·  Esc to cancel")


def _snap_target(long_px: int):
    """The standard size the given long side snaps to, or None if it's larger
    than the biggest preset's tolerance (nothing to round up to)."""
    for p in _SIZE_PRESETS:
        if long_px < p * _SNAP_TOL:
            return p
    return None


# Common photographic aspect ratios (long/short). Sensors sit a hair off these
# (OM-1: 5220×3912 = 1.3344, not 1.3333), so locking the crop to the exact sensor
# ratio yields ugly short sides like 1200×899. Snapping to the nominal ratio gives
# the round numbers a 4:3 / 3:2 crop "should" have.
_COMMON_RATIOS = (4 / 3, 5 / 4, 3 / 2, 16 / 10, 16 / 9, 1 / 1)


def nominal_aspect(w: int, h: int):
    """The width/height aspect to lock the crop to: the nearest common ratio when
    the frame is within 2% of one (almost always), else the frame's exact ratio.
    Orientation preserved. None when dimensions are unknown."""
    if not w or not h:
        return None
    landscape = w >= h
    r = (w / h) if landscape else (h / w)   # long/short, ≥ 1
    best = min(_COMMON_RATIOS, key=lambda c: abs(c - r))
    if abs(best - r) / r > 0.02:
        best = r
    return best if landscape else 1.0 / best


class CropOverlay(QWidget):
    committed = pyqtSignal(dict)   # normalised {left,top,width,height}
    cancelled = pyqtSignal()
    changed = pyqtSignal()         # the rectangle moved, resized or was redrawn
    released = pyqtSignal()        # a drag on the picture ended
    levelled = pyqtSignal(float)   # a line was drawn: turn this many degrees MORE
    level_ended = pyqtSignal()     # drawing that line is over (also when cancelled)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._aspect = 3.0 / 2.0        # w/h; None = free; set via set_aspect
        self._full_w = 0                # full-frame pixel size, for the size readout
        self._full_h = 0
        self._rect: QRectF | None = None  # crop in widget (pixel) coords
        self._mode = None               # 'new'|'move'|'nw'|'ne'|'sw'|'se'
        self._anchor = QPointF()        # fixed point during a drag
        self._move_off = QPointF()      # cursor→rect offset while moving
        self._angle = 0.0               # degrees the picture shown is turned
        self._ratio = 0.0               # width / height of the picture before turning
        self._kept = None               # the crop as you last left it (see set_frame)
        self._largest = False           # it is still the largest one, untouched
        self._line = None               # (start, end) while drawing the horizon
        self._flash_msg = ""            # transient note shown in the hint line
        # The hint line before / after a rectangle is drawn (the host may reword
        # it: the large view's "AI: name a part" uses this overlay too).
        self.hints = CROP_HINTS

    # ── the picture under it ─────────────────────────────────────────────────
    def _picture(self) -> tuple[float, float]:
        """The unturned picture's size in widget pixels."""
        w, h = float(self.width()), float(self.height())
        if not self._angle or not self._ratio:
            return w, h
        kw, _ = canvas(self._ratio, 1.0, self._angle)
        ph = w / kw
        return ph * self._ratio, ph

    def _to_picture(self, p: QPointF) -> tuple[float, float]:
        pw, ph = self._picture()
        dx, dy = turn(p.x() - self.width() / 2, p.y() - self.height() / 2, -self._angle)
        return pw / 2 + dx, ph / 2 + dy

    def _to_canvas(self, x: float, y: float) -> QPointF:
        pw, ph = self._picture()
        dx, dy = turn(x - pw / 2, y - ph / 2, self._angle)
        return QPointF(self.width() / 2 + dx, self.height() / 2 + dy)

    def angle(self) -> float:
        return self._angle

    def set_frame(self, x: int, y: int, w: int, h: int, angle: float, ratio: float):
        """Lie over the shown pixmap: the picture (width/height `ratio`) turned by
        `angle`. The crop keeps its place in the picture and its size. While you turn,
        that is each time worked out from the crop as you left it: turning far and back
        gives it back, instead of the smaller one that fitted on the way."""
        turned = abs(angle - self._angle) > 1e-6
        if not turned and not self._angle:
            prev = self.normalized() if self.has_crop() else None
            self._ratio = ratio
            left_as = self._kept, self._largest
            self.setGeometry(x, y, w, h)
            if prev is not None:
                self.set_normalized(prev)
            self._kept, self._largest = left_as
            return
        if self._rect and self._kept is None:
            pw, _ = self._picture()
            r = self._rect.normalized()
            cx, cy = self._to_picture(r.center())
            if pw > 0:
                self._kept = (cx / pw, cy / pw, r.width() / pw, r.height() / pw)
        kept, largest = self._kept, self._largest
        self._angle, self._ratio = angle, ratio
        self.setGeometry(x, y, w, h)
        if largest:
            self.fill_largest()
        elif kept is not None:
            pw, _ = self._picture()
            cx, cy, cw, ch = (v * pw for v in kept)
            self._place(self._to_canvas(cx, cy), cw, ch)
            self._kept = kept
            self.changed.emit()
        if turned:
            self._show_grid()
        self.update()

    def _show_grid(self):
        """A finer grid for a moment, to judge the horizon by."""
        self._grid = True
        if getattr(self, "_grid_timer", None) is None:
            self._grid_timer = QTimer(self)
            self._grid_timer.setSingleShot(True)
            self._grid_timer.timeout.connect(self._hide_grid)
        self._grid_timer.start(1500)

    def _hide_grid(self):
        self._grid = False
        self.update()

    # ── drawing the horizon ──────────────────────────────────────────────────
    def start_level(self):
        """The next drag draws a line; `levelled` tells how far to turn for it."""
        self._mode = None
        self._line = (None, None)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocus()
        self.update()

    def levelling(self) -> bool:
        return self._line is not None

    def stop_level(self):
        if self._line is not None:
            self._line = None
            self.update()
            self.level_ended.emit()

    # ── configuration ────────────────────────────────────────────────────────
    def set_aspect(self, aspect, reshape: bool = False):
        """Lock the crop to `aspect` (w/h), or free it with None. With reshape,
        a rectangle already drawn takes the new shape around its centre,
        keeping about its area, shrunk to fit the frame."""
        self._aspect = aspect if aspect and aspect > 0 else None
        if reshape and self._rect and self._aspect:
            r = self._rect.normalized()
            area = r.width() * r.height()
            w = (area * self._aspect) ** 0.5
            self._place(r.center(), w, w / self._aspect)
        self.changed.emit()
        self.update()

    def fill_largest(self):
        """The largest crop of the locked shape, centred — what you see the
        moment you start cropping or pick a shape (PhotoLab does the same).
        Free: the whole frame."""
        w, h = float(self.width()), float(self.height())
        if w <= 1 or h <= 1:
            return
        if self._aspect:
            cw = min(w, h * self._aspect)
            self._place(QPointF(w / 2, h / 2), cw, cw / self._aspect)
        elif self._angle:
            pw, ph = self._picture()       # the picture's own shape
            self._place(QPointF(w / 2, h / 2), pw, ph)
        else:
            self._rect = QRectF(0, 0, w, h)
        self._largest, self._kept = True, None
        self.changed.emit()
        self.update()

    def is_whole_frame(self) -> bool:
        """The crop is (all but) the whole picture: nothing to crop."""
        c = self.normalized()
        return bool(c) and not self._angle and c["width"] > 0.995 and c["height"] > 0.995

    def aspect(self):
        return self._aspect

    def is_portrait(self) -> bool:
        """The drawn rectangle is higher than wide (else the locked shape is)."""
        if self._rect:
            r = self._rect.normalized()
            return r.height() > r.width()
        return bool(self._aspect) and self._aspect < 1

    def _place(self, c: QPointF, w: float, h: float) -> None:
        """A w×h rectangle around centre `c`, shrunk to fit and kept inside."""
        pw, ph = self._picture()
        cx, cy = self._to_picture(c)
        cx, cy, w, h = fit_inside(cx, cy, w, h, pw, ph, self._angle)
        c = self._to_canvas(cx, cy)
        self._rect = QRectF(c.x() - w / 2, c.y() - h / 2, w, h)
        self._touched()

    def _touched(self):
        """The crop was changed by you, not by turning: this is the one to keep."""
        self._kept, self._largest = None, False

    def set_full_size(self, w: int, h: int):
        """The pixel dimensions of the picture before turning, so the readout can show the crop's
        approximate size in RAW pixels."""
        self._full_w, self._full_h = int(w or 0), int(h or 0)

    def crop_pixels(self):
        """The crop's size in full-frame pixels, or None if unknown. Uses ONE
        uniform frame→widget scale (the widget's integer pixmap dims make the
        per-axis ratios differ by ~1px otherwise — which showed as 2000×1499)."""
        if not self._rect or not self._full_w or self.width() <= 0:
            return None
        scale = self._full_w / self._picture()[0]   # the basis snap_to_standard uses
        r = self._rect.normalized()
        return (round(r.width() * scale), round(r.height() * scale))

    def set_normalized(self, crop: dict | None):
        """Seed the crop from a normalised crop, or None for a blank canvas."""
        if crop and self.width() > 1 and self.height() > 1:
            w, h = self.width(), self.height()
            self._rect = QRectF(crop["left"] * w, crop["top"] * h,
                                crop["width"] * w, crop["height"] * h)
        else:
            self._rect = None
        self._touched()
        self.changed.emit()
        self.update()

    def normalized(self) -> dict | None:
        if not self._rect or self.width() <= 0 or self.height() <= 0:
            return None
        w, h = float(self.width()), float(self.height())
        r = self._rect.normalized()
        left = max(0.0, min(1.0, r.left() / w))
        top = max(0.0, min(1.0, r.top() / h))
        return with_angle({
            "left": left,
            "top": top,
            "width": max(0.0, min(1.0 - left, r.width() / w)),
            "height": max(0.0, min(1.0 - top, r.height() / h)),
        }, self._angle)

    def has_crop(self) -> bool:
        return self._rect is not None

    # ── snap to a standard size ────────────────────────────────────────────────
    def snap_to_standard(self, shrink: bool = False):
        """Resize the crop so its long side matches the nearest standard size
        (keeping the aspect and the current centre). No-op with a flashed note if
        there's no crop yet or it's larger than the biggest preset — unless
        `shrink`, which then brings it down to the biggest preset (the 100 %
        size choice: never more pixels than that). Returns the target size, or
        None."""
        if not self._rect:
            self.flash("Draw a crop first")
            return None
        px = self.crop_pixels()
        if not px or not self._full_w or not self._full_h:
            return None
        long_px = max(px)
        target = _snap_target(long_px) or (_SIZE_PRESETS[-1] if shrink else None)
        if target is None:
            self.flash(f"Long side {long_px}px is above {_SIZE_PRESETS[-1]} — kept free")
            return None
        # Build a rectangle whose FRAME-pixel long side is exactly `target`, at the
        # locked aspect. Uniform scale (KeepAspectRatio) means frame px × s = screen
        # px, so the readout reads back the round target and target/aspect.
        s = self._picture()[0] / self._full_w
        r0 = self._rect.normalized()
        A = self._aspect or (r0.width() / r0.height() if r0.height() else 1.0)
        if A >= 1:                       # landscape: long side is the width
            w_frame, h_frame = target, target / A
        else:                            # portrait: long side is the height
            h_frame, w_frame = target, target * A
        w, h = w_frame * s, h_frame * s
        self._place(self._rect.center(), w, h)
        self.flash(f"Snapped to {target}px")
        self.changed.emit()
        self.update()
        return target

    def toggle_orientation(self):
        """Swap the crop between portrait and landscape (w/h ↔ h/w), so an
        upright frame can still yield a horizontal crop (and vice-versa). Any
        current rectangle is turned 90° around its centre, then shrunk to fit
        inside the frame."""
        if self._aspect:
            self._aspect = 1.0 / self._aspect
        if self._rect:
            r = self._rect.normalized()
            if self._aspect:
                long_side = max(r.width(), r.height())
                if self._aspect >= 1:        # landscape now: width is the long side
                    w, h = long_side, long_side / self._aspect
                else:                        # portrait now: height is the long side
                    w, h = long_side * self._aspect, long_side
            else:                            # free: the rectangle itself turns
                w, h = r.height(), r.width()
            self._place(r.center(), w, h)
        self.changed.emit()
        self.update()

    def flash(self, msg: str, ms: int = 1800):
        self._flash_msg = msg
        self.update()
        QTimer.singleShot(ms, self._clear_flash)

    def _clear_flash(self):
        self._flash_msg = ""
        try:
            self.update()
        except RuntimeError:
            pass

    # ── geometry helpers ──────────────────────────────────────────────────────
    def _corners(self) -> dict:
        r = self._rect
        return {"nw": r.topLeft(), "ne": r.topRight(),
                "sw": r.bottomLeft(), "se": r.bottomRight()}

    def _hit_corner(self, pos: QPointF):
        if not self._rect:
            return None
        for name, pt in self._corners().items():
            if (abs(pos.x() - pt.x()) <= _HANDLE_HIT
                    and abs(pos.y() - pt.y()) <= _HANDLE_HIT):
                return name
        return None

    def _rect_from_anchor(self, anchor: QPointF, cur: QPointF) -> QRectF:
        """An aspect-locked rectangle spanning from a fixed anchor corner to the
        cursor, clamped to the frame."""
        if self._angle:
            return self._rect_on_turned(anchor, cur)
        if not self._aspect:                 # free: straight to the cursor
            x = min(max(0.0, cur.x()), float(self.width()))
            y = min(max(0.0, cur.y()), float(self.height()))
            return QRectF(QPointF(anchor.x(), anchor.y()), QPointF(x, y)).normalized()
        dx, dy = cur.x() - anchor.x(), cur.y() - anchor.y()
        # Pick the dominant axis so the drag feels natural, then derive the other.
        if abs(dx) >= abs(dy) * self._aspect:
            w = abs(dx)
            h = w / self._aspect
        else:
            h = abs(dy)
            w = h * self._aspect
        sx = 1 if dx >= 0 else -1
        sy = 1 if dy >= 0 else -1
        # Clamp the size so the rectangle stays inside the frame from the anchor.
        max_w = (self.width() - anchor.x()) if sx > 0 else anchor.x()
        max_h = (self.height() - anchor.y()) if sy > 0 else anchor.y()
        scale = min(1.0,
                    max_w / w if w else 1.0,
                    (max_h * self._aspect) / w if w else 1.0)
        w *= scale
        h = w / self._aspect
        left = anchor.x() if sx > 0 else anchor.x() - w
        top = anchor.y() if sy > 0 else anchor.y() - h
        return QRectF(left, top, w, h)

    def _rect_on_turned(self, anchor: QPointF, cur: QPointF) -> QRectF:
        """The same on a turned picture: as far towards the cursor as all four
        corners stay on the picture."""
        dx, dy = cur.x() - anchor.x(), cur.y() - anchor.y()
        if self._aspect:
            w = max(abs(dx), abs(dy) * self._aspect)
            dx = math.copysign(w, dx)
            dy = math.copysign(w / self._aspect, dy)
        pw, ph = self._picture()
        ax, ay = self._to_picture(anchor)

        def reach(sx, sy):
            """How far (0-1) the corner at this step may go."""
            vx, vy = turn(sx, sy, -self._angle)
            f = 1.0
            for a, v, size in ((ax, vx, pw), (ay, vy, ph)):
                if v > 1e-9:
                    f = min(f, (size - a) / v)
                elif v < -1e-9:
                    f = min(f, a / -v)
            return max(0.0, f)
        if self._aspect:
            f = min(reach(dx, dy), reach(dx, 0), reach(0, dy))
            dx, dy = dx * f, dy * f
        else:                              # free: each side as far as it can
            dx *= reach(dx, 0)
            dy *= min(reach(0, dy), 1.0)
            f = reach(dx, dy)
            dx, dy = dx * f, dy * f
        return QRectF(anchor, QPointF(anchor.x() + dx, anchor.y() + dy)).normalized()

    def _clamp_move(self, rect: QRectF) -> QRectF:
        if self._angle:
            pw, ph = self._picture()
            cx, cy = self._to_picture(rect.center())
            cx, cy, w, h = fit_inside(cx, cy, rect.width(), rect.height(),
                                      pw, ph, self._angle)
            c = self._to_canvas(cx, cy)
            return QRectF(c.x() - w / 2, c.y() - h / 2, w, h)
        x = min(max(0.0, rect.left()), self.width() - rect.width())
        y = min(max(0.0, rect.top()), self.height() - rect.height())
        return QRectF(x, y, rect.width(), rect.height())

    # ── mouse ─────────────────────────────────────────────────────────────────
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(e)
            return
        pos = e.position()
        if self._line is not None:
            self._line = (pos, pos)
            self.update()
            return
        self._touched()
        corner = self._hit_corner(pos)
        if corner:
            self._mode = corner
            opp = {"nw": "se", "ne": "sw", "sw": "ne", "se": "nw"}[corner]
            self._anchor = self._corners()[opp]
        elif self._rect and self._rect.contains(pos):
            self._mode = "move"
            self._move_off = pos - self._rect.topLeft()
        else:
            self._mode = "new"
            if self._angle:                # not from an empty corner
                pw, ph = self._picture()
                x, y = self._to_picture(pos)
                pos = self._to_canvas(min(max(x, 0.0), pw), min(max(y, 0.0), ph))
            self._anchor = pos
            self._rect = QRectF(pos, pos)
        self.setFocus()
        self.update()

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._line is not None:
            if self._line[0] is not None:
                self._line = (self._line[0], pos)
                self.update()
            return
        if self._mode in (None,):
            # hover feedback: corner → diagonal resize, inside → move
            c = self._hit_corner(pos)
            if c:
                self.setCursor(Qt.CursorShape.SizeFDiagCursor if c in ("nw", "se")
                               else Qt.CursorShape.SizeBDiagCursor)
            elif self._rect and self._rect.contains(pos):
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self.setCursor(Qt.CursorShape.CrossCursor)
            return
        if self._mode == "move":
            self._rect = self._clamp_move(QRectF(pos - self._move_off,
                                                 self._rect.size()))
        else:  # 'new' or a corner resize — both span from a fixed anchor
            self._rect = self._rect_from_anchor(self._anchor, pos)
        self.changed.emit()
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(e)
            return
        if self._line is not None:
            self._end_line(e.position())
            return
        # Discard an accidental micro-drag so a stray click doesn't leave a dot.
        if (self._rect and (self._rect.width() < self._MIN_PX()
                            or self._rect.height() < self._MIN_PX())):
            self._rect = None
        was = self._mode
        self._mode = None
        self.changed.emit()
        self.update()
        if was is not None:
            self.released.emit()

    def _end_line(self, end: QPointF):
        start = self._line[0]
        if start is None:
            return
        dx, dy = end.x() - start.x(), end.y() - start.y()
        if math.hypot(dx, dy) < 20:        # a click, not a line: draw again
            self._line = (None, None)
            self.update()
            return
        off = math.degrees(math.atan2(dy, dx))
        off = (off + 45) % 90 - 45         # nearest to level, or to upright
        self.stop_level()
        self.levelled.emit(-off)

    def mouseDoubleClickEvent(self, e):
        if self._rect and self._line is None:
            self._emit_commit()

    def _MIN_PX(self) -> float:
        return _MIN_FRAC * min(self.width(), self.height())

    # ── keyboard ──────────────────────────────────────────────────────────────
    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._rect:
            self._emit_commit()
            e.accept()
        elif e.key() == Qt.Key.Key_Escape and self._line is not None:
            self.stop_level()              # only the line; the crop stays
            e.accept()
        elif e.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            e.accept()
        else:
            super().keyPressEvent(e)

    def commit(self) -> bool:
        """Apply the drawn crop, exactly as Enter does. Public so a host action
        that CONSUMES the crop — hand the picture to PhotoLab, bake a JPG — can
        apply it first instead of silently using the previous framing. Returns
        True when a crop was emitted; a rectangle that collapsed to nothing is
        not a crop."""
        crop = self.normalized()
        if crop and crop["width"] > 0 and crop["height"] > 0:
            self.committed.emit(crop)
            return True
        return False

    def _emit_commit(self):
        self.commit()

    # ── paint ─────────────────────────────────────────────────────────────────
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        full = QRectF(0, 0, self.width(), self.height())
        if self._line is not None:         # nothing dimmed: see the whole picture
            a, b = self._line
            if a is not None:
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                for colour, width in ((QColor(0, 0, 0, 160), 4), (QColor(255, 210, 60), 2)):
                    p.setPen(QPen(colour, width))
                    p.drawLine(a, b)
            self._draw_hint(p, LEVEL_HINT)
            return
        if not self._rect:
            p.fillRect(full, QColor(0, 0, 0, 60))
            self._draw_hint(p, self._flash_msg or self.hints[0])
            return

        r = self._rect.normalized()
        # Dim everything outside the crop (four bands around it).
        shade = QColor(0, 0, 0, 120)
        p.fillRect(QRectF(0, 0, full.width(), r.top()), shade)
        p.fillRect(QRectF(0, r.bottom(), full.width(), full.height() - r.bottom()), shade)
        p.fillRect(QRectF(0, r.top(), r.left(), r.height()), shade)
        p.fillRect(QRectF(r.right(), r.top(), full.width() - r.right(), r.height()), shade)

        # Rule-of-thirds guides.
        p.setPen(QPen(QColor(255, 255, 255, 90), 1))
        for i in (1, 2):
            x = r.left() + r.width() * i / 3
            y = r.top() + r.height() * i / 3
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))

        if getattr(self, "_grid", False):
            p.setPen(QPen(QColor(255, 255, 255, 70), 1))
            for i in range(1, 12):
                x = r.left() + r.width() * i / 12
                y = r.top() + r.height() * i / 12
                p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
                p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))

        # Crop border + corner handles.
        p.setPen(QPen(QColor(255, 255, 255), 2))
        p.drawRect(r)
        p.setBrush(QColor(255, 255, 255))
        p.setPen(Qt.PenStyle.NoPen)
        for pt in self._corners().values():
            p.drawRect(QRectF(pt.x() - 4, pt.y() - 4, 8, 8))

        # Approximate crop size in RAW pixels, as plain white text under the crop
        # (with a faint shadow for legibility over any background).
        px = self.crop_pixels()
        if px:
            self._draw_size(p, r, f"{px[0]} × {px[1]}")

        self._draw_hint(p, self._flash_msg or self.hints[1])

    def _draw_size(self, p: QPainter, r: QRectF, text: str):
        f = QFont()
        f.setPixelSize(14)
        f.setBold(True)
        p.setFont(f)
        # Keep the label on-screen even when the crop hugs the bottom edge.
        y = r.bottom() + 4 if r.bottom() + 24 < self.height() else r.bottom() - 24
        box = QRectF(r.left(), y, r.width(), 22)
        p.setPen(QColor(0, 0, 0, 160))
        p.drawText(box.translated(1, 1),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, text)
        p.setPen(QColor(255, 255, 255))
        p.drawText(box,
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, text)

    def _draw_hint(self, p: QPainter, text: str):
        p.setPen(QColor(255, 255, 255, 220))
        f = QFont()
        f.setPixelSize(12)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(0, 6, self.width(), 20),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, text)
