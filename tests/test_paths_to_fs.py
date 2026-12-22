"""utils.paths.to_fs_path: a stored path read back on this machine.

The trap (2026-12-02, first runs on a Mac): a root-relative value is stored with
a leading '/', and so is a full macOS/Linux path. A full path that already lies
under the root must come back unchanged, not glued onto the root a second time.
"""
import os
from pathlib import Path

from utils import paths
from utils.paths import to_fs_path

ROOT = "/Users/me/svdata/master"


def test_relative_value_is_joined_onto_the_root():
    assert to_fs_path("/biota/aves/p1.jpg", ROOT) == Path(ROOT) / "biota/aves/p1.jpg"
    assert to_fs_path("biota/aves/p1.jpg", ROOT) == Path(ROOT) / "biota/aves/p1.jpg"


def test_backslash_relative_value_is_joined_onto_the_root():
    assert to_fs_path("\\biota\\aves\\p1.jpg", ROOT) == Path(ROOT) / "biota/aves/p1.jpg"


def test_full_path_under_the_root_is_not_doubled():
    full = ROOT + "/biota/aves/p1.jpg"
    assert to_fs_path(full, ROOT) == Path(full)
    assert to_fs_path(ROOT, ROOT) == Path(ROOT)


def test_root_given_with_a_trailing_slash():
    full = ROOT + "/biota/aves/p1.jpg"
    assert to_fs_path(full, ROOT + "/") == Path(full)


def test_a_folder_that_only_starts_like_the_root_is_still_relative(monkeypatch):
    # "/Users/me/svdata/master2/…" is not under ".../master"
    odd = "/Users/me/svdata/master2/p1.jpg"
    monkeypatch.setattr(paths, "_top_is_system", lambda top, root: False)
    assert to_fs_path(odd, ROOT) == Path(ROOT) / odd.lstrip("/")


def test_a_full_path_elsewhere_on_a_mac_is_kept(monkeypatch):
    # "/Users" is a folder of the computer, not of the root (2026-12-20)
    if os.name == "nt":
        return                              # there a full path has a drive letter
    odd = "/Users/me/svdata/master2/p1.jpg"
    monkeypatch.setattr(paths, "_top_is_system", lambda top, root: top == "Users")
    assert to_fs_path(odd, ROOT) == Path(odd)


def test_windows_absolute_is_kept():
    assert str(to_fs_path("D:\\naturedb\\biota\\p1.jpg", ROOT)).endswith("p1.jpg")
    assert "naturedb" in str(to_fs_path("D:\\naturedb\\biota\\p1.jpg", ROOT))
    assert not str(to_fs_path("D:\\naturedb\\biota\\p1.jpg", ROOT)).startswith(ROOT)


def test_full_path_under_a_resolved_root(tmp_path):
    """macOS: /var is a link to /private/var. A row written with the resolved
    form must still be recognised when the root is given the short way."""
    real = tmp_path.resolve()
    full = str(real / "biota" / "p1.jpg")
    assert to_fs_path(full, str(tmp_path)) == Path(full)


def test_relativize_path_knows_mac_and_windows_paths():
    from engine.handling import relativize_path, resolve_path
    pics = "/Users/me/svdata/CurrentPictures/2025/2025 Gambia"
    day = pics + "/2025-02-24"
    assert relativize_path(day, pics) == "/2025-02-24"
    assert relativize_path("/2025-02-24", pics) == "/2025-02-24"      # already relative
    # Beside the root on the same disk: "../" steps (22 Dec 2026); another volume: full.
    assert relativize_path("/Users/me/other/x", pics) == "../../../../other/x"
    assert relativize_path("/Volumes/T7/x", pics) == "/Volumes/T7/x"
    assert relativize_path("", pics) == ""
    assert relativize_path("D:\\Pics\\trip\\day", "D:/Pics/trip") == "/day"
    assert Path(resolve_path(relativize_path(day, pics), pics)) == Path(day)
