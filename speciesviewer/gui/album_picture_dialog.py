"""Choose the part of a picture that becomes a trip's or album's cover.

ONE JOB: show the picture with a 4:3 frame the person moves and sizes (the
whole picture, or a part of it), show the 600x450 that will be written, and on
"Use this picture" hand the frame to utils.album_picture.set_album_picture.
Nothing is written before that button.

A bird is rarely centred, and a 3:2 photograph loses about 12% off each side
becoming 4:3; the frame starts as the largest centred 4:3 (what was always
written) and can be moved or made smaller. Plain mouse drag (no Ctrl/Shift),
the Size slider and the arrow keys all work, as in the banner window.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QMessageBox, QSlider,
    QVBoxLayout,
)

from utils.album_picture import (
    ALBUM_PICTURE_SIZE, is_seeded_default, render_cover, set_album_picture,
    target_path,
)

logger = logging.getLogger("speciesviewer")

RATIO = ALBUM_PICTURE_SIZE[0] / ALBUM_PICTURE_SIZE[1]      # 4:3


def _pil_to_pixmap(img) -> QPixmap:
    data = img.convert("RGB").tobytes("raw", "RGB")
    qimg = QImage(data, img.width, img.height, img.width * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(qimg.copy())      # copy: the buffer is temporary


class AlbumPictureDialog(QDialog):
    def __init__(self, parent, source, album_root, album_name="", kind="album"):
        super().__init__(parent)
        self._kind = kind
        self.setWindowTitle(f"Use as {kind} picture")
        self._source = Path(source)
        self._album_root = Path(album_root)
        self.written: Path | None = None

        try:
            from utils.album_banner import load_source
            self._img = load_source(self._source)      # upright; a RAW works too
        except Exception as e:
            logger.warning(f"album picture: could not read {self._source}: {e}")
            QMessageBox.warning(parent, f"Use as {kind} picture",
                                f"Could not read that picture:\n\n{e}")
            self._failed = True
            return
        self._failed = False

        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        name = album_name or self._album_root.name
        intro = QLabel(
            f"Make the picture of {kind} <b>{name}</b> from "
            f"<b>{self._source.name}</b>. Drag the frame (or use the arrow keys) and "
            f"set its size: all the way right is the whole picture.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        from gui.banner_crop_dialog import _BandView
        top = QHBoxLayout()
        self._view = _BandView(self._img, self._changed, ratio=RATIO,
                               height_share=0.55)
        top.addWidget(self._view)
        side = QVBoxLayout()
        w, h = ALBUM_PICTURE_SIZE
        side.addWidget(QLabel(f"<b>What is written ({w}×{h})</b>"))
        self._preview = QLabel()
        self._preview.setFixedSize(w // 2, h // 2)
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setStyleSheet("border: 1px solid #bbb;")
        side.addWidget(self._preview)
        side.addStretch()
        top.addLayout(side)
        lay.addLayout(top)

        size_row = QHBoxLayout()
        size_row.addWidget(QLabel("Size:"))
        self._slider = QSlider(Qt.Orientation.Horizontal)
        # In picture pixels: from exactly 600 wide (1:1, never enlarged) up to
        # the widest 4:3 the picture holds.
        iw, ih = self._img.size
        widest = int(min(iw, ih * RATIO))
        self._slider.setRange(min(w, widest), widest)
        self._slider.setValue(widest)
        self._slider.setSingleStep(20)
        self._slider.setPageStep(200)
        self._slider.setEnabled(widest > w)
        self._slider.setToolTip(f"How much of the picture the frame holds. All the "
                                f"way left is exactly {w} pixels: no scaling.")
        self._slider.valueChanged.connect(self._on_size)
        size_row.addWidget(self._slider, 1)
        self._size_note = QLabel("")
        size_row.addWidget(self._size_note)
        lay.addLayout(size_row)

        notes = []
        # Replacing the shipped placeholder is nothing; replacing a picture the
        # user chose (or made by hand) deserves to be said out loud.
        if not is_seeded_default(self._album_root):
            cur = target_path(self._album_root)
            warn = QLabel(
                f"⚠ <b>{cur.name}</b> is not the default placeholder — it will be "
                f"replaced. The current one is kept as a dated copy "
                f"(<i>{cur.stem}-YYYYMMDD-HHMMSS{cur.suffix}</i>), which Browse ▸ "
                f"Choose a file… can bring back.")
            warn.setWordWrap(True)
            warn.setStyleSheet("color: #b8860b; font-size: 11px;")
            lay.addWidget(warn)
            notes.append(warn)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Use this picture")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

        # The 600x450 is re-rendered a moment after the last move.
        self._redraw = QTimer(self)
        self._redraw.setSingleShot(True)
        self._redraw.setInterval(120)
        self._redraw.timeout.connect(self._render_preview)
        self._changed()
        self._view.setFocus()
        width = self._view.width() + w // 2 + 16
        for lbl in [intro, *notes]:
            lbl.setFixedWidth(width)
            lbl.setMinimumHeight(lbl.heightForWidth(width))
        lay.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
        self.adjustSize()

    def box(self):
        return self._view.box()

    def _on_size(self, v):
        self._view.size_share = v / self._img.size[0]
        self._view._settle()

    def _changed(self):
        bw = self.box()[2] - self.box()[0]
        w = ALBUM_PICTURE_SIZE[0]
        if bw < w:
            tail = f"the picture is smaller than {w} wide, so it is enlarged"
        elif bw <= w:
            tail = "1:1, not scaled"
        else:
            tail = f"from {bw} px of the picture"
        self._size_note.setText(tail)
        self._redraw.start()

    def _render_preview(self):
        cover = render_cover(self._img, box=self.box())
        self._preview.setPixmap(_pil_to_pixmap(cover).scaled(
            self._preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))

    def _save(self):
        try:
            written = set_album_picture(self._source, self._album_root,
                                        image=self._img, box=self.box())
        except Exception as e:
            logger.warning(f"album picture: write failed: {e}")
            QMessageBox.warning(self, f"Use as {self._kind} picture",
                                f"Could not write the picture:\n\n{e}")
            return
        self.written = written
        self.accept()
