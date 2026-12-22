"""A picture outside its list's folder is stored "../…", so a trip works on
the Mac and on Windows alike (22 Dec 2026)."""

import csv
import os
import sys
from pathlib import Path

import pytest

from utils.paths import relative_beyond_root, to_fs_path, to_relative, is_beyond_root
from engine.handling import relativize_path
from engine.csv_columns import COLUMN_NAMES

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import svr_relativize_trip_paths as tool  # noqa: E402

TRIP_W = r"K:\SpeciesViewerData\Trips\madagascardb"
PIC_W = r"K:\SpeciesViewerData\CurrentPictures\2026\2026 Madagascar\2026-10-30\a.xmp"
TRIP_M = "/Volumes/T7 Shield/SpeciesViewerData/Trips/madagascardb"
PIC_M = "/Volumes/T7 Shield/SpeciesViewerData/CurrentPictures/2026/2026 Madagascar/2026-10-30/a.xmp"
WANT = "../../CurrentPictures/2026/2026 Madagascar/2026-10-30/a.xmp"


def test_windows_same_drive():
    assert relative_beyond_root(PIC_W, TRIP_W) == WANT
    assert relativize_path(PIC_W, TRIP_W) == WANT


def test_mac_same_volume():
    assert relative_beyond_root(PIC_M, TRIP_M) == WANT
    assert relativize_path(PIC_M, TRIP_M) == WANT


def test_both_computers_store_the_same_text():
    assert relativize_path(PIC_W, TRIP_W) == relativize_path(PIC_M, TRIP_M)


def test_case_of_shared_folders_does_not_matter():
    assert relative_beyond_root(PIC_W.replace("SpeciesViewerData", "speciesviewerdata"),
                                TRIP_W) == WANT


@pytest.mark.parametrize("path,root", [
    (r"D:\CurrentPictures\x.jpg", TRIP_W),                             # other drive
    ("/Volumes/Other/SpeciesViewerData/x.jpg", TRIP_M),                # other volume
    ("/Users/me/x.jpg", TRIP_M),                                       # system disk vs T7
    (PIC_M, TRIP_W),                                                   # Mac path, Windows root
    ("/2026-10-30/a.xmp", r"K:\SpeciesViewerData\CurrentPictures\2026\X"),  # already relative
    ("/biota/aves/a.jpg", "/Users/me/master"),                         # already relative
    ("", TRIP_W),
])
def test_left_alone(path, root):
    assert relative_beyond_root(path, root) == path


def test_inside_root_stays_slash_form():
    assert to_relative(TRIP_W + r"\biota\aves\a.jpg", TRIP_W) == "/biota/aves/a.jpg"


def test_read_back(tmp_path):
    trip = tmp_path / "Data" / "Trips" / "t"
    pic = tmp_path / "Data" / "CurrentPictures" / "2026" / "a.jpg"
    stored = relativize_path(str(pic), str(trip))
    assert stored == "../../CurrentPictures/2026/a.jpg"
    assert is_beyond_root(stored)
    assert to_fs_path(stored, str(trip)) == Path(os.path.normpath(pic))


# ── a list that is read and saved again stays relative ────────────────────
def _write_list(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(COLUMN_NAMES.values()), delimiter=";",
                           restval="")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _read_list(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def _layout(tmp_path):
    trip = tmp_path / "Data" / "Trips" / "tdb"
    (trip / "biota" / "aves").mkdir(parents=True)
    (trip / "trip.ini").write_text("[trip_config]\ntrip_name = t\n", encoding="utf-8")
    day = tmp_path / "Data" / "CurrentPictures" / "2026" / "T" / "2026-10-30"
    day.mkdir(parents=True)
    (day / "a.xmp").write_text("x")
    (trip / "biota" / "aves" / "b.jpg").write_text("x")
    return trip, day


def test_saving_keeps_beyond_root_rows_relative(tmp_path):
    from engine.filecsv import Files
    trip, day = _layout(tmp_path)
    active = trip / "metadata" / "active" / "data_files.csv"
    _write_list(active, [
        {"File:FileName": "a.xmp", "File:Directory": "../../CurrentPictures/2026/T/2026-10-30",
         "WindowsFileName": "../../CurrentPictures/2026/T/2026-10-30/a.xmp",
         "EXIF:DateTimeOriginal": ""},
        {"File:FileName": "b.jpg", "File:Directory": "/biota/aves",
         "WindowsFileName": "/biota/aves/b.jpg", "EXIF:DateTimeOriginal": ""}])
    f = Files(None)
    f.read_file(str(active))
    assert Path(f.files_dict["a.xmp"]["WindowsFileName"]) == day / "a.xmp"
    f.write_project_files()
    rows = {r["File:FileName"]: r for r in _read_list(active)}
    assert rows["a.xmp"]["WindowsFileName"] == "../../CurrentPictures/2026/T/2026-10-30/a.xmp"
    assert rows["b.jpg"]["WindowsFileName"] == "/biota/aves/b.jpg"


# ── the conversion tool ───────────────────────────────────────────────────
def _other_computer(path: Path) -> str:
    """How the other computer wrote `path` (on the same drive, named its way)."""
    rel = path.relative_to(path.parents[len(path.parents) - 2])   # below the drive
    tail = "/".join(rel.parts[rel.parts.index("Data"):])
    return ("/Volumes/T7 Shield/" + tail) if os.name == "nt" else ("K:\\" + tail.replace("/", "\\"))


def test_tool_dry_run_then_apply(tmp_path):
    trip, day = _layout(tmp_path)
    active = trip / "metadata" / "active" / "data_files.csv"
    _write_list(active, [
        {"File:FileName": "a.xmp", "File:Directory": str(day),
         "WindowsFileName": str(day / "a.xmp")},
        {"File:FileName": "a2.xmp", "File:Directory": _other_computer(day),
         "WindowsFileName": _other_computer(day / "a.xmp")},
        {"File:FileName": "gone.xmp", "File:Directory": _other_computer(day / "nope"),
         "WindowsFileName": _other_computer(day / "nope" / "gone.xmp")},
        {"File:FileName": "b.jpg", "File:Directory": "/biota/aves",
         "WindowsFileName": "/biota/aves/b.jpg"}])
    before = active.read_bytes()

    tool.main([str(trip)])                                   # dry run
    assert active.read_bytes() == before

    tool.main([str(trip), "--apply"])
    rows = {r["File:FileName"]: r for r in _read_list(active)}
    rel = "../../CurrentPictures/2026/T/2026-10-30"
    assert rows["a.xmp"]["File:Directory"] == rel
    assert rows["a.xmp"]["WindowsFileName"] == rel + "/a.xmp"
    assert rows["a2.xmp"]["WindowsFileName"] == rel + "/a.xmp"     # translated
    assert rows["gone.xmp"]["WindowsFileName"] == _other_computer(day / "nope" / "gone.xmp")
    assert rows["b.jpg"]["WindowsFileName"] == "/biota/aves/b.jpg"
    backups = list((trip / "metadata").glob("backup-relative-*/active/data_files.csv"))
    assert len(backups) == 1 and backups[0].read_bytes() == before

    tool.main([str(trip), "--apply"])                        # second run: nothing to do
    assert len(list((trip / "metadata").glob("backup-relative-*"))) == 1
