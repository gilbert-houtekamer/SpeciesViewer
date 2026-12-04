"""The main menu bar (gui/menu.py): on the Mac it is app-wide (no parent), so
another SpeciesViewer window in front no longer leaves only "Python" in the
macOS menu bar; and a rebuild refills the same bar instead of swapping it."""
import sys

from PyQt6.QtWidgets import QApplication, QMainWindow

from gui.menu import MenuSpec, create_menubar, fill_menubar, is_app_wide


def _titles(bar):
    return [(a.text(), [x.text() for x in a.menu().actions()]) for a in bar.actions()
            if a.text() != "Window"]          # the Mac's own (test_mac_window_menu)


def test_a_rebuild_refills_the_same_bar():
    app = QApplication.instance() or QApplication([])
    win = QMainWindow()
    bar = create_menubar(win, {"Trips": {"Open Trip…": MenuSpec(lambda: None)}})
    assert _titles(bar) == [("Trips", ["Open Trip…"])]
    fill_menubar(bar, win, {"Trips": {"Open Trip…": MenuSpec(lambda: None),
                                      "Import Trip…": MenuSpec(lambda: None)},
                            "Help": {"About": MenuSpec(lambda: None)}})
    assert _titles(bar) == [("Trips", ["Open Trip…", "Import Trip…"]),
                            ("Help", ["About"])]
    app.processEvents()


def test_app_wide_on_the_mac_only():
    app = QApplication.instance() or QApplication([])
    win = QMainWindow()
    bar = create_menubar(win, {"Help": {"About": MenuSpec(lambda: None)}})
    assert is_app_wide(bar) == (sys.platform == "darwin")
