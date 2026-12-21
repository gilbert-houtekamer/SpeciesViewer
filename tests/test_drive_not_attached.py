"""A master on a drive that is not attached is not a missing master (2026-12-21):
the Setup Checklist offered to create one in its place, which read as if all
data were lost."""
import string
import sys
from pathlib import Path

import pytest

from utils import drives


def _free_letter() -> str:
    import os
    for letter in reversed(string.ascii_uppercase):
        if not os.path.exists(f"{letter}:\\"):
            return letter
    pytest.skip("no free drive letter")


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="drive letters")
def test_a_missing_drive_letter_is_named():
    letter = _free_letter()
    assert drives.missing_drive(f"{letter}:\\SpeciesViewerDemo") == f"{letter}:"


def test_a_folder_on_an_attached_drive_is_not_missing(tmp_path):
    assert drives.missing_drive(tmp_path / "gone" / "master") == ""
    assert drives.missing_drive("") == ""
    assert drives.missing_drive("relative/master") == ""


@pytest.mark.skipif(sys.platform.startswith("win"), reason="a POSIX path is not absolute on Windows")
def test_a_mac_volume_that_is_not_mounted(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(drives.os.path, "ismount", lambda p: False)
    assert drives.missing_drive("/Volumes/T7 Shield/SpeciesViewerDemo") == "T7 Shield"
    # the computer's own disk is never "not attached"
    assert drives.missing_drive("/Users/someone/naturedb") == ""


@pytest.mark.skipif(sys.platform.startswith("win"), reason="a POSIX path is not absolute on Windows")
def test_a_mac_volume_that_is_mounted(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(drives.os.path, "ismount", lambda p: p == "/Volumes/T7 Shield")
    assert drives.missing_drive("/Volumes/T7 Shield/SpeciesViewerDemo") == ""


@pytest.mark.skipif(sys.platform != "darwin", reason="/Volumes is the Mac's")
def test_the_macs_own_disk_under_volumes_is_there():
    """/Volumes/Macintosh HD is a link to "/", and a link is never a mount."""
    own = [p for p in Path("/Volumes").iterdir() if p.is_symlink()]
    for link in own:
        assert drives.missing_drive(link / "Users" / "someone") == ""


def test_checklist_says_not_attached_and_never_offers_create(monkeypatch):
    from gui import setup_checklist as sc
    monkeypatch.setattr(sc, "missing_drive", lambda p: "T7 Shield" if p else "")
    monkeypatch.setattr(sc._config, "get",
                        lambda s, k, fallback="": "/Volumes/T7 Shield/Demo"
                        if (s, k) == ("master", "masterbiotadatabase") else fallback)
    state, text = sc.master_collection_state()
    assert state == sc.MISSING
    assert "not attached" in text and "Nothing is lost" in text
    assert "Create here" not in text
    assert not sc._folder_is_free("/Volumes/T7 Shield/Demo")


def test_startup_warns_instead_of_the_checklist(monkeypatch):
    from gui import setup_checklist as sc
    said = []
    monkeypatch.setattr(sc, "missing_drive", lambda p: "K:" if p else "")
    monkeypatch.setattr(sc._config, "get",
                        lambda s, k, fallback="": "K:\\SpeciesViewerDemo"
                        if (s, k) == ("master", "masterbiotadatabase") else fallback)
    monkeypatch.setattr(sc.QMessageBox, "warning",
                        lambda parent, title, text: said.append((title, text)))
    assert sc.warn_master_drive_missing(None) is True
    assert said and "not attached" in said[0][1] and "Nothing is lost" in said[0][1]


def test_no_warning_for_an_attached_master(monkeypatch, tmp_path):
    from gui import setup_checklist as sc
    monkeypatch.setattr(sc._config, "get",
                        lambda s, k, fallback="": str(tmp_path)
                        if (s, k) == ("master", "masterbiotadatabase") else fallback)
    monkeypatch.setattr(sc.QMessageBox, "warning",
                        lambda *a: pytest.fail("warned for an attached drive"))
    assert sc.warn_master_drive_missing(None) is False
