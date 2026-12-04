"""The Mac's Window menu (gui/mac_window_menu.py): placed before Help, lists
the open windows (dialogs too) when it opens, and the window in front is
ticked. Only made for the Mac's app-wide menu bar."""
from PyQt6.QtWidgets import QApplication, QDialog, QMainWindow, QMenuBar

from gui import mac_window_menu, menu
from gui.menu import MenuSpec, fill_menubar


def test_window_menu_sits_before_help_and_lists_dialogs_too(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(menu, "_ON_MAC", True)
    win = QMainWindow()
    win.setWindowTitle("SpeciesViewer 0.6.2.dev")
    dlg = QDialog()
    dlg.setWindowTitle("AI — this day")
    win.show(); dlg.show()
    bar = QMenuBar(None)
    fill_menubar(bar, win, {"File": {"Open…": MenuSpec(lambda: None)},
                            "Help": {"About": MenuSpec(lambda: None)}})
    assert [a.text() for a in bar.actions()] == ["File", "Window", "Help"]
    wm = bar.actions()[1].menu()
    wm._refill()
    names = [a.text() for a in wm.actions() if a.isCheckable()]
    assert "SpeciesViewer 0.6.2.dev" in names and "AI — this day" in names
    assert [a.text() for a in wm.actions()][:2] == ["Minimize", "Show All Windows"]
    dlg.hide()
    wm._refill()
    assert "AI — this day" not in [a.text() for a in wm.actions()]
    win.close(); dlg.close()
    app.processEvents()


def test_no_window_menu_off_the_mac(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(menu, "_ON_MAC", False)
    win = QMainWindow()
    bar = QMenuBar(None)
    fill_menubar(bar, win, {"Help": {"About": MenuSpec(lambda: None)}})
    assert [a.text() for a in bar.actions()] == ["Help"]
    app.processEvents()
