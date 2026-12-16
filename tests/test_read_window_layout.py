"""Read Card or Folder: an enlarged window gives its height to the day table
first — no empty band under a table that still scrolls — and a day's row
stays one line, whatever the AI writes in it."""
import logging

from PyQt6.QtWidgets import QApplication, QWidget

from gui import sdcard_read as sr

_APP = QApplication.instance() or QApplication([])   # kept: a lost app crashes Qt


def _window(n_days, monkeypatch):
    import engine.tracklog_geotag as tg
    import batch.sv0ReadSDCard as sv0
    monkeypatch.setattr(tg, "find_day_tracklogs", lambda *a, **k: [])
    monkeypatch.setattr(sv0, "pictures_on_disk_by_day", lambda d: {})
    parent = QWidget()
    parent.logger = logging.getLogger("test")
    _window.parents.append(parent)                 # the dialog's parent stays alive
    dlg = sr.ReadSDCardDialog(parent, None)
    monkeypatch.setattr(dlg, "_trip_range", lambda: None)
    dlg.tabs.setCurrentIndex(1)
    dlg.show()
    days = [(f"2016-07-{d:02d}", 10) for d in range(1, n_days + 1)]
    dlg._populate_days(days)
    _APP.processEvents()
    return dlg


_window.parents = []


def _gap(dlg):
    """Free pixels between the day block and the status line."""
    box = dlg.days_container
    bottom = box.mapTo(dlg._tab_card, box.rect().bottomLeft()).y()
    top = dlg.status_label.mapTo(dlg._tab_card, dlg.status_label.rect().topLeft()).y()
    return top - bottom


def test_a_taller_window_shows_more_days_not_an_empty_band(monkeypatch):
    dlg = _window(24, monkeypatch)
    try:
        before = dlg.days_table.height()
        dlg.resize(dlg.width(), dlg.height() + 200)
        _APP.processEvents()
        assert dlg.days_table.height() >= before + 150     # (almost) all of it
        assert _gap(dlg) < 40                             # only the layout's spacing
    finally:
        dlg.close()


def test_once_every_day_shows_the_rest_goes_below_the_block(monkeypatch):
    dlg = _window(3, monkeypatch)
    try:
        dlg.resize(dlg.width(), dlg.height() + 400)
        _APP.processEvents()
        assert dlg.days_table.height() <= dlg.days_table.maximumHeight()
        assert dlg.days_container.height() <= dlg.days_container.maximumHeight()
        assert _gap(dlg) > 200                            # the stretch took it
    finally:
        dlg.close()


def test_a_long_ai_line_keeps_its_row_one_line(monkeypatch):
    dlg = _window(3, monkeypatch)
    try:
        dlg.days_table.setColumnHidden(sr.AI_COL, False)
        normal = dlg.days_table.rowHeight(1)
        dlg._on_ai_state("2016-07-01", "0 of 445 · looking for the animals 135/163 · "
                                       "part 1: many words that would wrap " * 3)
        dlg._size_days_table()
        assert dlg.days_table.rowHeight(0) == normal
    finally:
        dlg.close()
