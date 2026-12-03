"""HEIC through macOS on a Mac, pillow-heif elsewhere and as the fallback
(utils/heic_read.py): both give the same upright RGB picture."""
import sys

import numpy as np
import pytest
from PIL import Image

from utils import heic_read

pillow_heif = pytest.importorskip("pillow_heif")


def _heic(path, w=64, h=40):
    """A small HEIC: red left half, blue right half."""
    a = np.zeros((h, w, 3), np.uint8)
    a[:, : w // 2] = (220, 30, 30)
    a[:, w // 2:] = (30, 30, 220)
    pillow_heif.register_heif_opener()
    Image.fromarray(a).save(str(path), format="HEIF", quality=95)
    return path


def test_pillow_heif_reads_it(tmp_path):
    im = heic_read.via_pillow_heif(_heic(tmp_path / "a.heic"))
    assert im.mode == "RGB" and im.size == (64, 40)


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS reader only on a Mac")
def test_macos_reads_the_same_picture(tmp_path):
    src = _heic(tmp_path / "a.HIF")                 # a camera's extension: read by content
    mac = heic_read.via_macos(src)
    ref = heic_read.via_pillow_heif(src)
    assert mac is not None and mac.size == ref.size and mac.mode == "RGB"
    diff = np.abs(np.asarray(mac, np.int16) - np.asarray(ref, np.int16)).mean()
    assert diff < 3                                  # colour-management rounding only
    assert mac.getpixel((5, 20))[0] > 150 and mac.getpixel((60, 20))[2] > 150


def test_falls_back_when_macos_cannot(tmp_path, monkeypatch):
    monkeypatch.setattr(heic_read, "via_macos", lambda p: None)
    im = heic_read.open_upright(_heic(tmp_path / "a.heic"))
    assert im.size == (64, 40)


def test_not_a_picture_raises(tmp_path):
    bad = tmp_path / "bad.heic"
    bad.write_bytes(b"not a picture")
    with pytest.raises(Exception):
        heic_read.open_upright(bad)
