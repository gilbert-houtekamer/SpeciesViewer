"""Settings ▸ Author & rights — the defaults for a picture's author, copyright
and licence.

ONE JOB: edit the four defaults of engine.picture_rights and its two switches:
put them into new pictures when a card is read, show the author on the website. Saved the moment a field
is left or the box is ticked, like the Cards page.

INVARIANT: this page writes settings only — never a picture or a sidecar.
"""
from __future__ import annotations

from PyQt6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                             QGroupBox, QLineEdit, QVBoxLayout)

from gui.widgets import wrapped

_PLACEHOLDER = {
    "author": "e.g. Jan Jansen",
    "copyright": "e.g. © {year} {author}",
    "terms": "e.g. All rights reserved, or CC BY-NC 4.0",
    "url": "e.g. https://creativecommons.org/licenses/by-nc/4.0/",
}


class AuthorRightsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Author & rights")
        from engine import picture_rights as pr
        root = QVBoxLayout(self)
        root.addWidget(wrapped(
            "Who made your pictures and how others may use them. These are standard "
            "fields: PhotoLab shows the first two as Author and Copyright, and "
            "Lightroom and Photo Mechanic read all four. In the Editor you can see "
            "and change them per picture, under AUTHOR & RIGHTS."))

        box = QGroupBox("Your defaults")
        form = QFormLayout(box)
        self._edits = {}
        current = pr.defaults()
        for key, label, _tag, _cam in pr.FIELDS:
            e = QLineEdit(current.get(key, ""))
            e.setPlaceholderText(_PLACEHOLDER[key])
            e.editingFinished.connect(lambda k=key, w=e: pr.save_default(k, w.text()))
            form.addRow(label + ":", e)
            self._edits[key] = e
            if key == "copyright":
                self.auto_copyright = QCheckBox(
                    "Automatic: “© year author” — e.g. © 2016 "
                    + (current.get("author") or "your name"))
                self.auto_copyright.setChecked(current.get("copyright") == pr.STANDARD_COPYRIGHT)
                self.auto_copyright.toggled.connect(self._on_auto_copyright)
                form.addRow("", self.auto_copyright)
        form.addRow(wrapped(
            "{year} becomes the year the picture was taken, {author} the picture's "
            "author — the name the camera wrote, else yours. Usage terms is the "
            "licence in words; the licence URL links to its full text or to your own "
            "terms."))
        self._on_auto_copyright(self.auto_copyright.isChecked(), save=False)
        root.addWidget(box)

        auto = QGroupBox("New pictures")
        al = QVBoxLayout(auto)
        self.fill_box = QCheckBox("Add these to new pictures when reading a card or folder")
        self.fill_box.setChecked(pr.fill_on_card_read())
        self.fill_box.toggled.connect(pr.set_fill_on_card_read)
        al.addWidget(self.fill_box)
        al.addWidget(wrapped(
            "Only fields that are still empty are filled: a name or copyright your "
            "camera already wrote is kept. They go into the XMP sidecar made for "
            "each RAW; the RAW itself is not changed, and neither is a JPG or HEIC "
            "copied from the card. For those, and for older pictures, use “Fill "
            "empty from my defaults” in the Editor."))
        root.addWidget(auto)
        web = QGroupBox("Your website")
        wl = QVBoxLayout(web)
        self.web_box = QCheckBox("Show my name at the foot of every page")
        self.web_box.setChecked(pr.line_on_website())
        self.web_box.toggled.connect(pr.set_line_on_website)
        wl.addWidget(self.web_box)
        wl.addWidget(wrapped(
            "A small line such as “Photos © Jan Jansen”, with the author you filled "
            "in above. Your pictures are yours without it; it tells visitors whom to "
            "ask. Pages that are already published get it when they are made again: "
            "Master ▸ Rebuild Websites for the master and the albums, Publish Day "
            "for a trip."))
        root.addWidget(web)
        root.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self._close)
        root.addWidget(buttons)

    def _on_auto_copyright(self, on: bool, save: bool = True):
        """Ticked: the copyright is the standard line and can't be typed over.
        Unticked: the field is free again (the standard line stays as a start)."""
        from engine import picture_rights as pr
        e = self._edits["copyright"]
        if on:
            e.setText(pr.STANDARD_COPYRIGHT)
        e.setReadOnly(on)
        e.setEnabled(not on)
        if save:
            pr.save_default("copyright", e.text())

    def _close(self):
        # A field still being typed in has not had its editingFinished yet.
        from engine import picture_rights as pr
        for key, e in self._edits.items():
            pr.save_default(key, e.text())
        self.accept()
