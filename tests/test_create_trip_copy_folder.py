"""Create Trip ▸ "Copy these pictures into the trip" (gui/trip_name_panel.py)
and the own-folder read it leads to (gui/sdcard_read.py).

INVARIANTS: a pictures folder without day folders offers the copy; the trip
never copies into (or out of) its own folder; and a read in own-folder mode
writes nothing into the user's folder.
"""
from pathlib import Path

import pytest
from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QApplication, QDateEdit, QWidget


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class _Dates(QWidget):
    """The two things TripNamePanel asks of its date field."""
    def __init__(self):
        super().__init__()
        self.from_date = QDateEdit(QDate(2026, 4, 6))

    def get_dates(self):
        return ("2026-04-06", "2026-04-13")


def _panel(app):
    from gui.trip_name_panel import TripNamePanel
    p = TripNamePanel(_Dates())
    p.name.setText("Spain")
    return p


def _point_at(panel, folder):
    panel.pictures.setText(str(folder))
    panel._edited("pictures")


def test_flat_folder_offers_copy_and_moves_the_trip_out(app, tmp_path):
    flat = tmp_path / "Spain pictures"
    flat.mkdir()
    (flat / "a.jpg").write_bytes(b"x")
    p = _panel(app)
    _point_at(p, flat)
    assert p.copy_btn.isVisibleTo(p)
    assert p.copy_source() is None

    p.copy_btn.click()
    assert p.copy_source() == flat
    dest = p.pictures_folder()
    assert dest != flat and flat not in dest.parents
    assert not any("copy from" in x for x in p.problems())
    assert "Don't copy" in p.copy_btn.text()

    p.copy_btn.click()                       # "Don't copy": back as it was
    assert p.copy_source() is None
    assert p.pictures_folder() == flat


def test_trip_folder_inside_the_source_is_refused(app, tmp_path):
    flat = tmp_path / "flat"
    flat.mkdir()
    (flat / "a.jpg").write_bytes(b"x")
    p = _panel(app)
    _point_at(p, flat)
    p.copy_btn.click()
    _point_at(p, flat / "inside")
    assert any("copy from" in x for x in p.problems())


def test_day_folders_and_empty_folders_offer_no_copy(app, tmp_path):
    trip = tmp_path / "trip"
    (trip / "2026-04-06").mkdir(parents=True)
    empty = tmp_path / "empty"
    empty.mkdir()
    p = _panel(app)
    for folder in (trip, empty):
        _point_at(p, folder)
        assert not p.copy_btn.isVisibleTo(p)


def test_own_folder_scan_leaves_nothing_behind(tmp_path):
    from batch.sv0ReadSDCard import scan_days
    src = tmp_path / "mine"
    src.mkdir()
    (src / "a.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    before = sorted(x.name for x in src.iterdir())
    scan_days(str(src), use_card_cache=False)
    assert sorted(x.name for x in src.iterdir()) == before
