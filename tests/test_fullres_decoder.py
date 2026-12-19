"""The full-res (100 %) decode on a Mac (2026-12-04): macOS's own decoder by
default, LibRaw by choice, each the other's fallback (a High Efficiency NEF:
LibRaw cannot); LibRaw only off the Mac. The Decode Quality tab greys LibRaw's
settings when macOS decodes; render scale counts for both."""
import sys

import numpy as np
from PyQt6.QtWidgets import QApplication

from gui import fullres


def test_decoder_default_and_choice(monkeypatch):
    from utils.config import _config
    monkeypatch.setattr(sys, "platform", "darwin")
    if _config.has_option("fullres", "decoder"):
        _config.remove_option("fullres", "decoder")
    assert fullres.decoder() == "macos"
    if not _config.has_section("fullres"):
        _config.add_section("fullres")
    _config.set("fullres", "decoder", "libraw")
    assert fullres.decoder() == "libraw"
    monkeypatch.setattr(sys, "platform", "win32")
    assert fullres.decoder() == "libraw"
    _config.remove_option("fullres", "decoder")


def test_the_other_decoder_is_the_fallback(monkeypatch, tmp_path):
    raw = tmp_path / "Z8_HE.NEF"
    raw.write_bytes(b"x")
    monkeypatch.setattr(fullres, "decoder", lambda: "libraw")
    monkeypatch.setattr(fullres, "_decode_libraw",
                        lambda p: (_ for _ in ()).throw(RuntimeError("TicoRAW")))
    monkeypatch.setattr(fullres, "_decode_macos",
                        lambda p: np.zeros((40, 60, 3), np.uint8))
    out = fullres.ensure_fullres_jpeg(raw, tmp_path / "cache")
    assert out is not None and out.exists()


def test_camera_jpeg_when_no_decoder_reads_it(monkeypatch, tmp_path):
    """A RAW no decoder here reads (a High Efficiency NEF on Windows, a camera
    newer than LibRaw): the RAW tab gets the camera's own JPEG — and nothing is
    cached under the decode's name, so the real decode takes over later."""
    from gui import preview_extract
    raw = tmp_path / "Z70_HE.NEF"
    raw.write_bytes(b"x")
    monkeypatch.setattr(fullres, "decoder", lambda: "libraw")
    monkeypatch.setattr(fullres, "_decode_libraw",
                        lambda p: (_ for _ in ()).throw(RuntimeError("unsupported")))
    monkeypatch.setattr(fullres, "_decode_macos", lambda p: None)
    monkeypatch.setattr(preview_extract, "extract_preview_bytes",
                        lambda p, edited=False: b"\xff\xd8camera")
    cache = tmp_path / "cache"
    assert fullres.ensure_fullres_jpeg(raw, cache) is None
    assert fullres.camera_jpeg_instead(raw) == b"\xff\xd8camera"
    assert not fullres.fullres_cache_path(raw, cache).exists()
    assert fullres.camera_jpeg_instead(tmp_path / "gone.NEF") is None


def test_macos_greys_libraws_settings_only(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(sys, "platform", "darwin")
    from settings.rawsettings import RawProcessingDialog
    dlg = RawProcessingDialog()
    dlg._mac_rb.setChecked(True)
    assert not dlg._algo.isEnabled() and not dlg._preset_box.isEnabled()
    assert dlg._scale.isEnabled()
    dlg._libraw_rb.setChecked(True)
    assert dlg._algo.isEnabled()
    dlg.deleteLater()
    app.processEvents()
