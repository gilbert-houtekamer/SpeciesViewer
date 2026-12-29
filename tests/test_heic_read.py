"""HEIC through macOS on a Mac, pi-heif elsewhere and as the fallback
(utils/heic_read.py): both give the same upright RGB picture. The two samples
are ours: a red left half and a blue right half, in 8 and in 10 bit."""
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

from utils import heic_read

DATA = Path(__file__).parent / "data"
SAMPLES = ["red_blue_64x40.heic", "red_blue_10bit.heic"]


@pytest.mark.parametrize("name", SAMPLES)
def test_pi_heif_reads_it(name):
    im = heic_read.via_pi_heif(DATA / name)
    assert im.mode == "RGB" and im.size == (64, 40)
    assert im.getpixel((5, 20))[0] > 150 and im.getpixel((60, 20))[2] > 150


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS reader only on a Mac")
def test_macos_reads_the_same_picture(tmp_path):
    src = tmp_path / "a.HIF"                        # a camera's extension: read by content
    shutil.copy(DATA / SAMPLES[0], src)
    mac = heic_read.via_macos(src)
    ref = heic_read.via_pi_heif(src)
    assert mac is not None and mac.size == ref.size and mac.mode == "RGB"
    diff = np.abs(np.asarray(mac, np.int16) - np.asarray(ref, np.int16)).mean()
    assert diff < 3                                  # colour-management rounding only
    assert mac.getpixel((5, 20))[0] > 150 and mac.getpixel((60, 20))[2] > 150


def test_falls_back_when_macos_cannot(monkeypatch):
    monkeypatch.setattr(heic_read, "via_macos", lambda p: None)
    assert heic_read.open_upright(DATA / SAMPLES[0]).size == (64, 40)


def test_the_reader_does_not_need_the_encoder_we_do_not_ship():
    """pillow-heif's library did, and the released program could read no HEIC."""
    import pi_heif
    folder = Path(pi_heif.__file__).parent.parent
    libs = [p for p in folder.glob("*heif*") if p.suffix.lower() in (".dll", ".pyd", ".so")]
    libs += list(folder.glob("pi_heif*/**/*heif*.dylib")) + list(folder.glob("pi_heif*/**/*heif*.so*"))
    assert libs
    assert [p.name for p in libs if b"libx265" in p.read_bytes()] == []


def test_not_a_picture_raises(tmp_path):
    bad = tmp_path / "bad.heic"
    bad.write_bytes(b"not a picture")
    with pytest.raises(Exception):
        heic_read.open_upright(bad)
