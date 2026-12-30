"""Set rating / color for one picture or a selection.

ONE JOB: ask which stars and which colour, showing what the pictures have now.
The caller writes them.

INVARIANT: what was not touched is not changed: it comes back as None. The grids
used to write the stars of an untouched row as well, so giving a selection a
colour took all its stars away (2026-12-30).

Stars and colour are looked at separately. What all pictures share is shown; what
differs is left open and looks grey, with a line saying so. "No stars" and "No color" clear,
also when the row is open and there is nothing to click off.
"""
from __future__ import annotations

from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QGraphicsOpacityEffect,
                             QGridLayout, QLabel, QPushButton, QVBoxLayout)

from gui import theme


def shared(values):
    """The value all have in common, or None when they differ."""
    values = set(values)
    return values.pop() if len(values) == 1 else None


def _color(item) -> str:
    return (getattr(item, "color", "") or "").capitalize()


class RatingColorDialog(QDialog):
    def __init__(self, parent, items, *, can_rate=True, can_color=True):
        super().__init__(parent)
        from gui.rating_editor import ColorSelector, StarWidget
        n = len(items)
        many = f"{n} picture{'s' if n != 1 else ''}"
        self.setWindowTitle(f"Set rating / color — {many}")
        self._stars_now = shared(int(getattr(i, "rating", 0) or 0) for i in items)
        self._color_now = shared(_color(i) for i in items)
        self._stars = self._color = None            # None: not touched
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"Apply to {many}:"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        lay.addLayout(grid)

        self.stars = StarWidget(self._stars_now or 0)
        self.no_stars = QPushButton("No stars")
        self._stars_note = self._row(grid, 0, "Rating:", self.stars, self.no_stars,
                                     self._stars_now is None)
        self.stars.rating_changed.connect(self._on_stars)
        self.no_stars.clicked.connect(lambda: (self.stars.set_rating(0), self._on_stars(0)))

        self.colors = ColorSelector(self._color_now or "")
        self.no_color = QPushButton("No color")
        self._color_note = self._row(grid, 2, "Color:", self.colors, self.no_color,
                                     self._color_now is None)
        self.colors.color_changed.connect(self._on_color)
        self.no_color.clicked.connect(lambda: (self.colors.set_color(""), self._on_color("")))
        for w in (self.stars, self.no_stars):
            w.setEnabled(can_rate)
        for w in (self.colors, self.no_color):
            w.setEnabled(can_color)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)
        btns.button(QDialogButtonBox.StandardButton.Ok).setDefault(True)

    @staticmethod
    def _row(grid, row, title, widget, clear, differs) -> QLabel:
        clear.setAutoDefault(False)
        grid.addWidget(QLabel(title), row, 0)
        grid.addWidget(widget, row, 1)
        grid.addWidget(clear, row, 2)
        note = QLabel("They differ now, and stay as they are.\n"
                      "Click to give them all the same." if differs else "")
        note.setStyleSheet(f"color: {theme.INK_FAINT};")
        note.setVisible(differs)
        grid.addWidget(note, row + 1, 1, 1, 2)
        if differs:                 # looks grey: nothing will change; a click wakes it
            for w in (widget, clear):
                faint = QGraphicsOpacityEffect(w)
                faint.setOpacity(0.4)
                w.setGraphicsEffect(faint)
        return note

    @staticmethod
    def _wake(*widgets):
        for w in widgets:
            w.setGraphicsEffect(None)

    def _on_stars(self, n: int):
        self._stars = n
        self._wake(self.stars, self.no_stars)
        self._stars_note.setText("All will have no stars." if n == 0 else
                                 f"All will have {n} star{'s' if n != 1 else ''}.")

    def _on_color(self, name: str):
        self._color = name
        self._wake(self.colors, self.no_color)
        self._color_note.setText(f"All will be {name.lower()}." if name else
                                 "All will have no color.")

    def chosen(self):
        """(stars or None, color or None): only what really changes something."""
        return (None if self._stars == self._stars_now else self._stars,
                None if self._color == self._color_now else self._color)


def ask_rating_color(parent, collection, keys, *, can_rate=True, can_color=True):
    """(stars, color) to write, None for the one to leave alone; None when there is
    nothing to do (cancelled, or nothing changed). Stars 0 and color "" clear."""
    items = []
    for k in keys:
        try:
            items.append(collection.item_for_key(k))
        except (ValueError, KeyError):
            continue
    if not items:
        return None
    dlg = RatingColorDialog(parent, items, can_rate=can_rate, can_color=can_color)
    ok = dlg.exec() == QDialog.DialogCode.Accepted
    stars, color = dlg.chosen()
    dlg.deleteLater()
    return (stars, color) if ok and (stars, color) != (None, None) else None
