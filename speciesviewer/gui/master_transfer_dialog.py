"""Master ▸ Masters ▸ Export Master… / Open Master from Folder… (plan step 6b/6c,
docs/plans/master_relative_paths_plan.md).

ONE JOB: the windows over engine/master_transfer.py. Export shows what travels
and writes the description file; Open reads a master's folder on this
computer, adds it as a master with this computer's settings, and restarts into
it. Neither copies pictures: the folder tree itself moves (a drive, a copy).
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLineEdit,
                             QMessageBox, QPlainTextEdit, QPushButton)

from gui.widgets import wrapped
from utils import masters


def _report_box():
    box = QPlainTextEdit()
    box.setReadOnly(True)
    box.setStyleSheet("font-family: Consolas, Menlo, monospace; font-size: 11px;")
    return box


# ── Export ─────────────────────────────────────────────────────────────────
class ExportMasterDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        from engine import master_transfer as mt
        from utils.config import _config
        self.setWindowTitle("Export Master")
        self._plan = mt.export_plan(_config, masters.ACTIVE["name"])
        from gui.wait_picture import picture_column
        lay = picture_column(self, "albatross")       # it travels far
        lay.addWidget(wrapped(
            "Prepares this master to be opened on another computer: it writes a "
            "small description into the master's folder, saying where its trips, "
            "albums and pictures are. Nothing is copied — take the whole folder "
            "along (the drive it is on, or a copy of it), then use Master ▸ "
            "Masters ▸ Open Master from Folder… there.", self))
        report = _report_box()
        report.setPlainText(self._describe())
        lay.addWidget(report, 1)
        buttons = QDialogButtonBox()
        self.write_btn = buttons.addButton("Export", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        self.write_btn.setEnabled(bool(self._plan["folders"]))
        buttons.accepted.connect(self._write)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.resize(900, 520)

    def _describe(self) -> str:
        p = self._plan
        lines = [f"Master:   {p['name']}", f"Folder:   {p['master']}",
                 f"Website folder: {p['web_root']}", ""]
        if p["folders"]:
            lines.append("Travels with it (relative to the master's folder):")
            for label, here, rel in p["folders"].values():
                lines.append(f"  {label:28} {rel if rel else '— does not travel'}"
                             + (f"   ({here})" if here else ""))
        for (section, key), value in p["carried"].items():
            lines.append(f"  {key:28} {value}")
        lines += ["", "Does not travel: website passwords and API keys (enter them "
                  "again), and this computer's local website (Rebuild Websites "
                  "makes it there)."]
        if p["problems"]:
            lines += ["", "To note:"] + [f"  • {x}" for x in p["problems"]]
        return "\n".join(lines)

    def _write(self):
        from engine import master_transfer as mt
        try:
            path = mt.write_export(self._plan)
        except OSError as e:
            QMessageBox.warning(self, "Export Master", f"Could not write the description:\n{e}")
            return
        QMessageBox.information(
            self, "Export Master",
            f"Done: {path.name} is in the master's folder.\n\nTake the folder "
            f"{self._plan['master'].parent} along, with everything in it, and open "
            f"it there with Master ▸ Masters ▸ Open Master from Folder….\n\n"
            "Close SpeciesViewer here before you unplug the drive.")
        self.accept()


def export_master(main_window) -> None:
    ExportMasterDialog(main_window).exec()


# ── Open ───────────────────────────────────────────────────────────────────
class OpenMasterDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Open Master from Folder")
        self._plan = None
        from gui.wait_picture import picture_column
        lay = picture_column(self, "albatross")
        lay.addWidget(wrapped(
            "Opens a master that came from another computer — on a drive, or a "
            "copy of its folder. Choose the master's folder (or the folder that "
            "holds it). SpeciesViewer adds it as a master on this computer, with "
            "this computer's settings; nothing in the folder is changed.", self))
        row = QHBoxLayout()
        # Type or paste a folder (Enter or Tab reads it), or choose one; Choose
        # Folder starts where the typed path is (23 Dec 2026: the field looked
        # editable but was read-only, and Choose Folder ignored it).
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("Type or paste the master's folder, or choose it")
        self.folder.editingFinished.connect(self._typed)
        browse = QPushButton("Choose Folder…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        lay.addLayout(row)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Name for this master on this computer")
        lay.addWidget(self.name)
        self.report = _report_box()
        lay.addWidget(self.report, 1)
        buttons = QDialogButtonBox()
        self.open_btn = buttons.addButton("Open", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        self.open_btn.setEnabled(False)
        buttons.accepted.connect(self._check_and_accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.resize(900, 560)

    def _typed_path(self) -> str:
        return self.folder.text().strip().strip('"').strip()

    def _typed(self):
        """The folder typed or pasted into the field: read it when it exists."""
        text = self._typed_path()
        if not text or (self._plan is not None and text == str(self._plan.get("chosen", ""))):
            return
        if Path(text).is_dir():
            self._load(Path(text))
            return
        self._plan = None
        self.open_btn.setEnabled(False)
        self.report.setPlainText(f"There is no folder {text}.\n\nCheck the spelling, "
                                 "or use Choose Folder…")

    def _browse(self):
        from PyQt6.QtWidgets import QFileDialog
        from utils.start_folder import start_folder
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose the master's folder", start_folder(self._typed_path()))
        if chosen:
            self._load(Path(chosen))

    def _load(self, chosen: Path):
        from engine import master_transfer as mt
        self.folder.setText(str(chosen))
        collection = mt.find_collection(chosen)
        if collection is None:
            self._plan = None
            self.open_btn.setEnabled(False)
            self.report.setPlainText(
                f"No master found in {chosen}.\n\nChoose the master's own folder "
                "(it holds metadata/active/data_pictures.csv), or the folder just above it.")
            return
        self._plan = mt.open_plan(collection)
        self._plan["chosen"] = str(chosen)
        taken = mt.already_open_as(collection)
        name = self._plan["name"] or collection.name
        self.name.setText(self._free_name(name))
        p = self._plan
        lines = [f"Master folder:  {p['master']}",
                 ("Described by:   " + (p["exported"] or "Export Master")) if p["from_file"]
                 else "Not exported: the usual layout is assumed (trips, albums, "
                      "CurrentPictures beside the master's folder).",
                 f"Website folder: {p['web_root']}", ""]
        for label, here, found in p["folders"].values():
            lines.append(f"  {label:28} {here or '—'}" + ("" if found or not here else "   NOT FOUND"))
        for (_s, key), value in p["carried"].items():
            lines.append(f"  {key:28} {value}")
        lines += ["", "The website is set to this computer (a local website). Run "
                  "Master ▸ Rebuild Websites… after opening to fill it."]
        if p["problems"]:
            lines += ["", "To note:"] + [f"  • {x}" for x in p["problems"]]
        if taken:
            lines += ["", f"Nothing to open: this folder is already the master “{taken}” "
                      "on this computer. Switch to it in Master ▸ Masters (it may be "
                      "the one open now). To give it a clearer name, use Master ▸ "
                      "Masters ▸ Rename Master…; to fill its website, use Master ▸ "
                      "Rebuild Websites…"]
        self.report.setPlainText("\n".join(lines))
        self.open_btn.setEnabled(not taken)

    @staticmethod
    def _free_name(name: str) -> str:
        try:
            taken = {m["name"].casefold() for m in masters.load()["masters"]}
        except Exception:
            return name
        if name.casefold() not in taken:
            return name
        n = 2
        while f"{name} {n}".casefold() in taken:
            n += 1
        return f"{name} {n}"

    def _check_and_accept(self):
        try:
            masters.check_new_name(self.name.text())
        except masters.MasterError as e:
            QMessageBox.warning(self, "Open Master from Folder", str(e))
            return
        self.accept()


def open_master_from_folder(main_window) -> None:
    from engine import master_transfer as mt
    from gui.master_switch import _ask_restart
    from utils.config import CONFIG_FILENAME
    dlg = OpenMasterDialog(main_window)
    if dlg.exec() != QDialog.DialogCode.Accepted or dlg._plan is None:
        return
    plan = dlg._plan
    try:
        entry = masters.create(dlg.name.text())
        mt.write_settings(masters.folder_of(entry) / "config" / CONFIG_FILENAME,
                          mt.settings_for(plan))
    except (masters.MasterError, OSError) as e:
        QMessageBox.warning(main_window, "Open Master from Folder", str(e))
        return
    main_window.logger.info(f"Master “{entry['name']}” opened from {plan['master']}.")
    main_window.rebuild_menu()
    _ask_restart(main_window, entry["name"],
                 f"The master “{entry['name']}” is ready on this computer.\n\n"
                 "After the restart: Master ▸ Rebuild Websites… (everything ticked) "
                 "makes its website on this computer.")
