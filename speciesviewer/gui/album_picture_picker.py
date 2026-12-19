"""Pick an album's picture from the album's own date range in the master.

ONE JOB: show the master pictures an album over [from, to] would hold — one per
species, its best — and return the JPG the person clicks. Nothing is written
here; the caller crops and saves (gui.album_picture_dialog / utils.album_picture).

INVARIANT: only pictures inside the date range are offered, and only ones whose
JPG exists on disk — so whatever is picked can be made into the 600x450 picture.
"""
from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QImageReader, QPixmap
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QListView,
                             QListWidget, QListWidgetItem, QVBoxLayout)

logger = logging.getLogger("speciesviewer")

THUMB = 150


def _rate(row) -> float:
    try:
        return float(row.get("Rate") or 0)
    except (TypeError, ValueError):
        return 0.0


def range_pictures(master_root, by_day: dict) -> list:
    """[(jpg Path, caption, day)] from pictures_in_daterange's {day: [rows]}:
    per species the best-rated picture with a JPG on disk, best first (ties:
    earliest). A picture without a species name stands for itself."""
    root = Path(master_root)
    return _best_per_species(by_day, lambda _day, rel, jpg: [root / rel / jpg])


def trip_pictures(trip_root, picture_root="", master_root="") -> list:
    """The same list for a TRIP, from its day lists (metadata/review/<day>/
    data_pictures.csv). A trip's JPG sits in the trip folder until it is
    committed, then in the master; the picture folder's day folder is the last
    place to look (a JPG-only trip)."""
    import csv
    trip = Path(trip_root)
    review = trip / "metadata" / "review"
    by_day: dict = {}
    if review.is_dir():
        for day_dir in sorted(review.iterdir()):
            csv_path = day_dir / "data_pictures.csv"
            if not csv_path.is_file():
                continue
            try:
                with open(csv_path, encoding="utf-8-sig", newline="") as f:
                    by_day[day_dir.name] = list(csv.DictReader(f, delimiter=";"))
            except (OSError, UnicodeDecodeError, csv.Error) as e:
                logger.info(f"Trip picture: could not read {csv_path}: {e}")
    places = [trip] + ([Path(master_root)] if master_root else [])
    pics = Path(picture_root) if picture_root else None

    def locate(day, rel, jpg):
        out = [p / rel / jpg for p in places]
        if pics is not None:
            out.append(pics / day / jpg)
        return out
    return _best_per_species(by_day, locate)


def _best_per_species(by_day: dict, locate) -> list:
    """Per species the best-rated row whose JPG exists at one of
    locate(day, rel, jpg)'s paths; best first, ties earliest."""
    best: dict = {}
    for day, rows in sorted(by_day.items()):
        for r in rows:
            jpg = (r.get("BestJPG") or "").strip()
            rel = (r.get("TargetPath") or r.get("BestJPGPathName") or "").strip()
            if not jpg or not rel:
                continue
            sp = ((r.get("WetSoortNaam") or "").strip().lower()
                  or r.get("UniquePictureName", ""))
            name = (r.get("EngSoortNaam") or r.get("NLSoortNaam")
                    or r.get("WetSoortNaam") or Path(jpg).stem).strip()
            cand = (_rate(r), day, (day, rel, jpg), name[:1].upper() + name[1:])
            have = best.get(sp)
            if have is None or cand[0] > have[0]:
                best[sp] = cand
    ranked = sorted(best.values(), key=lambda c: (-c[0], c[1]))
    out = []
    for _r, day, where, cap in ranked:
        path = next((p for p in locate(*where) if p.is_file()), None)
        if path is not None:
            out.append((path, cap, day))
    return out


class AlbumPicturePicker(QDialog):
    """Grid of the range's pictures; double-click or Choose returns one."""

    def __init__(self, parent, items: list, fromdate: str, todate: str,
                 kind: str = "album", start_dir: str = "", what: str = "picture"):
        super().__init__(parent)
        self.setWindowTitle(f"Choose the {kind} {what}")
        self._start_dir = start_dir
        self.resize(900, 640)
        self.chosen: Path | None = None
        self._items = items
        lay = QVBoxLayout(self)
        note = QLabel(
            f"The best picture of each species between {fromdate} and {todate}, "
            f"best rated first. Choose one; the next window shows the "
            f"{'2000×270 banner' if what == 'banner' else '600×450 crop'} "
            f"before anything is saved. Another picture on this computer: "
            f"Choose a file…")
        note.setWordWrap(True)
        lay.addWidget(note)
        self._list = QListWidget()
        self._list.setViewMode(QListView.ViewMode.IconMode)
        self._list.setIconSize(QSize(THUMB, THUMB))
        self._list.setGridSize(QSize(THUMB + 24, THUMB + 44))
        self._list.setWordWrap(False)
        self._list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._list.setResizeMode(QListView.ResizeMode.Adjust)
        self._list.setMovement(QListView.Movement.Static)
        self._list.setStyleSheet("QListWidget::item:selected { border: 4px solid #2f7de1; }")
        # Every tile starts with a grey square of the full size: the tile is
        # measured right (not text-high) and shows a picture is still coming.
        blank = QPixmap(THUMB, THUMB)
        blank.fill(QColor("#55595f"))
        placeholder = QIcon(blank)
        for path, caption, day in items:
            it = QListWidgetItem(placeholder, caption)
            it.setSizeHint(QSize(THUMB + 20, THUMB + 40))
            it.setToolTip(f"{caption}\n{day}\n{path.name}")
            it.setData(Qt.ItemDataRole.UserRole, str(path))
            self._list.addItem(it)
        self._list.itemDoubleClicked.connect(lambda _it: self._choose())
        lay.addWidget(self._list, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Choose")
        file_btn = buttons.addButton("Choose a file…",
                                     QDialogButtonBox.ButtonRole.ActionRole)
        file_btn.clicked.connect(self._choose_file)
        buttons.accepted.connect(self._choose)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        # Thumbnails a few at a time, so the window is there at once.
        self._next = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._load_some)
        self._timer.start(0)

    def _load_some(self, n: int = 8):
        end = min(self._next + n, self._list.count())
        for i in range(self._next, end):
            it = self._list.item(i)
            reader = QImageReader(it.data(Qt.ItemDataRole.UserRole))
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid():
                reader.setScaledSize(size.scaled(THUMB, THUMB,
                                                 Qt.AspectRatioMode.KeepAspectRatio))
            img = reader.read()
            if not img.isNull():
                it.setIcon(QIcon(QPixmap.fromImage(img)))
        self._next = end
        if self._next >= self._list.count():
            self._timer.stop()

    def _choose(self):
        it = self._list.currentItem()
        if it is None:
            return
        self.chosen = Path(it.data(Qt.ItemDataRole.UserRole))
        self.accept()

    def _choose_file(self):
        """Any JPG on this computer, of any size: the next window crops it."""
        from PyQt6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a picture", self._start_dir,
            "JPEG pictures (*.jpg *.jpeg *.JPG *.JPEG)")
        if path:
            self.chosen = Path(path)
            self.accept()


def pick_cover(parent, items: list, fromdate: str, todate: str, root,
               kind: str = "album", owner_name: str = ""):
    """Choose a picture (grid or any file), show the 600x450 crop, write it as
    the collection's cover. Returns the Path written, or None (cancelled or
    failed; a failure has been shown).

    A 600x450 JPG that already sits in the collection's folder (a dated copy
    of an earlier picture) is taken as it is: restoring it needs no new crop."""
    from PyQt6.QtWidgets import QDialog
    picker = AlbumPicturePicker(parent, items, fromdate, todate, kind=kind,
                                start_dir=str(root))
    if picker.exec() != QDialog.DialogCode.Accepted or picker.chosen is None:
        return None
    chosen = Path(picker.chosen)
    if _is_ready_cover(chosen, root):
        return chosen
    from gui.album_picture_dialog import AlbumPictureDialog
    dlg = AlbumPictureDialog(parent, chosen, root, album_name=owner_name, kind=kind)
    if getattr(dlg, "_failed", False):
        return None
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    written = getattr(dlg, "written", None)
    return Path(written) if written is not None else None


def _is_ready_cover(path: Path, root) -> bool:
    """True for a 600x450 JPG directly inside root."""
    try:
        if path.parent.resolve() != Path(root).resolve():
            return False
        if path.suffix.lower() not in (".jpg", ".jpeg"):
            return False
        from PIL import Image
        with Image.open(path) as img:
            return img.size == (600, 450)
    except OSError:
        return False


def pick_banner(parent, items: list, fromdate: str, todate: str, root,
                kind: str = "album", owner_name: str = ""):
    """Choose a picture (grid or any file), cut the 2000x270 banner out of it
    in the banner window, write it. Returns the Path written, or None."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
    picker = AlbumPicturePicker(parent, items, fromdate, todate, kind=kind,
                                start_dir=str(root), what="banner")
    if picker.exec() != QDialog.DialogCode.Accepted or picker.chosen is None:
        return None
    chosen = raw_beside(Path(picker.chosen)) or Path(picker.chosen)
    from utils.album_banner import load_source
    from gui.banner_crop_dialog import BannerCropDialog
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        img = load_source(chosen)
    except Exception as e:
        QApplication.restoreOverrideCursor()
        QMessageBox.warning(parent, "Banner", f"Could not read that picture:\n\n{e}")
        return None
    QApplication.restoreOverrideCursor()
    ini = "virttrip.ini" if kind == "album" else "trip.ini"
    dlg = BannerCropDialog(parent, img, chosen, root, kind=kind,
                           owner=owner_name, ini_name=ini)
    if dlg.exec() != QDialog.DialogCode.Accepted or not dlg.written:
        return None
    return Path(dlg.written)


_JPG_TAILS = ("_dxo", "-small", "_small")


def raw_beside(jpg: Path):
    """The RAW this JPG was made from, when it sits in the same folder:
    'x_DxO.jpg' / 'x-small.jpg' / 'x.jpg' -> 'x.NEF'. None otherwise.

    A banner is wide: the RAW gives the camera's full-size picture and often
    a wider framing, where the JPG is cropped on the bird and may be small."""
    from utils.raw_extensions import is_raw
    stem = jpg.stem.lower()
    for tail in _JPG_TAILS:
        if stem.endswith(tail):
            stem = stem[: -len(tail)]
            break
    try:
        for f in jpg.parent.iterdir():
            if f.stem.lower() == stem and is_raw(f):
                return f
    except OSError:
        pass
    return None
