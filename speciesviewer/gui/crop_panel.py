"""The CROP section of the large viewer's right-hand panel.

ONE JOB: let you choose the crop's SHAPE (Original, Free, 3:2, your own …),
landscape or portrait, how far the picture is turned to straighten the horizon,
and snap or apply it — the controls that used to ride
the toolbar. It draws nothing: the host turns its choices into the overlay's
aspect (gui.crop_overlay) and does the writing.

INVARIANT: a shape is stored as long side / short side (≥ 1), or None for
Free; orientation is separate. So "3:2" is one entry whether the crop ends up
3:2 or 2:3, and your own shapes survive a turn of the picture.

A shape is only a ratio. The SIZE choice is separate, and its answers
exclude each other:
  * As drawn — nothing more.
  * 100 % — the crop snaps to a standard long side (1000–2000): that many of
    the picture's own pixels, never scaled.
  * A print size such as 3240×2160 — the shape follows the size, and Make JPG
    scales the crop to exactly that size (as much of the picture as fits). It
    is the Make JPG setting [createjpg] output_size, so it holds for every
    Make JPG until you choose another.
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout,
                             QInputDialog, QLabel, QPushButton, QSlider, QToolButton, QVBoxLayout, QWidget,
                             QButtonGroup)

# The shapes always offered (long:short), after Original and Free.
STANDARD_SHAPES = ((1, 1), (5, 4), (4, 3), (7, 5), (3, 2), (16, 10), (16, 9), (2, 1))
MAX_OWN = 6                 # your own shapes remembered, newest first
_OWN_KEY = "own_shapes"     # [crop] in the GUI cache: "5:4,2.39:1"
_LAST_KEY = "shape"         # [crop] in the GUI cache: "original" | "free" | "3:2"

ORIGINAL, FREE, OWN = "original", "free", "own"

# Print sizes always offered (width × height); a 4K screen is 2160 high.
STANDARD_SIZES = ((3840, 2160), (3240, 2160), (2160, 2160), (1440, 2160))
AS_DRAWN, SNAP, OWN_SIZE, FROM_SIZE = "", "snap", "own_size", "from_size"
_OWN_SIZES_KEY = "own_sizes"   # [crop]: "3000x2000,1080x1920"
_SIZE_MODE_KEY = "size_mode"   # [crop]: "" | "snap" (a print size is in config)


def parse_size(text: str):
    """'3240×2160', '3240 x 2160', '3240*2160' → (3240, 2160); None if not a
    usable size (each side 100 – 20000 pixels)."""
    t = (text or "").lower()
    for sep in ("×", "*", ":", " "):
        t = t.replace(sep, "x")
    parts = [p for p in t.split("x") if p]
    if len(parts) != 2:
        return None
    try:
        w, h = (int(p) for p in parts)
    except ValueError:
        return None
    return (w, h) if all(100 <= v <= 20000 for v in (w, h)) else None


def size_text(size) -> str:
    return f"{size[0]}×{size[1]}"


def output_size():
    """The Make JPG print size (w, h), or None: scale by the usual rule."""
    from utils.config import get_setting
    return parse_size(get_setting("createjpg", "output_size", fallback=""))


def _set_output_size(size) -> None:
    from utils.config import set_setting
    set_setting("createjpg", "output_size", f"{size[0]}x{size[1]}" if size else "")


def _load_own_sizes() -> list:
    from utils.gui_config import get_cache_gui_section
    out = []
    for t in (get_cache_gui_section("crop", _OWN_SIZES_KEY) or "").split(","):
        sz = parse_size(t)
        if sz and sz not in out:
            out.append(sz)
    return out[:MAX_OWN]


def ratio_text(r: float) -> str:
    """1.5 → '3:2', 1.7778 → '16:9', 2.39 → '2.39:1' (long:short)."""
    for b in range(1, 33):        # 65:24 must stay 65:24, not become 19:7
        a = round(r * b)
        if a and abs(a / b - r) < 0.0002 * r:
            return f"{a}:{b}"
    return f"{r:.2f}".rstrip("0").rstrip(".") + ":1"


def parse_ratio(text: str):
    """'5:4', '5x4', '5 × 4', '2.39' or '2.39:1' → long/short (≥ 1), or None
    when it is not a usable shape."""
    t = (text or "").strip().lower()
    for sep in ("×", "x", "/", " "):
        t = t.replace(sep, ":")
    parts = [p for p in t.split(":") if p]
    try:
        if len(parts) == 1:
            a, b = float(parts[0].replace(",", ".")), 1.0
        elif len(parts) == 2:
            a, b = (float(p.replace(",", ".")) for p in parts)
        else:
            return None
    except ValueError:
        return None
    if a <= 0 or b <= 0:
        return None
    r = max(a, b) / min(a, b)
    return r if r <= 10 else None


def matching_shape(r: float, shapes, tol: float = 0.01):
    """The shape in `shapes` (long/short values) within 1% of `r`, else None."""
    if not r:
        return None
    r = max(r, 1 / r)
    best = min(shapes, key=lambda s: abs(s - r), default=None)
    return best if best is not None and abs(best - r) / r <= tol else None


def _load_own() -> list[float]:
    from utils.gui_config import get_cache_gui_section
    out = []
    for t in (get_cache_gui_section("crop", _OWN_KEY) or "").split(","):
        r = parse_ratio(t)
        if r and all(abs(r - o) > 1e-3 for o in out):
            out.append(r)
    return out[:MAX_OWN]


def _save(key: str, value: str) -> None:
    from utils.gui_config import update_cache_gui_section
    update_cache_gui_section("crop", key, value)


SLIDER_DEGREES = 15         # the slider's reach; the number box goes to 45


class CropPanel(QWidget):
    """Shape · orientation · size · Apply / Cancel."""
    shape_changed = pyqtSignal()            # read .ratio() and .portrait()
    orientation_clicked = pyqtSignal(bool)  # True = portrait
    size_changed = pyqtSignal()             # read .size_mode()
    angle_changed = pyqtSignal(float)       # degrees, clockwise positive
    level_clicked = pyqtSignal(bool)        # draw the horizon (False: stop that)
    apply_clicked = pyqtSignal()
    cancel_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._original = 1.5
        self._px = None             # the crop's size now, for the size note
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 4)
        lay.setSpacing(6)

        row = QHBoxLayout()
        row.addWidget(QLabel("Shape"))
        self.shape_combo = QComboBox()
        self.shape_combo.setToolTip(
            "The crop's proportions. Original keeps the camera's; Free lets you "
            "draw any rectangle. Your own shapes are remembered.")
        self.shape_combo.activated.connect(self._on_activated)
        row.addWidget(self.shape_combo, 1)
        lay.addLayout(row)

        row = QHBoxLayout()
        self.landscape_btn = QToolButton()
        self.landscape_btn.setText("▭ Landscape")
        self.portrait_btn = QToolButton()
        self.portrait_btn.setText("▯ Portrait")
        self._orient = QButtonGroup(self)
        self._orient.setExclusive(True)
        for b in (self.landscape_btn, self.portrait_btn):
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self._orient.addButton(b)
            row.addWidget(b)
        self.landscape_btn.setToolTip("A crop wider than it is high.")
        self.portrait_btn.setToolTip("A crop higher than it is wide — also from a "
                                     "landscape picture.")
        self.landscape_btn.clicked.connect(lambda: self.orientation_clicked.emit(False))
        self.portrait_btn.clicked.connect(lambda: self.orientation_clicked.emit(True))
        row.addStretch(1)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Size"))
        self.size_combo = QComboBox()
        self.size_combo.setToolTip(
            "As drawn: the crop as you draw it.\n"
            "100 %: the long side snaps to 1000, 1200, 1500 or 2000 of the "
            "picture's own pixels — never scaled.\n"
            "A print size such as 3240×2160: the shape follows, and Make JPG "
            "scales the crop to exactly that size. It stays the Make JPG size "
            "until you choose another.")
        self.size_combo.activated.connect(self._on_size_activated)
        row.addWidget(self.size_combo, 1)
        lay.addLayout(row)

        self.size_lbl = QLabel("")
        self.size_lbl.setWordWrap(True)
        self.size_lbl.setToolTip("The crop's size in the picture's own pixels.")
        lay.addWidget(self.size_lbl)

        row = QHBoxLayout()
        row.addWidget(QLabel("Turn"))
        self.angle_spin = QDoubleSpinBox()
        self.angle_spin.setRange(-45.0, 45.0)
        self.angle_spin.setDecimals(1)
        self.angle_spin.setSingleStep(0.1)
        self.angle_spin.setSuffix("°")
        self.angle_spin.setKeyboardTracking(False)
        self.angle_spin.setToolTip("Straighten the horizon: how far the picture is "
                                   "turned. Above zero is clockwise.")
        self.angle_spin.valueChanged.connect(self._on_spin)
        row.addWidget(self.angle_spin)
        self.level_btn = QToolButton()
        self.level_btn.setText("Draw horizon")
        self.level_btn.setCheckable(True)
        self.level_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.level_btn.setToolTip("Draw a line along the horizon, or along something "
                                  "that should stand upright: the picture is turned "
                                  "to fit it.")
        self.level_btn.clicked.connect(self.level_clicked)
        row.addWidget(self.level_btn)
        self.straight_btn = QToolButton()
        self.straight_btn.setText("0°")
        self.straight_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.straight_btn.setToolTip("Do not turn the picture.")
        self.straight_btn.clicked.connect(lambda: self.angle_spin.setValue(0.0))
        row.addWidget(self.straight_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.angle_slider = QSlider(Qt.Orientation.Horizontal)
        self.angle_slider.setRange(-SLIDER_DEGREES * 10, SLIDER_DEGREES * 10)
        self.angle_slider.setPageStep(5)
        self.angle_slider.setToolTip(self.angle_spin.toolTip())
        self.angle_slider.valueChanged.connect(
            lambda v: self.angle_spin.setValue(v / 10))
        lay.addWidget(self.angle_slider)

        self.hint_lbl = QLabel("Drag on the picture to draw the crop; drag it to "
                               "move it, or a corner to resize it.")
        self.hint_lbl.setWordWrap(True)
        lay.addWidget(self.hint_lbl)

        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setToolTip("Leave without changing the crop (Esc).")
        self.cancel_btn.clicked.connect(self.cancel_clicked)
        self.apply_btn = QPushButton("Apply")
        self.apply_btn.setToolTip("Save this crop for PhotoLab and Lightroom (Enter).")
        self.apply_btn.clicked.connect(self.apply_clicked)
        row.addWidget(self.cancel_btn)
        row.addWidget(self.apply_btn)
        lay.addLayout(row)

    # ── the host ─────────────────────────────────────────────────────────────
    def start(self, original: float | None, existing: float | None = None,
              portrait: bool = False) -> None:
        """A new crop session. `original` is the picture's own shape (long/
        short); `existing` the shape of a crop it already has (picked when it
        matches a listed shape, else Free); with none, the shape you used last."""
        self._original = original or 1.5
        self._fill()
        if existing:
            r = max(existing, 1 / existing)
            want = self._find(ORIGINAL) if matching_shape(r, [self._original]) else None
            if want is None:
                hit = matching_shape(r, self._listed())
                want = self._find(hit) if hit else self._find(FREE)
        else:
            want = self._find(self._last()) or self._find(ORIGINAL)
        self.shape_combo.setCurrentIndex(want if want is not None else 0)
        self._fill_sizes()
        size = output_size()
        if size:
            self.size_combo.setCurrentIndex(self._find_size(size) or 0)
        else:
            from utils.gui_config import get_cache_gui_section
            mode = get_cache_gui_section("crop", _SIZE_MODE_KEY) or AS_DRAWN
            self.size_combo.setCurrentIndex(1 if mode == SNAP else 0)
        self._follow_size(portrait)

    def _on_spin(self, value: float) -> None:
        self._show_slider(value)
        self.angle_changed.emit(value)

    def _show_slider(self, value: float) -> None:
        self.angle_slider.blockSignals(True)
        self.angle_slider.setValue(round(value * 10))
        self.angle_slider.blockSignals(False)

    def show_angle(self, value: float) -> None:
        """Show an angle without reporting it as your choice."""
        self.angle_spin.blockSignals(True)
        self.angle_spin.setValue(value)
        self.angle_spin.blockSignals(False)
        self._show_slider(value)

    def ratio(self):
        """The chosen shape, long/short (≥ 1); None for Free."""
        size = self.size_mode()
        if isinstance(size, tuple):
            return max(size) / min(size)
        d = self.shape_combo.currentData()
        if d == ORIGINAL:
            return self._original
        return d if isinstance(d, float) else None

    def size_mode(self):
        """AS_DRAWN (''), SNAP ('snap'), or a print size (w, h)."""
        d = self.size_combo.currentData()
        if d == SNAP:
            return SNAP
        return parse_size(d) or AS_DRAWN if d not in (AS_DRAWN, OWN_SIZE, None) else AS_DRAWN

    def set_portrait(self, yes: bool) -> None:
        size = self.size_mode()
        if isinstance(size, tuple) and size[0] != size[1]:
            yes = size[1] > size[0]          # a print size has its own way round
        (self.portrait_btn if yes else self.landscape_btn).setChecked(True)
        fixed = (isinstance(size, tuple) or
                 (self.ratio() is not None and abs(self.ratio() - 1) < 1e-3))
        self.landscape_btn.setEnabled(not fixed)
        self.portrait_btn.setEnabled(not fixed)

    def portrait(self) -> bool:
        return self.portrait_btn.isChecked()

    def show_size(self, px) -> None:
        """The crop's size in the picture's pixels, and what Make JPG makes of
        it under a print size — said plainly when it has to be enlarged."""
        self._px = px
        size = self.size_mode()
        if not px:
            self.size_lbl.setText("")
            return
        text = f"Crop: {px[0]} × {px[1]} px"
        style = ""
        if isinstance(size, tuple):
            text += f"  →  Make JPG: {size[0]} × {size[1]}"
            if px[0] < size[0] * 0.98 or px[1] < size[1] * 0.98:
                text += "  (enlarged: the crop has fewer pixels)"
                style = "color:#e0a040;"
        self.size_lbl.setStyleSheet(style)
        self.size_lbl.setText(text)

    # ── the list ─────────────────────────────────────────────────────────────
    def _listed(self) -> list[float]:
        return [a / b for a, b in STANDARD_SHAPES] + _load_own()

    def _fill(self) -> None:
        c = self.shape_combo
        c.blockSignals(True)
        c.clear()
        c.addItem(f"Original ({ratio_text(self._original)})", ORIGINAL)
        c.addItem("Free", FREE)
        c.insertSeparator(c.count())
        for a, b in STANDARD_SHAPES:
            c.addItem(f"{a}:{b}", a / b)
        own = [r for r in _load_own()
               if matching_shape(r, [a / b for a, b in STANDARD_SHAPES]) is None]
        if own:
            c.insertSeparator(c.count())
            for r in own:
                c.addItem(ratio_text(r), float(r))
        c.insertSeparator(c.count())
        c.addItem("Your own shape…", OWN)
        c.blockSignals(False)

    def _find(self, data):
        if data is None:
            return None
        for i in range(self.shape_combo.count()):
            d = self.shape_combo.itemData(i)
            if d == data or (isinstance(d, float) and isinstance(data, float)
                             and abs(d - data) < 1e-3):
                return i
        return None

    def _last(self):
        from utils.gui_config import get_cache_gui_section
        t = get_cache_gui_section("crop", _LAST_KEY) or ORIGINAL
        return t if t in (ORIGINAL, FREE) else parse_ratio(t)

    def _on_activated(self, index: int) -> None:
        d = self.shape_combo.itemData(index)
        if d == OWN:
            r = self._ask_own()
            if r is None:
                self.shape_combo.setCurrentIndex(self._find(self._last()) or 0)
                return
            own = [r] + [o for o in _load_own() if abs(o - r) > 1e-3]
            _save(_OWN_KEY, ",".join(ratio_text(o) for o in own[:MAX_OWN]))
            portrait = self.portrait()
            self._fill()
            self.shape_combo.setCurrentIndex(self._find(float(r)) or 0)
            self.set_portrait(portrait)
            d = self.shape_combo.currentData()
        _save(_LAST_KEY, d if d in (ORIGINAL, FREE) else ratio_text(d))
        self.set_portrait(self.portrait())
        self.shape_changed.emit()

    # ── sizes ────────────────────────────────────────────────────────────────
    def _fill_sizes(self) -> None:
        c = self.size_combo
        c.blockSignals(True)
        c.clear()
        c.addItem("As drawn", AS_DRAWN)
        c.addItem("100 % — snap to 1000–2000 px", SNAP)
        c.insertSeparator(c.count())
        for sz in STANDARD_SIZES:
            c.addItem(f"Make JPG {size_text(sz)}", f"{sz[0]}x{sz[1]}")
        own = [sz for sz in _load_own_sizes() if sz not in STANDARD_SIZES]
        cur = output_size()
        if cur and cur not in STANDARD_SIZES and cur not in own:
            own.insert(0, cur)
        if own:
            c.insertSeparator(c.count())
            for sz in own:
                c.addItem(f"Make JPG {size_text(sz)}", f"{sz[0]}x{sz[1]}")
        c.insertSeparator(c.count())
        c.addItem("Your own size…", OWN_SIZE)
        c.blockSignals(False)

    def _find_size(self, size):
        want = f"{size[0]}x{size[1]}"
        for i in range(self.size_combo.count()):
            if self.size_combo.itemData(i) == want:
                return i
        return None

    def _on_size_activated(self, index: int) -> None:
        d = self.size_combo.itemData(index)
        if d == OWN_SIZE:
            size = self._ask_own_size()
            if size is None:
                cur = output_size()
                self.size_combo.setCurrentIndex(self._find_size(cur) or 0 if cur else 0)
                return
            own = [size] + [o for o in _load_own_sizes() if o != size]
            _save(_OWN_SIZES_KEY, ",".join(f"{w}x{h}" for w, h in own[:MAX_OWN]))
            _set_output_size(size)
            self._fill_sizes()
            self.size_combo.setCurrentIndex(self._find_size(size) or 0)
        mode = self.size_mode()
        if isinstance(mode, tuple):
            _set_output_size(mode)
        else:
            _set_output_size(None)
            _save(_SIZE_MODE_KEY, mode)
        self._follow_size(self.portrait())
        self.size_changed.emit()

    def _follow_size(self, portrait: bool) -> None:
        """A print size fixes the shape: show it, and lock the shape list."""
        size = self.size_mode()
        c = self.shape_combo
        i = self._find(FROM_SIZE)
        if i is not None:
            c.removeItem(i)
        if isinstance(size, tuple):
            r = max(size) / min(size)
            c.insertItem(0, f"{ratio_text(r)} (from the size)", FROM_SIZE)
            c.setCurrentIndex(0)
            c.setEnabled(False)
            c.setToolTip("Set by the size below. Choose As drawn or 100 % there "
                         "to choose the shape yourself.")
        else:
            if c.currentData() in (FROM_SIZE, None):
                c.setCurrentIndex(self._find(self._last()) or self._find(ORIGINAL) or 0)
            c.setEnabled(True)
            c.setToolTip("The crop's proportions. Original keeps the camera's; Free "
                         "lets you draw any rectangle. Your own shapes are remembered.")
        self.set_portrait(portrait)
        self.show_size(self._px)

    def _ask_own_size(self):
        text, ok = QInputDialog.getText(
            self, "Your own size",
            "Width × height in pixels, for example 3240×2160 or 1080×1920.\n"
            "Make JPG scales the crop to exactly this size. It is kept in the "
            "list for next time.")
        if not ok:
            return None
        size = parse_size(text)
        if size is None:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(self, "Your own size",
                                    f"“{text}” is not a size I can use. Type two "
                                    "numbers, such as 3240×2160.")
        return size

    def _ask_own(self):
        text, ok = QInputDialog.getText(
            self, "Your own shape",
            "Width to height, for example 5:4, 65:24 or 2.39:1.\n"
            "It is kept in the list for next time.")
        if not ok:
            return None
        r = parse_ratio(text)
        if r is None:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(self, "Your own shape",
                                    f"“{text}” is not a shape I can use. Type two "
                                    "numbers, such as 5:4, or one, such as 2.39.")
        return r
