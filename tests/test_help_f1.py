"""F1 in any window opens the manual at that window's part (gui/help_f1.py).

The anchors are checked against a manual built from docs/manual/ into a temp
folder, so a renamed heading — or a renamed window class — fails here instead
of quietly sending F1 to the manual's first page.
"""

import importlib.util
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "speciesviewer"


@pytest.fixture(scope="module")
def index(tmp_path_factory):
    spec = importlib.util.spec_from_file_location(
        "svr_manual_build", REPO / "tools" / "svr_manual_build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    page = tmp_path_factory.mktemp("manual") / "manual.html"
    mod.build(REPO / "docs" / "manual", page, mermaid=False)
    from gui import help_f1
    return help_f1._Index(help_f1.headings_of(page.read_text(encoding="utf-8")))


@pytest.fixture(scope="module")
def app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_every_section_anchor_is_in_the_manual(index):
    from gui import help_f1
    missing = {k: a for k, a in {**help_f1.SECTIONS, **help_f1.TITLES}.items()
               if a not in index.anchors}
    assert not missing


def test_every_window_class_still_exists():
    from gui import help_f1
    source = "\n".join(p.read_text(encoding="utf-8", errors="replace")
                       for p in SRC.rglob("*.py"))
    gone = [c for c in help_f1.SECTIONS
            if not re.search(rf"^class {re.escape(c)}\b", source, re.M)]
    assert not gone


def test_normalise():
    from gui.help_f1 import normalise
    assert normalise("1. Read &amp; Summarize — <code>Ctrl+D</code>") == "read & summarize"
    assert normalise("Manage Caches…") == "manage caches"
    assert normalise("Look && Feel") == "look & feel"
    assert normalise("Legacy Steps ▸") == "legacy steps"


@pytest.mark.parametrize("title, anchor", [
    ("Export Trip", "04-trips--export-trip"),
    ("Read Card into Unfiled", "08-utilities--read-card-into-unfiled"),
    ("Copy Day from Card", "03-days--copy-day-from-card"),
    ("Read & Summarize", "04-trips--1-read-summarize-ctrld"),
    ("Album Map…", "02-browser--trip-map-album-map-species-map"),
    ("Copy Your Pictures into the Trip", "04-trips--read-card-or-folder"),
])
def test_window_titles_find_their_heading(index, title, anchor):
    assert index.title(title) == anchor


def test_appendix_rows_are_not_window_titles(index):
    assert index.title("Selection") is None    # only an appendix-D heading


def test_nearest_widget_wins_then_parents(index, app):
    from PyQt6.QtWidgets import QDialog, QLineEdit, QMessageBox
    from gui.help_f1 import section_for

    DayAiDialog = type("DayAiDialog", (QDialog,), {})
    dlg = DayAiDialog()
    edit = QLineEdit(dlg)
    assert section_for(edit, index) == "10-viewers--the-rest-of-the-bar"

    box = QMessageBox(dlg)                     # a question asked by that window
    assert section_for(box, index) == "10-viewers--the-rest-of-the-bar"

    plain = QDialog()
    plain.setWindowTitle("Export Trip")
    assert section_for(plain, index) == "04-trips--export-trip"

    unknown = QDialog()
    unknown.setWindowTitle("Something else")
    assert section_for(unknown, index) is None  # → the manual's first page


def test_help_section_hint_and_base_class(index, app):
    from PyQt6.QtWidgets import QDialog
    from gui.help_f1 import section_for

    class Hinted(QDialog):
        def help_section(self):
            return "LookFeelDialog"
    assert section_for(Hinted(), index) == "01-file--look-feel"

    MapView = type("MapView", (QDialog,), {})
    Sub = type("SomeMapWindow", (MapView,), {})
    assert section_for(Sub(), index) == "10-viewers--the-map"


def test_main_window_keeps_the_manual_top(index, app):
    from PyQt6.QtWidgets import QMainWindow, QDialog
    from gui.help_f1 import section_for
    MainWindow = type("MainWindow", (QMainWindow,), {})
    mw = MainWindow()
    mw.setWindowTitle("Export Trip")           # even a matching title
    assert section_for(mw, index) is None
    child = QDialog(mw)
    child.setWindowTitle("Export Trip")
    assert section_for(child, index) == "04-trips--export-trip"


def test_f1_key_opens_the_section(app, monkeypatch):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QDialog, QLineEdit
    from gui import help_f1
    opened = []
    monkeypatch.setattr(help_f1, "open_help_for", lambda w: opened.append(w))
    help_f1.install(app)
    dlg = QDialog()
    edit = QLineEdit(dlg)
    QTest.keyClick(edit, Qt.Key.Key_F1)
    QTest.keyClick(edit, Qt.Key.Key_A)
    assert opened == [edit]
    assert edit.text() == "a"


def test_mac_copy_goes_to_the_section_itself(monkeypatch, tmp_path):
    """macOS drops '#section' from a file address and Safari will not follow a
    page to a file in another folder: the copy carries the section inside."""
    from gui import help_f1
    import utils.cache_paths as cp
    monkeypatch.setattr(cp, "app_data_dir", lambda: tmp_path / "appdata")
    page = tmp_path / "manual.html"
    page.write_text("<html><body><h2 id='x'>X</h2></body></html>", encoding="utf-8")
    copy = help_f1._page_at(page, "01-file--cards")
    text = copy.read_text(encoding="utf-8")
    assert copy.parent == tmp_path / "appdata"
    assert 'location.replace("#01-file--cards")' in text
    assert text.index("location.replace") < text.index("</body>")
    assert "file:" not in text                  # no second file to go to


def test_menu_f1_uses_the_window_you_are_in(app, monkeypatch):
    """On a Mac the menu bar's F1 fires in every window: it must not mean 'top'."""
    from PyQt6.QtWidgets import QDialog
    from gui import help_f1
    got = []
    monkeypatch.setattr(help_f1, "open_help_for", lambda w: got.append(w))
    dlg = QDialog()
    monkeypatch.setattr(app, "focusWidget", lambda: dlg)
    help_f1.open_help_here(fallback=None)
    assert got == [dlg]


class _Run:
    """A stand-in for osascript: answers per browser, records the calls."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, cmd, **kw):
        from types import SimpleNamespace
        browser = "Safari" if '"Safari"' in cmd[2] else "Chrome"
        self.calls.append((browser, cmd[3], cmd[4]))
        out, code = self.answers.get(browser, ("no", 0))
        return SimpleNamespace(returncode=code, stdout=out + "\n", stderr="denied")


def test_mac_reuses_the_safari_tab(tmp_path):
    from gui import help_f1
    copy = tmp_path / "manual help.html"
    run, opened = _Run({"Safari": ("yes", 0)}), []
    got = help_f1._open_on_mac(copy, "01-file--cards", run=run, open_new=opened.append)
    assert got == "Safari" and not opened
    browser, target, base = run.calls[0]
    assert base == copy.as_uri() and target == base + "#01-file--cards"


def test_mac_tries_chrome_then_opens_a_new_tab(tmp_path):
    from gui import help_f1
    copy = tmp_path / "m.html"
    run, opened = _Run({"Safari": ("", 1)}), []      # e.g. permission refused
    assert help_f1._open_on_mac(copy, "x", run=run, open_new=opened.append) == "new tab"
    assert [c[0] for c in run.calls] == ["Safari", "Chrome"]
    assert opened == [copy]

    run = _Run({"Chrome": ("yes", 0)})
    assert help_f1._open_on_mac(copy, "x", run=run, open_new=opened.append) == "Chrome"


def test_mac_browser_that_hangs_falls_back(tmp_path):
    import subprocess
    from gui import help_f1

    def hang(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 60)
    opened = []
    assert help_f1._open_on_mac(tmp_path / "m.html", "x", run=hang,
                                open_new=opened.append) == "new tab"
    assert len(opened) == 1
