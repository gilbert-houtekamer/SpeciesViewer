"""Files of this picture: the RAW, its JPGs and its edit files.

ONE JOB: show every JPG of ONE picture beside the RAW (with the crop drawn on
it, one coloured box per crop), say which one the website uses, compare two, and
in a trip move one you no longer need to the trash.

INVARIANT: the only thing it can remove is one JPG (with the files that belong to
that JPG alone), to the trash, and never the last one. The master and albums are
view only (GH, 2026-12-29): we cannot know which JPG is on the website there.
The folder is read again right before a delete.
"""
import json
import logging
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel,
                             QMessageBox, QPushButton, QScrollArea, QVBoxLayout,
                             QWidget)

from engine import picture_files as pf
from engine.handling import deriveUniquePictureName
from gui import theme
from gui.image_loader import AsyncImageLoader
from gui.load_image import load_upright
from gui.picture_provider import VIEW_ONLY
from gui.widgets import wrapped
from utils.raw_extensions import is_raw, is_video

logger = logging.getLogger("speciesviewer")

THUMB_W, THUMB_H = 240, 180
# One per crop, the first for the only crop. Kept apart in lightness as well as hue.
BOX_COLOURS = ("#ffd200", "#50b4ff", "#ff6ec7", "#ff8a1f", "#7de07d")


def read_tags(paths) -> dict:
    """{file name: {"Group:Tag": value}} in one ExifTool call; {} when it fails."""
    from gui.preview_extract import _drop_helper, _get_helper, _lock
    paths = [str(p) for p in paths]
    if not paths:
        return {}
    with _lock:
        try:
            out = _get_helper().execute("-j", "-G0", "-ImageSize", "-Orientation#",
                                        "-Software", "-XMP:CreatorTool",
                                        "-MakerNotes:all", *paths)
            return {Path(r["SourceFile"]).name: r for r in json.loads(out or "[]")}
        except Exception as e:
            logger.warning(f"Files of this picture: could not read the tags: {e}")
            _drop_helper()
            return {}


def _size_text(n: int) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{max(1, round(n / 1e3))} KB"


def _facts(path: Path, tags: dict) -> str:
    dims = str(tags.get("Composite:ImageSize", "")).replace(" ", "x").split("x")
    if len(dims) == 2 and str(tags.get("EXIF:Orientation", "")) in ("5", "6", "7", "8"):
        dims.reverse()
    try:
        st = path.stat()
        when = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
        parts = [_size_text(st.st_size), when]
    except OSError:
        parts = []
    return " · ".join(([" × ".join(dims)] if len(dims) == 2 else []) + parts)


def crops_of(jpgs, preview, now: dict | None) -> list:
    """[(crop, [JPG names])]: where in the preview each JPG was cut from. When none
    is found, the crop of the sidecar (`now`) alone."""
    from PIL import Image, ImageOps

    from engine.crop_match import find_crop, group
    found = {}
    if jpgs:
        with Image.open(str(preview)) as im:
            frame = ImageOps.exif_transpose(im).convert("L")
        for p in jpgs:
            try:
                with Image.open(str(p)) as im:
                    im.draft("L", (1200, 1200))
                    found[p.name] = find_crop(ImageOps.exif_transpose(im).convert("L"),
                                              frame, now)
            except Exception as e:                # this JPG gets no box
                logger.debug(f"No place found in the RAW for {p.name}: {e}")
    return group(found) or ([(now, [])] if now else [])


def raw_with_crop(path: Path, now: dict | None, jpgs=(), found=None) -> QImage | None:
    """The whole frame of a RAW or HEIC with a box for every crop. `found` (a list)
    gets the crops, as crops_of gives them. Runs on a worker thread."""
    from gui.preview_provider import cached_jpg_for, preview_cache_dir_for
    shown = cached_jpg_for(path, preview_cache_dir_for(path.parent))
    img = load_upright(shown) if shown else QImage()
    if img.isNull():
        return None
    img = img.scaled(THUMB_W * 2, THUMB_H * 2, Qt.AspectRatioMode.KeepAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    crops = crops_of(jpgs, shown, now)
    if found is not None:
        found.extend(crops)
    for i, (crop, _names) in enumerate(crops):
        img = _with_box(img, crop, QColor(BOX_COLOURS[i % len(BOX_COLOURS)]))
    return img


def _with_box(img: QImage, crop: dict, box: QColor) -> QImage:
    import math

    from engine.crop_geometry import angle_of, in_picture
    img = img.convertToFormat(QImage.Format.Format_RGB32)
    cx, cy, cw, ch = in_picture(crop, img.width(), img.height())
    a = math.radians(angle_of(crop))
    c, s = math.cos(a), math.sin(a)
    corners = QPolygonF([QPointF(cx + c * p + s * q, cy - s * p + c * q) for p, q in
                         ((-cw / 2, -ch / 2), (cw / 2, -ch / 2),
                          (cw / 2, ch / 2), (-cw / 2, ch / 2))])
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    for colour, width in ((QColor(0, 0, 0), 6), (box, 3)):
        painter.setPen(QPen(colour, width))
        painter.drawPolygon(corners)
    painter.end()
    return img


class _Compare(QDialog):
    """Two JPGs side by side, as large as fits but never enlarged. `delete_part(jpg, parent,
    after)` gives the widget to delete that JPG with, or None."""

    def __init__(self, parent, paths, delete_part):
        super().__init__(parent)
        self.setWindowTitle("Compare two JPGs")
        self._images = [load_upright(p) for p in paths]
        self._labels = []
        row = QHBoxLayout()
        for p in paths:
            col = QVBoxLayout()
            pic = QLabel("This JPG cannot be shown.")
            pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pic.setMinimumSize(200, 150)
            col.addWidget(pic, 1)
            name = wrapped(Path(p).name)
            col.addWidget(name)
            part = delete_part(p, self, self.accept)
            if part is not None:
                col.addWidget(part, 0, Qt.AlignmentFlag.AlignLeft
                              if isinstance(part, QPushButton) else Qt.AlignmentFlag(0))
            row.addLayout(col, 1)
            self._labels.append(pic)
        lay = QVBoxLayout(self)
        lay.addLayout(row, 1)
        close = QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        room = self.screen().availableGeometry()
        self.resize(int(room.width() * 0.9), int(room.height() * 0.85))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def _fit(self):
        from PyQt6.QtGui import QPixmap
        dpr = self.devicePixelRatioF()
        for img, label in zip(self._images, self._labels):
            if img.isNull():
                continue
            room = label.size() * dpr
            # Never enlarged: a small JPG would look unsharp beside a large one.
            if img.width() > room.width() or img.height() > room.height():
                shown = img.scaled(room, Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
            else:
                shown = img
            px = QPixmap.fromImage(shown)
            px.setDevicePixelRatio(dpr)
            label.setPixmap(px)


class PictureFilesDialog(QDialog):
    """`trash_dir(jpg)` gives the trash folder for a JPG; `blog_names()` the JPGs
    used in the trip's blogs (None = not known)."""

    def __init__(self, parent, collection, key, *, trash_dir=None, blog_names=None,
                 frozen=False):
        super().__init__(parent)
        self._col, self._key = collection, key
        self._trash_dir, self._blog_names = trash_dir, blog_names or set
        self._frozen = frozen
        self.changed = False
        self._loader = AsyncImageLoader(self)
        own = collection.jpg_path(key) or collection.raw_path(key)
        self._folder = Path(own).parent if own else Path(collection.file_directory(key) or ".")
        self._picture = deriveUniquePictureName(Path(own).name if own else Path(key).name)

        lay = QVBoxLayout(self)
        self._note = wrapped("")
        lay.addWidget(self._note)
        self._area = QScrollArea()
        self._area.setWidgetResizable(True)
        self._area.setFrameShape(QFrame.Shape.NoFrame)
        lay.addWidget(self._area, 1)
        bar = QHBoxLayout()
        self._compare = QPushButton("Compare two JPGs")
        self._compare.clicked.connect(self._do_compare)
        bar.addWidget(self._compare)
        bar.addStretch(1)
        close = QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        bar.addWidget(close)
        lay.addLayout(bar)
        self.resize(720, min(780, int(self.screen().availableGeometry().height() * 0.9)))
        self._reload()

    def _blocked(self) -> str:
        if self._frozen:
            return "This day is frozen: Reset the trip to change it."
        return self._col.jpg_delete_block(self._key)

    # ── reading ──────────────────────────────────────────────────────────────
    def _used(self) -> str:
        """The name of the JPG the website uses."""
        jpgs = getattr(self._col, "master_jpgs", lambda _k: [])(self._key)
        if jpgs:
            return next((j["fname"] for j in jpgs if j["best"]), "")
        best = pf.best_jpg(self._files.jpgs)
        return Path(best).name if best else ""

    def _reload(self):
        from utils.drives import missing_drive
        self._loader.cancel_all()
        self._files, self._makers, self._ticks = pf.PictureFiles(), {}, {}
        self._pics = {}                          # {JPG name: its thumbnail}
        drive, tags = missing_drive(self._folder), {}
        if drive:
            self._block = (f"These files are on the drive {drive}, which is not attached. "
                           f"Nothing is lost.")
        else:
            self._block = self._blocked()
            try:
                self._files = pf.files_of(self._folder, self._picture)
            except OSError as e:
                self._block = f"The folder cannot be read: {e}"
            tags = read_tags(self._files.jpgs + self._files.originals)
        self._makers = {p.name: pf.maker_of(p.name, tags.get(p.name, {}))
                        for p in self._files.jpgs}
        # View only needs no words: there is simply no button.
        note = "" if self._block == VIEW_ONLY else self._block
        self._note.setText(note)
        self._note.setVisible(bool(note))
        first = (self._files.originals + self._files.jpgs)[:1]
        self.setWindowTitle(f"Files of this picture — {first[0].stem if first else self._key}")

        body = QWidget()
        col = QVBoxLayout(body)
        used = self._used().lower()
        for p in self._files.jpgs:
            col.addWidget(self._jpg_row(p, tags.get(p.name, {}), p.name.lower() == used))
        jpgs = self._files.jpgs                  # looked up in the first original only
        for p in self._files.originals:
            col.addWidget(self._original_row(p, tags.get(p.name, {}), jpgs))
            if not is_video(p):
                jpgs = []
        if self._files.edits:
            col.addWidget(wrapped("Edits: " + ", ".join(p.name for p in self._files.edits)))
        col.addStretch(1)
        self._area.setWidget(body)
        self._compare.setVisible(len(self._files.jpgs) > 1)
        self._update_compare()

    def _row(self, title: str, lines, producer, after=None):
        frame = QFrame()
        row = QHBoxLayout(frame)
        pic = QLabel()
        pic.setFixedSize(THUMB_W, THUMB_H)
        pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(pic)
        text = QVBoxLayout()
        name = wrapped(title)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setStyleSheet("font-weight: bold;")
        text.addWidget(name)
        for line in lines:
            text.addWidget(wrapped(line))
        row.addLayout(text, 1)

        def show(px):
            if after:
                after()
            if px.isNull():
                pic.setText("No preview")
                return
            dpr = pic.devicePixelRatioF()
            px = px.scaled(pic.size() * dpr, Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
            px.setDevicePixelRatio(dpr)
            pic.setPixmap(px)
        self._loader.request(producer, show, THUMB_W * 2)
        return frame, text, pic

    def _jpg_row(self, path: Path, tags: dict, used: bool):
        frame, text, self._pics[path.name] = self._row(
            path.name, [_facts(path, tags), f"Made by: {self._makers[path.name]}"],
            lambda p=path: load_upright(p))
        if used:
            mark = QLabel("Used for the website")
            mark.setStyleSheet(f"color: {theme.DONE_FG}; font-weight: bold;")
            text.addWidget(mark)
        if len(self._files.jpgs) > 2:
            tick = QCheckBox("Compare")
            tick.toggled.connect(self._update_compare)
            text.addWidget(tick)
            self._ticks[path] = tick
        part = self._delete_part(path)
        if isinstance(part, QPushButton):
            text.addWidget(part, 0, Qt.AlignmentFlag.AlignLeft)
        elif part is not None:
            text.addWidget(part)
        text.addStretch(1)
        return frame

    def _delete_part(self, jpg: Path, parent=None, after=None):
        """The button to delete this JPG, the reason why it stays, or None (view
        only). `after` runs when the list of files was read again."""
        if self._block or self._trash_dir is None:
            return None
        why = pf.keep_reason(jpg, self._files, self._makers)
        if why:
            return wrapped(why)
        b = QPushButton("Delete this JPG…")
        b.setAutoDefault(False)

        def clicked(_=False):
            if self._delete(jpg, parent) and after:
                after()
        b.clicked.connect(clicked)
        return b

    def _original_row(self, path: Path, tags: dict, jpgs):
        crop = None if is_video(path) else self._crop(path)
        about, found = wrapped("Original"), []
        frame, text, _pic = self._row(
            path.name, [_facts(path, tags)],
            lambda: None if is_video(path) else raw_with_crop(path, crop, jpgs, found),
            lambda: self._show_crops(about, found))
        text.addWidget(about)
        text.addStretch(1)
        return frame

    def _show_crops(self, about, found: list):
        """Say what the boxes mean, and give each JPG's picture the colour of its box."""
        if found:
            about.setText("Original, the yellow box shows the crop" if len(found) == 1
                          else "Original, the coloured boxes show the crops")
        if len(self._files.jpgs) < 2:
            return
        for i, (_crop, names) in enumerate(found):
            for name in names:
                self._pics[name].setStyleSheet(
                    f"border: 3px solid {BOX_COLOURS[i % len(BOX_COLOURS)]};")

    @staticmethod
    def _crop(path: Path):
        from gui.picture_provider import crop_for
        try:
            return crop_for(path)
        except Exception as e:                    # an unreadable sidecar: no outline
            logger.debug(f"No crop read for {path.name}: {e}")
            return None

    # ── comparing ────────────────────────────────────────────────────────────
    def _chosen(self) -> list:
        return ([p for p, t in self._ticks.items() if t.isChecked()] if self._ticks
                else list(self._files.jpgs))

    def _update_compare(self, *_):
        ok = len(self._chosen()) == 2
        self._compare.setEnabled(ok)
        self._compare.setToolTip("" if ok else "Tick two JPGs first.")

    def _do_compare(self):
        chosen = self._chosen()
        if len(chosen) == 2:
            _Compare(self, chosen, self._delete_part).exec()

    # ── deleting ─────────────────────────────────────────────────────────────
    def _question(self, jpg: Path, along: list, best: Path, used: bool) -> str:
        text = "This goes to the trash:\n\n" + "\n".join(f"  • {p.name}" for p in [jpg, *along])
        one = len(self._files.jpgs) == 2
        if any(is_raw(p) for p in self._files.originals):
            text += f"\n\nThe RAW picture and {'the other JPG' if one else 'other JPGs'} stay."
        else:
            text += f"\n\nThe other {'JPG stays' if one else 'JPGs stay'}."
        if used:
            text += f"\n\nThe website will then use {best.name}."
        blog = self._blog_names()
        if blog is None:
            text += ("\n\nThe list of blog pictures could not be read, so this JPG may be "
                     "in a blog of this trip.")
        elif jpg.name.lower() in {n.lower() for n in blog}:
            text += ("\n\nThis JPG is in a blog of this trip. Write that blog again "
                     "afterwards.")
        return text

    def _delete(self, jpg: Path, parent=None) -> bool:
        """Ask, then move to the trash. True when the files were read again."""
        parent = parent or self
        try:                       # the folder may have changed since it was shown
            files = pf.files_of(self._folder, self._picture)
        except OSError as e:
            QMessageBox.warning(parent, "Delete this JPG", f"The folder cannot be read:\n{e}")
            self._reload()
            return True
        why = (self._blocked()
               or ("" if jpg in files.jpgs else "This JPG is no longer in the folder.")
               or pf.keep_reason(jpg, files, self._makers))
        if why:
            if why != VIEW_ONLY:
                QMessageBox.information(parent, "Delete this JPG", why)
            self._reload()
            return True
        along = pf.goes_along(jpg)
        best = Path(pf.best_jpg([p for p in files.jpgs if p != jpg]))
        used = Path(pf.best_jpg(files.jpgs)) == jpg
        if QMessageBox.question(
                parent, "Delete this JPG", self._question(jpg, along, best, used),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
            return False
        from engine.trip_trash import trash_files
        try:
            trash_files([jpg, *along], self._trash_dir(jpg), self._picture)
        except OSError as e:
            QMessageBox.warning(parent, "Delete this JPG",
                                f"{jpg.name} could not be moved to the trash. Is it open in "
                                f"another program? Nothing was deleted.\n\n{e}")
            return False
        self.changed = True
        self._col.forget_jpg(self._key, [p.name for p in [jpg, *along]], best)
        self._reload()
        return True

    def done(self, result):
        self._loader.cancel_all()
        super().done(result)


def show_picture_files(host, key, parent=None, frozen=False) -> bool:
    """Open the window for `key` of a viewer; True when a JPG was deleted. The
    viewer may offer picture_files_trash(jpg) and picture_files_blog(); without
    them the window is view only."""
    col = getattr(host, "_collection", None)
    if col is None or not key:
        return False
    dlg = PictureFilesDialog(parent or host, col, key,
                             trash_dir=getattr(host, "picture_files_trash", None),
                             blog_names=getattr(host, "picture_files_blog", None),
                             frozen=frozen)
    dlg.exec()
    changed = dlg.changed
    dlg.deleteLater()
    return changed
