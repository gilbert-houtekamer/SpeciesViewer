"""A Mac's '._' files are never pictures; a finished JPG takes its picture's .xmp along."""
from pathlib import Path

from utils.mac_files import is_mac_shadow
from batch.sv0ReadSDCard import _SidecarIndex, sidecar_target


def _touch(d: Path, *names):
    for n in names:
        (d / n).write_bytes(b"x")


def test_is_mac_shadow():
    assert is_mac_shadow("._X_DxO.jpg")
    assert is_mac_shadow(Path("a") / "._X.xmp")
    assert not is_mac_shadow("X._DxO.jpg")
    assert not is_mac_shadow(".trash")


def test_jpg_without_raw_takes_the_pictures_xmp(tmp_path):
    _touch(tmp_path, "2026 Brazilie - N8301730_DxO.jpg", "2026 Brazilie - N8301730.XMP",
           "._2026 Brazilie - N8301730.XMP")
    found = _SidecarIndex().for_picture(tmp_path / "2026 Brazilie - N8301730_DxO.jpg")
    assert [p.name for p in found] == ["2026 Brazilie - N8301730.XMP"]
    target = sidecar_target(Path("dest") / "2026 Brazilie - N8301730_DxO.jpg", found[0])
    assert target.name == "2026 Brazilie - N8301730_DxO.xmp"


def test_jpg_beside_its_raw_leaves_the_xmp_to_the_raw(tmp_path):
    _touch(tmp_path, "X_DxO.jpg", "X.ORF", "X.xmp")
    idx = _SidecarIndex()
    assert idx.for_picture(tmp_path / "X_DxO.jpg") == []
    assert [p.name for p in idx.for_picture(tmp_path / "X.ORF")] == ["X.xmp"]


def test_grid_leaves_out_mac_shadow_files(tmp_path):
    from gui.sidecar_provider import SidecarCollection
    _touch(tmp_path, "X_DxO.jpg", "._X_DxO.jpg")
    c = SidecarCollection([tmp_path / "X_DxO.jpg", tmp_path / "._X_DxO.jpg"], readonly=True)
    assert [k for k in c.all_keys() if k.startswith("._")] == []


def test_rmtree_survives_the_mac_removing_shadow_files(tmp_path, monkeypatch):
    """Deleting 'X' on an exFAT drive makes macOS delete '._X' too: a file the
    delete has listed is gone when it gets to it."""
    import os
    import shutil
    from utils.mac_files import rmtree

    def make_day():
        day = tmp_path / "2018-11-20"
        day.mkdir()
        for n in ("a.csv", "._a.csv"):
            (day / n).write_text("x")
        return day

    real_unlink = os.unlink

    def mac_unlink(path, *a, **k):          # one delete takes the pair
        real_unlink(path, *a, **k)
        d, n = os.path.split(str(path))
        partner = os.path.join(d, n[2:] if n.startswith("._") else "._" + n)
        try:                                # on a Mac rmtree gives a bare name + dir_fd
            real_unlink(partner, *a, **k)
        except FileNotFoundError:
            pass

    monkeypatch.setattr(os, "unlink", mac_unlink)
    day = make_day()
    try:                                    # the plain delete stops: the test bites
        shutil.rmtree(day)
        bites = False
    except FileNotFoundError:
        bites = True
    assert bites
    rmtree(day)
    assert not day.exists()


def test_no_kind_of_picture_check_takes_a_shadow_file():
    from pathlib import Path as _P
    from utils.raw_extensions import ext_of, is_raw, is_jpeg, is_picture
    for name in ("._DSC_1.NEF", _P("/Volumes/T7/day/._P1.ORF"), "K:\\day\\._a.jpg"):
        assert ext_of(name) == "" and not is_raw(name) and not is_jpeg(name) \
            and not is_picture(name)
    assert ext_of("NEF") == ext_of(".NEF") == ext_of("DSC_1.NEF") == ".nef"


def test_master_checks_leave_shadow_files_alone(tmp_path):
    """Orphan Sidecars took '._X.xmp' for a sidecar without a picture (and its
    clean-up would move it); the disk index counted '._X.jpg' as a picture."""
    from engine import admin_rebuild as ar
    sp = tmp_path / "biota" / "animalia" / "Parus major"
    sp.mkdir(parents=True)
    for n in ("P1.ORF", "P1.ORF.dop", "P1.xmp", "._P1.ORF", "._P1.xmp", "._P1.ORF.dop"):
        (sp / n).write_bytes(b"x")
    assert ar.find_orphan_sidecars(str(tmp_path))["orphan_files"] == 0
    paths, byname, _species = ar._index_disk(str(tmp_path))
    assert not any(n.startswith("._") for n in byname)


def test_a_dropped_folder_brings_no_shadow_files(tmp_path):
    from types import SimpleNamespace
    from PyQt6.QtCore import QUrl
    from gui.add_to_master import AddToMasterDialog as D
    d = tmp_path / "day"
    d.mkdir()
    for n in ("a.jpg", "._a.jpg", "b.ORF", "._b.ORF"):
        (d / n).write_bytes(b"x")
    mime = SimpleNamespace(urls=lambda: [QUrl.fromLocalFile(str(d)),
                                         QUrl.fromLocalFile(str(d / "._a.jpg"))])
    got = sorted(Path(p).name for p in D._dropped_paths(None, mime))
    assert got == ["a.jpg", "b.ORF"]
