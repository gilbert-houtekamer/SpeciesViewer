"""Culling grid ▸ AI… — the AI's suggestion for a whole day, all species at once.

ONE JOB: measure every picture of the day once (engine.picture_score for the
pose, engine.ai_measure for the animal, its size, sharpness on it and the
names — on a worker thread, cached), then show what engine.day_ai suggests:
on the grid a bin on the pictures that could go and a name tag per pose; here
the day in numbers, the species found (click one to go to it), and the cut-offs
you can change — the view follows at once.

INVARIANTS
- Nothing is written until you press Accept… and say what (step 4 of
  docs/plans/ai_day_plan.md) — also when a card read opened it — or "Name"
  (N) on a species row: the AI's name on that species' pictures in one step,
  names only, also a name not in your list yet (looked up and added, as the
  tick in Accept… does), never over a species already set. Names not in
  your list yet only when ticked (they are added to your list first): names (only from your own species list, at or
  above the threshold, only on pictures without a species), Purple on what
  could go, Green on what stays (off unless ticked). Only candidates change
  colour. The Accept is recorded first (engine.day_ai_marks) and checked per
  picture after; "Undo the last accept" puts back only what is still the
  AI's. Closing the dialog takes the marks off the grid.
- Your word beats the AI's: a species set on a picture (or a name picked with
  "AI: name a part") names the other frames of that animal; the tag says
  "yours" where the AI had said otherwise. Read from the pictures, not kept.
- The worker reads only files and the app-data caches; the grid and the
  collection are touched on the GUI thread only.
"""
from __future__ import annotations

import logging
import time
from collections import Counter
from pathlib import Path

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QProgressBar, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from gui import theme
from gui.widgets import wrapped
from utils.languages import has_second, words

logger = logging.getLogger("speciesviewer")



def yardstick_note(sources: dict) -> str:
    """What "out of focus" was judged against, said only when it is not your
    own master: {camera: "yours" | "default" | "general" | "none"} → text."""
    from engine.ai_yardstick import MIN_PICTURES
    said = []
    for cam, src in sorted(sources.items()):
        if src == "default":
            said.append(f"Out of focus ({cam}): judged against a standard that comes with "
                        f"the program, until your master has {MIN_PICTURES} measured "
                        f"pictures from this camera.")
        elif src == "general":
            said.append(f"Out of focus ({cam}): judged against a general standard for all "
                        f"cameras — less precise — until your master has {MIN_PICTURES} "
                        f"measured pictures from this camera.")
        elif src == "none":
            said.append(f"Out of focus ({cam}): not judged — nothing to compare it with.")
    return "\n".join(said)


def among_line(pics) -> str:
    """What the day's names were chosen from, for the summary: the list MOST
    pictures were named from, then how many fell back to everything the AI
    knows (a blurry picture where nothing on the list fits) — not the first
    picture's case for the whole day (it said "everything the AI knows" for a
    day named from the Netherlands list, 2026-12-26)."""
    from collections import Counter
    animals = Counter(p["among"] for p in pics if p.get("among") and not p.get("plant_pose"))
    plants = Counter(p["among"] for p in pics if p.get("among") and p.get("plant_pose"))
    open_ = [a for a in animals if a.startswith("everything the AI knows")]
    lists = Counter({a: n for a, n in animals.items() if a not in open_})
    if lists:
        line = lists.most_common(1)[0][0]
        fell = sum(animals[a] for a in open_)
        if fell:
            line += (f"; {fell} picture{'s' if fell != 1 else ''} from everything "
                     "the AI knows (nothing on the list fits)")
    else:
        line = animals.most_common(1)[0][0] if animals else ""
    if plants:
        top = plants.most_common(1)[0][0]
        line = f"{line}; plants: {top}" if line else top
    return line

class _BusyDialog(QDialog):
    """A dialog that cannot be closed while it writes (busy)."""
    busy = False

    def reject(self):
        if not self.busy:
            super().reject()

    def closeEvent(self, e):
        if self.busy:
            e.ignore()
        else:
            super().closeEvent(e)


COUNTRY_LOOKS = 24     # pictures looked at, at most, for the day's country


def country_sample(pics: list) -> list:
    """At most COUNTRY_LOOKS pictures spread over the day, in order. A picture
    whose place is not in memory is read from its file (ExifTool), on the GUI
    thread: a day without any place (Eempolder, no GPS) read all 363, ~12 s of
    a spinning ball before the AI window showed (2026-12-04)."""
    if len(pics) <= COUNTRY_LOOKS:
        return list(pics)
    step = len(pics) / COUNTRY_LOOKS
    return [pics[int(i * step)] for i in range(COUNTRY_LOOKS)]


def day_pictures(grid) -> tuple[list[dict], str]:
    """(picture dicts, country ISO code) for every picture of the grid's day —
    read on the GUI thread."""
    from engine import redundancy as rd
    from engine.countries import iso_of
    coll = grid._collection
    pics = []
    for key in grid._base_keys():
        try:
            item = coll.item_for_key(key)
        except (KeyError, ValueError):
            continue
        if getattr(item, "is_video", False):
            continue
        src = None
        for get in ("raw_path", "jpg_path"):
            fn = getattr(coll, get, None)
            try:
                src = fn(key) if fn else None
            except Exception:
                src = None
            if src:
                break
        extra = {}
        waiting = getattr(coll, "waiting_info", None)
        info = waiting(key) if (not src and waiting) else None
        if info and info.get("preview"):
            # Still on its card: measured on its cached preview, with the camera
            # data the catalogue read from the RAW (engine.day_measure).
            src = info["preview"]
            extra = {"af": info.get("af"), "card_raw": coll.card_raw(key)}
        if not src or not Path(src).exists():
            continue
        src = Path(src)
        pics.append({**extra, "key": key, "upn": key, "src": src, "time": rd._time(item.date),
                     "stars": int(getattr(item, "rating", 0) or 0),
                     "label": (getattr(item, "color", "") or "").strip().capitalize()
                     .replace("Grey", "").replace("None", ""),
                     "jpg": False, "bytes": src.stat().st_size})
    from datetime import datetime
    pics.sort(key=lambda p: (p["time"] or datetime.min, p["key"]))
    # The day's country, from the first pictures that have a location.
    found = Counter()
    reader = getattr(coll, "read_location", None)
    for p in country_sample(pics):
        if reader is None or sum(found.values()) >= 12:
            break
        try:
            iso = iso_of((reader(p["key"]) or {}).get("Country", ""))
        except Exception:
            iso = ""
        if iso:
            found[iso] += 1
    region = found.most_common(1)[0][0] if found else ""
    return pics, region


def master_days(master_root, pics) -> dict:
    """{lower-case scientific name: days the master has pictures of it} for the
    first names the AI gave today (own connection: call on the worker thread)."""
    if not master_root:
        return {}
    from db.master_db import MasterDB
    names = {p["names"][0]["sci"].lower() for p in pics if p.get("names")}
    out = {}
    db = MasterDB(master_root)
    try:
        db.ensure_fresh()
        out = db.days_per_species(names)
    except Exception as e:
        logger.warning(f"Day AI: master lookup failed: {e}")
    finally:
        db.close()
    return out


def said_instead(p: dict) -> str:
    """The AI's own name for a picture whose name is yours and differs from it
    ("" when the AI agrees, said nothing, or the name is its own)."""
    n, ai = p.get("name"), p.get("ai_name")
    if not n or not n.get("yours") or not ai:
        return ""
    if (ai.get("sci") or "").lower() == (n.get("sci") or "").lower():
        return ""
    return ai.get("name") or ai.get("sci") or ""


class _SortItem(QTableWidgetItem):
    """A cell that sorts on its value (a number, or a name ignoring case; an
    empty name always last), not on its text."""

    def __init__(self, text: str, key):
        super().__init__(text)
        self._key = (key == "", key.lower()) if isinstance(key, str) else (False, key)

    def __lt__(self, other):
        try:
            return self._key < other._key
        except (AttributeError, TypeError):
            return super().__lt__(other)


class _Measure(QThread):
    progress = pyqtSignal(str, int, int)
    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, pics, region, master_root, parent=None, aggressive=False):
        super().__init__(parent)
        self.pics, self.region, self.master_root = pics, region, master_root
        self.aggressive = aggressive      # "Group similar pictures aggressively"
        self.master_days: dict = {}
        self.timing: list = []           # [(step, seconds)]: where the time went
        from engine.day_ai import Stopwatch
        self.clock = Stopwatch()         # … and within the animals and the names
        self.counts: dict = {}
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        try:
            from engine.day_measure import measure_day
            self.counts = measure_day(
                self.pics, self.region, self.master_root or None, names=True,
                aggressive=self.aggressive, progress=self.progress.emit,
                stopped=lambda: self._stop, clock=self.clock, timing=self.timing)
            if self._stop:
                return
            import engine.ai_saved as ai_saved
            ai_saved.save(self.pics)
            t0 = time.time()
            self.progress.emit("Looking which species you have in your master", len(self.pics), len(self.pics))
            self.master_days = master_days(self.master_root, self.pics)
            self.timing.append(("your master", time.time() - t0))
            logger.info("Day AI timing: " + ", ".join(f"{s} {v:.1f} s" for s, v in self.timing))
            logger.info("Day AI detail: " + self.clock.line())
            self.done.emit(self.pics)
        except Exception as e:
            logger.error(f"Day AI failed: {e}", exc_info=True)
            self.failed.emit(str(e))


_REMEMBERED = (("threshold", "day_name_from"), ("sharp_cut", "day_out_of_focus"),
               ("per_pose", "day_keep_per_pose"), ("small_px", "day_too_small"),
               ("use_master", "day_master_often"), ("thin", "day_thin_out"))


def remembered_settings():
    """The AI… settings as you left them last time ([ai] in this computer's
    settings); the defaults for anything never set or unreadable."""
    from dataclasses import replace
    from engine.day_ai import DaySettings
    from utils.config import get_setting
    d = DaySettings()
    got = {}
    for field, key in _REMEMBERED:
        v = (get_setting("ai", key, "") or "").strip()
        if not v:
            continue
        if isinstance(getattr(d, field), bool):
            got[field] = v == "yes"
        else:
            try:
                got[field] = int(v)
            except ValueError:
                pass
    return replace(d, **got)


def remember_settings(s) -> None:
    """Keep the AI… settings for the next time the window opens."""
    from utils.config import set_setting
    for field, key in _REMEMBERED:
        v = getattr(s, field)
        set_setting("ai", key, ("yes" if v else "no") if isinstance(v, bool) else str(v))


class DayAiDialog(QDialog):
    def __init__(self, grid, master_root: str):
        super().__init__(grid)
        from engine.day_ai import DaySettings
        self.setWindowTitle(grid.ai_title() if hasattr(grid, "ai_title") else "AI — this day")
        self._grid = grid
        # The viewer closes → so does its AI… window (its buttons act on that
        # viewer's grid). Both viewers are QDialogs: finished fires on X and Esc.
        if hasattr(grid, "finished"):
            grid.finished.connect(self.close)
        self._pics: list[dict] = []
        self._groups: list = []
        lay = QVBoxLayout(self)

        top = QHBoxLayout()
        self._stats = QLabel("")
        self._stats.setWordWrap(True)
        self._stats.setTextFormat(Qt.TextFormat.RichText)
        self._stats.setAlignment(Qt.AlignmentFlag.AlignTop)
        top.addWidget(self._stats, 1)
        form = QFormLayout()
        d = remembered_settings()
        self._thr = self._spin(0, 100, d.threshold, " %",
                               "A pose gets the AI's name when its first name is at least this sure")
        self._sharp = self._spin(0, 100, d.sharp_cut, " %",
                                 "Sharp on the animal below this = out of focus: could go")
        self._per_pose = self._spin(1, 20, d.per_pose, "",
                                    "How many frames of one pose stay (your own keepers count)")
        self._small = self._spin(0, 5000, d.small_px, " px",
                                 "An animal smaller than this (its longest side on the "
                                 "full picture) could go, and the AI does not name it: "
                                 "too small to be sure (0 = off)")
        self._small.setSingleStep(100)
        form.addRow("Name from", self._thr)
        form.addRow("Out of focus below", self._sharp)
        form.addRow("Keep per pose", self._per_pose)
        form.addRow("Too small below", self._small)
        from PyQt6.QtWidgets import QCheckBox
        self._use_master = QCheckBox("Fewer of species your master has often")
        self._use_master.setChecked(d.use_master)
        self._use_master.setToolTip(
            "Per species, keep no more today than the master's own rule: 12 of a species "
            "you never photographed, down to 4 of one you have on 32 days or more")
        self._use_master.toggled.connect(self._recompute)
        form.addRow(self._use_master)
        self._thin = QCheckBox("Thin out very similar pictures")
        self._thin.setChecked(d.thin)
        self._thin.setToolTip(
            "Off (a first look at a new day): only pictures out of focus, too small or "
            "cut off could go — every sharp picture stays.\nOn: also keep no more "
            "frames per pose than set above, and fewer of species your master has "
            "often.\nPictures without an animal never get a colour from the AI.")
        self._thin.toggled.connect(self._on_thin)
        form.addRow(self._thin)
        self._on_thin(d.thin, recompute=False)
        from utils.config import _config
        self._aggressive = QCheckBox("Group similar pictures aggressively")
        self._aggressive.setChecked(
            _config.get("ai", "group_aggressively", fallback="no") == "yes")
        self._aggressive.setToolTip(
            "Faster on a slow computer: when the AI can follow the animal from one pose "
            "into the next, those poses share one name, and fewer pictures need the full "
            "look.\nOff: every pose is looked at and named on its own.\nTakes effect "
            "the next time you open AI… on a day.")
        self._aggressive.toggled.connect(self._remember_aggressive)
        form.addRow(self._aggressive)
        top.addLayout(form)
        lay.addLayout(top)

        self._bar = QProgressBar()
        self._bar_text = QLabel("")
        self._bar_text.setWordWrap(True)      # the "out of focus judged against" note is long
        lay.addWidget(self._bar_text)
        # Where the time went, in detail (selectable, to copy into a message).
        self._detail = wrapped("", self)
        self._detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._detail.setStyleSheet(f"color: {theme.INK_FAINT};")
        self._detail.hide()
        lay.addWidget(self._detail)
        lay.addWidget(self._bar)

        # Show one group of pictures on its own on the grid (press again: all).
        row = QGridLayout()
        row.addWidget(QLabel("Show only:"), 0, 0)
        self._group_btns = {}
        self._group_on = None            # a group button shown on its own
        self._species_on = None          # "sp:<name>": a species row — both = the overlap
        self._ai_wrote: dict = {}        # key → the colour an Accept here wrote
        self._picked: dict = {}          # key → the name you picked with "AI: name a part"
        for i, (g, tip) in enumerate((
                ("keep", "The pictures the AI would keep (Green)"),
                ("best", "The best picture of each species, to make Yellow — one per "
                         "encounter (the same species more than an hour later is a new "
                         "one): a whole animal, a name the AI is about as sure of as its "
                         "surest, among the sharpest the biggest. None where you have a "
                         "Yellow or Red picture or a JPG of it already"),
                ("redundant", "Could go because there are enough of the same pose "
                              "or of this species: good pictures, just more than needed"),
                ("faulty", "Could go because of the picture itself: out of focus, "
                           "small, or cut off by the edge"),
                ("new", "Named by the AI, but the name is not in your species list yet"),
                ("nothing", "No animal found and no name: nothing the AI recognises as alive"))):
            b = QPushButton("")
            b.setCheckable(True)
            b.setToolTip(tip)
            b.setEnabled(False)
            b.clicked.connect(lambda _c=False, g=g: self._on_group(g))
            self._group_btns[g] = b
            row.addWidget(b, 0, 1 + i)
        row.setColumnStretch(6, 1)
        lay.addLayout(row)
        self._groups_keys = {g: [] for g in self._group_btns}
        self._label_groups()

        self._table = QTableWidget(0, len(self._COLUMNS))
        # English only: the second column shows the scientific name, so say so
        self._table.setHorizontalHeaderLabels(
            [words(c) if c != "{L2} name" or has_second() else "Scientific name"
             for c in self._COLUMNS])
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        hh = self._table.horizontalHeader()
        for c in (0, 1):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Stretch)
        for c in range(2, len(self._COLUMNS)):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(self._COPY_COL, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(self._COPY_COL, 30)
        # Sort by clicking a column title: names A-Z first, numbers high to low
        # first; the same title again turns the order round.
        self._sort = (4, Qt.SortOrder.DescendingOrder)          # most pictures first
        hh.setSectionsClickable(True)
        hh.setSortIndicatorShown(True)
        hh.setSortIndicator(*self._sort)
        hh.sectionClicked.connect(self._on_header)
        self._table.setToolTip("Click a species to show only its pictures on the grid; "
                               "click it again to show all. Name (or N) gives its pictures "
                               "the AI's name. Click a column title to sort.")
        self._table.cellClicked.connect(self._on_row)
        from PyQt6.QtGui import QKeySequence, QShortcut
        self._name_key = QShortcut(QKeySequence("N"), self)    # kept: PyQt GC
        self._name_key.activated.connect(self._on_name_key)
        lay.addWidget(self._table, 1)

        lay.addWidget(wrapped(
            "On the grid: a bin on the pictures that could go, and the AI's name on each "
            "pose (grey: not sure). Nothing is written until you press Accept…"))
        self._note = QLabel("")
        self._note.setWordWrap(True)
        lay.addWidget(self._note)
        # The day's country: what the AI names there (reptiles, insects, …) in one
        # step — its own row in Settings ▸ AI species lists is made on OK.
        self._country_btn = QPushButton("")
        self._country_btn.clicked.connect(self._on_country)
        self._country_btn.hide()
        self._fetch = None
        box = QDialogButtonBox()
        self._accept_btn = QPushButton("Accept…")
        self._accept_btn.setToolTip("Write the names and colours you choose to the pictures")
        self._accept_btn.setEnabled(False)
        self._accept_btn.clicked.connect(self._on_accept)
        box.addButton(self._accept_btn, QDialogButtonBox.ButtonRole.ActionRole)
        self._undo_btn = QPushButton("Undo the last accept")
        self._undo_btn.clicked.connect(self._on_undo)
        box.addButton(self._undo_btn, QDialogButtonBox.ButtonRole.ActionRole)
        self._stop_btn = QPushButton("Stop")
        self._stop_btn.clicked.connect(self._on_stop)
        box.addButton(self._stop_btn, QDialogButtonBox.ButtonRole.ActionRole)
        close = box.addButton(QDialogButtonBox.StandardButton.Close)
        close.clicked.connect(self.close)
        bottom = QHBoxLayout()
        bottom.addWidget(self._country_btn)
        bottom.addStretch(1)
        bottom.addWidget(box)
        lay.addLayout(bottom)
        # Tall and wide: many species in view, the group buttons on one line.
        # The size you left it at last time (remembered on close).
        scr = (self.screen() or grid.screen()).availableGeometry()
        from utils.config import get_setting
        try:
            w, h = (int(x) for x in get_setting("ai", "day_dialog_size", "").split("x"))
        except ValueError:
            w, h = 1250, scr.height()
        self.resize(min(w, scr.width()), min(h, int(scr.height() * 0.95)))
        # … and where you left it (Qt puts it back on a screen that still exists).
        from PyQt6.QtCore import QByteArray
        place = get_setting("ai", "day_dialog_place", "")
        if place:
            self.restoreGeometry(QByteArray.fromBase64(place.encode("ascii")))

        for w in (self._thr, self._sharp, self._per_pose, self._small):
            w.valueChanged.connect(self._recompute)

        # A viewer with its own pictures (the Trip Species Viewer) hands them over.
        pics, region = (grid.ai_pictures() if hasattr(grid, "ai_pictures")
                        else day_pictures(grid))
        self._region = region
        self._folder = (grid.ai_marks_place() if hasattr(grid, "ai_marks_place")
                        else str(pics[0]["src"].parent) if pics else "")
        self._refresh_undo()
        # No picture of the day says where it was taken: ask the country once
        # (gui/day_country_dialog) — without one the AI names from everything.
        self._cancelled = False
        if not region and pics and self._folder:
            from gui.day_country_dialog import ask_day_country
            go, region = ask_day_country(grid, self._folder)
            self._region = region
            if not go:
                self._cancelled = True      # show() closes it unseen
                self._closed = True         # nothing of it to remember
                return
        self._stats.setText(f"{len(pics)} pictures" + (f" · {region}" if region else ""))
        self._master_root = master_root
        if region:
            from gui.ai_countries_dialog import country_label
            self._country_btn.setText(f"What the AI names in {country_label(region)}…")
            self._country_btn.setToolTip(
                "Choose the groups the AI names in this country — birds always; "
                "mammals, reptiles, insects, plants, … as you tick them. The names "
                "of this day are looked up again at once.")
            self._country_btn.show()
        self._start_run(pics)

    def _start_run(self, pics):
        """Measure (cached after the first time) and name the day's pictures."""
        self._run = _Measure(pics, self._region, self._master_root, self,
                             aggressive=self._aggressive.isChecked())
        self._run.progress.connect(self._on_progress)
        self._run.done.connect(self._on_done)
        self._run.failed.connect(lambda m: self._bar_text.setText(f"Stopped by an error: {m}"))
        self._t0 = time.time()
        self._bar.show()
        self._stop_btn.show()
        self._accept_btn.setEnabled(False)
        self._country_btn.setEnabled(False)
        self._run.start()

    def _on_country(self):
        """Tick what the AI names in the day's country; fetch lists not on this
        computer yet; then name the day again (the measuring is cached)."""
        from engine import inat_lists
        from gui.ai_countries_dialog import GroupsDialog, _Fetch
        region = self._region
        chosen = inat_lists.countries_set().get(region, inat_lists.chosen_groups(""))
        dlg = GroupsDialog(region, chosen, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        inat_lists.set_groups(region, dlg.chosen())
        missing = [g for g in dlg.chosen() if inat_lists.saved(region, g) is None]
        if not missing:
            self._start_run(self._pics)
            return
        self._country_btn.setEnabled(False)
        self._accept_btn.setEnabled(False)
        self._fetch = _Fetch({region: missing}, False)
        self._fetch.step.connect(lambda t: self._bar_text.setText(f"Fetching lists — {t}"))
        self._fetch.done.connect(self._on_fetched)
        self._fetch.start()

    def _on_fetched(self, text: str):
        self._fetch = None
        if getattr(self, "_closed", False):
            return
        self._bar_text.setText(text)
        self._start_run(self._pics)

    def _on_thin(self, on: bool, recompute: bool = True):
        """The per-pose and master limits only count when thinning."""
        self._per_pose.setEnabled(on)
        self._use_master.setEnabled(on)
        if recompute:
            self._recompute()

    def _remember_aggressive(self, on: bool):
        from gui.ai_models_dialog import remember_aggressive
        remember_aggressive(on)
        self._bar_text.setText("Grouping changed — it takes effect the next time you "
                               "open AI… on a day.")

    @staticmethod
    def _spin(lo, hi, val, suffix, tip):
        s = QSpinBox()
        s.setRange(lo, hi)
        s.setValue(val)
        if suffix:
            s.setSuffix(suffix)
        s.setToolTip(tip)
        return s

    def _settings(self):
        from engine.day_ai import DaySettings
        return DaySettings(threshold=self._thr.value(), sharp_cut=self._sharp.value(),
                           per_pose=self._per_pose.value(), small_px=self._small.value(),
                           use_master=self._use_master.isChecked(),
                           thin=self._thin.isChecked())

    # ── the run ─────────────────────────────────────────────────────────────

    def _on_progress(self, what, i, n):
        self._bar_text.setText(f"{what}…")
        self._bar.setRange(0, n)          # n = 0: a moving bar, no end known
        self._bar.setValue(i)

    def _on_done(self, pics):
        self._pics = pics
        self._bar.hide()
        self._stop_btn.hide()
        parts = [f"{s} {v:.0f} s" for s, v in getattr(self._run, "timing", []) if v >= 0.5]
        c = getattr(self._run, "counts", {})
        note = yardstick_note((c or {}).get("yardstick") or {})
        self._bar_text.setText(f"Measured in {time.time() - self._t0:.0f} s"
                               + (f" — {', '.join(parts)}." if parts else ".")
                               + (f"\n{note}" if note else ""))
        detail = getattr(self._run, "clock", None)
        if detail is not None and detail.secs:
            self._detail.setText(
                (f"Animals: detector on {c.get('detected', 0)}, followed "
                 f"{c.get('followed', 0)}, from earlier {c.get('cached', 0)}. " if c else "")
                + "In detail: " + detail.line() + ".")
            self._detail.show()
        self._accept_btn.setEnabled(True)
        self._country_btn.setEnabled(True)
        self._read_yours()
        self._recompute()

    # ── your names ──────────────────────────────────────────────────────────

    def _read_yours(self, keys=None) -> None:
        """p["yours"]: the species you gave a picture — a name you picked with
        "AI: name a part" (until a species is written on it), else the species
        set on it, when that is a species of your list. engine.day_ai.decide
        gives it to the other frames of that animal."""
        from engine import ai_names
        for p in self._pics:
            k = p["key"]
            if keys is not None and k not in keys:
                continue
            try:
                p["yours"] = self._picked.get(k) or ai_names.from_subject(
                    self._grid.ai_species_of(k), self._master_root or None)
            except Exception as e:
                logger.warning(f"AI…: your species of {k}: {e}")
                p["yours"] = None

    def species_changed(self, keys) -> None:
        """A species was set on these pictures (Set species, 'a', Ctrl+V): the
        AI takes your word for them, and for the other frames of that animal."""
        if not self._pics or getattr(self, "_writing", False):
            return
        keys = set(keys)
        for k in keys:
            self._picked.pop(k, None)      # what is written now is your name
        self._read_yours(keys)
        self._recompute()

    def part_picked(self, key, name: dict) -> None:
        """You picked a name for a part of this picture ("AI: name a part"):
        the AI's name for it, and for the other frames of that animal."""
        if not self._pics or not name or not name.get("sci"):
            return
        self._picked[key] = dict(name, prob=1.0, yours=True)
        self._read_yours({key})
        self._recompute()

    def _on_stop(self):
        self._run.stop()
        self._bar_text.setText("Stopping…")

    # ── the suggestion ──────────────────────────────────────────────────────

    def _recompute(self):
        if not self._pics:
            return
        from engine import day_ai
        self._groups = day_ai.decide(self._pics, self._settings(),
                                     master_days=self._run.master_days)
        st = day_ai.summary(self._pics, self._groups)
        why = st["why"]
        reasons = ", ".join(f"{n} {w}" for w, n in sorted(why.items(), key=lambda x: -x[1]))
        among = among_line(self._pics)
        self._stats.setText(
            f"<b>{st['pictures']}</b> pictures in <b>{st['poses']}</b> poses"
            f"{' · ' + self._region if self._region else ''}<br>"
            f"Could go: <b>{st['purple']}</b> ({st['bytes'] / 1e9:.1f} GB)"
            f"{' — ' + reasons if reasons else ''}<br>"
            f"Kept: <b>{st['keep']}</b> · already yours (stars, colour): {st['yours']}"
            + (f", of which marked Blue or Purple: {st['marked']} "
               f"({st['marked_bytes'] / 1e9:.1f} GB)" if st['marked'] else "") + "<br>"
            f"Poses named: {sum(e['poses'] for e in st['species'].values())} · "
            f"not sure: {st['not_sure_poses']} · too small: {st.get('too_small_poses', 0)} · "
            f"no animal: {st['no_animal_poses']}"
            + (f"<br><span style='color:gray'>Names chosen from {among}</span>" if among else ""))
        self._groups_keys = day_ai.groups_of(self._pics)
        self._groups_keys.update({f"sp:{n}": e["keys"] for n, e in st["species"].items()})
        if self._species_on and self._species_on not in self._groups_keys:
            self._species_on = None     # that species is no longer named
        self._label_groups()
        self._show_group()
        rows = list(st["species"].items())
        self._row_sci = {n: (e["sci"] or "").lower() for n, e in rows}
        self._table.setSortingEnabled(False)
        self._table.setRowCount(len(rows))
        days = self._run.master_days
        from engine import ai_names
        for r, (name, e) in enumerate(rows):
            yours = ai_names.your_row(e["sci"], self._master_root) if e["how"] else None
            sci = e["sci"] or name
            en = (yours or {}).get("EnglishName") or ("" if yours else name)
            nl = (yours or {}).get("DutchName") or ""
            # A species without an English or Dutch name shows its scientific
            # name there, in italics — never an empty row (2026-12-05).
            stand_in = {0: not en, 1: not nl}
            en, nl = en or sci, nl or sci
            if not e["how"]:
                en += " (not in your list)"
            d = days.get((e["sci"] or "").lower())
            cells = [(en, en), (nl, nl), ("", sci.lower()), (str(e["poses"]), e["poses"]),
                     (str(e["pictures"]), e["pictures"]),
                     (f"{e['best'] * 100:.0f} %", e["best"]),
                     ("" if d is None else str(d), -1 if d is None else d),
                     (str(e["kept"]), e["kept"])]
            for c, (text, key) in enumerate(cells):
                it = _SortItem(text, key)
                if c < 2:
                    it.setToolTip(e["sci"] or "")
                    if stand_in[c]:
                        f = it.font()
                        f.setItalic(True)
                        it.setFont(f)
                else:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if c == 0:
                    it.setData(Qt.ItemDataRole.UserRole, name)   # the species' group key
                self._table.setItem(r, c, it)
            self._table.setCellWidget(r, self._COPY_COL, self._copy_button(sci))
            self._table.setCellWidget(r, self._NAME_COL, self._name_button(name, en))
        self._table.sortItems(*self._sort)
        self._select_shown_row()
        self._show_on_grid()

    def _select_shown_row(self) -> None:
        """The species shown on the grid stays the selected row when the table
        is filled again (a setting changed): else the grid shows one species and
        nothing says which (2027-01-01)."""
        self._table.clearSelection()
        if not self._species_on:
            return
        for r in range(self._table.rowCount()):
            it = self._table.item(r, 0)
            if it is not None and f"sp:{it.data(Qt.ItemDataRole.UserRole)}" == self._species_on:
                self._table.selectRow(r)
                return

    _COLUMNS = ["English name", "{L2} name", "", "Poses", "Pictures", "Best",
                "Days in master", "Kept", ""]
    _COPY_COL = 2                       # ⎘: copy the scientific name, as Edit Species List
    _NAME_COL = 8                       # Name N: the AI's name on that species' pictures

    def _copy_button(self, sci: str):
        """⎘ — the scientific name onto the clipboard, as plain text."""
        b = QPushButton("⎘")
        b.setFixedSize(24, 24)
        b.setStyleSheet("QPushButton { padding: 0; }")
        b.setToolTip(f"Copy the scientific name: {sci}")

        def copy(_c=False, sci=sci):
            from gui.name_copy import copy_plain
            copy_plain(sci)
            self._bar_text.setText(f"Copied: {sci}")
        b.clicked.connect(copy)
        return b

    # ── one step: the AI's name on one species' pictures ────────────────────

    def _row_plan(self, row_key: str):
        """What "Name" on this species' row writes: ({key: ["", name]} from your
        list, {key: scientific name} not in your list yet, how many of its
        pictures have a species already). Only pictures the AI named THIS species
        (at or above the threshold — below it a picture has no name) and only
        where no species is set: yours is never overwritten."""
        names, new, taken = {}, {}, 0
        keys = set(self._groups_keys.get(f"sp:{row_key}", []))
        row_sci = getattr(self, "_row_sci", {}).get(row_key)
        can_name = self._grid.ai_can_write_species()
        for p in self._pics:
            k, n = p["key"], p.get("name")
            if k not in keys or n is None:
                continue
            if ((n.get("name") or n.get("sci")) != row_key
                    and (not row_sci or (n.get("sci") or "").lower() != row_sci)):
                continue
            if self._grid.ai_species_of(k):
                taken += 1
                continue
            if not can_name:
                continue
            if n.get("how") in ("exact", "renamed") and n.get("name"):
                names[k] = ["", n["name"]]
            elif not n.get("how") and not n.get("outside") and n.get("sci"):
                new[k] = n["sci"]
        return names, new, taken

    def _name_button(self, row_key: str, shown: str):
        names, new, taken = self._row_plan(row_key)
        todo = len(names) + len(new)
        b = QPushButton(f"Name {todo}" if todo else ("✓ named" if taken else "—"))
        b.setEnabled(bool(todo) and not getattr(self, "_writing", False))
        if todo:
            tip = (f"Give these {todo} pictures the AI's name, {shown} (also N). "
                   "Only pictures without a species; \"Undo the last accept\" puts it back.")
            if new:
                tip += " Not in your list yet: it is looked up online and added to your list first."
            if taken:
                tip += f" {taken} already have a species and keep it."
        elif taken:
            tip = "Every picture the AI gave this name has a species."
        elif not self._grid.ai_can_write_species():
            tip = "This day is committed: its names do not change any more."
        else:
            tip = "Nothing to name."
        b.setToolTip(tip)
        b.clicked.connect(lambda _c=False, k=row_key: self._name_species(k))
        return b

    def _on_name_key(self):
        """N: "Name" on the selected species row."""
        row = self._table.currentRow()
        it = self._table.item(row, 0) if row >= 0 else None
        key = it.data(Qt.ItemDataRole.UserRole) if it is not None else None
        if not key:
            self._note.setText("Select a species first, then press N to give its "
                               "pictures the AI's name.")
            return
        self._name_species(key)

    def _name_species(self, row_key: str):
        """Write the AI's name on this species' pictures — one Accept, names only,
        recorded first so "Undo the last accept" puts it back."""
        if getattr(self, "_writing", False) or not self._pics:
            return
        names, new, taken = self._row_plan(row_key)
        if not names and not new:
            self._note.setText("Nothing to name: " + (
                f"all {taken} pictures already have a species." if taken
                else "no picture of it without a species."))
            return
        self._writing = True              # also greys the Name buttons
        try:
            if new:
                subject = self._grid.ai_learn_species(new.values(),
                                                      progress=self._bar_text.setText)
                names.update({k: ["", subject.get(s.lower(), s.lower())]
                              for k, s in new.items()})
            text, failed = self._write_accept(names, {}, self._bar, self._bar_text)
        finally:
            self._writing = False
            self._bar.hide()
        shown = next(iter({v[1] for v in names.values()}), row_key)
        text = (f"Named {len(names) - len(failed)} pictures {shown}."
                + (f" {len(failed)} could not be changed (see the log)." if failed else "")
                + (f" {taken} already had a species and kept it." if taken else "")
                + " \"Undo the last accept\" puts it back.")
        self._bar_text.setText("")
        self._after_write(text, failed, warn=True)

    def _on_header(self, col: int):
        """Names A-Z first, numbers high to low first; again = the other way."""
        if col in (self._COPY_COL, self._NAME_COL):
            self._table.horizontalHeader().setSortIndicator(*self._sort)
            return
        if self._sort[0] == col:
            order = (Qt.SortOrder.DescendingOrder
                     if self._sort[1] == Qt.SortOrder.AscendingOrder
                     else Qt.SortOrder.AscendingOrder)
        else:
            order = Qt.SortOrder.AscendingOrder if col < 2 else Qt.SortOrder.DescendingOrder
        self._sort = (col, order)
        self._table.horizontalHeader().setSortIndicator(col, order)
        self._table.sortItems(col, order)

    def _show_on_grid(self):
        from engine import ai_names
        marks, names = {}, {}
        for p in self._pics:
            n = p.get("name")
            said = said_instead(p)
            if n is not None:
                names[p["key"]] = dict(n, ai_said=said)
                if said:
                    # The AI's own name too, so the side panel can OFFER it: the
                    # button used to carry your name only (2026-12-20).
                    ai = p.get("ai_name") or {}
                    names[p["key"]]["ai_own"] = {k: ai.get(k) for k in
                                                 ("name", "sci", "how", "prob")}
                # Your name, and what the AI said instead: "· yours" alone read
                # as "your name was not recognised" (2026-12-20).
                shown = ai_names.shown_name(n, self._master_root)
                tag = (f"{shown} · AI: {said}" if said else
                       f"{shown} {n['prob'] * 100:.0f}%")
                sure = True
            elif p.get("small_pose"):
                tag, sure = "? too small", False
            elif p.get("has_animal_pose") or p.get("plant_pose"):
                tag, sure = "? not sure", False
            else:
                tag, sure = "", True
            marks[p["key"]] = ("best" if p.get("best") else p.get("verdict"), tag, sure)
        try:
            self._grid.show_ai_marks(marks, names)
        except RuntimeError:
            pass

    _GROUP_NAMES = {"keep": "Stays", "best": "Best per species", "redundant": "Too many", "faulty": "Not good enough",
                    "new": "Not in your list", "nothing": "Nothing alive"}

    def _label_groups(self):
        for g, b in self._group_btns.items():
            n = len(self._groups_keys.get(g, []))
            b.setText(f"{self._GROUP_NAMES[g]} ({n})")
            b.setEnabled(bool(n) or g == self._group_on)
            b.setChecked(g == self._group_on)
        if hasattr(self, "_accept_btn"):          # built after the group buttons
            only = self._shown_only()
            self._accept_btn.setText("Accept…" if only is None
                                     else f"Accept these {len(only)}…")

    def _on_group(self, g):
        """Show only that group (a button) or species (a row) on the grid; both
        at once show their overlap. The same one again lets it go."""
        if g.startswith("sp:"):
            self._species_on = None if self._species_on == g else g
        else:
            self._group_on = None if self._group_on == g else g
        self._label_groups()
        self._show_group()

    def clear_shown(self) -> None:
        """The viewer went its own way (a species picked there): show all again."""
        self._group_on = self._species_on = None
        self._shown_last = None          # the viewer shows all already
        self._table.clearSelection()
        self._label_groups()

    def _show_group(self):
        keys = self._shown_only()
        if keys == getattr(self, "_shown_last", None):
            return                       # the same as on the grid: no rebuild there
        self._shown_last = keys
        try:
            if keys is None:
                self._grid.show_ai_group(None)
            else:
                self._grid.show_ai_group(sorted(keys), f"AI: {self._shown_label()}")
        except RuntimeError:
            pass

    def _on_row(self, row, _col):
        """Show only that species' pictures on the grid; the same row again
        shows all."""
        it = self._table.item(row, 0)
        if it is None or not it.data(Qt.ItemDataRole.UserRole):
            return
        self._on_group(f"sp:{it.data(Qt.ItemDataRole.UserRole)}")
        if self._species_on is None:
            self._table.clearSelection()

    # ── accept + undo ───────────────────────────────────────────────────────

    def _plan(self):
        """What Accept would write: ({key: [before, name]}, {key: [before, "Purple"]},
        {key: [before, "Green"]}) — names only from your list and only where no
        species is set; colours only on candidates."""
        names, purple, green = self._plan_with_new()[:3]
        return names, purple, green

    def _plan_with_new(self):
        """_plan, plus {key: scientific name} for the names NOT in your list yet
        (the AI's name from the country's list, at or above the threshold, on
        pictures without a species) — written only when you tick it."""
        names, purple, green, new, yellow = {}, {}, {}, {}, {}
        can_name = self._grid.ai_can_write_species()
        only = self._shown_only()
        for p in self._pics:
            k = p["key"]
            if only is not None and k not in only:
                continue                  # a group or species is shown on its own
            n = p.get("name")
            free = can_name and n is not None and not self._grid.ai_species_of(k)
            if free and n.get("how") in ("exact", "renamed") and n.get("name"):
                names[k] = ["", n["name"]]
            elif free and not n.get("how") and not n.get("outside") and n.get("sci"):
                new[k] = n["sci"]
            before = self._grid.ai_colour_of(k)
            if p.get("verdict") == "purple" and before != "Purple":
                purple[k] = [before, "Purple"]
            elif p.get("verdict") == "keep" and before != "Green":
                green[k] = [before, "Green"]
            if p.get("best") and before != "Yellow":
                yellow[k] = [before, "Yellow"]
        return names, purple, green, new, yellow

    def _shown_only(self) -> set | None:
        """The pictures shown on their own — a group, a species, or the group's
        pictures of that species — which Accept then writes; None = all."""
        sets = [set(self._groups_keys.get(g, []))
                for g in (self._group_on, getattr(self, "_species_on", None)) if g]
        return set.intersection(*sets) if sets else None

    def _shown_label(self) -> str:
        from engine import ai_names
        parts = []
        if self._group_on:
            parts.append(self._GROUP_NAMES.get(self._group_on, self._group_on).lower())
        sp = getattr(self, "_species_on", None)
        if sp:
            n = next((p["name"] for p in getattr(self, "_pics", []) if p.get("name") and
                      (p["name"].get("name") or p["name"].get("sci")) == sp[3:]), None)
            parts.append(ai_names.shown_name(n, self._master_root) if n else sp[3:])
        return " · ".join(parts)

    def _on_accept(self):
        from PyQt6.QtWidgets import QCheckBox, QMessageBox
        from engine import day_ai_marks
        names, purple, green, new, yellow = self._plan_with_new()
        dlg = _BusyDialog(self)
        dlg.setWindowTitle("Accept the AI's suggestion")
        from gui.wait_picture import picture_column
        lay = picture_column(dlg, "martial_eagle")     # sharp eyes: it saw every picture
        only = self._shown_only()
        if only is not None:              # one species or group, as shown on the grid
            lay.addWidget(wrapped(
                f"<b>Only the {len(only)} pictures shown: {self._shown_label()}.</b> "
                f"Show all (click it again) to accept for the whole set."))
        n_poses = len({p["pose"] for p in self._pics if p["key"] in names})
        cb_names = QCheckBox(f"Names: {len(names)} pictures ({n_poses} poses) without a "
                             f"species get the AI's name")
        cb_names.setChecked(bool(names))
        cb_names.setEnabled(bool(names))
        n_new = len({s.lower() for s in new.values()})
        cb_new = QCheckBox(f"Also names not in your list yet: {len(new)} pictures, "
                           f"{n_new} species — added to your species list")
        cb_new.setToolTip(
            "For a trip with creatures you have not named before. Each species is "
            "looked up online (GBIF) and added to your species list; without internet "
            "the scientific name is written as it is, and your list learns it later.\n"
            + "\n".join(sorted({s for s in new.values()}, key=str.lower)[:25]))
        cb_new.setEnabled(bool(new))
        lay.addWidget(cb_names)
        lay.addWidget(cb_new)
        cb_purple = QCheckBox(f"Purple: {len(purple)} pictures that could go")
        cb_purple.setChecked(bool(purple))
        cb_purple.setEnabled(bool(purple))
        cb_green = QCheckBox(f"Green: {len(green)} pictures that stay")
        cb_green.setEnabled(bool(green))
        cb_yellow = QCheckBox(f"Yellow: the best picture of each species — {len(yellow)} "
                              f"pictures (instead of Green)")
        cb_yellow.setToolTip("One per species and encounter (more than an hour apart = a "
                             "new one): a whole animal, a sure name, among the sharpest the "
                             "biggest. Not where you have a Yellow or Red picture or a JPG "
                             "of it already. Red stays yours.")
        cb_yellow.setEnabled(bool(yellow))
        on_green = {k for d in (purple, yellow) for k, v in d.items() if v[0] == "Green"}
        cb_green_too = QCheckBox(f"Also change pictures that are Green ({len(on_green)})")
        cb_green_too.setToolTip("Off: a picture you coloured Green keeps its colour; only "
                                "pictures without a colour change. On: Green ones may "
                                "become Purple or Yellow too.")
        cb_green_too.setEnabled(bool(on_green))
        for w in (cb_purple, cb_green, cb_yellow, cb_green_too):
            lay.addWidget(w)
        extra = []
        if not self._grid.ai_can_write_species():
            extra.append("This day is committed: its names do not change any more.")
        extra.append("Only names at or above the threshold, only on pictures that have no "
                     "species yet, and only from your own species list unless you tick "
                     "\"also names not in your list yet\". Nothing is deleted: "
                     "Purple pictures go when you delete Purple. \"Undo the last accept\" "
                     "puts everything back.")
        lay.addWidget(wrapped(" ".join(extra)))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                              | QDialogButtonBox.StandardButton.Cancel)
        write_btn = bb.button(QDialogButtonBox.StandardButton.Ok)
        write_btn.setText("Write")
        close_btn = bb.button(QDialogButtonBox.StandardButton.Cancel)
        bar = QProgressBar()
        keep = bar.sizePolicy()           # room for the bar from the start, so showing
        keep.setRetainSizeWhenHidden(True)    # it never squeezes the text above
        bar.setSizePolicy(keep)
        bar.hide()
        status = QLabel("")
        status.setWordWrap(True)
        status.setMinimumHeight(2 * status.fontMetrics().lineSpacing())
        lay.addWidget(bar)
        lay.addWidget(status)
        lay.addWidget(bb)
        bb.rejected.connect(dlg.reject)
        from PyQt6.QtWidgets import QLayout
        dlg.layout().setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)   # never smaller than its text
        dlg.setMinimumWidth(dlg.fontMetrics().horizontalAdvance("M") * 42 + 264)   # + the picture

        def write():
            n_names = dict(names if cb_names.isChecked() else {})
            colours = dict(purple if cb_purple.isChecked() else {})
            if cb_green.isChecked():
                colours.update(green)
            if cb_yellow.isChecked():
                colours.update(yellow)          # the best of a species: Yellow, not Green
            if not cb_green_too.isChecked():    # your Green stays Green
                colours = {k: v for k, v in colours.items() if v[0] != "Green"}
            if not n_names and not colours and not (new and cb_new.isChecked()):
                dlg.reject()
                return
            for w in (cb_names, cb_new, cb_purple, cb_green, cb_yellow, cb_green_too,
                      write_btn, close_btn):
                w.setEnabled(False)
            dlg.busy = True
            bar.show()
            if new and cb_new.isChecked():
                subject = self._grid.ai_learn_species(new.values(), progress=status.setText)
                n_names.update({k: ["", subject.get(s.lower(), s.lower())]
                                for k, s in new.items()})
            text, failed = self._write_accept(n_names, colours, bar, status)
            dlg.busy = False
            status.setText(text)
            write_btn.hide()
            close_btn.setText("Close")
            close_btn.setEnabled(True)
            self._after_write(text, failed, warn=False)

        bb.accepted.connect(write)
        dlg.exec()

    def _write_accept(self, names: dict, colours: dict, bar, status) -> tuple[str, set]:
        """Write an Accept ({key: [before, new]} each), recorded BEFORE writing
        so "Undo the last accept" can put it back. → (what was written, failed)."""
        from engine import day_ai_marks
        eid = day_ai_marks.start(self._folder, colours, names)     # BEFORE writing
        self._writing = True               # the names written are read after, at once
        try:
            c_done, c_failed, s_done, s_failed = self._write_steps(
                {k: v[1] for k, v in colours.items()},
                {k: v[1] for k, v in names.items()}, bar, status)
        finally:
            self._writing = False
        day_ai_marks.confirm(eid, c_done, s_done)
        self._ai_wrote.update({k: colours[k][1] for k in c_done})
        text = f"Written: {len(s_done)} names, {len(c_done)} colours."
        if c_failed or s_failed:
            text += f" {len(c_failed | s_failed)} could not be changed (see the log)."
        return text, c_failed | s_failed


    def _on_undo(self):
        from PyQt6.QtWidgets import QMessageBox
        from engine import day_ai_marks
        last = day_ai_marks.last(self._folder)
        if not last:
            return
        colours, species, changed = day_ai_marks.undo_plan(
            last, self._grid.ai_colour_of, self._grid.ai_species_of)
        names_stay = ""
        if species and not self._grid.ai_can_write_species():
            # The day was committed since: its names no longer change.
            names_stay = (f"\n\nThe {len(species)} names stay: this day is committed "
                          f"now, so its names do not change any more.")
            species = {}
        if not colours and not species:
            QMessageBox.information(self, "Undo the last accept",
                                    "Nothing to put back." + names_stay)
            day_ai_marks.forget(last["id"])
            self._refresh_undo()
            return
        if QMessageBox.question(
                self, "Undo the last accept",
                f"Put back {len(species)} species and {len(colours)} colours as they were "
                f"before {last['when']}?"
                + (f"\n\n{changed} you changed since are left as they are." if changed else "")
                + names_stay,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes) != QMessageBox.StandardButton.Yes:
            return
        self.setEnabled(False)
        self._writing = True
        try:
            c_done, c_failed, s_done, s_failed = self._write_steps(
                colours, species, self._bar, self._bar_text)
        finally:
            self._writing = False
            self.setEnabled(True)
            self._bar.hide()
        day_ai_marks.forget(last["id"])
        for k in c_done:
            self._ai_wrote.pop(k, None)         # its own colour again
        self._after_write(f"Put back: {len(s_done)} species, {len(c_done)} colours.",
                          c_failed | s_failed)

    def _write_steps(self, colours: dict, species: dict, bar, status, step: int = 25):
        """Write {key: colour} and {key: species} a few pictures at a time, showing
        how far it is — the window stays alive. → (colours done, failed,
        species done, failed)."""
        from PyQt6.QtWidgets import QApplication
        total = len(colours) + len(species)
        bar.setRange(0, max(1, total))
        bar.setValue(0)
        bar.show()
        sets = [set(), set(), set(), set()]
        done = 0
        for what, todo, fn, at in (("colours", colours, self._grid.ai_write_colours, 0),
                                   ("names", species, self._grid.ai_write_species, 2)):
            keys = list(todo)
            for i in range(0, len(keys), step):
                part = {k: todo[k] for k in keys[i:i + step]}
                status.setText(f"Writing {what}: {done + len(part)} of {total}…")
                QApplication.processEvents()
                ok, bad = fn(part)
                sets[at] |= ok
                sets[at + 1] |= bad
                done += len(part)
                bar.setValue(done)
            if keys:                     # one line per accept, not one per 25
                bad = len(sets[at + 1])
                logger.info(f"AI… {what}: {len(sets[at])} of {len(keys)} pictures written"
                            + (f", {bad} could not be changed." if bad else "."))
        QApplication.processEvents()
        return tuple(sets)

    def _after_write(self, text: str, failed, warn: bool = True):
        from PyQt6.QtWidgets import QMessageBox
        for p in self._pics:                      # the new colours count from now on —
            now = self._grid.ai_colour_of(p["key"])  # except the AI's own: it keeps
            if self._ai_wrote.get(p["key"]) == now:  # showing what it suggested
                continue
            self._ai_wrote.pop(p["key"], None)
            p["label"] = now
        self._read_yours()
        self._recompute()
        self._refresh_undo()
        if failed and warn:
            QMessageBox.warning(self, "Not every picture took it",
                                f"{text}\n\n{len(failed)} could not be changed (see the log).")
        self._note.setText(text)

    def _refresh_undo(self):
        from engine import day_ai_marks
        last = day_ai_marks.last(self._folder) if self._folder else None
        self._undo_btn.setEnabled(last is not None)
        self._undo_btn.setText(f"Undo the last accept ({last['when']})" if last
                               else "Undo the last accept")

    # ── closing ─────────────────────────────────────────────────────────────

    def _finish(self):
        if not getattr(self, "_closed", False):
            from utils.config import set_setting
            set_setting("ai", "day_dialog_size", f"{self.width()}x{self.height()}")
            set_setting("ai", "day_dialog_place",
                        bytes(self.saveGeometry().toBase64()).decode("ascii"))
            remember_settings(self._settings())
        self._closed = True
        if self._fetch is not None:
            self._fetch.stop = True
        run = getattr(self, "_run", None)    # none when cancelled before a run
        if run is not None and run.isRunning():
            run.stop()
            run.wait(30000)
        try:
            self._grid.clear_ai_marks()
        except RuntimeError:
            pass

    def show(self):
        """Cancelled at the country question: end at once, never on screen
        (finished still fires, so the grid lets go of it)."""
        if getattr(self, "_cancelled", False):
            self._finish()
            self.done(QDialog.DialogCode.Rejected.value)
            self.deleteLater()
            return
        super().show()

    def closeEvent(self, e):
        self._finish()
        super().closeEvent(e)

    def reject(self):                    # Esc does not pass through closeEvent
        self._finish()
        super().reject()
