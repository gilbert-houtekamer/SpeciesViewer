"""Days ▸ Trash (backlog 1.22): a Day keeps its deletes inside itself,
<day>/.trash/<picture>/ — list, restore (never overwrite), discard."""

import pytest

from engine import trip_trash


def _picture(folder, stem, exts=(".ORF", ".xmp")):
    folder.mkdir(parents=True, exist_ok=True)
    for e in exts:
        (folder / f"{stem}{e}").write_bytes(b"x" * 10)


def test_lists_both_layouts_and_restores_into_the_day(tmp_path):
    day = tmp_path / "2026-06-26"
    day.mkdir()
    _picture(day / ".trash" / "p1", "P1")
    _picture(day / ".trash" / "2026-06-26" / "p2", "P2")      # older, one level deeper
    pics = trip_trash.own_trash_pictures(day)
    assert [p.name for p, _f in pics] == ["p1", "p2"]
    assert trip_trash.own_trash_size(day) == (2, 40)
    moved, clash = trip_trash.restore_picture(pics[0][0], day)
    assert sorted(moved) == ["P1.ORF", "P1.xmp"] and (day / "P1.ORF").exists()


def test_discard_removes_pictures_and_empty_folders_not_the_day(tmp_path):
    day = tmp_path / "2026-06-27"
    day.mkdir()
    (day / "KEEP.ORF").write_bytes(b"k")
    _picture(day / ".trash" / "p1", "P1")
    assert trip_trash.discard_own_trash(day) == 1
    assert not (day / ".trash").exists()
    assert (day / "KEEP.ORF").exists()


def test_window_in_one_day_mode(tmp_path):
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication, QWidget
    app = QApplication.instance() or QApplication([])
    from gui.trip_trash_dialog import TripTrashDialog
    day = tmp_path / "2026-06-28"
    day.mkdir()
    _picture(day / ".trash" / "p1", "P1", exts=(".jpg", ".xmp"))
    parent = QWidget()
    dlg = TripTrashDialog(parent, None, None, day.name, day_folder=day)
    assert dlg._day_combo.count() == 1 and dlg._keys == ["p1"]
    assert not dlg._day_locked(day.name)
    dlg._loader.cancel_all()
    dlg.close()
    app.processEvents()


def test_trash_list_leaves_out_the_macs_shadow_files(tmp_path):
    """On the T7 a Mac writes '._X.jpg' beside each file; it sorted first and
    the trash window showed no image (Mac test of beta 6)."""
    from engine.trip_trash import trash_pictures
    pic = tmp_path / ".trash" / "2026-12-05" / "2026 december - nc053692"
    pic.mkdir(parents=True)
    (pic / "._2026 december - NC053692.jpg").write_bytes(b"\0" * 4096)
    (pic / "2026 december - NC053692.jpg").write_bytes(b"jpg")
    [(folder, files)] = trash_pictures(tmp_path, "2026-12-05")
    assert [f.name for f in files] == ["2026 december - NC053692.jpg"]


def test_files_of_this_picture_after_a_card_read_into_a_trip(tmp_path):
    """The Editor opened by a card read: a JPG deleted on a trip day goes to the
    trip's trash; without the trip (a Day) the viewer's own trash, as before."""
    from types import SimpleNamespace
    from gui.image_viewer import ImagePreviewDialog
    trip = tmp_path / "2026 test2"
    jpg = trip / "2026-12-05" / "2026 december - NC053692.jpg"
    own = tmp_path / "own"
    host = SimpleNamespace(trip_pictures_root=trip, _color_delete_trash_root=lambda: own)
    assert ImagePreviewDialog.picture_files_trash(host, jpg) == trip / ".trash" / "2026-12-05"
    day = SimpleNamespace(_color_delete_trash_root=lambda: own)
    assert ImagePreviewDialog.picture_files_trash(day, jpg) == own
