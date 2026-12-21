"""PhotoLab's program on a Mac is an .app — a folder, not a file. A working
PhotoLab 9 was reported "Nothing at that path" (2026-12-03)."""
import sys
from pathlib import Path

from settings import photolablocation as pl


def test_a_mac_app_folder_is_the_program(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    app = tmp_path / "DXOPhotoLab9.app"
    app.mkdir()
    assert pl.is_program(app)
    assert not pl.is_program(tmp_path / "DXOPhotoLab10.app")      # not installed


def test_on_windows_the_exe_file_is_the_program(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    exe = tmp_path / "DxO.PhotoLab.exe"
    exe.write_bytes(b"MZ")
    assert pl.is_program(exe)
    assert not pl.is_program(tmp_path)                             # a folder is not
    assert not pl.is_program("")


def test_the_default_suits_the_platform(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    assert pl.default_path().startswith("/Applications/")
    monkeypatch.setattr(sys, "platform", "win32")
    assert pl.default_path().endswith("DxO.PhotoLab.exe")


def test_the_mac_process_pattern_finds_both_names():
    """pgrep -if: case ignored. DXOPhotoLab9 (installed by dragging) and
    'DxO PhotoLab' (older installs) are both PhotoLab; SpeciesViewer is not."""
    import re
    from utils.photolab_process import _MAC_PATTERN
    rx = re.compile(_MAC_PATTERN, re.IGNORECASE)
    assert rx.search("/Applications/DXOPhotoLab9.app/Contents/MacOS/DXOPhotoLab9")
    assert rx.search("/Applications/DxO PhotoLab 8.app/Contents/MacOS/DxO PhotoLab")
    assert not rx.search("python speciesviewer/SpeciesViewer.py")


def test_a_slash_after_the_mac_app_still_opens_it(tmp_path, monkeypatch):
    """Browse on a Mac returned "DXOPhotoLab10.app/", and the launch then tried
    to run the folder itself: "Permission denied" (2026-12-21)."""
    from utils import open_path
    calls = []
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(open_path.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
    raw = tmp_path / "a.ORF"
    assert open_path.launch_app_with_file("/Applications/DXOPhotoLab10.app/", raw)
    # str(Path(...)): the host's own spelling (backslashes when this runs on Windows)
    assert calls == [["open", "-a", str(Path("/Applications/DXOPhotoLab10.app")), str(raw)]]
