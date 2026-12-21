"""PhotoLab 10 writes the same denoise codes as 9 (read from PL 10.4 .dop
files, 2026-12-21); a Mac with PhotoLab 9 and 10 picks 10."""
import sys
from pathlib import Path

from utils import photolab_denoise as pd


def test_v10_has_the_v9_codes():
    assert dict(pd._DEFAULT_MAP["v10"]) == dict(pd._DEFAULT_MAP["v9"])
    assert pd._DEFAULT_MAP["v10"]["DeepPRIME XD3"] == "DeepRaw2RGBv7"


def test_mac_takes_the_newest_photolab(monkeypatch, tmp_path):
    from settings import photolablocation as pl
    for name in ("DXOPhotoLab9.app", "DXOPhotoLab10.app"):
        (tmp_path / name).mkdir()
    monkeypatch.setattr(sys, "platform", "darwin")
    real = Path

    class _P(type(real())):
        def __new__(cls, *a):
            return real(tmp_path) if a == ("/Applications",) else real(*a)
    monkeypatch.setattr(pl, "Path", _P)
    assert pl.default_path().endswith("DXOPhotoLab10.app")


def test_photolab_number_from_the_path():
    from settings.photolablocation import photolab_number
    assert photolab_number(r"C:\Program Files\DxO\DxO PhotoLab 10\DxO.PhotoLab.exe") == 10
    assert photolab_number("/Applications/DXOPhotoLab9.app") == 9
    assert photolab_number("") == 0


def test_a_newer_photolab_is_offered(monkeypatch, tmp_path):
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from settings import photolablocation as pl
    old = tmp_path / "DxO PhotoLab 9" / "DxO.PhotoLab.exe"
    new = tmp_path / "DxO PhotoLab 10" / "DxO.PhotoLab.exe"
    for p in (old, new):
        p.parent.mkdir()
        p.write_bytes(b"")
    monkeypatch.setattr(pl, "default_path", lambda: str(new))
    monkeypatch.setattr(pl._config, "get", lambda *a, **k: str(old))
    dlg = pl.PhotoLabLocationDialog()
    assert dlg.use_newer.text() == "Use PhotoLab 10"
    assert "PhotoLab 10 is installed as well" in dlg.newer.text()
    dlg.use_newer.click()
    assert dlg.field.text() == str(new)
    assert dlg.newer.isHidden()
