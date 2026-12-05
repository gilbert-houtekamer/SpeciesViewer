"""Card or drive, by size: under 750 GB a card, 750 GB and up a drive."""
from pathlib import Path
import shutil
from collections import namedtuple

from utils import storage_kind as sk

Usage = namedtuple("Usage", "total used free")


def _fake_size(monkeypatch, total):
    monkeypatch.setattr(shutil, "disk_usage", lambda p: Usage(total, 0, total))


def test_a_512_gb_card_is_not_a_drive(tmp_path, monkeypatch):
    _fake_size(monkeypatch, 512 * 10**9)
    assert not sk.is_drive(tmp_path)


def test_a_1_tb_drive_is_a_drive(tmp_path, monkeypatch):
    _fake_size(monkeypatch, 10**12)
    assert sk.is_drive(tmp_path)


def test_a_folder_not_made_yet_is_measured_on_its_device(tmp_path, monkeypatch):
    _fake_size(monkeypatch, 4 * 10**12)
    assert sk.is_drive(tmp_path / "2026 najaar" / "2026-10-21")


def test_unmeasurable_counts_as_a_card(tmp_path, monkeypatch):
    def boom(p):
        raise OSError("unplugged")
    monkeypatch.setattr(shutil, "disk_usage", boom)
    assert sk.device_total(tmp_path) == 0
    assert not sk.is_drive(tmp_path)
    assert not sk.is_drive("")


def test_only_the_top_of_a_drive_is_a_whole_drive(tmp_path, monkeypatch):
    _fake_size(monkeypatch, 4 * 10**12)
    top = tmp_path.anchor                   # / or C:\
    assert sk.is_device_top(top)
    assert sk.is_whole_drive(top)
    assert not sk.is_whole_drive(tmp_path)  # a folder on it is fine


def test_device_name():
    assert sk.device_name("/Volumes/T7 Shield") == "T7 Shield"
    # The top of a drive has no name: its path is shown, in this computer's
    # own writing ('/' on a Mac, '\' on Windows).
    assert sk.device_name("/") == str(Path("/"))
