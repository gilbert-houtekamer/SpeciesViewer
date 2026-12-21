"""Read Card or Folder ticks only the days within the trip's dates (Paul's
Costa Rica trip: a whole year folder offered every day of 2016)."""
import logging
from types import SimpleNamespace

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem, QWidget

from gui import sdcard_read as sr

_APP = QApplication.instance() or QApplication([])   # kept: a lost app crashes Qt


def _window(days, rng, copied=None, read=()):
    """copied: {day: Copied-column text}, as the scan fills it from the disk;
    read: the days Read & Summarize ran for."""
    table = QTableWidget(0, 10)
    for d in days:
        r = table.rowCount()
        table.insertRow(r)
        item = QTableWidgetItem(d)
        item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        item.setCheckState(Qt.CheckState.Checked)
        table.setItem(r, sr.DAY_COL, item)
        table.setItem(r, sr.COPIED_COL, QTableWidgetItem((copied or {}).get(d, "")))
    w = QWidget()
    stub = SimpleNamespace(days_table=table, palette=w.palette, _trip_range=lambda: rng,
                           _w=w)
    stub._show_copied_outside_trip = (
        lambda: sr.ReadSDCardDialog._show_copied_outside_trip(stub))
    stub._outside_note = lambda: sr.ReadSDCardDialog._outside_note(stub)
    stub._read_days = lambda: set(read)
    note = sr.ReadSDCardDialog._untick_outside_trip(stub)
    ticked = [table.item(r, sr.DAY_COL).text() for r in range(table.rowCount())
              if table.item(r, sr.DAY_COL).checkState() == Qt.CheckState.Checked]
    return note, ticked, table


def test_only_the_days_of_the_trip_are_shown_and_ticked():
    days = ["2016-03-16", "2016-03-17", "2016-03-30", "2016-04-01"]
    note, ticked, table = _window(days, ("2016-03-17", "2016-03-30"))
    assert ticked == ["2016-03-17", "2016-03-30"]
    assert [table.isRowHidden(r) for r in range(4)] == [True, False, False, True]
    assert "17 March 2016 – 30 March 2016" in note
    assert "2 more days" in note and "Select or Update Trip" in note


def test_only_a_read_day_outside_the_dates_stays_shown():
    days = ["2016-07-10", "2016-07-11", "2016-07-17"]
    copied = {"2016-07-10": "104 ✓", "2016-07-11": "104 ✓"}
    note, ticked, table = _window(days, ("2016-07-17", "2016-07-24"), copied,
                                  read=["2016-07-10"])
    assert ticked == ["2016-07-17"]                       # the tick is unchanged
    assert not table.isRowHidden(0)                       # read: part of the trip
    assert table.item(0, sr.DAY_COL).toolTip() == (
        "Read for this trip, but outside its dates (17 July 2016 – 24 July 2016)")
    assert table.isRowHidden(1)                           # copied, never read
    assert "1 more day (copied earlier, not read)" in note


def test_copied_count_reads_the_copied_cell():
    assert [sr._copied_count(t) for t in
            ("104 ✓", "3 of 10", "5 ✓ · 1 failed", "1 failed", "", None)] == [
        104, 3, 5, 0, 0, 0]


def test_no_day_within_the_dates_unticks_nothing():
    note, ticked, _ = _window(["2016-03-17", "2016-03-18"], ("2026-12-27", "2027-01-10"))
    assert ticked == ["2016-03-17", "2016-03-18"]
    assert "None of these days" in note


def test_all_days_within_the_dates_say_nothing():
    note, ticked, _ = _window(["2016-03-17"], ("2016-03-17", "2016-03-30"))
    assert ticked == ["2016-03-17"] and note == ""


def test_no_trip_dates_change_nothing():
    note, ticked, _ = _window(["2016-03-17", "2020-01-01"], None)
    assert len(ticked) == 2 and note == ""


def _range(tmp_path, monkeypatch, ini, **mode):
    (tmp_path / "trip.ini").write_text(ini, encoding="utf-8")
    monkeypatch.setattr(sr, "_config", SimpleNamespace(
        get=lambda s, k, fallback="": str(tmp_path) if k == "tripbiotadatabase" else fallback))
    stub = SimpleNamespace(days_mode=mode.get("days", False),
                           unfiled_mode=mode.get("unfiled", False),
                           logger=logging.getLogger("test"))
    return sr.ReadSDCardDialog._trip_range(stub)


def test_the_range_comes_from_trip_ini(tmp_path, monkeypatch):
    ini = "[trip_config]\nfromdate = 2016-03-17\ntodate = 2016-03-30\n"
    assert _range(tmp_path, monkeypatch, ini) == ("2016-03-17", "2016-03-30")


def test_no_range_for_a_day_or_unfiled_read(tmp_path, monkeypatch):
    ini = "[trip_config]\nfromdate = 2016-03-17\ntodate = 2016-03-30\n"
    assert _range(tmp_path, monkeypatch, ini, days=True) is None
    assert _range(tmp_path, monkeypatch, ini, unfiled=True) is None


def test_missing_or_odd_dates_give_no_range(tmp_path, monkeypatch):
    assert _range(tmp_path, monkeypatch, "[trip_config]\nfromdate = \n") is None
    ini = "[trip_config]\nfromdate = 2016-03-30\ntodate = 2016-03-17\n"
    assert _range(tmp_path, monkeypatch, ini) is None
