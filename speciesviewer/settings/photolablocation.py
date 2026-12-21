"""Where DxO PhotoLab is installed.

This used to be a field at the bottom of Global Settings, which put the DxO
options in three unrelated places (Global, PhotoLab Denoise, Sidecar Behaviour).
They now live together under File ▸ Settings ▸ Interfaces to Lightroom and
PhotoLab, and this is the "where is it" half of that group.

The key itself is unchanged — [Global] dxo_path — so nothing that reads it has to
move with it (large_image_view.dxo_executable is the reader).
"""

import os
import sys
from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QFileDialog, QDialogButtonBox, QFrame,
)

from utils.config import _config, persist_config

_WIN_DEFAULT = r"C:\Program Files\DxO\DxO PhotoLab 9\DxO.PhotoLab.exe"


def default_path() -> str:
    """Where PhotoLab is installed when nothing is set: on Windows the newest one
    in the standard install folder; on a Mac the newest PhotoLab app in /Applications (an
    install by dragging is named DXOPhotoLab9.app)."""
    import re

    def _number(p):              # "DXOPhotoLab10" is newer than "...9": by number, not text
        return int((re.findall(r"\d+", p.stem if p.suffix else p.name) or [0])[-1])

    if sys.platform == "darwin":
        apps = Path("/Applications")
        found = sorted(list(apps.glob("DXOPhotoLab*.app")) + list(apps.glob("DxO PhotoLab*.app")),
                       key=_number)
        return str(found[-1]) if found else "/Applications/DXOPhotoLab9.app"
    found = [p for p in Path(_WIN_DEFAULT).parent.parent.glob("DxO PhotoLab */DxO.PhotoLab.exe")]
    found.sort(key=lambda p: int((re.findall(r"\d+", p.parent.name) or [0])[-1]))
    return str(found[-1]) if found else _WIN_DEFAULT


def photolab_number(path) -> int:
    """The PhotoLab version a program path names ('DxO PhotoLab 10\\DxO.PhotoLab.exe',
    'DXOPhotoLab10.app'), or 0 when it names none."""
    import re
    for part in reversed(Path(str(path or "")).parts):
        if "photolab" in part.lower():
            nums = re.findall(r"\d+", part)
            if nums:
                return int(nums[-1])
    return 0


def is_program(path) -> bool:
    """A PhotoLab program is there: the .exe on Windows; on a Mac the .app,
    which is a folder, not a file (2026-12-03: a working PhotoLab 9 was
    reported "Nothing at that path")."""
    if not path:
        return False
    p = Path(path)
    if sys.platform == "darwin" and p.suffix.lower() == ".app":
        return p.is_dir()
    return p.is_file()


_DEFAULT = default_path()       # kept for readers of the old name


class PhotoLabLocationDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PhotoLab Location")
        self.setMinimumWidth(620)

        root = QVBoxLayout(self)
        root.setSpacing(8)

        intro = QLabel(
            "Where DxO PhotoLab is installed. SpeciesViewer uses this to open a "
            "picture — or a whole day — in PhotoLab.")
        intro.setWordWrap(True)
        root.addWidget(intro)

        row = QHBoxLayout()
        row.addWidget(QLabel("PhotoLab program"))
        self.field = QLineEdit(
            _config.get("Global", "dxo_path", fallback=default_path()))
        row.addWidget(self.field)
        browse = QPushButton("Browse")
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        root.addLayout(row)

        self.hint = QLabel("")
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet("font-size: 11px;")
        root.addWidget(self.hint)
        # A newer PhotoLab installed than the one set (an upgrade installs
        # beside the old one, and nothing switches over by itself).
        self.newer = QLabel("")
        self.newer.setWordWrap(True)
        self.newer.setStyleSheet("font-size: 11px;")
        self.use_newer = QPushButton("")
        self.use_newer.clicked.connect(
            lambda: self.field.setText(self._newest))
        newer_row = QHBoxLayout()
        newer_row.addWidget(self.newer, 1)
        newer_row.addWidget(self.use_newer)
        root.addLayout(newer_row)
        self._newest = default_path()

        self.field.textChanged.connect(self._check)
        self._check(self.field.text())

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        root.addWidget(sep)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _check(self, text):
        """Say straight away whether the path is real — an install that has moved
        (a PhotoLab upgrade renames the folder: 'DxO PhotoLab 9' → '10') otherwise
        only shows up much later, as a failure to open a picture."""
        path = (text or "").strip()
        self._show_newer(path)
        if not path:
            self.hint.setText("No path set — the default install location will be tried.")
            self.hint.setStyleSheet("color: #888; font-size: 11px;")
        elif is_program(path):
            self.hint.setText("✅ Found.")
            self.hint.setStyleSheet("color: #2e7d32; font-size: 11px;")
        else:
            self.hint.setText("⚠ Nothing at that path — opening a picture in PhotoLab will fail.")
            self.hint.setStyleSheet("color: #c0392b; font-size: 11px;")

    def _show_newer(self, path):
        """Offer the newest PhotoLab when the one set is older; and say that
        the computer's own choice of program for a RAW is separate."""
        newest = getattr(self, "_newest", "")
        have, best = photolab_number(path), photolab_number(newest)
        if not (is_program(newest) and best > have):
            self.newer.setText("")
            self.newer.hide()
            self.use_newer.hide()
            return
        if sys.platform == "darwin":
            own = ("The Finder keeps its own choice of program for opening a RAW: "
                   "change it with Get Info ▸ Open with ▸ Change All….")
        else:
            own = ("Windows keeps its own choice of program for a double-click on a "
                   "RAW in Explorer: change it in Windows Settings ▸ Apps ▸ Default "
                   "apps.")
        self.newer.setText(f"PhotoLab {best} is installed as well. SpeciesViewer "
                           f"uses the program above until you change it. {own}")
        self.use_newer.setText(f"Use PhotoLab {best}")
        self.newer.show()
        self.use_newer.show()

    def _browse(self):
        from utils.start_folder import start_folder
        mac = sys.platform == "darwin"
        start = start_folder(self.field.text(), "/Applications" if mac else "C:/Program Files")
        path, _ = QFileDialog.getOpenFileName(
            self, "Select the DxO PhotoLab program", start,
            "Apps (*.app)" if mac else "Programs (*.exe);;All files (*)")
        if path:
            self.field.setText(str(Path(path)))     # without the "/" a Mac puts after .app

    def _save(self):
        if not _config.has_section("Global"):
            _config.add_section("Global")
        _config.set("Global", "dxo_path", self.field.text().strip())
        persist_config()
        self.accept()
