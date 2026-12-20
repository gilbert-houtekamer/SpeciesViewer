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
