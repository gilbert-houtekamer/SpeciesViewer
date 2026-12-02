"""Master ▸ Get Wikipedia Texts… — the window that starts the fetch step.

ONE JOB: say what the step fetches and where it keeps it, then run
batch/svu7Wikipedia on a worker thread (progress goes to the log).
"""
from __future__ import annotations

import logging

from PyQt6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout)

from gui.batch import BatchModuleRunner
from gui.widgets import wrapped
from utils.config import _config

logger = logging.getLogger("speciesviewer")


class WikipediaDialog(QDialog):
    def __init__(self, parent, menu_spec):
        super().__init__(parent)
        self.setWindowTitle("Get Wikipedia Texts")
        self.resize(890, 300)
        self.menu_spec = menu_spec
        self.logger = logger
        self.passed_parent = parent

        from engine import wikipedia_info as wi
        master = _config.get("master", "masterbiotadatabase", fallback="").strip("'\"")
        rows = wi.load(master) if master else {}
        found = sum(r.get("Found") == "yes" for r in rows.values())
        so_far = (f"So far {len(rows)} species have been looked up, {found} of them with an article."
                  if rows else "Nothing has been looked up yet.")

        from gui.wait_picture import picture_column
        lay = picture_column(self, "galapagos_flycatcher")   # curious, Darwin's islands
        lay.addWidget(wrapped(
            "Looks up every species in your master on English Wikipedia and keeps, for "
            "each one, the opening paragraph of its article, a link to it, a small range "
            "map, its conservation status (IUCN) and its number on Observation.org. Each "
            "species page then shows this under the names, with a credit to Wikipedia. "
            "A species without an article gets no such section."))
        lay.addWidget(wrapped(
            "It is kept in your master (metadata/wikipedia), so it travels with the Small "
            "Master and a website is built without internet. This step needs internet; "
            "it goes gently (one request a second), so the first time takes about an "
            "hour and a quarter per 2,500 species; later only new "
            "species are looked up. " + so_far))
        self.all_box = QCheckBox("Also look up again what was looked up more than a year ago")
        lay.addWidget(self.all_box)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        lay.addWidget(self.status_label)

        row = QHBoxLayout()
        row.addStretch()
        self.start_btn = QPushButton("Start")
        close_btn = QPushButton("Close")
        row.addWidget(self.start_btn)
        row.addWidget(close_btn)
        lay.addLayout(row)
        self.start_btn.clicked.connect(self.on_start)
        close_btn.clicked.connect(self.close)

    def on_start(self):
        bp = self.menu_spec.get_batch_parms()
        bp["extra_config"] = [("utilities", "wikipedia_all",
                               "1" if self.all_box.isChecked() else "0")]
        self.start_btn.setEnabled(False)
        # Start comes back when the run ends, either way: after a stop the next
        # Start continues where it stopped.
        again = lambda *_: self.start_btn.setEnabled(True)  # noqa: E731
        BatchModuleRunner(self, self.passed_parent).run(
            self.menu_spec, on_success=again, on_failure=again)
