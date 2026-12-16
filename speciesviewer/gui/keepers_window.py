"""Copy the keepers: the one window for copying pictures chosen before copying.

ONE JOB: show, per day and card, the open trip's pictures that are still on a
card (engine.card_catalogue.waiting_days) and whether each card is in the
computer. Then copy the keepers of the ticked rows (keeper_plan + copy_keepers)
on a worker thread, with progress. Opened from the trip overview's "On card"
column, the culling viewer and Read Card or Folder; see
docs/plans/cull_on_card_plan.md, step 5.

INVARIANT: nothing is deleted, on a card or in the trip. Blue and purple pictures
are not copied, and the confirm box says first that they stay only on their card.
That is not final: given another colour, the next copy brings them in.
"""
from __future__ import annotations

import logging
import time

from PyQt6.QtCore import QObject, QThread, Qt, pyqtSignal
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QMessageBox,
                             QProgressBar, QPushButton, QTableWidget,
                             QTableWidgetItem, QVBoxLayout)

from gui.widgets import wrapped

logger = logging.getLogger("speciesviewer")

DAY_COL, CARD_COL, KEEP_COL, STAY_COL, WHERE_COL = range(5)


class _Job(QObject):
    """Runs fn(progress, should_cancel) on a worker thread."""
    progress = pyqtSignal(int, int, str)
    finished = pyqtSignal(object, str)

    def __init__(self, fn):
        super().__init__()
        self._fn = fn
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            result = self._fn(lambda d, t, n: self.progress.emit(d, t, n),
                              lambda: self._cancel)
            self.finished.emit(result, "")
        except Exception as e:
            logger.exception("Copy the keepers failed")
            self.finished.emit(None, str(e))


class KeepersDialog(QDialog):
    """Pick the days, see which cards are in, copy the keepers."""

    def __init__(self, parent=None, days=None, card=None):
        super().__init__(parent)
        from engine import card_catalogue as cc
        self.setWindowTitle("Copy the keepers")
        self._trip = cc.open_trip()
        self._want_days = set(days) if days else None
        self._want_card = card
        self._rows: list[dict] = []
        self._sources: dict = {}
        self._thread = self._job = None
        self._first_load = True
        self.copied_days: set[str] = set()

        lay = QVBoxLayout(self)
        from engine.card_catalogue import stayed_shown
        self._shown = stayed_shown()
        lay.addWidget(wrapped(
            "These days were chosen before copying: their pictures are still on the "
            "card. Tick the days, put the card in, and copy the keepers. Each picture "
            "lands next to its XMP in the trip. Blue and purple pictures are not "
            "copied: they stay only on the card. "
            + ("They keep showing in the day's pictures: give one another colour "
               "there and copy the keepers again to bring it in, as long as the card "
               "is not formatted. " if self._shown else
               "They no longer show in the day (Settings ▸ Cards). ")
            + "Nothing is deleted, on the card or here."))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Day", "Card", "To copy", "Blue or purple — stay on the card",
             "Card in the computer"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        hdr = self.table.horizontalHeader()
        for c in range(4):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(WHERE_COL, QHeaderView.ResizeMode.Stretch)
        self.table.itemChanged.connect(self._update_button)
        lay.addWidget(self.table, 1)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        lay.addWidget(self.progress)
        self.status = wrapped("")
        lay.addWidget(self.status)

        row = QHBoxLayout()
        self.look_btn = QPushButton("Look for the cards again")
        self.look_btn.setToolTip("Put a card in, then press this: the window finds it "
                                 "by itself, under whatever drive it has.")
        self.look_btn.clicked.connect(self._load)
        row.addWidget(self.look_btn)
        row.addStretch()
        self.copy_btn = QPushButton("Copy the keepers")
        self.copy_btn.setDefault(True)
        self.copy_btn.clicked.connect(self._on_copy)
        row.addWidget(self.copy_btn)
        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.reject)
        row.addWidget(self.close_btn)
        lay.addLayout(row)
        self.resize(780, 440)

        if not self._trip[0] or self._trip[2] is None:
            self.status.setText("Open a trip first.")
            self.copy_btn.setEnabled(False)
            self.look_btn.setEnabled(False)
        else:
            self._load()

    # ── loading ──────────────────────────────────────────────────────────────
    def _busy(self, text: str, total: int = 0):
        self.status.setText(text)
        self.progress.setRange(0, total)       # 0: a busy bar, no count yet
        self.progress.setValue(0)
        self.progress.setVisible(True)
        self.copy_btn.setEnabled(False)
        self.look_btn.setEnabled(False)

    def _start(self, fn, done):
        self._job = _Job(fn)
        self._thread = QThread()
        self._job.moveToThread(self._thread)
        self._thread.started.connect(self._job.run)
        self._job.progress.connect(self._on_progress)
        self._job.finished.connect(done)
        self._thread.start()

    def _stop_thread(self):
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
        self._thread = self._job = None

    def _load(self):
        from engine import card_catalogue as cc
        trip = self._trip
        self._busy("Looking at the days and for the cards…")

        def work(progress, should_cancel):
            cc.settle_cards(trip[0])     # each picture under the card that holds it
            return cc.waiting_days(trip), cc.card_sources(trip[0])
        self._start(work, self._on_loaded)

    def _on_loaded(self, result, error):
        self._stop_thread()
        self.progress.setVisible(False)
        self.look_btn.setEnabled(True)
        if error:
            self.status.setText(f"❌ Cannot read which pictures are still on a card: {error}")
            return
        ticked = {(r["day"], r["card"]) for r in self._ticked()} \
            if not self._first_load else None
        self._rows, self._sources = result
        self._fill(ticked)
        self._first_load = False
        if not self._rows:
            self.status.setText("✅ No picture of this trip is waiting on a card.")
        else:
            out = sorted({r["label"] for r in self._rows if not self._sources.get(r["card"])})
            self.status.setText(
                ("Not in the computer: " + ", ".join(out) + ". Put a card in and press "
                 "“Look for the cards again”.") if out else "")
        result = getattr(self, "_result", "")
        if result:
            self._result = ""
            self.status.setText((result + "\n\n" + self.status.text()).strip())
        self._update_button()

    def _fill(self, ticked):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self._rows))
        for i, r in enumerate(self._rows):
            src = self._sources.get(r["card"])
            if ticked is not None:
                on = (r["day"], r["card"]) in ticked
            elif self._want_days is not None:
                on = r["day"] in self._want_days
            elif self._want_card is not None:
                on = r["card"] == self._want_card
            else:
                on = src is not None
            day = QTableWidgetItem(r["day"])
            day.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            day.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            self.table.setItem(i, DAY_COL, day)
            self.table.setItem(i, CARD_COL, QTableWidgetItem(r["label"]))
            for col, n in ((KEEP_COL, r["keepers"]), (STAY_COL, r["stay"])):
                it = QTableWidgetItem(str(n))
                it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(i, col, it)
            where = QTableWidgetItem(f"✅ {src}" if src else "✖ not in — put it in")
            self.table.setItem(i, WHERE_COL, where)
        self.table.blockSignals(False)

    def _ticked(self) -> list[dict]:
        out = []
        for i, r in enumerate(self._rows):
            it = self.table.item(i, DAY_COL)
            if it is not None and it.checkState() == Qt.CheckState.Checked:
                out.append(r)
        return out

    def _update_button(self, *_):
        if self._thread is not None:
            return
        ready = [r for r in self._ticked() if self._sources.get(r["card"])]
        n = sum(r["keepers"] for r in ready)
        stay = sum(r["stay"] for r in ready)
        self.copy_btn.setText(f"Copy {n} keeper(s)" if n or not stay
                              else "Leave the blue and purple ones")
        self.copy_btn.setEnabled(bool(n or stay))

    # ── copying ──────────────────────────────────────────────────────────────
    def _on_copy(self):
        from engine import card_catalogue as cc
        ticked = self._ticked()
        ready = [r for r in ticked if self._sources.get(r["card"])]
        out = sorted({r["label"] for r in ticked if not self._sources.get(r["card"])})
        n = sum(r["keepers"] for r in ready)
        stay = sum(r["stay"] for r in ready)
        days = sorted({r["day"] for r in ready})
        lines = [f"Copy the keepers of {len(days)} day(s):", "",
                 f"• {n} picture(s) are copied into the trip, each next to its XMP."]
        if stay:
            lines.append(f"• {stay} blue or purple picture(s) are NOT copied: they "
                         f"exist only on their card. "
                         + ("Another colour and a next copy still bring them in — "
                            "until you format the card." if self._shown else
                            "They no longer show in the day."))
        if out:
            lines.append(f"• Left for later, their card is not in: {', '.join(out)}.")
        lines += ["", "Nothing is deleted, on the card or here. Go ahead?"]
        if QMessageBox.question(self, "Copy the keepers", "\n".join(lines)) \
                != QMessageBox.StandardButton.Yes:
            return
        by_card: dict[str, set] = {}
        for r in ready:
            by_card.setdefault(r["card"], set()).add(r["day"])
        sources, trip = dict(self._sources), self._trip
        labels = {r["card"]: r["label"] for r in ready}
        total = max(n, 1)
        self._t0 = time.time()

        def work(progress, should_cancel):
            results, done = [], 0
            for card, card_days in by_card.items():
                if should_cancel():
                    break
                progress(done, total, f"Looking for the pictures on card “{labels[card]}”…")
                plan = cc.keeper_plan(sources[card], card_days, trip)
                base = done
                summary = cc.copy_keepers(
                    plan, trip,
                    progress=lambda i, t, name: progress(base + i, total, f"Copying {name}"),
                    should_cancel=should_cancel)
                done = base + len(plan["copy"])
                results.append((plan, summary))
            return results

        self._busy("Copying the keepers — each copy is verified…", total)
        self.close_btn.setText("Stop")
        self._start(work, self._on_copied)

    def _on_progress(self, done, total, text):
        if total:
            self.progress.setValue(min(done, total))
        self.status.setText(text)

    def _on_copied(self, results, error):
        stopped = bool(self._job and self._job._cancel)
        self._stop_thread()
        self.progress.setVisible(False)
        self.close_btn.setText("Close")
        if error:
            self.status.setText(f"❌ Copying stopped with an error: {error}")
            self._load()
            return
        copied = stayed = missing = failed = renamed = 0
        for plan, s in results or []:
            copied += s.get("copied", 0) + s.get("skipped", 0)
            stayed += s.get("stayed", 0)
            missing += s.get("missing", 0)
            failed += s.get("failed", 0)
            renamed += len(s.get("moved_name", []))
            self.copied_days |= set(plan.get("days", []))
        secs = time.time() - getattr(self, "_t0", time.time())
        parts = [f"Copied {copied} picture(s) into the trip in {secs:.0f} s."]
        if stayed:
            parts.append(f"{stayed} blue or purple picture(s) stay on the card"
                         + (": give one another colour in the day's pictures and copy "
                            "again to bring it in, as long as the card is not "
                            "formatted." if self._shown else
                            ", out of sight."))
        if missing:
            parts.append(f"⚠ {missing} picture(s) were not found on the card — another card?")
        if renamed:
            parts.append(f"⚠ {renamed} landed under another name than their XMP — see the log.")
        if failed:
            parts.append(f"❌ {failed} could not be copied — copy the keepers again.")
        if stopped:
            parts.insert(0, "Stopped.")
            parts.append("Copy the keepers again to finish.")
        else:
            parts.append("The previews of a finished card can be released in "
                         "Settings ▸ Cards.")
        self._result = " ".join(parts)
        logger.info(f"Copy the keepers: {self._result}")
        self._load()

    def reject(self):
        if self._thread is not None:
            if self._job is not None:
                self._job.cancel()
                self.status.setText("Stopping after this picture…")
            return
        super().reject()

    def closeEvent(self, event):
        if self._thread is not None:
            if self._job is not None:
                self._job.cancel()
            event.ignore()
            return
        super().closeEvent(event)


def open_keepers(parent, days=None, card=None) -> set[str]:
    """Show Copy the keepers (modal); the days whose keepers were copied. Those
    days are then read again and the trip overview repainted (after_copy)."""
    dlg = KeepersDialog(parent, days=days, card=card)
    dlg.exec()
    if dlg.copied_days:
        after_copy(parent, dlg.copied_days)
    return dlg.copied_days


def _main_window(widget):
    """The main window, from any window of the app (None in a test)."""
    w = widget
    while w is not None:
        if hasattr(w, "rerun_read_summarize_day"):
            return w
        w = getattr(w, "main_window", None) or getattr(w, "passed_parent", None) \
            or (w.parent() if hasattr(w, "parent") else None)
    return None


def after_copy(parent, days, after=None):
    """The copied days changed on disk. A day already read (Read & Summarize)
    still has the summary from when its pictures were on the card — 0 pictures —
    so it is read again, one day after the other, silently. A published day is
    left alone. Then the trip overview is repainted and `after` runs."""
    from pathlib import Path
    mw = _main_window(parent)
    if mw is None:
        if after:
            after()
        return
    from utils.config import _config
    from engine.statemachine import StateMachine
    trip_root = Path(_config.get("trip", "tripbiotadatabase", fallback=""))
    stale = []
    for day in sorted(days):
        review = trip_root / "metadata" / "review" / day
        if not (review / "data_files.csv").exists():
            continue                       # never read: nothing out of date
        sm = StateMachine(str(trip_root), str(review), readState=True)
        if sm.Taskstate.get("WriteCommit", [False])[0]:
            logger.warning(f"{day} is published: not read again after copying the "
                           f"keepers. Reset the trip to bring them in.")
            continue
        stale.append(day)

    def finish():
        try:
            from gui.trip_overview import populate_trip_overview
            populate_trip_overview(mw)
        except Exception:
            logger.exception("The trip overview could not be repainted after copying")
        if after:
            after()

    def step(i):
        if i >= len(stale):
            finish()
            return
        mw.rerun_read_summarize_day(
            stale[i], "The keepers were copied from the card.", confirm=False,
            on_done=lambda: step(i + 1))
    step(0)
