"""Create Trip and Create Album, first tab: one name, the rest suggested
(docs/plans/trip_create_naming_plan.md, docs/plans/album_create_naming_plan.md).
An album has no pictures folder of its own (kind="album").

ONE JOB: let the user type a trip name and dates, show the folders and web
address that follow from them — each with what will happen to it — and hand
the chosen values to Create. Creates nothing itself.

Each suggested folder follows the name until the user edits it; "↺" puts the
suggestion back. Blocking problems (no name, the data folder holds something,
the web name is taken) are listed by problems(); a pictures folder that
already exists is only a warning — cards are often copied before the trip is
made.
"""

from __future__ import annotations

import re
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox, QFileDialog, QGridLayout, QHBoxLayout,
                             QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget)

from engine import trip_naming
from gui import theme
from utils.config import (_config, get_currentpictures_root, get_trips_root,
                          get_virttrips_root)

WEB_FOLDER = "/trips/"      # fixed in code: the site layout assumes it (plan §1)


def _trip_admin_csv() -> str:
    master = _config.get("master", "masterbiotadatabase", fallback="").strip()
    return str(Path(master) / "admin" / "trip_admin.csv") if master else ""


class TripNamePanel(QWidget):
    def __init__(self, date_field, parent=None, kind="trip"):
        """kind "trip": data folder in the Trips folder + a pictures folder.
        kind "album": data folder in the Albums folder, no pictures folder — an
        album draws its pictures from the master by date range."""
        super().__init__(parent)
        self.date_field = date_field
        self.kind = kind if kind in ("trip", "album") else "trip"
        if self.kind == "album":
            # The explicit key only: get_virttrips_root() falls back to the
            # active album's parent, which is a guess, not a choice.
            self.data_root = _config.get("virttrip", "virttriprootdirectory",
                                         fallback="").strip()
        else:
            self.data_root = get_trips_root().strip()
        self.pictures_root = get_currentpictures_root().strip()
        try:
            site_names = trip_naming.local_site_names()
        except Exception:
            site_names = None           # unreadable: the master's list, to be safe
        # Both folders, whatever is being made: for an album data_root IS the
        # Albums folder, and passing it as the trips root (as before) never
        # looked at the trips — "spain" was found only in the master's list.
        self.used = trip_naming.used_web_names(get_trips_root().strip(),
                                               get_virttrips_root(),
                                               _trip_admin_csv(), site_names)
        self._follow_data = self._follow_pictures = True

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        top = QHBoxLayout()
        top.addWidget(QLabel(f"<b>{self.kind.capitalize()} name</b>"))
        self.name = QLineEdit()
        self.name.setPlaceholderText("e.g. Spain" if self.kind == "trip" else "e.g. North Spain")
        self.name.setMaximumWidth(260)
        top.addWidget(self.name)
        top.addSpacing(20)
        top.addWidget(date_field)
        top.addStretch()
        outer.addLayout(top)
        self.name_note = self._note()
        outer.addWidget(self.name_note)

        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        outer.addLayout(grid)

        # Row 0 — SpeciesViewer's own files: the folder NAME only; it always
        # lives in the Trips folder, which Create records as the trips root.
        grid.addWidget(QLabel("SpeciesViewer's files"), 0, 0)
        data_row = QHBoxLayout()
        data_row.addWidget(QLabel(self._shown_root(self.data_root)))
        self.data_name = QLineEdit()
        self.data_name.setMaximumWidth(260)
        data_row.addWidget(self.data_name)
        data_row.addStretch()
        grid.addLayout(data_row, 0, 1)
        self.data_reset = self._reset_button(lambda: self._reset("data"))
        grid.addWidget(self.data_reset, 0, 2)
        self.data_note = self._note()
        grid.addWidget(self.data_note, 1, 1, 1, 3)

        # Row 2 — your pictures: a full path; it may already exist anywhere.
        pictures_label = QLabel("Your pictures")
        grid.addWidget(pictures_label, 2, 0)
        self.pictures = QLineEdit()
        grid.addWidget(self.pictures, 2, 1)
        self.pictures_reset = self._reset_button(lambda: self._reset("pictures"))
        grid.addWidget(self.pictures_reset, 2, 2)
        browse = QPushButton("Browse")
        browse.clicked.connect(self._browse_pictures)
        grid.addWidget(browse, 2, 3)
        self.pictures_note = self._note()
        # A folder of pictures without day folders: copy them in, sorted into
        # days, instead of pointing the trip at them (see _copy_toggled).
        self.copy_from: Path | None = None
        self.copy_btn = QPushButton("Copy these pictures into the trip…")
        self.copy_btn.setVisible(False)
        self.copy_btn.clicked.connect(self._copy_toggled)
        # Day folders named the user's own way (2016_03_17): use them as they
        # are, read in the format chosen here (see _own_toggled).
        self.day_format = ""                 # chosen; "" = not using own names
        self._format_folder: Path | None = None
        self._suggested: dict = {}           # folder -> suggest_formats(...)
        self.format_combo = QComboBox()
        self.format_combo.setVisible(False)
        self.format_combo.currentIndexChanged.connect(self._format_changed)
        self.own_btn = QPushButton("Use my day folders as they are")
        self.own_btn.setVisible(False)
        self.own_btn.clicked.connect(self._own_toggled)
        note_box = QVBoxLayout()
        note_box.setContentsMargins(0, 0, 0, 0)
        note_box.addWidget(self.pictures_note)
        copy_row = QHBoxLayout()
        copy_row.addWidget(self.format_combo)
        copy_row.addWidget(self.own_btn)
        copy_row.addWidget(self.copy_btn)
        copy_row.addStretch()
        note_box.addLayout(copy_row)
        grid.addLayout(note_box, 3, 1, 1, 3)
        if self.kind == "album":
            for w in (pictures_label, self.pictures, self.pictures_reset, browse,
                      self.pictures_note):
                w.setVisible(False)

        # Row 4 — the web address, derived from the name, never typed.
        grid.addWidget(QLabel("Web address"), 4, 0)
        self.web = QLabel("")
        self.web.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        grid.addWidget(self.web, 4, 1, 1, 3)
        self.web_note = self._note()
        grid.addWidget(self.web_note, 5, 1, 1, 3)
        # A taken name without a year: one click adds the start year
        # ("Spain" → "Spain 2015"). A descriptive name ("North Spain") is the
        # better answer; this is the quick one.
        self.year_btn = QPushButton("")
        self.year_btn.setVisible(False)
        self.year_btn.clicked.connect(self._add_year)
        year_row = QHBoxLayout()
        year_row.addWidget(self.year_btn)
        year_row.addStretch()
        grid.addLayout(year_row, 6, 1, 1, 3)

        self.name.textChanged.connect(self._refresh)
        self.data_name.textEdited.connect(lambda _: self._edited("data"))
        self.pictures.textEdited.connect(lambda _: self._edited("pictures"))
        date_field.from_date.dateChanged.connect(lambda _: self._refresh())
        self._refresh()

    # ── small builders ────────────────────────────────────────────────────────
    def _note(self) -> QLabel:
        n = QLabel("")
        n.setWordWrap(True)
        return n

    def _reset_button(self, action) -> QPushButton:
        b = QPushButton("↺")
        b.setToolTip("Back to the suggested name")
        # As wide as the theme's padding needs: a fixed 32 px clipped the ↺
        # to a "!" sliver at 150 % scaling.
        b.ensurePolished()
        b.setFixedWidth(max(40, b.sizeHint().width()))
        b.clicked.connect(action)
        b.setVisible(False)
        return b

    @staticmethod
    def _shown_root(root: str) -> str:
        return (str(Path(root)) + ("\\" if "\\" in str(Path(root)) else "/")) if root else ""

    def _set_note(self, label: QLabel, text: str, kind: str):
        colour = {"ok": theme.INK_FAINT, "warn": "#c98a00", "bad": theme.ALERT}[kind]
        label.setStyleSheet(f"color: {colour};")
        label.setText(text)

    # ── follow-until-edited ──────────────────────────────────────────────────
    def _edited(self, which):
        if which == "data":
            self._follow_data = False
            self.data_reset.setVisible(True)
        else:
            self._follow_pictures = False
            self.pictures_reset.setVisible(True)
        self._refresh()

    def _reset(self, which):
        if which == "data":
            self._follow_data = True
            self.data_reset.setVisible(False)
        else:
            self._follow_pictures = True
            self.pictures_reset.setVisible(False)
        self._refresh()

    def _browse_pictures(self):
        from utils.start_folder import start_folder
        start = start_folder(self.pictures.text(), self.pictures_root)
        chosen = QFileDialog.getExistingDirectory(self, f"Choose the {self.kind}'s pictures folder", start)
        if chosen:
            self.pictures.setText(str(Path(chosen)))
            self._edited("pictures")

    # ── the suggestions and their state ──────────────────────────────────────
    def _start_date(self) -> str:
        return self.date_field.get_dates()[0]

    def _refresh(self, *_):
        name = self.name.text().strip()
        problem = trip_naming.name_problem(name)
        self._set_note(self.name_note, problem if name else "", "bad")
        if self._follow_data:
            self.data_name.setText(trip_naming.web_name(name) + "db" if not problem else "")
        if self._follow_pictures:
            self.pictures.setText(
                str(trip_naming.suggest_pictures_folder(self.pictures_root, name, self._start_date()))
                if not problem and self.pictures_root else "")
        self._refresh_data()
        self._refresh_pictures()
        self._refresh_web(name, problem)

    def data_folder(self) -> Path | None:
        n = self.data_name.text().strip()
        return Path(self.data_root) / n if (n and self.data_root) else None

    def pictures_folder(self) -> Path | None:
        p = self.pictures.text().strip()
        return Path(p) if p else None

    def slug(self) -> str:
        return trip_naming.web_name(self.name.text())

    def _refresh_data(self):
        if not self.data_root:
            return self._set_note(self.data_note, f"Choose {self._root_name()} first: "
                                  f"Help ▸ Setup Checklist ▸ {self._root_name(article=False)}.", "bad")
        folder = self.data_folder()
        if folder is None:
            return self._set_note(self.data_note, "", "ok")
        if trip_naming.name_problem(folder.name):
            return self._set_note(self.data_note, trip_naming.name_problem(folder.name), "bad")
        if folder.exists() and any(folder.iterdir()):
            return self._set_note(self.data_note,
                                  f"✗ {folder} already exists — choose another name.", "bad")
        other = self._other_kind_folder()
        if other:
            return self._set_note(self.data_note, other, "bad")
        if folder.exists():
            return self._set_note(self.data_note, f"{folder} exists, empty — will be used.", "ok")
        self._set_note(self.data_note, f"{folder} — will be created.", "ok")

    def _other_kind_folder(self) -> str:
        """A trip and an album with the same name share one web address and
        clash later on (a trip retired to an album of that name, the site's
        trip list). Said here, at the name — not only at the web address.
        Returns the note, or "" when no album (for a trip) or trip (for an
        album) has this name."""
        where = self.used.get(self.slug(), "")
        other = "the album in " if self.kind == "trip" else "the trip in "
        if not where.startswith(other):
            return ""
        noun = "An album" if self.kind == "trip" else "A trip"
        return (f"✗ {noun} already has this name ({where[len(other):]}) — "
                "choose another name.")

    # ── copy a folder without day folders into the trip ─────────────────────
    def _copy_toggled(self):
        """First press: the folder shown becomes the one to copy FROM, and the
        trip gets a new folder of its own to copy INTO. Second press (the button
        then reads "Don't copy"): back to the folder as it was."""
        if self.copy_from is not None:
            self.pictures.setText(str(self.copy_from))
            self.copy_from = None
            self._edited("pictures")
            return
        self.copy_from = self.pictures_folder()
        self.pictures.setText(str(self._new_pictures_folder()))
        self._edited("pictures")

    def _new_pictures_folder(self) -> Path:
        """The suggested pictures folder — or, when that is the folder being
        copied from (or holds something already), the first free
        "<suggestion> (2)", "(3)", … beside it."""
        name = self.name.text().strip()
        if not name or trip_naming.name_problem(name):
            name = self.copy_from.name          # no usable trip name typed yet
        base = trip_naming.suggest_pictures_folder(self.pictures_root or str(self.copy_from.parent),
                                                   name, self._start_date())
        candidate, n = base, 1
        while self._overlaps_copy(candidate) or trip_naming.has_entries(candidate):
            n += 1
            candidate = base.with_name(f"{base.name} ({n})")
        return candidate

    def _overlaps_copy(self, folder: Path | None) -> bool:
        """True when *folder* is the copy source, inside it, or holds it: a copy
        into itself would read its own output."""
        if self.copy_from is None or folder is None:
            return False
        a, b = Path(folder).resolve(), self.copy_from.resolve()
        return a == b or b in a.parents or a in b.parents

    def copy_source(self) -> Path | None:
        """The folder to copy into the new trip after Create, or None."""
        return self.copy_from

    # ── use day folders named the user's own way ────────────────────────────
    def _suggestions(self, folder: Path) -> list:
        """suggest_formats for this folder, checked against a few pictures'
        own dates; once per folder (it reads pictures)."""
        key = str(folder)
        if key not in self._suggested:
            from utils.day_folders import suggest_formats
            from engine.day_format_check import picture_days
            self._suggested[key] = suggest_formats(folder, picture_days=picture_days)
        return self._suggested[key]

    def _fill_formats(self, folder: Path, cands: list):
        from utils.day_folders import describe_format
        if self._format_folder == folder and self.format_combo.count() == len(cands):
            return
        self._format_folder = folder
        self.format_combo.blockSignals(True)
        self.format_combo.clear()
        for c in cands:
            self.format_combo.addItem(describe_format(c["format"]), c["format"])
        self.format_combo.setCurrentIndex(0)
        self.format_combo.blockSignals(False)

    def _own_toggled(self):
        """First press: read this folder's day folders in the format shown.
        Second press ("Don't use them"): back to the warning."""
        self.day_format = "" if self.day_format else (self.format_combo.currentData() or "")
        self._refresh()

    def _format_changed(self, *_):
        if self.day_format:
            self.day_format = self.format_combo.currentData() or ""
        self._refresh()

    def day_format_choice(self) -> str:
        """The day format to save with the trip, or "" (YYYY-MM-DD)."""
        return self.day_format if self.copy_from is None else ""

    def _own_note(self, folder: Path, cand: dict) -> tuple[str, str]:
        """What using the folders as they are means, and its colour."""
        from datetime import date
        from utils.day_folders import duplicate_days, parse_day
        fmt = cand["format"]
        dups = duplicate_days(folder, fmt)
        if dups:
            day, names = next(iter(dups.items()))
            return (f"✗ Two folders are the same day ({day}): {' and '.join(names)}. "
                    "Rename or merge one of them first.", "bad")
        names = sorted(p.name for p in folder.iterdir() if p.is_dir()
                       and not p.name.startswith("."))
        days = [parse_day(n, fmt) for n in names]
        days = [d for d in days if d]
        ex_name, ex_day = cand["example"]
        when = f"{int(ex_day[8:])} {date.fromisoformat(ex_day):%B %Y}"   # 17 March 2016
        text = (f"✓ Your folders are used as they are — nothing is renamed or moved. "
                f"SpeciesViewer reads {ex_name} as {when}: {len(days)} of your "
                f"{len(names)} folders are days")
        other = len(names) - len(days)
        text += f", the other {other} {'is' if other == 1 else 'are'} left out." if other else "."
        start, end = self.date_field.get_dates()
        inside = sum(1 for d in days if start <= d <= end)
        if inside < len(days):
            text += (f" {inside} of the days lie within the trip's dates; "
                     f"{len(days) - inside} fall outside them.")
        if cand["checked"]:
            if cand["agree"] == cand["checked"]:
                text += (f" Checked against the pictures in {cand['checked']} "
                         f"folder{'s' if cand['checked'] != 1 else ''}: they agree.")
            else:
                text += (f" ⚠ In {cand['checked'] - cand['agree']} of "
                         f"{cand['checked']} folders checked, the pictures were taken "
                         "on another day than the folder's name says.")
                return text, "warn"
        return text, "ok"

    def _refresh_pictures(self):
        if self.kind == "album":
            return
        self.copy_btn.setVisible(False)
        self.own_btn.setVisible(False)
        self.format_combo.setVisible(False)
        if not self.pictures_root and self._follow_pictures and self.copy_from is None:
            return self._set_note(self.pictures_note, "Choose a Pictures folder first: "
                                  "Help ▸ Setup Checklist ▸ Pictures folder — or Browse.", "bad")
        folder = self.pictures_folder()
        if folder is None:
            return self._set_note(self.pictures_note, "", "ok")
        if self.copy_from is not None:
            self.copy_btn.setText("Don't copy")
            self.copy_btn.setVisible(True)
            if self._overlaps_copy(folder):
                return self._set_note(
                    self.pictures_note,
                    f"✗ The trip's folder can't be inside {self.copy_from}, the folder "
                    "you copy from — choose another one.", "bad")
            state = ("exists, empty — will be used" if folder.is_dir() and not
                     trip_naming.has_entries(folder) else
                     "exists — will be used" if folder.is_dir() else "will be created")
            return self._set_note(
                self.pictures_note,
                f"This folder {state}. After Create Trip, the pictures from "
                f"{self.copy_from} are copied into it, sorted into one folder per day. "
                "Your own folder is only read: nothing in it changes.", "ok")
        if folder != self._format_folder:
            self.day_format = ""                 # another folder: choose again
        if folder.is_dir():
            days = trip_naming.day_folder_count(folder)
            if days == 0:
                if not trip_naming.has_entries(folder):
                    return self._set_note(self.pictures_note, "Exists, empty — will be used.", "ok")
                # Pictures straight in the folder, or day folders named
                # otherwise: the trip would look empty. Say so, and the ways out.
                self.copy_btn.setText("Copy these pictures into the trip…")
                self.copy_btn.setVisible(True)
                cands = self._suggestions(folder)
                if cands:
                    self._fill_formats(folder, cands)
                    self.format_combo.setVisible(True)
                    self.own_btn.setVisible(True)
                    if self.day_format:
                        self.own_btn.setText("Don't use them")
                        self.copy_btn.setVisible(False)
                        cand = next((c for c in cands if c["format"] == self.day_format),
                                    cands[0])
                        return self._set_note(self.pictures_note,
                                              *self._own_note(folder, cand))
                    self.own_btn.setText("Use my day folders as they are")
                    ex_name, ex_day = cands[0]["example"]
                    return self._set_note(
                        self.pictures_note,
                        f"Your day folders are named your own way, like {ex_name}. "
                        "SpeciesViewer can use them as they are — choose how the "
                        "names read — and never renames them. Or copy the pictures "
                        "into the trip: they go into a new folder, sorted into days "
                        "named like 2026-04-06.",
                        "warn")
                return self._set_note(
                    self.pictures_note,
                    "⚠ This folder has no day folders, so the trip will look empty. "
                    "SpeciesViewer keeps a trip's pictures in one folder per day, named "
                    "like 2026-04-06. Copy these pictures into the trip instead: they "
                    "go into a new folder, sorted into days, and your own folder stays "
                    "as it is.",
                    "warn")
            return self._set_note(
                self.pictures_note,
                f"⚠ Exists, {days} day folder{'s' if days != 1 else ''} — this {self.kind} will use "
                f"{'it' if days == 1 else 'them'}.",
                "warn")
        self._set_note(self.pictures_note, "Will be created.", "ok")

    def _root_name(self, article=True) -> str:
        name = "Trips folder" if self.kind == "trip" else "Albums folder"
        return ("a " + name) if article else name

    def _year_suggestion(self) -> str:
        """"Spain 2015" for a taken name without a year in it, else ""."""
        name = self.name.text().strip()
        year = self._start_date()[:4]
        if not year.isdigit() or re.search(r"(19|20)\d{2}", name):
            return ""
        candidate = f"{name} {year}"
        return "" if trip_naming.web_name(candidate) in self.used else candidate

    def _add_year(self):
        suggestion = self._year_suggestion()
        if suggestion:
            self.name.setText(suggestion)

    def _refresh_web(self, name, problem):
        from utils import site_config
        slug = self.slug()
        self.year_btn.setVisible(False)
        if problem or not slug:
            self.web.setText("")
            return self._set_note(self.web_note, "", "ok")
        base = site_config.site_base()
        self.web.setText((base + WEB_FOLDER + slug) if base else (WEB_FOLDER + slug))
        if slug in self.used:
            suggestion = self._year_suggestion()
            if suggestion:
                self.year_btn.setText(f"Use “{suggestion}”")
                self.year_btn.setVisible(True)
            return self._set_note(
                self.web_note, f"✗ “{slug}” is already used by {self.used[slug]} — "
                "change the name. A web address can never change later. A trip "
                "you no longer want frees its name with Trips ▸ Delete Trip Completely… "
                "(tick its website parts too).", "bad")
        self._set_note(self.web_note, "✓ Free." if base else
                       "✓ Free — it goes online once you set up a website.", "ok")

    # ── for Create ───────────────────────────────────────────────────────────
    def problems(self) -> list[str]:
        """What blocks Create, in plain words; empty = go."""
        out = []
        name = self.name.text().strip()
        problem = trip_naming.name_problem(name)
        if problem:
            return [problem]
        if not self.data_root:
            out.append(f"choose {self._root_name()} first (Help ▸ Setup Checklist)")
        folder = self.data_folder()
        if folder is None:
            out.append("the folder for SpeciesViewer's files has no name")
        elif trip_naming.name_problem(folder.name):
            out.append(trip_naming.name_problem(folder.name))
        elif folder.exists() and any(folder.iterdir()):
            out.append(f"{folder} already exists")
        elif self._other_kind_folder():
            out.append(("an album" if self.kind == "trip" else "a trip")
                       + " already has this name")
        if self.kind == "trip" and self.pictures_folder() is None:
            out.append("the pictures folder is not set")
        elif self.kind == "trip" and self._overlaps_copy(self.pictures_folder()):
            out.append("the trip's pictures folder can't be inside the folder you copy from")
        elif self.kind == "trip" and self.day_format_choice():
            from utils.day_folders import duplicate_days
            if duplicate_days(self.pictures_folder(), self.day_format_choice()):
                out.append("two of your day folders are the same day")
        if self.slug() in self.used:
            out.append(f"the web name “{self.slug()}” is already used")
        return out

    def trip_name(self) -> str:
        return self.name.text().strip()
