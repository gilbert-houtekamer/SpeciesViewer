"""Which JPG stands for a picture, when it is out of date, and an Apply that changes
nothing. From his macaws of 2026-12-17: our Make JPG with the old crop was shown beside
PhotoLab's newer export, and Apply without a change asked to replace it."""
import sys

import pytest
from PIL import Image, ImageDraw
from PyQt6.QtWidgets import QApplication

from engine.crop_geometry import cut_pil
from gui import picture_provider as pp
from gui.preview_extract import MAKE_JPG_SOFTWARE

_APP = QApplication.instance() or QApplication([])

CROP = {"left": .1, "top": .1, "width": .4, "height": .4}
OTHER = {"left": .5, "top": .45, "width": .4, "height": .4, "angle": 5.0}


def _picture():
    im = Image.new("RGB", (900, 600), (40, 90, 60))
    d = ImageDraw.Draw(im)
    for i, (x, y) in enumerate([(120, 90), (300, 200), (520, 330), (700, 420), (430, 500)]):
        d.ellipse((x - 60, y - 40, x + 60, y + 40), fill=(250 - 40 * i, 60 * i, 200))
    return im


def _jpg(path, crop, software):
    im, exif = cut_pil(_picture(), crop), Image.Exif()
    if software:
        exif[305] = software
    im.save(path, "JPEG", quality=92, exif=exif)
    return path


@pytest.fixture
def preview(tmp_path):
    p = tmp_path / "preview.jpg"
    _picture().save(p, "JPEG", quality=92)
    return p


def test_photolabs_export_goes_before_ours_whatever_comes_first():
    ours, theirs, web = "EOS1.jpg", "EOS1_DxO.jpg", "EOS1_DxO_2-small.jpg"
    assert pp.better_jpg(ours, theirs) == pp.better_jpg(theirs, ours) == theirs
    assert pp.better_jpg(web, ours) == pp.better_jpg(ours, web) == ours
    assert pp.better_jpg(None, ours) == pp.better_jpg(ours, None) == ours


def test_our_own_jpg_is_out_of_date_once_the_crop_is_another(tmp_path, preview):
    ours = _jpg(tmp_path / "a.jpg", CROP, MAKE_JPG_SOFTWARE)
    assert not pp.jpg_ignores_crop(ours, preview, CROP)
    assert pp.jpg_ignores_crop(ours, preview, OTHER)
    assert pp.jpg_ignores_crop(ours, preview, CROP | {"left": .13})


def test_an_export_of_another_program_is_never_judged_so(tmp_path, preview):
    # cropped otherwise over there: that is the finished picture
    theirs = _jpg(tmp_path / "a_DxO.jpg", CROP, "DxO PhotoLab 9")
    assert not pp.jpg_ignores_crop(theirs, preview, OTHER)


def test_the_export_takes_over_in_an_open_day(tmp_path):
    from gui.sidecar_provider import SidecarCollection
    (tmp_path / "EOS1.CR3").write_bytes(b"raw")
    _jpg(tmp_path / "EOS1.jpg", CROP, MAKE_JPG_SOFTWARE)
    c = SidecarCollection(sorted(tmp_path.iterdir()), cache_root=tmp_path / "cache")
    key = list(c._groups)[0]
    assert c.jpg_path(key).name == "EOS1.jpg"
    _jpg(tmp_path / "EOS1_DxO.jpg", OTHER, "DxO PhotoLab 9")
    assert c._attach_sibling_jpgs() == {key}
    assert c.jpg_path(key).name == "EOS1_DxO.jpg"
    assert c._attach_sibling_jpgs() == set()


class _View:
    """Just enough of LargeImageView to apply a crop."""

    def __init__(self, start, existing):
        self.saved, self.left, self._start_crop = [], [], existing
        self._crop_start, self._crop_purpose, self._crop_overlay = start, "crop", None
        self._item = type("I", (), {"key": "k", "set_crop": lambda s, c: self.saved.append(c)})()
        self.picture_changed = self.picture_image_changed = type(
            "S", (), {"emit": lambda *a: None})()

    def _existing_crop(self):
        return self._start_crop

    def _shows_a_jpg(self, item):
        return False

    def _exit_crop_mode(self, reload):
        self.left.append(reload)

    def refresh_external(self, *a, **k):
        pass


def test_apply_without_a_change_saves_and_asks_nothing():
    from gui.large_image_view import LargeImageView
    v = _View(dict(OTHER), dict(OTHER))
    LargeImageView._on_crop_committed(v, dict(OTHER))
    assert v.saved == [] and v.left == [True]
    LargeImageView._on_crop_committed(v, OTHER | {"angle": 4.0})      # only turned
    assert v.saved == [OTHER | {"angle": 4.0}]


def test_photolab_is_started_by_its_own_registered_command(monkeypatch):
    from utils import photolab_process as p
    exe = r"C:\Program Files\DxO\DxO PhotoLab 9\DxO.PhotoLab.exe"
    said = {r"DxO.PhotoLab.cr3.9\shell\open\command": f'"{exe}" --mode=openwith "%1"',
            r"DxO.PhotoLab.cr3.8\shell\open\command":
                f'"{exe.replace("9", "8")}" --mode=other "%1"'}

    class _Reg:
        HKEY_CLASSES_ROOT = 0

        @staticmethod
        def QueryValue(root, key):
            try:
                return said[key]
            except KeyError:
                raise OSError(key)
    monkeypatch.setitem(sys.modules, "winreg", _Reg)
    monkeypatch.setattr(p.sys, "platform", "win32")
    assert p.photolab_command(exe, "a b.CR3") == [exe, "--mode=openwith", "a b.CR3"]
    assert p.photolab_command(exe, "a.XYZ") == [exe, "a.XYZ"]
    monkeypatch.setattr(p.sys, "platform", "linux")
    assert p.photolab_command(exe, "a.CR3") == [exe, "a.CR3"]
