"""A vertical JPG lies on its side in the file, with a tag that says how to turn it
(phones, cameras, Sony's Edit). Every viewer must show it standing up (2026-12-17)."""
import pytest
from PIL import Image
from PyQt6.QtWidgets import QApplication

from gui.load_image import load_upright

_APP = QApplication.instance() or QApplication([])


def _lying(path, tag):
    """The stored picture is 80 x 60 with a red top left corner."""
    im = Image.new("RGB", (80, 60), "white")
    im.paste("red", (0, 0, 24, 24))
    exif = Image.Exif()
    if tag:
        exif[274] = tag
    im.save(path, "JPEG", quality=95, exif=exif)
    return path



@pytest.mark.parametrize("tag,size,corner", [
    (None, (80, 60), (5, 5)), (1, (80, 60), (5, 5)), (3, (80, 60), (75, 55)),
    (6, (60, 80), (55, 5)), (8, (60, 80), (5, 75))])
def test_turned_as_the_tag_says(tmp_path, tag, size, corner):
    im = load_upright(_lying(tmp_path / "a.jpg", tag))
    assert (im.width(), im.height()) == size
    c = im.pixelColor(*corner)
    assert c.red() > 200 and c.green() < 90


def test_a_file_that_cannot_be_read_gives_a_null_image(tmp_path):
    assert load_upright(tmp_path / "none.jpg").isNull()


def test_the_websites_small_picture_stands_up(tmp_path):
    from engine.websupport import jpgResizeCopy
    jpgResizeCopy(str(_lying(tmp_path / "a.jpg", 6)))
    assert Image.open(tmp_path / "a-small.jpg").size == (450, 600)


def test_the_culling_viewer_shows_it_standing(tmp_path):
    from gui.sidecar_provider import SidecarCollection
    _lying(tmp_path / "IMG_1.JPG", 6)
    c = SidecarCollection([tmp_path / "IMG_1.JPG"], cache_root=tmp_path / "cache")
    got = []
    c._loader = type("L", (), {"request": lambda s, produce, on_ready, **k:
                               got.append(produce())})()
    c.request_image(list(c._groups)[0], None, None)
    assert (got[0].width(), got[0].height()) == (60, 80)
