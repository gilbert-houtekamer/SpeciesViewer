"""Create JPG picks its source: the camera's embedded JPEG, or (Mac) the RAW
decoded by macOS when the cropped embed is under the resize threshold."""
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

import gui.fullres as fr
import gui.preview_extract as pe


def _jpeg(w, h):
    b = BytesIO()
    Image.new("RGB", (w, h), (10, 20, 30)).save(b, "JPEG")
    return b.getvalue()


def _setup(monkeypatch, embed=(3200, 2400), decoder="macos", mac_ok=True):
    calls = []
    monkeypatch.setattr(pe, "extract_preview_bytes",
                        lambda src: _jpeg(*embed) if embed else None)
    monkeypatch.setattr(fr, "decoder", lambda: decoder)

    def fake_mac(src):
        calls.append(src)
        return np.zeros((3888, 5184, 3), np.uint8) if mac_ok else None
    monkeypatch.setattr(fr, "_decode_macos", fake_mac)
    monkeypatch.setattr(pe, "decode_preview_jpeg", lambda *a: _jpeg(1000, 750))
    return calls


HALF = {"left": 0.25, "top": 0.25, "width": 0.5, "height": 0.5}


def test_tight_crop_uses_macos_decode(monkeypatch):
    calls = _setup(monkeypatch)
    im = pe._raw_lane_image(Path("x.orf"), HALF, 3200)
    assert calls and im.size == (2592, 1944)          # half the sensor, not 1600x1200


def test_uncropped_om1_keeps_camera_jpeg(monkeypatch):
    calls = _setup(monkeypatch)
    im = pe._raw_lane_image(Path("x.orf"), None, 3200)
    assert not calls and im.size == (3200, 2400)


def test_libraw_setting_keeps_camera_jpeg(monkeypatch):
    calls = _setup(monkeypatch, decoder="libraw")
    im = pe._raw_lane_image(Path("x.orf"), HALF, 3200)
    assert not calls and im.size == (1600, 1200)


def test_macos_refuses_falls_back_to_embed(monkeypatch):
    _setup(monkeypatch, mac_ok=False)
    assert pe._raw_lane_image(Path("x.orf"), HALF, 3200).size == (1600, 1200)


def test_no_embed_macos_then_libraw(monkeypatch):
    calls = _setup(monkeypatch, embed=None)
    assert pe._raw_lane_image(Path("x.nef"), None, 3200).size == (5184, 3888)
    assert calls
    _setup(monkeypatch, embed=None, mac_ok=False)
    assert pe._raw_lane_image(Path("x.nef"), None, 3200).size == (1000, 750)
