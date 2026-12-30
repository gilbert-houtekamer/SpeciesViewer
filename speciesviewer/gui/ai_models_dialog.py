"""File ▸ Settings ▸ AI Models… — download the optional AI models.

ONE JOB: say whether the AI models are on this computer, and fetch them
(engine.ai_download) with a progress bar, on a worker thread. A stopped or
broken download carries on where it stopped the next time.

INVARIANT: optional — nothing here is needed for the rest of SpeciesViewer.
Only app-data `ai/` is written, and a model file only appears once it is whole
and checked (engine.ai_download).
"""
from __future__ import annotations

import time

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QProgressBar,
                             QPushButton, QSpinBox, QVBoxLayout)

from gui import theme
from gui.wait_picture import picture_column
from gui.widgets import fit_height, wrapped

PICTURE = "tree_frog"       # large eyes: it looks at every picture
INTRO = (
    "With the AI models SpeciesViewer can suggest which pictures of a day could go "
    "and name the species in them (the AI… button in culling, and the Sharpness tab "
    "of the Editor). They are optional: everything else works without them.\n\n"
    "The download is about 2.3 GB and needs about 3 GB on the disk. After that "
    "everything runs on this computer, also without internet; nothing about your "
    "pictures is sent anywhere.")


def state() -> tuple[str, str]:
    """(mark, text) for the Setup checklist: "ok" or "optional"."""
    from engine import ai_models
    problem = ai_models.runtime_problem()
    if problem:
        import sys
        text = ("Not possible in this installation: the AI program library (ONNX "
                f"Runtime) does not load — {problem}.")
        if not getattr(sys, "frozen", False):     # running from source
            pkg = "onnxruntime-directml" if sys.platform == "win32" else "onnxruntime"
            text += (f" To install it for the Python that runs SpeciesViewer: "
                     f"\"{sys.executable}\" -m pip install {pkg}")
        return "optional", text
    if ai_models.available():
        return "ok", f"Installed — {ai_models.ai_dir()}"
    if (ai_models.ai_dir() / "megadetector_v5a.onnx").is_file():
        return "optional", ("A newer, faster version of the AI models is available "
                            "(16 bit) — Download fetches the two models that changed "
                            "(0.9 GB).")
    if ai_models.missing_files() != list((ai_models.DETECTOR_FILE,) + ai_models.BIOCLIP_FILES):
        return "optional", "Partly downloaded — Download carries on where it stopped."
    return "optional", "Not installed — species suggestions and culling advice (2.3 GB)."


def remember_aggressive(on: bool) -> None:
    """Save "Group similar pictures aggressively" (used when AI… next opens)."""
    from utils.config import _config, persist_config
    if not _config.has_section("ai"):
        _config.add_section("ai")
    _config.set("ai", "group_aggressively", "yes" if on else "no")
    persist_config()


def remember_name_from(pct: int) -> None:
    """Save the AI… window's "name from" (also the Editor's "Not sure" line)."""
    from utils.config import set_setting
    set_setting("ai", "day_name_from", str(int(pct)))


# Running downloads, held here and not by the dialog: closing the window (or the
# Settings window around this page) mid-download only asks the thread to stop;
# Qt must not destroy a QThread that is still running.
_running: list = []


class _Fetch(QThread):
    step = pyqtSignal(object, object, str)      # done, total (bytes; may pass 2 GB), file
    done = pyqtSignal(str)                      # "" = all good, else what went wrong

    def __init__(self):
        super().__init__()
        self.stop = False
        _running.append(self)
        self.finished.connect(lambda: _running.remove(self))

    def run(self):
        from engine import ai_download, ai_models
        try:
            self.step.emit(0, 0, "Reading the download list…")
            m = ai_download.manifest()
            self.step.emit(0, 0, "Checking what is already on this computer…")
            ai_download.download(m, progress=lambda d, t, n: self.step.emit(d, t, n),
                                 cancelled=lambda: self.stop)
            ai_models.reset()
            gone = ai_download.remove_replaced(m)
            self.done.emit("" if not gone else
                           "Removed the older model files, no longer used: "
                           + ", ".join(n for n, _s in gone)
                           + f" ({sum(s for _n, s in gone) / 1e9:.1f} GB).")
        except ai_download.Cancelled:
            self.done.emit("Stopped. Download carries on where it stopped.")
        except Exception as e:      # network, disk, checksum — said in words
            self.done.emit(f"The download did not finish: {e}\n"
                           "Download carries on where it stopped.")


class AiModelsDialog(QDialog):
    def __init__(self, parent=None, picture=False):
        """`picture`: as a window of its own; in Settings that window shows it."""
        super().__init__(parent)
        self.setWindowTitle("AI Models")
        self._width = 820 if picture else 560
        lay = picture_column(self, PICTURE) if picture else QVBoxLayout(self)
        lay.addWidget(wrapped(INTRO, self))
        self._state = wrapped("", self)
        self._state.setStyleSheet("font-weight: bold;")
        lay.addWidget(self._state)
        self._bar = QProgressBar()
        self._bar.setRange(0, 1000)
        self._bar.setTextVisible(False)
        self._bar.hide()
        lay.addWidget(self._bar)
        # Wrapped: "Done in … Removed the older model files …" is longer than the window.
        self._line = wrapped("", self)
        self._line.setStyleSheet(f"color: {theme.INK_FAINT};")
        lay.addWidget(self._line)
        # The same choice as in the AI… dialog of culling ([ai] group_aggressively).
        from utils.config import _config
        self._aggressive = QCheckBox("Group similar pictures aggressively (AI… in culling)")
        self._aggressive.setChecked(
            _config.get("ai", "group_aggressively", fallback="no") == "yes")
        self._aggressive.setToolTip(
            "Faster on a slow computer: when the AI can follow the animal from one pose "
            "into the next, those poses share one name, and fewer pictures need the full "
            "look.\nOff: every pose is looked at and named on its own.")
        self._aggressive.toggled.connect(remember_aggressive)
        lay.addWidget(self._aggressive)
        # The same value as "name from" in the AI… window ([ai] day_name_from).
        from gui.day_ai_dialog import remembered_settings
        sure_row = QHBoxLayout()
        sure_row.addWidget(QLabel("A species name counts as sure from"))
        self._sure = QSpinBox()
        self._sure.setRange(0, 100)
        self._sure.setSuffix(" %")
        self._sure.setValue(remembered_settings().threshold)
        self._sure.setToolTip(
            "Below this the Editor says \"Not sure\", and AI… in culling does not give "
            "the name.\nThe same setting as \"name from\" in the AI… window.")
        self._sure.valueChanged.connect(remember_name_from)
        sure_row.addWidget(self._sure)
        sure_row.addStretch()
        lay.addLayout(sure_row)
        # [ai] preload — engine.ai_preload, read at the next start.
        from engine import ai_preload
        self._preload = QCheckBox("Load the AI when SpeciesViewer starts")
        self._preload.setChecked(ai_preload.wanted())
        self._preload.setToolTip(
            "The AI then loads in the background a few seconds after the start, so "
            "the first AI step does not have to wait for it (half a minute or more "
            "from a slow disk).\nIt uses about 4 GB of memory for as long as "
            "SpeciesViewer runs. Off: the AI loads the first time it is used.\n"
            "Takes effect the next time SpeciesViewer starts.")
        self._preload.toggled.connect(ai_preload.remember)
        lay.addWidget(self._preload)
        lay.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        self._go = QPushButton("Download")
        self._go.clicked.connect(self._start)
        self._stop = QPushButton("Stop")
        self._stop.clicked.connect(self._on_stop)
        self._stop.hide()
        self._close = QPushButton("Close")
        self._close.clicked.connect(self.reject)
        for b in (self._go, self._stop, self._close):
            row.addWidget(b)
        lay.addLayout(row)
        self._job = None
        self._t0 = 0.0
        self.resize(self._width, 0)
        self._show_state()              # fills the bold line, then sizes the window

    def _fit(self):
        # Only as a window of its own (Setup checklist): inside the Settings window
        # this page is a tab, and that window has its own size.
        if self.isWindow():
            fit_height(self, self._width)

    def _show_state(self):
        from engine import ai_models
        mark, text = state()
        self._state.setText(text)
        self._go.setVisible(ai_models.runtime_available() and mark != "ok")
        self._fit()

    def _start(self):
        self._go.hide()
        self._stop.show()
        self._bar.show()
        self._bar.setValue(0)
        self._t0 = time.time()
        self._job = _Fetch()
        self._job.step.connect(self._on_step)
        self._job.done.connect(self._on_done)
        self._job.start()

    def _on_step(self, done, total, name):
        if not total:
            self._line.setText(name)
            return
        self._bar.setValue(int(1000 * done / total))
        secs = max(1e-3, time.time() - self._t0)
        speed = done / secs
        left = (total - done) / speed if speed > 0 else 0
        self._line.setText(f"{done / 1e9:.2f} of {total / 1e9:.2f} GB · {speed / 1e6:.1f} MB/s"
                           f" · about {left / 60:.0f} min to go · {name}")
        self._fit()

    def _on_stop(self):
        if self._job:
            self._job.stop = True
            self._stop.setEnabled(False)
            self._line.setText("Stopping…")

    def _on_done(self, problem: str):
        self._job = None
        self._stop.hide()
        self._stop.setEnabled(True)
        self._bar.hide()
        ok = not problem or problem.startswith("Removed")
        self._line.setText((f"Done in {(time.time() - self._t0) / 60:.0f} min. The AI is "
                            "ready to use. " if ok else "") + (problem or ""))
        self._show_state()

    def stop_work(self):
        """Closing mid-download: stop it; the .part stays for next time."""
        if self._job is not None:
            self._job.stop = True

    def done(self, r):
        self.stop_work()
        super().done(r)


def show(parent) -> None:
    """The AI models tab of the Settings window."""
    from settings.settings_window import SettingsWindow
    SettingsWindow(parent, tab="AI models").exec()
