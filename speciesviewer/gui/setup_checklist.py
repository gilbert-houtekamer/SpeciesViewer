"""Help ▸ Setup checklist — what a new user has to set up, and what is optional
(docs/plans/setup_checklist_plan.md).

ONE JOB: show, per setting, whether it is done — DERIVED FROM THE REAL SETTINGS,
never from "the user clicked Next" — with a button that opens the dialog that
already exists for it. So the same window answers "why is everything grey?"
at any later moment, not only on day one.

Opened by itself at start-up while the open master has no collection.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from PyQt6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLabel,
                             QMessageBox, QPushButton, QVBoxLayout)
from PyQt6.QtCore import Qt

from gui import theme
from gui.widgets import wrapped
from utils import default_folders
from utils.drives import missing_drive
from utils.config import (_config, get_currentpictures_root, get_trips_root,
                          get_virttrips_root, persist_config)

# Marks: done, needed and missing, optional and not set up, works on defaults.
OK, MISSING, OPTIONAL, DEFAULT = "ok", "missing", "optional", "default"
_MARK = {OK: ("✓", theme.GATE_FG), MISSING: ("✗", theme.ALERT),
         OPTIONAL: ("–", theme.INK_FAINT), DEFAULT: ("·", theme.INK_FAINT)}


def drive_not_attached_text(path: str, drive: str) -> str:
    return (f"{path} — the drive {drive} is not attached. Nothing is lost: attach "
            "it, then close and open this window (or start SpeciesViewer again).")


def _folder(path: str, missing_text: str):
    if not path:
        return MISSING, missing_text
    drive = missing_drive(path)
    if drive:
        return MISSING, drive_not_attached_text(path, drive)
    if not Path(path).is_dir():
        return MISSING, f"{path} — this folder does not exist"
    return OK, path


# ── the checks: each returns (mark, text) ─────────────────────────────────────

def master_collection_state():
    path = _config.get("master", "masterbiotadatabase", fallback="").strip()
    if not path:
        return MISSING, ("No collection yet. Suggested: "
                         f"{default_folders.master_folder()} — or choose an "
                         "existing one.")
    drive = missing_drive(path)
    if drive:
        # Not "no collection here": the drive is just not attached. Never offer
        # to create a master in its place (2026-12-21).
        return MISSING, drive_not_attached_text(path, drive)
    if not (Path(path) / "metadata" / "active" / "data_pictures.csv").is_file():
        if master_was_here(path):
            # Its drive is attached, but the master is gone from the folder it
            # was opened from: moved or renamed (the Demo master on the T7,
            # 2026-12-22). Never offer to create a new one in its place.
            return MISSING, moved_master_text(path)
        if _folder_is_free(path):
            return MISSING, f"{path} — no master collection here yet. Create here makes one."
        return MISSING, (f"{path} — this folder holds other files and is not a master "
                         "collection. Choose an empty folder, or an existing collection.")
    return OK, path


def moved_master_text(path: str) -> str:
    return (f"{path} — your master is no longer in this folder. Was it moved or "
            "renamed? Then open it from its new place: Open Master from Folder…")


def master_was_here(path: str) -> bool:
    """True when this master's collection USED to be in `path` and is gone now.

    The evidence is this master's own read cache (db/master.db in app-data):
    it records the folder it was built from. A new folder chosen to create a
    master in has no such record, so it still gets "Create here"."""
    if not path or (Path(path) / "metadata" / "active" / "data_pictures.csv").is_file():
        return False
    try:
        import sqlite3
        from db.master_db import db_path
        db = db_path()
        if not db.is_file():
            return False
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT value FROM meta WHERE key = 'master_root'").fetchone()
        finally:
            con.close()
    except Exception:
        return False
    if not row or not row[0]:
        return False
    same = lambda p: os.path.normcase(os.path.normpath(str(p)))
    return same(row[0]) == same(path)


def _folder_is_free(path) -> bool:
    """New or empty: a master collection can be created there safely. Never a
    folder on a drive that is not attached: it only looks free."""
    if missing_drive(path) or master_was_here(path):
        return False
    folder = Path(path)
    return not folder.exists() or (folder.is_dir() and not any(folder.iterdir()))


def website_state():
    """Required: where the website goes — this computer, or a web server."""
    from utils import site_config
    target = site_config.publish_target()
    if target == site_config.LOCAL:
        return OK, f"On this computer — {site_config.site_base()}/"
    if target == site_config.SERVER:
        if site_config.publishing_set_up():
            return OK, f"On your web server — {site_config.sftp_host()}"
        return MISSING, ("Web server chosen, but the server, account or website "
                         "folder is not filled in yet.")
    return MISSING, "Choose where your website goes: on this computer, or on your web server."


def pictures_folder_state():
    return _folder(get_currentpictures_root(),
                   "Not chosen — where your pictures are kept, one folder per "
                   f"year. Suggested: {default_folders.pictures_folder()}")


def trips_folder_state():
    return _folder(get_trips_root(), "Not chosen — where SpeciesViewer keeps "
                   f"your trips. Suggested: {default_folders.trips_folder()}")


def albums_folder_state():
    return _folder(get_virttrips_root(), "Not chosen — where SpeciesViewer keeps "
                   f"your albums. Suggested: {default_folders.albums_folder()}")


# The folder rows' "Use suggested": (config section, key, default folder).
_FOLDER_KEYS = {
    "Pictures folder": ("currentpictures", "rootdirectory", default_folders.pictures_folder),
    "Trips folder": ("trip", "tripsrootdirectory", default_folders.trips_folder),
    "Albums folder": ("virttrip", "virttriprootdirectory", default_folders.albums_folder),
}


# What each row with a suggestion has set today ("" = nothing).
_CURRENT = {
    "Master collection": lambda: _config.get("master", "masterbiotadatabase", fallback=""),
    "Pictures folder": get_currentpictures_root,
    "Trips folder": get_trips_root,
    "Albums folder": get_virttrips_root,
}


def use_suggested_folder(parent, title: str) -> bool:
    """Create the suggested folder for a checklist row and save it as the
    setting. True when done."""
    section, key, default = _FOLDER_KEYS[title]
    folder = default()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        QMessageBox.warning(parent, title, f"{folder} could not be created:\n{e}")
        return False
    if not _config.has_section(section):
        _config.add_section(section)
    _config.set(section, key, str(folder))
    persist_config()
    return True


def exiftool_state():
    from utils.exiftool_path import describe
    path, where = describe()
    if path:
        return OK, f"{path} ({where})"
    return MISSING, ("Not found. SpeciesViewer reads and writes picture data with "
                     "ExifTool — Locate… tells you where to get it.")


# Windows only for now: there is no macOS or Linux download of SpeciesViewer
# yet, so a how-to for them would be premature (Gilbert, 2026-10-11).
EXIFTOOL_HOWTO = (
    "SpeciesViewer reads and writes picture data with ExifTool, free software "
    "by Phil Harvey. SpeciesViewer comes with a tested version; choose another "
    "one here only to use a newer version.\n\n"
    "Use the official version from exiftool.org: download the Windows 64-bit "
    "package and unzip it. Rename “exiftool(-k).exe” to “exiftool.exe” and keep "
    "the “exiftool_files” folder beside it. Then choose that exiftool.exe here."
    if sys.platform.startswith("win") else
    "SpeciesViewer reads and writes picture data with ExifTool, free software "
    "by Phil Harvey. Install the official version from exiftool.org.")


def locate_exiftool(parent) -> None:
    """Explain where to get exiftool, then choose it; keep it only if it
    answers with a version."""
    from utils import no_window
    from PyQt6.QtCore import QUrl
    from PyQt6.QtGui import QDesktopServices
    from PyQt6.QtWidgets import QFileDialog, QMessageBox
    from utils.config import persist_config
    box = QMessageBox(QMessageBox.Icon.Information, "Locate exiftool", EXIFTOOL_HOWTO,
                      parent=parent)
    website = box.addButton("Open exiftool.org", QMessageBox.ButtonRole.ActionRole)
    choose = box.addButton("Choose exiftool…", QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.exec()
    if box.clickedButton() is website:
        QDesktopServices.openUrl(QUrl("https://exiftool.org"))
        return
    if box.clickedButton() is not choose:
        return
    from utils.start_folder import start_folder
    chosen, _ = QFileDialog.getOpenFileName(parent, "Choose exiftool",
                                            start_folder(Path.home() / "Downloads"))
    if not chosen:
        return
    try:
        out = no_window.run([chosen, "-ver"], capture_output=True, text=True, timeout=20)
        version = out.stdout.strip()
        if out.returncode != 0 or not version:
            raise RuntimeError(out.stderr.strip() or "no version reported")
    except Exception as e:
        QMessageBox.warning(parent, "Locate exiftool",
                            f"{chosen} does not answer like exiftool:\n{e}")
        return
    _config.set("Global", "exiftool_path", chosen)
    persist_config()
    QMessageBox.information(parent, "Locate exiftool",
                            f"exiftool {version} will be used from now on. "
                            "Restart SpeciesViewer to use it everywhere.")


def ai_models_state():
    from gui.ai_models_dialog import state
    mark, text = state()
    return (OK if mark == "ok" else OPTIONAL), text


def decode_quality_state():
    if _config.has_section("fullres") and _config.items("fullres"):
        return OK, "Your own settings."
    return DEFAULT, "Defaults — fine to leave as they are."


def photolab_state():
    from settings.photolablocation import default_path, is_program
    path = (_config.get("Global", "dxo_path", fallback="") or "").strip() or default_path()
    if is_program(path):
        return OK, path
    return OPTIONAL, "Not found — only needed to open pictures in DxO PhotoLab."


class SetupChecklistDialog(QDialog):
    """Non-modal: it stays open beside the dialogs it opens."""

    def __init__(self, main_window):
        super().__init__(main_window)
        self.main_window = main_window
        self.setWindowTitle("Setup Checklist")
        # the great horned owl watches over the setup from the left
        # (Gilbert's Firefly set, 2026-10-18); the checklist beside it
        from gui.wait_picture import picture_label
        row = QHBoxLayout(self)
        row.setSpacing(24)          # room between the owl and the checkmarks
        pic = picture_label("owl", 250, self.devicePixelRatioF())
        if pic is not None:
            row.addWidget(pic, alignment=Qt.AlignmentFlag.AlignVCenter)
        outer = QVBoxLayout()
        row.addLayout(outer, 1)
        outer.addWidget(wrapped(
            "What SpeciesViewer needs, and what is optional. Start at the top: "
            "with a master collection you can already copy days off a card, add "
            "them to the master and browse it. Trips and albums need their folder "
            "first; until then those menus stay grey.", self))
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(12)
        self.grid.setColumnStretch(2, 1)
        outer.addLayout(self.grid)
        buttons = QHBoxLayout()
        buttons.addStretch()
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        buttons.addWidget(close)
        outer.addLayout(buttons)
        self._rows()
        self.resize(760 + (274 if pic is not None else 0), self.sizeHint().height())

    def _open(self, make_dialog):
        """Open one of the existing settings dialogs, then re-check everything."""
        make_dialog().exec()
        self.refresh()

    def _rows(self):
        from gui.ai_models_dialog import AiModelsDialog
        from settings.globalsettings import GlobalSettingsDialog
        from settings.photolablocation import PhotoLabLocationDialog
        from settings.rawsettings import RawProcessingDialog
        from settings.reposettings import RepoSettingsDialog
        mw = self.main_window

        def repo(tab):
            return lambda: self._open(lambda: RepoSettingsDialog(mw, tab=tab))

        # (title, needed for, check, [(button, action)]) — Gilbert's order.
        self.spec = [
            ("Master collection", "everything", master_collection_state,
             [("Choose…", repo(RepoSettingsDialog.TAB_MASTER))]),
            ("Website", "species pages, blogs", website_state,
             [("Choose…", lambda: self._open(lambda: GlobalSettingsDialog(mw)))]),
            ("Pictures folder", "unfiled days, trips", pictures_folder_state,
             [("Choose…", repo(RepoSettingsDialog.TAB_PICTURES))]),
            ("Trips folder", "trips", trips_folder_state,
             [("Choose…", repo(RepoSettingsDialog.TAB_TRIP))]),
            ("Albums folder", "albums", albums_folder_state,
             [("Choose…", repo(RepoSettingsDialog.TAB_ALBUM))]),
            ("exiftool", "reading pictures", exiftool_state,
             [("Locate…", lambda: (locate_exiftool(self), self.refresh()))]),
            ("Decode Quality", "the 100% view", decode_quality_state,
             [("Change…", lambda: self._open(lambda: RawProcessingDialog(mw)))]),
            ("DxO PhotoLab", "editing (optional)", photolab_state,
             [("Locate…", lambda: self._open(lambda: PhotoLabLocationDialog(mw)))]),
            ("AI models", "culling advice (optional)", ai_models_state,
             [("Download…", lambda: self._open(lambda: AiModelsDialog(mw, picture=True)))]),
        ]
        for col, head in enumerate(("", "Setting", "", "Needed for", "")):
            if head:
                h = QLabel(head)
                h.setStyleSheet(f"color: {theme.INK_FAINT};")
                self.grid.addWidget(h, 0, col)
        self.marks, self.texts, self.suggest_buttons = [], [], []
        for r, (title, needed, _check, actions) in enumerate(self.spec, start=1):
            mark = QLabel()
            mark.setStyleSheet("font-weight: bold; font-size: 15px;")
            name = QLabel(title)
            name.setStyleSheet("font-weight: bold;")
            text = wrapped("", self)
            self.grid.addWidget(mark, r, 0)
            self.grid.addWidget(name, r, 1)
            self.grid.addWidget(text, r, 2)
            self.grid.addWidget(QLabel(needed), r, 3)
            row_buttons = QHBoxLayout()
            for label, action in actions:
                b = QPushButton(label)
                b.clicked.connect(lambda _=False, a=action: a())
                row_buttons.addWidget(b)
            # The recommendation as one click — shown only while the row is ✗.
            suggest = None
            if title in _FOLDER_KEYS:
                suggest = QPushButton("Use suggested")
                suggest.setToolTip(f"Create {_FOLDER_KEYS[title][2]()} and use it.")
                suggest.clicked.connect(lambda _=False, t=title: self._use_suggested(t))
            elif title == "Master collection":
                # The folder the user chose, when it is new or empty.
                self._create_here = QPushButton("Create here")
                self._create_here.setToolTip(
                    "Create a new master collection in the folder chosen above.")
                self._create_here.clicked.connect(self._create_master_here)
                row_buttons.addWidget(self._create_here)
                # A master that was moved: open it from where it is now.
                self._open_moved = QPushButton("Open Master from Folder…")
                self._open_moved.setToolTip(
                    "Your master was here before. Choose the folder it is in now.")
                self._open_moved.clicked.connect(self._open_master_from_folder)
                row_buttons.addWidget(self._open_moved)
                suggest = QPushButton("Create suggested")
                suggest.setToolTip(f"Create a new master collection in "
                                   f"{default_folders.master_folder()}.")
                suggest.clicked.connect(self._create_suggested_master)
            if suggest is not None:
                row_buttons.addWidget(suggest)
            self.suggest_buttons.append(suggest)
            row_buttons.addStretch()
            self.grid.addLayout(row_buttons, r, 4)
            self.marks.append(mark)
            self.texts.append(text)
        self.refresh()

    def _use_suggested(self, title):
        if use_suggested_folder(self, title):
            self.main_window.rebuild_menu()       # its menus are no longer grey
        self.refresh()

    def _create_suggested_master(self):
        from gui.master_switch import create_collection
        create_collection(self.main_window, folder=default_folders.master_folder())
        self.refresh()

    def _open_master_from_folder(self):
        from gui.master_transfer_dialog import open_master_from_folder
        open_master_from_folder(self.main_window)
        self.refresh()

    def _create_master_here(self):
        from gui.master_switch import create_collection
        path = _config.get("master", "masterbiotadatabase", fallback="").strip()
        if path:
            create_collection(self.main_window, folder=path)
        self.refresh()

    def refresh(self):
        for (title, _needed, check, _actions), mark, text, suggest in zip(
                self.spec, self.marks, self.texts, self.suggest_buttons):
            state, detail = check()
            if suggest is not None:
                # Only when NOTHING is set: a set folder that is missing (an
                # unplugged drive) or a wrong collection is not fixed by
                # quietly pointing somewhere else.
                configured = _CURRENT[title]().strip()
                suggest.setVisible(state == MISSING and not configured)
            if title == "Master collection":
                configured = _CURRENT[title]().strip()
                self._create_here.setVisible(
                    state == MISSING and bool(configured) and _folder_is_free(configured))
                self._open_moved.setVisible(
                    state == MISSING and bool(configured) and master_was_here(configured))
            symbol, colour = _MARK[state]
            mark.setText(symbol)
            mark.setStyleSheet(f"font-weight: bold; font-size: 15px; color: {colour};")
            text.setText(detail)


def master_needs_setup() -> bool:
    """True while a REQUIRED row is ✗ — the master collection, where the
    website goes, exiftool. Without them nothing gets far; the checklist then
    opens at start instead of the user finding out from a failing step
    (Write Blog in a new master, 2026-10-11). Trips/albums folders are not
    required: they only unlock their own menus."""
    return any(check()[0] == MISSING
               for check in (master_collection_state, website_state, exiftool_state))


def warn_master_drive_missing(main_window) -> bool:
    """At start: the master is on a drive that is not attached. Say so plainly,
    instead of a Setup Checklist that reads as if the master were gone. Also
    when the drive is there but the master was moved out of its folder
    (_warn_master_moved). Returns True when it warned."""
    path = _config.get("master", "masterbiotadatabase", fallback="").strip()
    drive = missing_drive(path)
    if not drive:
        if master_was_here(path):
            return _warn_master_moved(main_window, path)
        return False
    QMessageBox.warning(
        main_window, "The master's drive is not attached",
        f"Your master collection is on the drive {drive}, and that drive is not "
        f"attached to this computer.\n\n{path}\n\nNothing is lost. Attach the "
        "drive and start SpeciesViewer again. To work with another master "
        "meanwhile, choose it in Master ▸ Masters.")
    return True


def _warn_master_moved(main_window, path: str) -> bool:
    """At start: the drive is there, the master is not — moved or renamed. Say
    so, and offer to open it from its new place, instead of a checklist that
    offers to create a new master in the old folder (Mac, 2026-12-22)."""
    box = QMessageBox(QMessageBox.Icon.Warning, "Your master is not in its folder",
                      f"Your master collection is no longer in this folder:\n\n{path}"
                      "\n\nWas it moved or renamed? Then open it from its new place. "
                      "Nothing in the new place is changed: SpeciesViewer only "
                      "learns where it is now.", parent=main_window)
    open_btn = box.addButton("Open Master from Folder…", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
    box.exec()
    if box.clickedButton() is open_btn:
        from gui.master_transfer_dialog import open_master_from_folder
        open_master_from_folder(main_window)
    return True


def show_checklist(main_window) -> None:
    """Open (or raise) the one checklist window. A reference is kept on the main
    window: a parented-but-unreferenced dialog can be garbage-collected by
    Python while it is still on screen."""
    dlg = getattr(main_window, "_setup_checklist", None)
    if dlg is None:
        dlg = main_window._setup_checklist = SetupChecklistDialog(main_window)
    dlg.refresh()
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
