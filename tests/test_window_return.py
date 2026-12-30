"""Closing a window brings back the one it was opened from, not the main window
(GH, Mac, 30 Dec 2026: grid -> Editor -> close -> the main window came up)."""
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QDialog, QMainWindow

from gui import window_return


@pytest.fixture
def desk(monkeypatch):
    """A main window and the watcher; `up(w)` = the system activates w."""
    app = QApplication.instance() or QApplication([])
    state = {"active": None, "modal": None}
    monkeypatch.setattr(window_return.QApplication, "activeWindow",
                        staticmethod(lambda: state["active"]))
    monkeypatch.setattr(window_return.QApplication, "activeModalWidget",
                        staticmethod(lambda: state["modal"]))
    watch = window_return._WindowReturn(app)
    app.focusWindowChanged.disconnect(watch._changed)       # only what the test says
    asked, made = [], []

    class Desk:
        def window(self, parent=None, cls=QDialog):
            w = cls(parent)
            if parent is not None:
                w.setWindowFlags(Qt.WindowType.Window)
            w.activateWindow = lambda w=w: asked.append(w)
            w.show()
            made.append(w)
            return w

        def up(self, w):
            state["active"] = w
            watch._look()

    d = Desk()
    d.asked, d.state = asked, state
    d.main = d.window(cls=QMainWindow)
    d.up(d.main)
    yield d
    for w in reversed(made):
        if not window_return.sip.isdeleted(w):
            w.hide()
    d.main.deleteLater()
    app.processEvents()


def test_editor_closed_brings_back_its_grid(desk):
    grid = desk.window(desk.main); desk.up(grid)
    editor = desk.window(grid); desk.up(editor)
    editor.close(); desk.up(desk.main)
    assert desk.asked == [grid]


def test_also_when_nothing_was_active_for_a_moment(desk):
    grid = desk.window(desk.main); desk.up(grid)
    editor = desk.window(grid); desk.up(editor)
    editor.close(); desk.up(None); desk.up(desk.main)
    assert desk.asked == [grid]


def test_also_when_the_main_window_was_looked_at_in_between(desk):
    grid = desk.window(desk.main); desk.up(grid)
    editor = desk.window(grid); desk.up(editor)
    desk.up(desk.main); desk.up(editor)
    editor.close(); desk.up(desk.main)
    assert desk.asked == [grid]


def test_editor_already_deleted(desk):
    grid = desk.window(desk.main); desk.up(grid)
    editor = desk.window(grid); desk.up(editor)
    window_return.sip.delete(editor); desk.up(desk.main)
    assert desk.asked == [grid]


def test_window_of_the_main_window_goes_to_the_one_used_last(desk):
    card = desk.window(desk.main); desk.up(card)
    grid = desk.window(desk.main); desk.up(grid)        # opened from the card window
    grid.close(); desk.up(desk.main)
    assert desk.asked == [card]


def test_grid_closed_goes_to_the_main_window_it_came_from(desk):
    other = desk.window(desk.main); desk.up(other)
    desk.up(desk.main)
    grid = desk.window(desk.main); desk.up(grid)
    grid.close(); desk.up(desk.main)
    assert desk.asked == []


def test_a_click_on_the_main_window_stays(desk):
    grid = desk.window(desk.main); desk.up(grid)
    editor = desk.window(grid); desk.up(editor)
    desk.up(desk.main)
    assert desk.asked == []


def test_back_from_another_program_stays(desk):
    grid = desk.window(desk.main); desk.up(grid)
    editor = desk.window(grid); desk.up(editor)
    desk.up(None)                       # PhotoLab in front
    editor.close()
    desk.up(desk.main)                  # the main window clicked
    assert desk.asked == []


def test_a_question_waiting_for_an_answer_is_left_alone(desk):
    grid = desk.window(desk.main); desk.up(grid)
    editor = desk.window(grid); desk.up(editor)
    editor.close()
    desk.state["modal"] = object(); desk.up(desk.main)
    assert desk.asked == []


def test_minimised_grid_is_not_opened_again(desk):
    grid = desk.window(desk.main); desk.up(grid)
    editor = desk.window(grid); desk.up(editor)
    grid.showMinimized()
    editor.close(); desk.up(desk.main)
    assert desk.asked == []


def test_hide_and_show_for_the_taskbar_button(desk):
    grid = desk.window(desk.main); desk.up(grid)
    editor = desk.window(grid); desk.up(editor)
    editor.hide(); editor.show(); desk.up(desk.main); desk.up(editor)
    assert desk.asked == []


def test_installed_at_start_up():
    from pathlib import Path
    src = (Path(window_return.__file__).parent.parent / "SpeciesViewer.py").read_text(encoding="utf-8")
    assert "window_return.install(app)" in src


@pytest.mark.parametrize("system, back", [("win32", True), ("darwin", False)])
def test_another_program_came_up_when_a_window_closed(desk, monkeypatch, system, back):
    monkeypatch.setattr(window_return.sys, "platform", system)
    monkeypatch.setattr(window_return, "_SETTLE_MS", 0)
    monkeypatch.setattr(window_return, "_ASK_AGAIN_MS", ())
    grid = desk.window(desk.main); desk.up(grid)
    grid.close(); desk.up(None)
    QApplication.processEvents(); QApplication.processEvents()
    assert desk.asked == ([desk.main] if back else [])


def test_going_to_another_program_yourself_is_left_alone(desk, monkeypatch):
    monkeypatch.setattr(window_return.sys, "platform", "win32")
    monkeypatch.setattr(window_return, "_SETTLE_MS", 0)
    grid = desk.window(desk.main); desk.up(grid)
    desk.up(None); grid.close(); desk.up(None)
    QApplication.processEvents(); QApplication.processEvents()
    assert desk.asked == []


@pytest.mark.parametrize("listens_at, asked", [(1, 1), (2, 2), (99, 3)])
def test_windows_is_asked_again_until_it_listens(desk, monkeypatch, listens_at, asked):
    from PyQt6.QtTest import QTest
    monkeypatch.setattr(window_return.sys, "platform", "win32")
    monkeypatch.setattr(window_return, "_SETTLE_MS", 0)
    monkeypatch.setattr(window_return, "_ASK_AGAIN_MS", (5, 5))
    grid = desk.window(desk.main); desk.up(grid)

    def activate():
        desk.asked.append(desk.main)
        if len(desk.asked) >= listens_at:
            desk.state["active"] = desk.main
    desk.main.activateWindow = activate
    grid.close(); desk.up(None)
    QTest.qWait(60)
    assert len(desk.asked) == asked
