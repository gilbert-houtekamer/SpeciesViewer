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


# ── Dates in your own folder: the capture date, never the file date ───────────
# A RAW on a disk carries the date it was last changed (Canon DPP writes its
# edits into the CR2) or copied, not the day it was shot. A 2016 trip folder
# showed its CR2s on the days they were edited, and ticking the trip's days
# copied none of them (2026-12-13).

def _edited_raws(tmp_path, monkeypatch, n=3):
    import os
    from datetime import datetime
    import batch.sv0ReadSDCard as card
    src = tmp_path / "2016_03_20"
    src.mkdir()
    edited = datetime(2026, 4, 1, 12, 0).timestamp()
    files = []
    for i in range(n):
        f = src / f"IMG_{i:04d}.CR2"
        f.write_bytes(b"raw" + bytes([i]))
        os.utime(f, (edited, edited))
        files.append(f)
    shot = datetime(2016, 3, 20, 12, 35)
    monkeypatch.setattr(card, "_read_capture_datetimes",
                        lambda fs, *a, **k: {card._norm(f): shot for f in fs})
    return src


def test_own_folder_dates_raws_by_capture_time(tmp_path, monkeypatch):
    from batch.sv0ReadSDCard import scan_days
    src = _edited_raws(tmp_path, monkeypatch)
    days, total, _ = scan_days(str(src), use_card_cache=False, trust_file_dates=False)
    assert days == [("2016-03-20", 3)] and total == 3


def test_card_keeps_the_file_date_shortcut(tmp_path, monkeypatch):
    """On a card the camera set the file date: no EXIF read needed."""
    from batch.sv0ReadSDCard import scan_days
    src = _edited_raws(tmp_path, monkeypatch)
    days, _, _ = scan_days(str(src), use_card_cache=False)
    assert days == [("2026-04-01", 3)]


def test_own_folder_copy_takes_the_ticked_day(tmp_path, monkeypatch):
    from batch.sv0ReadSDCard import copy_card
    src = _edited_raws(tmp_path, monkeypatch)
    dest = tmp_path / "trip"
    summary = copy_card(str(src), str(dest), bucket_by_date=True, write_sidecars=False,
                        use_card_cache=False, trust_file_dates=False,
                        include_dates={"2016-03-20"})
    assert summary["copied"] == 3
    assert len(list((dest / "2016-03-20").glob("*.CR2"))) == 3
    assert sorted(x.name for x in src.iterdir()) == ["IMG_0000.CR2", "IMG_0001.CR2",
                                                    "IMG_0002.CR2"]



def test_only_a_dcim_folder_is_a_camera_card(tmp_path):
    from batch.sv0ReadSDCard import is_camera_card
    card = tmp_path / "card"
    (card / "DCIM" / "100CANON").mkdir(parents=True)
    assert is_camera_card(card)
    assert is_camera_card(card / "DCIM" / "100CANON")
    assert not is_camera_card(tmp_path / "Canon" / "EOS_R7")


def test_a_disk_folder_read_as_a_card_copies_the_ticked_day(tmp_path, monkeypatch):
    """Read Card on a folder on the disk (no DCIM): the scan and the copy must
    date the pictures the same way. Before, the scan used the file date (an
    edit day), the copy the real date, and every picture was 'day-deselected'."""
    from batch.sv0ReadSDCard import copy_card, scan_days, is_camera_card
    src = _edited_raws(tmp_path, monkeypatch)
    trust = is_camera_card(src)                  # what the dialog now passes
    days, _, _ = scan_days(str(src), use_card_cache=False, trust_file_dates=trust)
    ticked = {d for d, _ in days}
    summary = copy_card(str(src), str(tmp_path / "trip"), bucket_by_date=True,
                        write_sidecars=False, use_card_cache=False,
                        trust_file_dates=trust, include_dates=ticked)
    assert ticked == {"2016-03-20"}
    assert summary["copied"] == 3 and summary["deselected"] == 0

# ── Day folders named your own way: use them as they are (step 2) ────────────

def _paul(tmp_path):
    root = tmp_path / "Photos RAW" / "2016"
    for n in ("2016_03_17", "2016_03_18", "2016_04_02", "iphone"):
        (root / n).mkdir(parents=True)
        (root / n / "IMG_0001.CR2").write_bytes(b"raw")
    return root


def test_own_day_folders_are_offered_and_chosen(app, tmp_path, monkeypatch):
    import engine.day_format_check as dfc
    from utils.day_folders import forget_formats
    forget_formats()
    monkeypatch.setattr(dfc, "picture_days",
                        lambda folders: {f: Path(f).name.replace("_", "-") for f in folders
                                         if Path(f).name[0].isdigit()})
    root = _paul(tmp_path)
    p = _panel(app)
    p.date_field.get_dates = lambda: ("2016-03-17", "2016-03-30")
    _point_at(p, root)
    assert p.own_btn.isVisibleTo(p) and p.copy_btn.isVisibleTo(p)
    assert p.format_combo.currentData() == "YYYY_MM_DD"
    assert p.day_format_choice() == ""

    p.own_btn.click()
    assert p.day_format_choice() == "YYYY_MM_DD"
    note = p.pictures_note.text()
    assert "2016_03_17 as 17 March 2016" in note
    assert "3 of your 4 folders are days" in note
    assert "2 of the days lie within the trip's dates" in note
    assert "they agree" in note
    assert not any("day" in x for x in p.problems())

    p.own_btn.click()                        # "Don't use them": back
    assert p.day_format_choice() == ""


def test_two_folders_for_one_day_block_create(app, tmp_path, monkeypatch):
    import engine.day_format_check as dfc
    monkeypatch.setattr(dfc, "picture_days", lambda folders: {})
    root = _paul(tmp_path)
    (root / "2016_03_17 b").mkdir()
    p = _panel(app)
    _point_at(p, root)
    p.own_btn.click()
    assert "same day" in p.pictures_note.text()
    assert any("same day" in x for x in p.problems())


def test_the_pipeline_names_a_formatted_day_by_its_date(tmp_path):
    from engine.projectlib import Project
    from utils.day_folders import forget_formats, set_format
    root = _paul(tmp_path)
    forget_formats()
    set_format(root, "YYYY_MM_DD")
    try:
        assert Project(str(tmp_path / "trip"), str(root / "2016_03_18"), "/x").ProjectName() \
            == "2016-03-18"
    finally:
        forget_formats()


def test_a_card_read_into_a_formatted_trip_uses_its_names(tmp_path, monkeypatch):
    from batch.sv0ReadSDCard import copy_card
    from utils.day_folders import forget_formats, set_format
    src = _edited_raws(tmp_path, monkeypatch)            # shot 2016-03-20
    dest = tmp_path / "Photos RAW" / "2016"
    (dest / "2016_03_17").mkdir(parents=True)
    forget_formats()
    set_format(dest, "YYYY_MM_DD")
    try:
        copy_card(str(src), str(dest), bucket_by_date=True, write_sidecars=False,
                  use_card_cache=False, trust_file_dates=False)
        assert sorted(p.name for p in dest.iterdir()) == ["2016_03_17", "2016_03_20"]
    finally:
        forget_formats()


# ── a trip folder inside the folder you read ────────────────────────────────

def _year_with_trip_inside(tmp_path):
    """D:/CurrentPictures/2016 with an original, and the trip folder under it
    holding the copy of an earlier read."""
    year = tmp_path / "2016"
    (year / "juli").mkdir(parents=True)
    (year / "juli" / "DS5_1.NEF").write_bytes(b"nef")
    trip = year / "2016 range-test"
    (trip / "2016-07-17").mkdir(parents=True)
    (trip / "2016-07-17" / "2016 range-test - DS5_1.NEF").write_bytes(b"nef")
    return year, trip


def test_the_scan_leaves_out_the_trip_folder_inside_the_source(tmp_path):
    from batch.sv0ReadSDCard import scan_source
    year, trip = _year_with_trip_inside(tmp_path)
    assert len(scan_source(year)[0]) == 2                      # without: the copy too
    pictures, _ = scan_source(year, skip=(trip,))
    assert [p.name for p in pictures] == ["DS5_1.NEF"]


def test_the_copy_leaves_out_its_own_destination(tmp_path):
    from batch.sv0ReadSDCard import copy_card
    year, trip = _year_with_trip_inside(tmp_path)
    summary = copy_card(year, trip, prefix="2016 range-test", bucket_by_date=True)
    assert summary["total"] == 1                     # without the fix: 2, its own copy
    assert summary["failed"] == 0 and summary["present"] == 1
