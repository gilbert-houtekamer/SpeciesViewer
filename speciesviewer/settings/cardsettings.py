"""Settings ▸ Cards — choosing pictures before copying them from a card.

ONE JOB: the settings of "Choose before copying" (docs/plans/cull_on_card_plan.md)
and the cards it keeps: the preview size, what happens to the blue and purple
pictures left on a card, and a table of every card kept for choosing, across all
trips, with releasing its previews.

INVARIANT: releasing removes previews from this computer's cache only — never a
picture, never an XMP, never the trip's record of what is on a card.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup,
                             QComboBox, QDialog, QDialogButtonBox, QGroupBox,
                             QHBoxLayout, QLabel,
                             QHeaderView, QMessageBox, QPushButton, QRadioButton,
                             QTableWidget, QTableWidgetItem, QVBoxLayout)

from gui.widgets import wrapped

COLUMNS = ["Card", "Trip", "Days", "Not copied yet", "Left on the card", "Copied",
           "Previews", "In the computer"]


def _mb(b: int) -> str:
    if b >= 1e9:
        return f"{b / 1e9:.1f} GB"
    return f"{b / 1e6:.1f} MB" if b < 10e6 else f"{b / 1e6:,.0f} MB"


class CardSettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cards")
        self._rows: list[dict] = []
        root = QVBoxLayout(self)
        root.addWidget(wrapped(
            "With “Choose before copying” in Read Card or Folder you choose your "
            "pictures from previews kept on this computer, and copy only the keepers "
            "later. These settings are for that."))

        from engine import card_catalogue as cc
        size = QGroupBox("Previews")
        sl = QVBoxLayout(size)
        row = QHBoxLayout()
        row.addWidget(QLabel("Longest side:"))
        self.size_box = QComboBox()
        for edge in (*cc.SIZE_STEPS, cc.CAMERA_OWN):
            text = ("as large as the camera made it" if edge == cc.CAMERA_OWN else
                    f"{edge} pixels" + (" (recommended)" if edge == cc.DEFAULT_EDGE else ""))
            self.size_box.addItem(text, edge)
        row.addWidget(self.size_box)
        row.addStretch()
        sl.addLayout(row)
        sl.addWidget(wrapped(
            "Large previews take more room and more time to handle, but can make the "
            "AI more sensitive: it finds the animal at 1280 pixels, names it from a "
            "cut-out of at most 1024 pixels, and measures sharpness on the preview "
            "itself. 3200 is a good compromise. Each step takes about twice the room "
            "of the one before; a camera whose own picture is smaller keeps its own "
            "size. Applies to the next card you read — keep one size for all the "
            "cards of a day."))
        self.size_note = wrapped("")
        sl.addWidget(self.size_note)
        root.addWidget(size)

        stay = QGroupBox("Blue and purple pictures left on the card")
        stl = QVBoxLayout(stay)
        self._shown = QRadioButton(
            "Keep showing them — change your mind and copy them later, as long as "
            "the card is not formatted")
        self._hidden = QRadioButton(
            "Put them out of sight — once the keepers are copied, the others no longer "
            "show in the day and are never copied")
        self._stay_group = QButtonGroup(self)
        for b in (self._shown, self._hidden):
            self._stay_group.addButton(b)
            stl.addWidget(b)
        stl.addWidget(wrapped(
            "Out of sight keeps the days clean. Nothing is forgotten: switch back to "
            "“Keep showing them” and they return, as long as their previews are kept."))
        root.addWidget(stay)

        cards = QGroupBox("Cards kept for choosing")
        cl = QVBoxLayout(cards)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        hdr = self.table.horizontalHeader()
        for c in range(len(COLUMNS) - 1):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(len(COLUMNS) - 1, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._update_release)
        cl.addWidget(self.table)
        self.total = wrapped("")
        cl.addWidget(self.total)
        row = QHBoxLayout()
        self.release_btn = QPushButton("Release the previews of this card…")
        self.release_btn.setToolTip("Removes its previews from this computer. The "
                                    "pictures on the card, their XMPs and the trip's "
                                    "record of the card are not touched.")
        self.release_btn.clicked.connect(self._on_release)
        row.addWidget(self.release_btn)
        again = QPushButton("Look again")
        again.setToolTip("Count again, and look which cards are in the computer now.")
        again.clicked.connect(self._load)
        row.addWidget(again)
        row.addStretch()
        cl.addLayout(row)
        root.addWidget(cards, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.accept)
        root.addWidget(buttons)

        self._read_settings()
        self.size_box.currentIndexChanged.connect(self._save_size)
        self._stay_group.buttonToggled.connect(self._save_stay)
        self._load()
        self.resize(900, 640)

    # ── the two settings: saved the moment they change ───────────────────────
    def _read_settings(self):
        from engine.card_catalogue import preview_edge, stayed_shown
        self.size_box.setCurrentIndex(max(0, self.size_box.findData(preview_edge())))
        (self._shown if stayed_shown() else self._hidden).setChecked(True)

    def _save_size(self, index):
        from utils.config import set_setting
        edge = self.size_box.itemData(index)
        set_setting("cardcatalogue", "preview_size", str(edge) if edge else "camera")

    def _save_stay(self, button, checked):
        if checked:
            from utils.config import set_setting
            set_setting("cardcatalogue", "stayed",
                        "shown" if button is self._shown else "hidden")
            self._refresh_overview()

    def _refresh_overview(self):
        """The trip overview's Pictures and On card cells follow this setting."""
        mw = self.parent()
        if mw is not None and getattr(mw, "trip_table", None) is not None:
            try:
                from gui.trip_overview import populate_trip_overview
                populate_trip_overview(mw)
            except Exception:
                pass

    # ── the cards ────────────────────────────────────────────────────────────
    def _load(self):
        from engine import card_catalogue as cc
        from utils.config import get_trips_root
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            open_root = cc.open_trip()[0]
            self._rows = cc.all_cards(get_trips_root(), extra_trips=[open_root])
        except Exception as e:
            self._rows = []
            self.total.setText(f"❌ The kept cards cannot be read: {e}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.table.setRowCount(len(self._rows))
        for i, r in enumerate(self._rows):
            gone = r["trip_root"] is None
            offline = r.get("offline", "")
            days = (r["first_day"] if r["first_day"] == r["last_day"]
                    else f"{r['first_day']} – {r['last_day']}")
            on = r["waiting"] + r["stayed"]
            where = ("—" if not on else
                     f"✅ {r['where']}" if r["where"] else "✖ not in")
            cells = [r["label"] or ("(drive not attached)" if offline else "(trip removed)"),
                     r["trip"], days,
                     str(r["waiting"]) if not gone else "", str(r["stayed"]) if not gone else "",
                     str(r["copied"]) if not gone else "",
                     f"{r['previews']} · {_mb(r['bytes'])}" if r["previews"] else "released",
                     where if not gone else (
                         f"the drive {offline} is not attached" if offline
                         else "the trip is no longer here")]
            for c, text in enumerate(cells):
                it = QTableWidgetItem(text)
                if c in (3, 4, 5, 6):
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(i, c, it)
        total = sum(r["bytes"] for r in self._rows)
        n = sum(r["previews"] for r in self._rows)
        self.total.setText(
            f"All card previews together: {n} picture(s), {_mb(total)}, in "
            f"{cc.preview_root()}." if self._rows else
            "No card is kept for choosing on this computer.")
        if n:
            self.size_note.setText(f"Your previews so far: {_mb(total / n)} a picture on "
                                   f"average.")
        self._update_release()

    def _selected(self) -> dict | None:
        rows = self.table.selectionModel().selectedRows()
        return self._rows[rows[0].row()] if rows else None

    def _update_release(self):
        r = self._selected()
        # Previews of a trip on a drive that is not attached are not unused.
        self.release_btn.setEnabled(bool(r and r["previews"] and not r.get("offline")))

    def _on_release(self):
        from engine import card_catalogue as cc
        r = self._selected()
        if not r or not r["previews"] or r.get("offline"):
            return
        if r["trip_root"] is None:
            text = (f"Remove the {r['previews']} card preview(s) of “{r['trip']}” from "
                    f"this computer ({_mb(r['bytes'])})?\n\nThat trip is no longer "
                    f"here, so nothing uses them.")
        else:
            text = (f"Remove the {r['previews']} preview(s) of card “{r['label']}” "
                    f"(trip {r['trip']}) from this computer ({_mb(r['bytes'])})?")
            if r["waiting"]:
                text += (f"\n\n{r['waiting']} of its pictures are not copied yet. "
                         f"Without previews you can only look at them with the card in.")
            if r["stayed"]:
                text += (f"\n\nThe {r['stayed']} blue or purple picture(s) left on the "
                         f"card no longer show, so they can no longer be brought back.")
            text += ("\n\nThe pictures on the card, their XMPs and the trip's record of "
                     "the card are not touched.")
        if QMessageBox.question(self, "Release the previews", text) \
                != QMessageBox.StandardButton.Yes:
            return
        if r["trip_root"] is None:
            n, freed = cc.release_gone_trip(r["trip_id"])
        else:
            n, freed = cc.release_card(r["trip_root"], r["trip_id"], r["card"])
        self._load()
        self.total.setText(f"Released {n} preview(s), {_mb(freed)} freed. "
                           + self.total.text())
