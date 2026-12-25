"""Master ▸ Split a Species… — one species becomes two or more, decided by place.

ONE JOB: lead through the six steps of docs/plans/species_split_procedure.md
on top of engine.species_split: (1) what is there now, (2) where each picture
goes, (3) move them, (4) the other names, (5) the websites — only the pages
the split touched, (6) check again.
The window decides nothing itself; the rules are the engine's.

INVARIANTS
- Nothing is written without a question first that says what will happen.
- Workers open their OWN master database (SQLite connections do not cross
  threads); the window only shows what they report.
- All moves of one split are ONE undo action (Master ▸ Undo Last Species Move…).
- Stop finishes the picture in hand; what is moved stays moved, and undoable.
- On a computer where the master may not be changed, nothing can be written.
"""
from __future__ import annotations

import logging
import time

from PyQt6.QtCore import QThread, Qt, pyqtSignal, QStringListModel
from PyQt6.QtWidgets import (
    QComboBox, QCompleter, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListWidget, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from gui.master_cleanup import master_writable
from gui.widgets import wrapped
from utils.config import get_trips_root, get_virttrips_root
from utils.languages import has_second, second_name, typed_names

logger = logging.getLogger("speciesviewer")


def names_wanted() -> str:
    """The names a new species needs: both languages, or English only."""
    return f"a {second_name()} and an English name" if has_second() else "an English name"

STEPS = ["1  What is there now", "2  Where each picture goes", "3  Move",
         "4  Other names", "5  Websites", "6  Check again"]
STAYS = "stays"                 # combo data: the picture keeps the old species
PER_PICTURE = "per picture"     # combo data: decide each picture of this country


def _sci_of(text: str) -> str:
    """'giraffa giraffa — zuidelijk giraffe / southern giraffe' → 'giraffa giraffa'."""
    return (text or "").split(" — ", 1)[0].strip().lower()


class _Check(QThread):
    done = pyqtSignal(object)          # [(section, level, text)]
    failed = pyqtSignal(str)

    def __init__(self, root, old, new, parent=None):
        super().__init__(parent)
        self._args = (root, old, new)

    def run(self):
        from engine import species_split as ss
        try:
            root, old, new = self._args
            self.done.emit(ss.check(root, old, new, get_trips_root(), get_virttrips_root()))
        except Exception as e:
            logger.error(f"Split a Species: the check failed: {e}", exc_info=True)
            self.failed.emit(str(e))


class _Move(QThread):
    progress = pyqtSignal(int, int, str, str)
    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, root, moves, old, parent=None):
        super().__init__(parent)
        self._root, self._moves, self._old = root, moves, old
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        from db.master_db import MasterDB
        from engine import species_split as ss
        db = None
        try:
            db = MasterDB(self._root)
            db.ensure_fresh()
            before = ss.species_count(db)
            r = ss.move_pictures(db, self._root, self._moves, self._old,
                                 progress=lambda i, n, u, t: self.progress.emit(i, n, u, t),
                                 stopped=lambda: self._stop)
            r["count_before"], r["count_after"] = before, ss.species_count(db)
            left = db._connect().execute(
                'SELECT COUNT(*) FROM pictures WHERE LOWER("WetSoortNaam")=?',
                (self._old.lower(),)).fetchone()[0]
            r["left_on_old"] = left
            db.checkpoint()
            self.done.emit(r)
        except Exception as e:
            logger.error(f"Split a Species: the move failed: {e}", exc_info=True)
            self.failed.emit(str(e))
        finally:
            if db is not None:
                db.close()


class _Web(QThread):
    """Step 5: the websites, for this split only — the master pages of these
    species, their parents, the all-species pages and count, and the albums
    whose pages still name the old species (with their blogs). The same code
    as Master ▸ Rebuild Websites…, scoped (svrRebuildAllWebsites)."""
    line = pyqtSignal(str)
    done = pyqtSignal(str)             # "" = success, else what went wrong

    def __init__(self, old, species, parent=None):
        super().__init__(parent)
        self._old, self._species = old, species

    def run(self):
        import contextlib
        import batch.svrRebuildAllWebsites as sweep
        import engine.connectivity as connectivity
        from engine import species_split as ss
        from gui.rebuild_all_dialog import _LineStream
        from utils.config import _config
        try:
            if not connectivity.publish_reachable():
                self.done.emit(connectivity.publish_unreachable_msg())
                return
            albums = [a for a, *_ in ss.albums_naming(get_virttrips_root(), self._old)]
            self.line.emit("Albums to rebuild: " + (", ".join(albums) or "none"))

            class Args:
                apply = True
                blogs = True
                website = True
                master = True
                only = ""
            Args.albums = bool(albums)
            Args.album_names = albums
            Args.only_species = self._species
            stream = _LineStream(self.line.emit)
            with contextlib.redirect_stdout(stream):
                rc = sweep.main(Args(), _config)
            stream.flush()
            self.done.emit("" if not rc else "a part failed — see the lines above")
        except Exception as e:
            logger.error(f"Split a Species: the website update failed: {e}", exc_info=True)
            self.done.emit(str(e))


class SpeciesSplitWindow(QDialog):
    def __init__(self, parent, master_root: str):
        super().__init__(parent)
        self.setWindowTitle("Split a Species")
        self._root = master_root
        self._run = None
        self._by_place: dict = {}
        self._moved: dict = {}
        self._left_on_old = 0
        self._count = (None, None)
        self._checks = {}                 # step → its last check lines
        self._t0 = 0.0

        outer = QVBoxLayout(self)
        outer.addWidget(wrapped(
            "One species becomes two or more — mostly decided by place. This moves "
            "the pictures that are not the old species to the new ones (files, the "
            "master's rows, the keywords; sex and age words kept), as ONE action that "
            "Master ▸ Undo Last Species Move… puts back. Every step looks first and "
            "asks before it changes anything."))
        body = QHBoxLayout()
        self._steps = QListWidget()
        self._steps.addItems(STEPS)
        self._steps.setFixedWidth(220)
        self._steps.currentRowChanged.connect(self._show_step)
        body.addWidget(self._steps)
        self._pages = QStackedWidget()
        for build in (self._page_now, self._page_where, self._page_move,
                      self._page_names, self._page_web, self._page_again):
            self._pages.addWidget(build())
        body.addWidget(self._pages, 1)
        outer.addLayout(body, 1)

        self._status = QLabel("")
        outer.addWidget(self._status)
        self._bar = QProgressBar()
        self._bar.setVisible(False)
        outer.addWidget(self._bar)
        self._log = QPlainTextEdit()
        self._log.setReadOnly(True)
        self._log.setMaximumHeight(150)
        outer.addWidget(self._log)
        row = QHBoxLayout()
        row.addStretch(1)
        self._next_btn = QPushButton("Next step ▸")
        self._next_btn.clicked.connect(lambda: self._steps.setCurrentRow(
            min(self._steps.currentRow() + 1, len(STEPS) - 1)))
        self._stop_btn = QPushButton("Stop")
        self._stop_btn.setEnabled(False)
        self._stop_btn.clicked.connect(self._on_stop)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        for b in (self._next_btn, self._stop_btn, close):
            row.addWidget(b)
        outer.addLayout(row)
        self.resize(1100, 780)
        self._steps.setCurrentRow(0)
        if not master_writable():
            self._status.setText("The master may not be changed on this computer — "
                                 "you can look, not move.")

    # ── shared ──────────────────────────────────────────────────────────────

    @property
    def old(self) -> str:
        return self._to_sci(self._old_edit.text())

    @property
    def new(self) -> list[str]:
        return [self._new_list.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self._new_list.count())]

    def _busy(self) -> bool:
        return self._run is not None and self._run.isRunning()

    def _ready(self) -> bool:
        if not self.old or not self.new:
            QMessageBox.information(self, "Split a Species",
                                    "Choose the species you split and at least one "
                                    "species it is split into (step 1).")
            self._steps.setCurrentRow(0)
            return False
        return True

    def _show_step(self, i):
        self._pages.setCurrentIndex(i)
        self._next_btn.setEnabled(i < len(STEPS) - 1)      # no step after the last
        if i == 1 and self.old:
            self._load_places()
        elif i == 2:
            self._describe_move()
        elif i == 3:
            self._load_names()
        elif i == 4:
            self._describe_web()

    def _start_check(self, step: int, out: QPlainTextEdit):
        if self._busy() or not self._ready():
            return
        out.setPlainText("Looking…")
        self._status.setText("Reading the master, the albums and the trips…")
        self._run = _Check(self._root, self.old, self.new, self)
        self._run.done.connect(lambda lines: self._check_done(step, out, lines))
        self._run.failed.connect(lambda m: out.setPlainText(f"The check failed: {m}"))
        self._run.start()

    def _check_done(self, step, out, lines):
        from engine import species_split as ss
        self._checks[step] = lines
        out.setPlainText(ss.check_text(lines))
        n = sum(1 for _, level, _ in lines if level == ss.TODO)
        self._status.setText("Nothing left to do." if not n else f"{n} thing(s) to do.")

    # ── 1 what is there now ─────────────────────────────────────────────────

    def _page_now(self):
        from db.master_db import MasterDB
        from engine import species_name_copies as snc
        w = QWidget()
        lay = QVBoxLayout(w)
        old_choices, all_choices = [], []
        try:
            db = MasterDB(self._root)
            db.ensure_fresh()
            old_choices = [f"{r['sci']} — {r['nl'] or '—'} / {r['en'] or '—'}"
                           for r in db.all_species_rows()]
            db.close()
            all_choices = [f"{s} — {nl or '—'} / {en or '—'}"
                           for s, (nl, en) in sorted(snc.list_names(self._root).items())]
        except Exception as e:
            logger.warning(f"Split a Species: could not read the species: {e}")
        lay.addWidget(QLabel("The species you split (a species of your master):"))
        self._old_edit = QLineEdit()
        self._old_edit.setPlaceholderText(f"type {typed_names()}")
        self._old_edit.setCompleter(self._completer(old_choices))
        self._old_edit.editingFinished.connect(self._show_old_in_full)
        lay.addWidget(self._old_edit)
        lay.addWidget(QLabel("Into (species from your species list — add them there "
                             f"first, with {names_wanted()}):"))
        row = QHBoxLayout()
        self._new_edit = QLineEdit()
        self._new_edit.setPlaceholderText("type a name, then Add")
        self._new_edit.setCompleter(self._completer(all_choices))
        self._new_edit.returnPressed.connect(self._add_new)
        add = QPushButton("Add")
        add.clicked.connect(self._add_new)
        rem = QPushButton("Remove the chosen one")
        rem.clicked.connect(lambda: self._new_list.takeItem(self._new_list.currentRow()))
        for x in (self._new_edit, add, rem):
            row.addWidget(x)
        lay.addLayout(row)
        self._new_list = QListWidget()
        self._new_list.setMaximumHeight(90)
        lay.addWidget(self._new_list)
        self._names = dict((c.split(" — ")[0].lower(), c) for c in all_choices)
        self._old_names = dict((c.split(" — ")[0].lower(), c) for c in old_choices)
        # A name typed by hand — scientific, Dutch or English — finds its species.
        # The master's own species win over the list's (the old species is one).
        self._name_to_sci = {}
        for choices in (all_choices, old_choices):
            for c in choices:
                sci, _, rest = c.partition(" — ")
                sci = sci.strip().lower()
                for name in [sci] + rest.split(" / "):
                    name = name.strip().lower()
                    if name and name != "—":
                        self._name_to_sci[name] = sci
        look = QPushButton("Look")
        self._now_out = QPlainTextEdit()
        self._now_out.setReadOnly(True)
        look.clicked.connect(lambda: self._start_check(0, self._now_out))
        lay.addWidget(look)
        lay.addWidget(self._now_out, 1)
        return w

    def _completer(self, items):
        # Both need a Qt parent: QLineEdit.setCompleter does not take ownership,
        # so without one Python frees them while Qt still uses them — a hard
        # crash (the "keep a reference" trap).
        from gui.widgets import ShortGenusCompleter

        def own():                                  # "D. jimela" beside damaliscus
            box = getattr(self, "_old_edit", None)
            return _sci_of(box.text()) if box is not None else ""
        c = ShortGenusCompleter([], [_sci_of(x) for x in items], own, self)
        c.setModel(QStringListModel(items, c))
        return c

    def _to_sci(self, text: str) -> str:
        """The scientific name of what was typed or picked: 'iduna pallida —
        oostelijke vale spotvogel / …', 'iduna pallida' or 'Oostelijke vale
        spotvogel' all give 'iduna pallida'. Unknown text comes back as typed."""
        typed = _sci_of(text)
        known = getattr(self, "_name_to_sci", {})
        if typed not in known:
            from engine.short_genus import expand
            old_box = getattr(self, "_old_edit", None)     # not self.old: it calls us
            own = known.get(_sci_of(old_box.text()), "") if old_box is not None else ""
            full, _ = expand(typed, set(known.values()), own)
            if full:                          # "D. jimela" → "damaliscus jimela"
                return full
        return known.get(typed, typed)

    def _show_old_in_full(self):
        full = self._old_names.get(self.old)
        if full and self._old_edit.text() != full:
            self._old_edit.setText(full)

    def _add_new(self):
        sci = self._to_sci(self._new_edit.text())
        if not sci:
            return
        if sci not in self._names:
            QMessageBox.information(self, "Split a Species",
                                    f"“{sci}” is not in your species list. Add it there "
                                    f"first (with {names_wanted()}).")
            return
        if sci == self.old or sci in self.new:
            return
        self._new_list.addItem(self._names[sci])
        self._new_list.item(self._new_list.count() - 1).setData(Qt.ItemDataRole.UserRole, sci)
        self._new_edit.clear()
        self._by_place = {}

    # ── 2 where each picture goes ───────────────────────────────────────────

    def _page_where(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(wrapped(
            "Per country, where its pictures go. “Stays” keeps them as the old species "
            "(the old name often remains a species of its own). “Per picture” lists "
            "that country's pictures below, to decide one by one — pictures without "
            "a country start that way."))
        self._place_table = QTableWidget(0, 3)
        self._place_table.setHorizontalHeaderLabels(["Country", "Pictures", "Go to"])
        self._place_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._place_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self._place_table, 1)
        lay.addWidget(QLabel("Pictures to decide one by one:"))
        self._pic_table = QTableWidget(0, 4)
        self._pic_table.setHorizontalHeaderLabels(["Date", "Place", "Picture", "Go to"])
        self._pic_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._pic_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self._pic_table, 1)
        self._where_sum = QLabel("")
        lay.addWidget(self._where_sum)
        return w

    def _combo(self, per_picture: bool, chosen: str) -> QComboBox:
        c = QComboBox()
        c.addItem(f"stays {self.old}", STAYS)
        for s in self.new:
            c.addItem(f"→ {self._names.get(s, s)}", s)
        if per_picture:
            c.addItem("per picture (below)", PER_PICTURE)
        i = c.findData(chosen)
        c.setCurrentIndex(i if i >= 0 else 0)
        return c

    def _load_places(self):
        from db.master_db import MasterDB
        from engine import species_split as ss
        if self._by_place.get("__for__") == (self.old, tuple(self.new)):
            return
        db = MasterDB(self._root)
        try:
            db.ensure_fresh()
            by_place = ss.pictures_by_place(db, self.old)
        finally:
            db.close()
        self._by_place = {"__for__": (self.old, tuple(self.new)), **by_place}
        if not by_place:
            self._place_table.setRowCount(0)
            self._pic_table.setRowCount(0)
            self._where_sum.setText(
                f"Your master has no pictures of “{self.old}”. Choose the species you "
                "split in step 1 — from the list that opens while you type, or by its "
                f"{typed_names()}.")
            return
        self._place_table.setRowCount(0)
        for country, pics in sorted(by_place.items(), key=lambda kv: -len(kv[1])):
            r = self._place_table.rowCount()
            self._place_table.insertRow(r)
            self._place_table.setItem(r, 0, QTableWidgetItem(country))
            self._place_table.setItem(r, 1, QTableWidgetItem(str(len(pics))))
            c = self._combo(True, PER_PICTURE if country == ss.NO_COUNTRY else STAYS)
            c.currentIndexChanged.connect(self._fill_pictures)
            self._place_table.setCellWidget(r, 2, c)
        self._fill_pictures()

    def _rule(self) -> dict:
        out = {}
        for r in range(self._place_table.rowCount()):
            out[self._place_table.item(r, 0).text()] = \
                self._place_table.cellWidget(r, 2).currentData()
        return out

    def _fill_pictures(self):
        keep = self._by_hand(include_unset=True)
        self._pic_table.setRowCount(0)
        for country, choice in self._rule().items():
            if choice != PER_PICTURE:
                continue
            for p in self._by_place.get(country, []):
                r = self._pic_table.rowCount()
                self._pic_table.insertRow(r)
                self._pic_table.setItem(r, 0, QTableWidgetItem(p["date"]))
                self._pic_table.setItem(r, 1, QTableWidgetItem(p["place"] or country))
                item = QTableWidgetItem(p["upn"])
                item.setData(Qt.ItemDataRole.UserRole, p["upn"])
                self._pic_table.setItem(r, 2, item)
                c = self._combo(False, keep.get(p["upn"], STAYS))
                c.currentIndexChanged.connect(self._summarise)
                self._pic_table.setCellWidget(r, 3, c)
        self._summarise()

    def _by_hand(self, include_unset=False) -> dict:
        """{upn: choice} of the pictures decided one by one."""
        out = {}
        if not hasattr(self, "_pic_table"):
            return out
        for r in range(self._pic_table.rowCount()):
            out[self._pic_table.item(r, 2).data(Qt.ItemDataRole.UserRole)] = \
                self._pic_table.cellWidget(r, 3).currentData()
        return out

    def _moves(self) -> list[tuple[str, str]]:
        from engine import species_split as ss
        rule = {k: ("" if v in (STAYS, PER_PICTURE) else v) for k, v in self._rule().items()}
        hand = {u: ("" if v == STAYS else v) for u, v in self._by_hand().items()}
        places = {k: v for k, v in self._by_place.items() if k != "__for__"}
        return ss.plan_moves(places, rule, hand)

    def _summarise(self):
        from collections import Counter
        moves = self._moves()
        total = sum(len(v) for k, v in self._by_place.items() if k != "__for__")
        per = Counter(t for _, t in moves)
        self._where_sum.setText(
            (", ".join(f"{n} → {t}" for t, n in per.most_common()) or "nothing moves")
            + f";  {total - len(moves)} stay {self.old}.")

    # ── 3 move ──────────────────────────────────────────────────────────────

    def _page_move(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self._move_text = wrapped("")
        lay.addWidget(self._move_text)
        self._move_btn = QPushButton("Move the pictures…")
        self._move_btn.clicked.connect(self._ask_move)
        lay.addWidget(self._move_btn)
        lay.addStretch(1)
        return w

    def _describe_move(self):
        if not self.old or not self._by_place:
            self._move_text.setText("Choose the species (step 1) and where the pictures "
                                    "go (step 2) first.")
            self._move_btn.setEnabled(False)
            return
        moves = self._moves()
        self._move_btn.setEnabled(bool(moves) and master_writable() and not self._busy())
        self._move_text.setText(
            f"{len(moves)} picture(s) will move ({self._where_sum.text()})\n\n"
            "For each: all its files (RAW, sidecars, JPGs, the small JPG) go to the "
            "new species' folder; the master's rows and counters follow, with the new "
            "species' Dutch and English names; the keyword in the sidecar and the JPGs "
            "becomes the new name and keeps its sex/age words — also in Lightroom's "
            "keyword fields. Nothing is deleted or overwritten. All of it is one "
            "action: Master ▸ Undo Last Species Move… puts every picture back.")

    def _ask_move(self):
        moves = self._moves()
        if not moves or self._busy():
            return
        if QMessageBox.question(
                self, "Split a Species",
                f"Move {len(moves)} picture(s) away from {self.old}?\n\n"
                f"{self._where_sum.text()}\n\nYou can stop at any time; what is moved "
                "can be put back with Master ▸ Undo Last Species Move….",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._t0 = time.time()
        self._log.appendPlainText(f"── Moving {len(moves)} picture(s) from {self.old} ──")
        self._bar.setRange(0, len(moves))
        self._bar.setValue(0)
        self._bar.setVisible(True)
        self._run = _Move(self._root, moves, self.old, self)
        self._run.progress.connect(self._on_progress)
        self._run.done.connect(self._on_moved)
        self._run.failed.connect(lambda m: self._log.appendPlainText(f"Stopped by an error: {m}"))
        self._run.finished.connect(lambda: (self._stop_btn.setEnabled(False),
                                            self._describe_move()))
        self._stop_btn.setEnabled(True)
        self._move_btn.setEnabled(False)
        self._run.start()

    def _on_progress(self, i, n, upn, target):
        self._bar.setValue(i)
        left = (time.time() - self._t0) / i * (n - i) if i else 0
        self._status.setText(f"Picture {i} of {n}: {upn} → {target}"
                             + (f" — about {round(left / 60)} min left" if left >= 60 else ""))

    def _on_moved(self, r):
        self._moved, self._left_on_old = r.get("moved", {}), r.get("left_on_old", 0)
        self._count = (r.get("count_before"), r.get("count_after"))
        self._by_place = {}
        for t, n in self._moved.items():
            self._log.appendPlainText(f"{n} picture(s) → {t}")
        if r.get("lr_fixed"):
            self._log.appendPlainText(f"Lightroom keyword fields: {r['lr_fixed']} file(s) "
                                      f"now say the new name.")
        for upn, why in r.get("failed", []):
            self._log.appendPlainText(f"⚠ {upn} not moved: {why}")
        if r.get("keyword_failed"):
            self._log.appendPlainText(f"⚠ keyword not written in {len(r['keyword_failed'])} "
                                      f"file(s): {', '.join(r['keyword_failed'][:5])}")
        self._log.appendPlainText(
            f"{self._left_on_old} picture(s) stay {self.old}. Species in the master: "
            f"{self._count[0]} → {self._count[1]} (the all-species page follows at the "
            f"next master rebuild)." + (" Stopped." if r.get("stopped") else ""))
        self._status.setText("Moved. Next: the other names (step 4).")

    # ── 4 other names ───────────────────────────────────────────────────────

    def _page_names(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(wrapped(
            "Other names that meant the old species (Master ▸ Other Species Names…). "
            "A name whose pictures all went to one species can point there; a name "
            "that would now mean more than one species is better removed. Removing "
            "keeps the row, marked removed."))
        self._name_table = QTableWidget(0, 4)
        self._name_table.setHorizontalHeaderLabels(["Name", "Language", "Means now", "Do"])
        self._name_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._name_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self._name_table, 1)
        self._names_btn = QPushButton("Apply these choices…")
        self._names_btn.clicked.connect(self._apply_names)
        lay.addWidget(self._names_btn)
        return w

    def _load_names(self):
        from engine import species_split as ss
        if not self.old:
            return
        self._sugg = ss.name_suggestions(self._root, self.old, self._moved, self._left_on_old)
        self._name_table.setRowCount(0)
        for s in self._sugg:
            r = self._name_table.rowCount()
            self._name_table.insertRow(r)
            for col, v in enumerate((s["name"], s["language"], s["points_to"])):
                self._name_table.setItem(r, col, QTableWidgetItem(v))
            c = QComboBox()
            c.addItem(f"keep: it means {self.old}", ss.KEEP)
            c.addItem("remove it", ss.REMOVE)
            for t in self.new:
                c.addItem(f"point it at {t}", t)
            c.setCurrentIndex(max(0, c.findData(s["suggest"])))
            self._name_table.setCellWidget(r, 3, c)
        self._names_btn.setEnabled(bool(self._sugg) and master_writable())
        if not self._sugg:
            self._status.setText(f"No other name points at {self.old}.")

    def _apply_names(self):
        from engine import species_split as ss
        decisions = []
        for r, s in enumerate(self._sugg):
            decisions.append(dict(s, choice=self._name_table.cellWidget(r, 3).currentData()))
        todo = [d for d in decisions if d["choice"] != ss.KEEP]
        if not todo:
            return
        lines = "\n".join(f"• “{d['name']}”: " + ("remove" if d["choice"] == ss.REMOVE
                                                  else f"point at {d['choice']}") for d in todo)
        if QMessageBox.question(self, "Split a Species", f"Change these names?\n\n{lines}",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            r = ss.apply_names(self._root, decisions)
        except Exception as e:
            QMessageBox.warning(self, "Split a Species", f"The names were not changed:\n{e}")
            return
        self._log.appendPlainText(f"Other names: {r['removed']} removed, "
                                  f"{r['repointed']} pointed at a new species.")
        self._load_names()

    # ── 5 websites ──────────────────────────────────────────────────────────

    def _page_web(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self._web_text = wrapped("")
        lay.addWidget(self._web_text)
        row = QHBoxLayout()
        self._web_btn = QPushButton("Update the websites for this split…")
        self._web_btn.clicked.connect(self._ask_web)
        row.addWidget(self._web_btn)
        full = QPushButton("Rebuild all websites…")
        full.setToolTip("Every page of the master and every album — "
                        "after a change to the page design, not needed for a split")
        full.clicked.connect(self._open_rebuild)
        row.addWidget(full)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        return w

    def _web_species(self) -> list[str]:
        return [self.old] + [n for n in self.new if n != self.old]

    def _describe_web(self):
        before, after = self._count
        count = (f"Species in the master: {before} → {after}.\n\n" if before is not None else "")
        albums = [t for s, level, t in self._checks.get(0, []) if t.startswith("album pages")]
        self._web_btn.setEnabled(bool(self.old and self.new) and not self._busy())
        self._web_text.setText(
            count + "The website shows the split only after its pages are made again. "
            "This makes again only what the split touched:\n"
            f"• on the master site: the pages of {', '.join(self._web_species())}, "
            "their family and order pages, the all-species page and its count, and "
            "the moved pictures;\n"
            "• the albums whose pages still name the old species, with their blogs "
            "(that is what fixes a blog that linked to the old species' page)."
            + (f"\n\nStep 1 found: {albums[0].split(' — ')[0]}" if albums else "")
            + "\n\nNo master data is changed. The old species' page folder stays on the "
              "site; nothing links to it any more.")

    def _ask_web(self):
        if self._busy() or not self._ready():
            return
        if QMessageBox.question(
                self, "Split a Species",
                "Make the pages of this split again and put them on the website?\n\n"
                f"Master: {', '.join(self._web_species())}, their family pages and the "
                "all-species page. Albums: those whose pages still name "
                f"{self.old}, with their blogs.\n\nThis takes a few minutes; it "
                "cannot be stopped halfway.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes) != QMessageBox.StandardButton.Yes:
            return
        self._t0 = time.time()
        self._log.appendPlainText("── Updating the websites for this split ──")
        self._bar.setRange(0, 0)                 # busy, no count known
        self._bar.setVisible(True)
        self._status.setText("Updating the websites…")
        self._web_btn.setEnabled(False)
        self._run = _Web(self.old, self._web_species(), self)
        self._run.line.connect(self._log.appendPlainText)
        self._run.done.connect(self._on_web_done)
        self._run.start()

    def _on_web_done(self, err):
        self._bar.setVisible(False)
        took = round(time.time() - self._t0)
        took = f"{took // 60} min {took % 60} s" if took >= 60 else f"{took} s"
        if err:
            self._status.setText(f"The website update stopped: {err}")
            self._log.appendPlainText(f"⚠ {err}")
        else:
            self._status.setText(f"The websites are up to date for this split ({took}). "
                                 "Step 6 checks it.")
            self._log.appendPlainText(f"Websites updated in {took}.")
        self._web_btn.setEnabled(True)

    def _open_rebuild(self):
        from gui.rebuild_all_dialog import RebuildAllWebsitesDialog
        RebuildAllWebsitesDialog(self).exec()

    # ── 6 check again ───────────────────────────────────────────────────────

    def _page_again(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(wrapped("The check of step 1 once more — until it says nothing is "
                              "left to do."))
        self._again_out = QPlainTextEdit()
        self._again_out.setReadOnly(True)
        b = QPushButton("Look")
        b.clicked.connect(lambda: self._start_check(5, self._again_out))
        lay.addWidget(b)
        lay.addWidget(self._again_out, 1)
        return w

    # ── stop / close ────────────────────────────────────────────────────────

    def _on_stop(self):
        if isinstance(self._run, _Move) and self._run.isRunning():
            self._run.stop()
            self._status.setText("Stopping after the picture in hand…")

    def _may_close(self) -> bool:
        if not self._busy():
            return True
        if isinstance(self._run, _Web):
            QMessageBox.information(self, "Split a Species",
                                    "The websites are being updated; that cannot be "
                                    "stopped halfway. Close the window when it is done.")
            return False
        if QMessageBox.question(self, "Split a Species",
                                "Something is still running. Stop it and close?",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return False
        if isinstance(self._run, _Move):
            self._run.stop()
        self._run.wait(60000)
        return True

    def closeEvent(self, e):
        if not self._may_close():
            e.ignore()
            return
        super().closeEvent(e)

    def reject(self):
        if self._may_close():
            super().reject()
