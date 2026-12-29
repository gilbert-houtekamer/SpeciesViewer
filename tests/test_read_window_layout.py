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


def test_which_days_gives_the_dates_to_copy_without_a_scan(monkeypatch):
    """GH 2026-12-27: "Only today" and a date range go straight to copying —
    no Scan days, no ticking; after a scan only the scanned days inside count."""
    from datetime import date
    from PyQt6.QtCore import QDate
    dlg = _window(0, monkeypatch)
    try:
        assert dlg.bucket_by_date and dlg.write_sidecars     # no longer a choice
        dlg.days_scan_radio.setChecked(True)
        assert dlg._days_from_choice() is None               # Read alone: every day
        dlg.days_today_radio.setChecked(True)
        assert dlg._days_from_choice() == {date.today().isoformat()}
        dlg.days_range_radio.setChecked(True)
        dlg.days_from.setDate(QDate(2024, 7, 11))
        dlg.days_to.setDate(QDate(2024, 7, 9))               # typed backwards: still a range
        assert dlg._days_from_choice() == {"2024-07-09", "2024-07-10", "2024-07-11"}
        dlg._populate_days([("2024-07-08", 5), ("2024-07-10", 7)])
        assert dlg._days_from_choice() == {"2024-07-10"}     # only what the card has
        assert dlg._selected_file_count({"2024-07-10"}) == 7
    finally:
        dlg.close()


def test_the_options_sit_in_boxes_and_the_tracklog_folder_shows(monkeypatch):
    dlg = _window(0, monkeypatch)
    try:
        titles = {b.title() for b in (dlg.days_box, dlg.choose_box, dlg.gps_box, dlg.ai_box)}
        assert titles == {"Which days", "Choose before copying", "GPS and location", "AI"}
        assert "…" not in dlg.tracklog_checkbox.text()       # it opened no window
        text = dlg.tracklog_folder_label.text()
        assert text.startswith("Tracklogs:") or text == "No tracklog folder set."
    finally:
        dlg.close()


def test_a_range_outside_the_trip_is_refused_with_the_way_out(monkeypatch):
    from PyQt6.QtCore import QDate
    dlg = _window(0, monkeypatch)
    try:
        monkeypatch.setattr(dlg, "_trip_range", lambda: ("2024-07-09", "2024-07-10"))
        dlg.days_range_radio.setChecked(True)
        dlg.days_from.setDate(QDate(2024, 7, 9))
        dlg.days_to.setDate(QDate(2024, 7, 10))
        assert dlg._outside_trip_dates(dlg._days_from_choice()) == ""
        dlg.days_to.setDate(QDate(2024, 7, 12))
        msg = dlg._outside_trip_dates(dlg._days_from_choice())
        assert "2024-07-09 to 2024-07-12" in msg and "2 day(s) outside" in msg
        assert "Select or Update Trip" in msg
        dlg.days_scan_radio.setChecked(True)                # the table decides there
        assert dlg._outside_trip_dates({"2030-01-01"}) == ""
    finally:
        dlg.close()


def test_a_read_without_a_scan_gets_a_row_per_day_for_the_ai(monkeypatch):
    dlg = _window(0, monkeypatch)
    try:
        assert dlg._day_row("2024-07-10") is None           # no read running: no row
        dlg._rows_as_they_come = True
        dlg._on_ai_state("2024-07-10", "looking for the animals 10/250")
        assert dlg.days_table.rowCount() == 1
        assert dlg.days_table.item(0, sr.AI_COL).text().startswith("looking")
        dlg._fill_copied_column({"2024-07-10": {"copied": 250, "skipped": 1},
                                 "2024-07-11": {"copied": 3}})
        assert dlg.days_table.rowCount() == 2
        assert dlg.days_table.item(0, sr.FILES_COL).text() == "251"
        assert dlg.days_table.item(0, sr.COPIED_COL).text() == "251 ✓"
    finally:
        dlg.close()


def test_scan_days_with_a_range_ticks_those_days_and_reads(monkeypatch):
    """GH 2026-12-27: with "Only today" or a range, Scan days goes on to Read
    by itself — the days ticked, no "Proceed?" to answer."""
    from PyQt6.QtCore import QDate, Qt
    dlg = _window(0, monkeypatch)
    try:
        started = []
        monkeypatch.setattr(sr.QTimer, "singleShot", lambda _ms, fn: started.append(fn))
        dlg._populate_days([("2026-06-17", 4), ("2026-06-18", 59)])
        dlg.days_range_radio.setChecked(True)
        dlg.days_from.setDate(QDate(2026, 6, 18))
        dlg.days_to.setDate(QDate(2026, 6, 18))
        dlg._read_after_scan(63, 2)
        ticks = [dlg.days_table.item(r, sr.DAY_COL).checkState() for r in range(2)]
        assert ticks == [Qt.CheckState.Unchecked, Qt.CheckState.Checked]
        # Other timers may start too (on the Mac the scroll bar's range changes).
        assert started.count(dlg.on_read) == 1 and dlg._auto_read
        started.clear()
        dlg._auto_read = False
        dlg.days_scan_radio.setChecked(True)                # the old way: you tick
        dlg._read_after_scan(63, 2)
        assert not started
    finally:
        dlg.close()
