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


def test_the_sideways_scroll_bar_does_not_cover_the_only_day(monkeypatch):
    """2026-12-16, on a Mac: a card with one day. The AI column came, the columns
    no longer fitted, and the scroll bar lay over the one row there was."""
    dlg = _window(1, monkeypatch)
    try:
        table = dlg.days_table
        table.setColumnHidden(sr.CHOOSE_COL, False)     # "On card": chosen before copying
        for text in ("✓ 263 of 388 with an animal " * 12, "✓"):
            table.setColumnHidden(sr.AI_COL, False)
            dlg._on_ai_state("2016-07-01", text)
            for _ in range(5):
                _APP.processEvents()
            assert (table.horizontalScrollBar().maximum() > 0) == (len(text) > 5)
            assert table.viewport().height() >= table.rowHeight(0)
            assert table.viewport().height() < 2 * table.rowHeight(0)   # no empty band
            area = dlg._tab_card.parentWidget().parentWidget()
            assert area.verticalScrollBar().maximum() == 0              # the window grew along
    finally:
        dlg.close()


def _settle():
    for _ in range(8):
        _APP.processEvents()


def test_after_a_scan_everything_shows_without_scrolling(monkeypatch):
    """2026-12-16: a clock warning and a three-line status. The window was sized
    before the status was written, and the warning's last line was cut off."""
    from types import SimpleNamespace
    dlg = _window(1, monkeypatch)
    try:
        dlg.resize(700, 320)
        _settle()
        monkeypatch.setattr(dlg, "_trip_range", lambda: ("2017-07-17", "2017-07-24"))

        def clock(_days):
            dlg.clock_note.setText("<b>The camera's clock is set to another time zone.</b><br>"
                                   + "Positions are unaffected, the local time is off. " * 14)
            dlg.clock_note.setVisible(True)
        monkeypatch.setattr(dlg, "_check_camera_clock", clock)
        dlg._scan_thread = SimpleNamespace(quit=lambda: None, wait=lambda: None,
                                           isRunning=lambda: False)
        dlg._scan_worker = SimpleNamespace(stopped=False, preview={}, by_day={})
        area = dlg._tab_card.parentWidget().parentWidget()
        note = dlg.clock_note

        def check(when):
            _settle()
            assert area.verticalScrollBar().maximum() == 0, when
            assert note.height() >= note.heightForWidth(note.width()), when

        dlg.on_scan_finished([("2016-06-27", 388)], 388, {}, "")
        check("after the scan")
        dlg._set_progress("Copying 1/388")
        check("while copying")
        dlg._show_ai_line("The AI looks at the pictures as soon as they are copied " * 3)
        check("while the AI runs")
        big = dlg.height() + 60
        dlg.resize(dlg.width() - 60, big)                # yours: narrower and taller
        check("after resizing by hand")
        dlg._set_progress("")
        dlg._set_progress("Copying 2/388")
        _settle()
        assert dlg.height() == big                       # never made smaller while it runs
    finally:
        dlg.close()
