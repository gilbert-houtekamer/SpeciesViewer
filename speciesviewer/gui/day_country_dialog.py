"""Ask the country of a day whose pictures do not say where they were taken.

ONE JOB: before AI… names a day without any place, ask once: use a country,
go on without one, or stop to add the places first (engine.day_country keeps
the answer per day).

INVARIANT: asked only when no picture of the day has a place and the day was
not answered before; Cancel changes nothing and remembers nothing.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox, QCompleter, QDialog, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout)

from gui.widgets import wrapped

USE, WITHOUT, CANCEL = "use", "without", "cancel"

TEXT = ("With the country, the AI names only species found there: far fewer "
        "wrong names. The country is used by the AI only; nothing is written into "
        "the pictures. To give them their real places first (a tracklog, or "
        "Edit location… on the pictures), cancel.")


class DayCountryDialog(QDialog):
    def __init__(self, parent=None, suggest: str = "", recent=()):
        super().__init__(parent)
        from engine.countries import all_countries
        from gui.ai_countries_dialog import _lang
        self.setWindowTitle("Where were these pictures taken?")
        self.answer = CANCEL
        lay = QVBoxLayout(self)
        head = QLabel("This day's pictures don't say where they were taken")
        f = head.font()
        f.setBold(True)
        head.setFont(f)
        lay.addWidget(head)
        lay.addWidget(wrapped(TEXT))
        self._chosen = ""
        self.recent_buttons = []
        if recent:                          # one click: use that country
            from engine.countries import country_name
            quick = QHBoxLayout()
            quick.addWidget(QLabel("Recent:"))
            for iso in recent:
                b = QPushButton(country_name(iso, _lang()) or iso)
                b.setAutoDefault(False)
                b.setToolTip(f"Use {country_name(iso, _lang()) or iso} for this day")
                b.clicked.connect(lambda _=False, iso=iso: self._pick(iso))
                quick.addWidget(b)
                self.recent_buttons.append(b)
            quick.addStretch(1)
            lay.addLayout(quick)
        row = QHBoxLayout()
        row.addWidget(QLabel("Country (type part of its name):"))
        self._combo = QComboBox()
        self._combo.setEditable(True)
        self._combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        for iso, name in all_countries(_lang()):
            self._combo.addItem(f"{name} ({iso})", iso)
        c = self._combo.completer()
        c.setFilterMode(Qt.MatchFlag.MatchContains)
        c.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self._combo.setCurrentIndex(self._combo.findData(suggest) if suggest else -1)
        row.addWidget(self._combo, 1)
        lay.addLayout(row)
        buttons = QHBoxLayout()
        self._use = QPushButton("Use this country")
        without = QPushButton("Go on without a country")
        cancel = QPushButton("Cancel — add the places first")
        self._use.clicked.connect(lambda: self._done(USE))
        without.clicked.connect(lambda: self._done(WITHOUT))
        cancel.clicked.connect(self.reject)
        for b in (self._use, without, cancel):
            b.setAutoDefault(False)
            buttons.addWidget(b)
        self._use.setDefault(True)
        lay.addLayout(buttons)
        self._combo.currentTextChanged.connect(self._check)
        self._check()
        self.resize(560, self.sizeHint().height())

    def region(self) -> str:
        if self._chosen:
            return self._chosen
        i = self._combo.findText(self._combo.currentText())
        return self._combo.itemData(i) if i >= 0 else ""

    def _check(self, *_):
        self._use.setEnabled(bool(self.region()))

    def _pick(self, iso: str):
        self._chosen = iso
        self._done(USE)

    def _done(self, answer: str):
        self.answer = answer
        self.accept()


def ask_day_country(parent, folder) -> tuple[bool, str]:
    """(go on?, country code or "") for a day without places. Asks only the
    first time for this day; the answer is remembered (Cancel is not)."""
    from engine import day_country
    known = day_country.get(folder)
    if known is not None:
        return True, known
    dlg = DayCountryDialog(parent, day_country.last(), day_country.recent())
    dlg.exec()
    if dlg.answer == USE:
        iso = dlg.region()
        day_country.put(folder, iso)
        return True, iso
    if dlg.answer == WITHOUT:
        day_country.put(folder, "")
        return True, ""
    return False, ""
