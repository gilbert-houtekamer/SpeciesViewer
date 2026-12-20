"""master_commits: merged trips are recorded relative to CurrentPictures, and
old full-path rows still match (and turn relative on the next write)."""
import os

from engine import master_commits as mc


def _write_old(master, rows):
    os.makedirs(os.path.join(master, "admin"), exist_ok=True)
    with open(mc.commits_path(master), "w", encoding="utf-8", newline="") as f:
        f.write("picture_directory;committed_at\n")
        for p, t in rows:
            f.write(f"{p};{t}\n")


def test_record_is_relative_and_found(tmp_path):
    master, pics = str(tmp_path / "master"), str(tmp_path / "CurrentPictures")
    trip = os.path.join(pics, "2026", "Brazil")
    assert mc.record(master, trip, pics, "2026-12-20 10:00:00")
    assert mc.read_rows(master)[0]["picture_directory"] == "2026/Brazil"
    assert mc.committed_at(master, trip, pics) == "2026-12-20 10:00:00"


def test_moved_pictures_folder_still_matches(tmp_path):
    master = str(tmp_path / "master")
    old_pics = str(tmp_path / "old" / "CurrentPictures")
    new_pics = str(tmp_path / "new" / "CurrentPictures")
    mc.record(master, os.path.join(old_pics, "2024", "Costa Rica"), old_pics, "t1")
    # the same master opened where CurrentPictures lives elsewhere
    assert mc.committed_at(master, os.path.join(new_pics, "2024", "costa rica"), new_pics) == "t1"
    assert mc.committed_at(master, os.path.join(new_pics, "2025", "Gambia"), new_pics) is None


def test_old_full_rows_match_and_become_relative(tmp_path):
    master, pics = str(tmp_path / "master"), str(tmp_path / "CurrentPictures")
    old_row = os.path.join(pics, "2018", "Sri Lanka")
    _write_old(master, [(old_row, "t0")])
    assert mc.committed_at(master, old_row, pics) == "t0"
    mc.record(master, os.path.join(pics, "2026", "Brazil"), pics, "t1")
    stored = sorted(r["picture_directory"] for r in mc.read_rows(master))
    assert stored == ["2018/Sri Lanka", "2026/Brazil"]


def test_record_again_replaces_row(tmp_path):
    master, pics = str(tmp_path / "master"), str(tmp_path / "CurrentPictures")
    trip = os.path.join(pics, "2026", "Brazil")
    mc.record(master, trip, pics, "t1")
    mc.record(master, trip, pics, "t2")
    rows = mc.read_rows(master)
    assert len(rows) == 1 and rows[0]["committed_at"] == "t2"


def test_trip_outside_pictures_keeps_full_path(tmp_path):
    master, pics = str(tmp_path / "master"), str(tmp_path / "CurrentPictures")
    outside = str(tmp_path / "elsewhere" / "Trip")
    mc.record(master, outside, pics, "t1")
    assert os.path.isabs(mc.read_rows(master)[0]["picture_directory"])
    assert mc.committed_at(master, outside, pics) == "t1"


def test_relativize_dry_run_then_apply(tmp_path):
    master, pics = str(tmp_path / "master"), str(tmp_path / "CurrentPictures")
    _write_old(master, [(os.path.join(pics, "2025", "Gambia"), "t0")])
    assert mc.relativize(master, pics) == (1, 1)
    assert os.path.isabs(mc.read_rows(master)[0]["picture_directory"])   # dry run
    mc.relativize(master, pics, apply=True)
    assert mc.read_rows(master)[0]["picture_directory"] == "2025/Gambia"
