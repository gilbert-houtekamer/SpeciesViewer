"""A full Mac path in a file list is used as it is, not glued onto the root."""
from pathlib import Path

import utils.paths as paths


def _posix(monkeypatch, system_tops):
    monkeypatch.setattr(paths.os, "name", "posix")
    monkeypatch.setattr(paths, "_top_is_system",
                        lambda top, root: top in system_tops)


def test_full_mac_path_of_the_pictures_folder_is_kept(monkeypatch):
    _posix(monkeypatch, {"Volumes", "Users"})
    stored = "/Volumes/T7 Shield/SpeciesViewerData/CurrentPictures/2025/x.ORF"
    # to_fs_path itself cannot run here (no PosixPath on Windows); it returns
    # the value as-is when this is True.
    assert paths._full_posix_path(stored, "/Volumes/T7 Shield/SpeciesViewerData/Trips/gambiadb")


def test_relative_value_is_still_joined(monkeypatch):
    _posix(monkeypatch, {"Volumes", "Users"})
    assert not paths._full_posix_path("/biota/aves/x.ORF", "/Volumes/T7 Shield/demo/master")


def test_windows_never_takes_a_slash_path_as_full():
    if paths.os.name != "nt":
        return
    got = paths.to_fs_path("/biota/aves/x.ORF", "D:/master")
    assert Path(got) == Path("D:/master/biota/aves/x.ORF")
