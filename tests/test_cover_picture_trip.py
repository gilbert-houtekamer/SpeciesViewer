"""Trip picture chosen like an album's, and a new picture put on the website."""
from pathlib import Path

from PIL import Image


def _day_csv(folder: Path, rows):
    folder.mkdir(parents=True, exist_ok=True)
    cols = ["UniquePictureName", "Rate", "WetSoortNaam", "EngSoortNaam",
            "BestJPG", "TargetPath"]
    lines = [";".join(cols)] + [";".join(r.get(c, "") for c in cols) for r in rows]
    (folder / "data_pictures.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_trip_pictures_look_in_trip_then_master_then_day_folder(tmp_path):
    from gui.album_picture_picker import trip_pictures
    trip, master, pics = tmp_path / "tripdb", tmp_path / "master", tmp_path / "pics"
    rel = "biota/x/"
    (trip / rel).mkdir(parents=True)
    (trip / rel / "a.jpg").write_bytes(b"j")             # not yet committed
    (master / rel).mkdir(parents=True)
    (master / rel / "b.jpg").write_bytes(b"j")           # committed
    (pics / "2025-02-25").mkdir(parents=True)
    (pics / "2025-02-25" / "c.jpg").write_bytes(b"j")    # JPG-only day folder
    review = trip / "metadata" / "review"
    _day_csv(review / "2025-02-24", [
        {"UniquePictureName": "a", "Rate": "10", "WetSoortNaam": "aa aa",
         "EngSoortNaam": "alpha", "BestJPG": "a.jpg", "TargetPath": rel},
        {"UniquePictureName": "b", "Rate": "50", "WetSoortNaam": "bb bb",
         "EngSoortNaam": "beta", "BestJPG": "b.jpg", "TargetPath": rel},
        {"UniquePictureName": "n", "Rate": "99", "WetSoortNaam": "nn nn",
         "EngSoortNaam": "nowhere", "BestJPG": "n.jpg", "TargetPath": rel}])
    _day_csv(review / "2025-02-25", [
        {"UniquePictureName": "c", "Rate": "30", "WetSoortNaam": "cc cc",
         "EngSoortNaam": "gamma", "BestJPG": "c.jpg", "TargetPath": rel}])
    got = trip_pictures(trip, pics, master)
    assert [(p.parent.name if p.parent.name != "x" else p.parents[2].name, p.name, cap)
            for p, cap, _d in got] == [
        ("master", "b.jpg", "Beta"), ("2025-02-25", "c.jpg", "Gamma"),
        ("tripdb", "a.jpg", "Alpha")]


def test_a_600x450_jpg_in_the_folder_is_taken_as_it_is(tmp_path):
    from gui.album_picture_picker import _is_ready_cover
    Image.new("RGB", (600, 450)).save(tmp_path / "tripimage-20261219.jpg")
    Image.new("RGB", (800, 600)).save(tmp_path / "big.jpg")
    other = tmp_path / "elsewhere"
    other.mkdir()
    Image.new("RGB", (600, 450)).save(other / "x.jpeg")
    assert _is_ready_cover(tmp_path / "tripimage-20261219.jpg", tmp_path)
    assert not _is_ready_cover(tmp_path / "big.jpg", tmp_path)
    assert not _is_ready_cover(other / "x.jpeg", tmp_path)


def _trip(tmp_path, name="gambia"):
    root = tmp_path / f"{name}db"
    root.mkdir()
    (root / "trip.ini").write_text(
        "[trip_config]\ntrip_banner = tripbanner.jpg\ntrip_picture = tripimage.jpg\n"
        f"trip_name = {name}\nweb_slug = {name}\n", encoding="utf-8")
    Image.new("RGB", (600, 450)).save(root / "tripimage.jpg")
    return root


def _local_site(monkeypatch, site, listed):
    import engine.publish_index as pi
    from utils import site_config
    monkeypatch.setattr(site_config, "is_local", lambda: True)
    monkeypatch.setattr(site_config, "local_root", lambda: site)
    rows = None if listed is None else {
        n: {"trip_name": n, "trip_picture": "tripimage.jpg",
            "trip_banner": "tripbanner.jpg"} for n in listed}
    monkeypatch.setattr(pi, "advertised_rows", lambda *a, **k: rows)


def test_listed_trip_gets_its_new_picture_on_the_website(tmp_path, monkeypatch):
    from engine.cover_publish import publish_cover
    root = _trip(tmp_path)
    site = tmp_path / "site"
    _local_site(monkeypatch, site, {"gambia"})
    msg, stale = publish_cover(root, "trip", names=["tripimage.jpg"])
    assert "updated" in msg and not stale
    assert (site / "trips" / "gambia" / "tripimage.jpg").is_file()


def test_unlisted_trip_is_left_alone(tmp_path, monkeypatch):
    from engine.cover_publish import publish_cover
    root = _trip(tmp_path)
    site = tmp_path / "site"
    _local_site(monkeypatch, site, {"other"})
    msg, stale = publish_cover(root, "trip", names=["tripimage.jpg"])
    assert "not on the website" in msg and not stale
    assert not (site / "trips").exists()


def test_unreachable_site_says_so(tmp_path, monkeypatch):
    from engine.cover_publish import publish_cover
    root = _trip(tmp_path)
    _local_site(monkeypatch, tmp_path / "site", None)
    assert "Could not reach" in publish_cover(root, "trip")[0]


def test_list_naming_another_picture_asks_to_list_again(tmp_path, monkeypatch):
    """The album case of 19 Dec: the site's trip list still named an old
    '-small.jpg'; copying tripimage.jpg alone left a broken picture."""
    import engine.publish_index as pi
    from engine.cover_publish import publish_cover
    root = _trip(tmp_path)
    site = tmp_path / "site"
    _local_site(monkeypatch, site, {"gambia"})
    monkeypatch.setattr(pi, "advertised_rows", lambda *a, **k: {
        "gambia": {"trip_name": "gambia", "trip_picture": "old-small.jpg",
                   "trip_banner": "tripbanner.jpg"}})
    msg, stale = publish_cover(root, "trip", names=["tripimage.jpg"])
    assert stale and "still names another picture" in msg
    assert (site / "trips" / "gambia" / "tripimage.jpg").is_file()


def _app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _two_halves(path):
    """1200x600: left half red, right half blue."""
    img = Image.new("RGB", (1200, 600), (255, 0, 0))
    img.paste((0, 0, 255), (600, 0, 1200, 600))
    img.save(path)


def test_cover_frame_starts_as_the_centre_crop_and_writes_what_is_chosen(tmp_path):
    app = _app()                                             # noqa: F841 kept: a dropped one crashes
    from gui.album_picture_dialog import AlbumPictureDialog
    src = tmp_path / "bird.jpg"
    _two_halves(src)
    root = tmp_path / "albumdb"
    root.mkdir()
    dlg = AlbumPictureDialog(None, src, root, kind="album")
    assert not dlg._failed
    assert dlg.box() == (200, 0, 1000, 600)                  # largest centred 4:3
    dlg._slider.setValue(600)                                # smallest: 1:1
    dlg._view.cx = 1.0                                       # all the way right
    dlg._view._settle()
    assert dlg.box() == (600, 75, 1200, 525)
    dlg._save()
    out = Image.open(root / "tripimage.jpg")
    assert out.size == (600, 450)
    r, g, b = out.convert("RGB").getpixel((300, 225))
    assert b > 200 and r < 60                                # the blue half only


def test_listing_again_works_without_the_dialog(monkeypatch):
    """19 Dec: the stand-in widget had no logger, so BatchModuleRunner failed."""
    app = _app()                                             # noqa: F841 kept: a dropped one crashes
    from PyQt6.QtWidgets import QWidget
    import gui.batch
    import gui.cover_publish_run as run
    seen = {}

    class _Runner:
        def __init__(self, gui_, main_window):
            seen["gui"] = gui_
            gui_.logger, gui_.status_label, gui_.passed_parent.status_bar  # what the real one reads

        def run(self, spec, **_k):
            seen["module"] = spec.get_batch_parms()["module_called"]

    monkeypatch.setattr(gui.batch, "BatchModuleRunner", _Runner)
    main = QWidget()
    main.status_bar = object()
    run._relist(None, main, "album")
    import batch.svv5AddToMaster
    assert seen["module"] is batch.svv5AddToMaster.main
    assert seen["gui"].passed_parent is main


def test_banner_uses_the_raw_beside_the_jpg(tmp_path):
    from gui.album_picture_picker import raw_beside
    (tmp_path / "trip-N123.ORF").write_bytes(b"r")
    (tmp_path / "trip-N123_DxO.jpg").write_bytes(b"j")
    (tmp_path / "trip-N9.jpg").write_bytes(b"j")
    assert raw_beside(tmp_path / "trip-N123_DxO.jpg").name == "trip-N123.ORF"
    assert raw_beside(tmp_path / "trip-N9.jpg") is None
