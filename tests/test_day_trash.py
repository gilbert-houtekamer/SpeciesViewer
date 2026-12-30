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


def _viewer(trip, own):
    """An ImagePreviewDialog without its window: only where it deletes to."""
    from types import SimpleNamespace
    from gui.image_viewer import ImagePreviewDialog as V
    host = SimpleNamespace(trip_pictures_root=trip, _color_delete_trash_root=lambda: own)
    host._trip_day_trash = lambda f: V._trip_day_trash(host, f)
    host.picture_files_trash = lambda j: V.picture_files_trash(host, j)
    return host


def test_files_of_this_picture_after_a_card_read_into_a_trip(tmp_path):
    """The Editor opened by a card read: a JPG deleted on a trip day goes to the
    trip's trash; without the trip (a Day) the viewer's own trash, as before."""
    trip = tmp_path / "2026 test2"
    jpg = trip / "2026-12-05" / "2026 december - NC053692.jpg"
    own = tmp_path / "own"
    assert _viewer(trip, own).picture_files_trash(jpg) == trip / ".trash" / "2026-12-05"
    assert _viewer(None, own).picture_files_trash(jpg) == own


def _blue(folder, stem, colour="Blue"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{stem}.ORF").write_bytes(b"raw " + stem.encode())
    (folder / f"{stem}.xmp").write_text(
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf='
        '"http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about="" '
        f'xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmp:Label="{colour}"/></rdf:RDF></x:xmpmeta>',
        encoding="utf-8")


def _collection(tmp_path, monkeypatch, colours):
    """The culling grid's collection over the RAWs; colours given, no ExifTool."""
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from gui import sidecar_provider as sp
    c = sp.SidecarCollection.__new__(sp.SidecarCollection)
    c._groups = {p.stem: {"raw": str(p), "xmp": str(p.with_suffix(".xmp"))} for p in colours}
    c._rows, c._waiting = {}, set()
    by_stem = {p.stem: colour for p, colour in colours.items()}
    from types import SimpleNamespace
    monkeypatch.setattr(sp, "SidecarItem", lambda _c, s: SimpleNamespace(color=by_stem[s]))
    monkeypatch.setattr(sp.SidecarCollection, "all_keys", lambda self: list(self._groups))
    return c


def test_colour_delete_after_a_read_of_two_days_goes_to_each_days_trash(tmp_path, monkeypatch):
    trip = tmp_path / "2026 test"
    a, b, keep = trip / "2026-12-05" / "P1.ORF", trip / "2026-12-06" / "P2.ORF", trip / "2026-12-06" / "P3.ORF"
    _blue(a.parent, "P1"); _blue(b.parent, "P2"); _blue(keep.parent, "P3", "Green")
    c = _collection(tmp_path, monkeypatch, {a: "Blue", b: "Blue", keep: "Green"})
    v = _viewer(trip, trip / ".trash")
    assert c.delete_by_color("Blue", trip / ".trash", trash_for=v._trip_day_trash) == (2, 0, 2)
    # The trip's Trash window sees both, each under its own day ...
    assert trip_trash.trash_days(trip) == ["2026-12-05", "2026-12-06"]
    [(folder, files)] = trip_trash.trash_pictures(trip, "2026-12-06")
    assert [f.name for f in files] == ["P2.ORF", "P2.xmp"]
    assert keep.exists() and not b.exists()
    # ... and puts a picture back where it was.
    assert trip_trash.restore_picture(folder, b.parent)[0] == ["P2.ORF", "P2.xmp"]
    assert b.read_bytes() == b"raw P2"


def test_colour_delete_outside_a_trip_stays_in_the_days_own_trash(tmp_path, monkeypatch):
    day = tmp_path / "2026-12-05"
    _blue(day, "P1")
    c = _collection(tmp_path, monkeypatch, {day / "P1.ORF": "Blue"})
    c.delete_by_color("Blue", day / ".trash", trash_for=_viewer(None, None)._trip_day_trash)
    assert (day / ".trash" / "P1" / "P1.ORF").exists()


@pytest.fixture
def own_naming(tmp_path):
    """A trip whose day folders are named 2016_03_17."""
    from utils import day_folders
    trip = tmp_path / "Costa Rica"
    (trip / "2016_03_17").mkdir(parents=True)
    day_folders.set_format(trip, "YYYY_MM_DD")
    yield trip
    day_folders.set_format(trip, "")


def test_trip_with_its_own_day_names_trashes_by_our_day(own_naming):
    day = own_naming / "2016_03_17"
    assert trip_trash.day_trash_dir(day) == own_naming / ".trash" / "2016-03-17"
    assert _viewer(own_naming, None)._trip_day_trash(day / "P1.CR2") == own_naming / ".trash" / "2016-03-17"


def test_trash_from_before_under_the_trips_own_day_name_is_shown(own_naming):
    _picture(own_naming / ".trash" / "2016_03_17" / "p1", "P1")
    _picture(own_naming / ".trash" / "2016-03-17" / "p2", "P2")
    (own_naming / ".trash" / "replaced").mkdir()
    day = "2016-03-17"
    assert trip_trash.trash_days(own_naming) == [day]
    assert [p.name for p, _f in trip_trash.trash_pictures(own_naming, day)] == ["p1", "p2"]
    assert trip_trash.trash_size(own_naming) == (2, 40)
    assert trip_trash.trash_day_count(own_naming, day) == 2
    assert trip_trash.trash_day_size(own_naming, day) == 40
    from engine.work_restore import _trashed_pictures
    assert _trashed_pictures(own_naming / "2016_03_17") == {"p1", "p2"}   # not copied back
    assert trip_trash.discard_day(own_naming, day) == 2
    assert [d.name for d in (own_naming / ".trash").iterdir()] == ["replaced"]
