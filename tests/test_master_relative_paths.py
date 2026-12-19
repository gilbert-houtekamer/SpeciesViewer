"""Master file paths stored RELATIVE to the master (docs/plans/master_relative_paths_plan.md,
step 1: the readers).

A repository's own metadata/active/data_files.csv may hold "/biota/…" paths, relative to the
repository folder three levels above the file. Every reader must resolve those against the
repository — never against the pictures folder — and keep full (older) rows as they are.
The danger it guards: a relative master row resolved against the pictures folder becomes
"<pictures>/biota/…" in memory, and Freeze writes every master row back from memory.
"""
import csv
import os
from pathlib import Path

from engine.csv_columns import COLUMN_NAMES
from engine.handling import read_file, repository_root_of

HEADER = list(COLUMN_NAMES.values())
REL = "/biota/animalia/chordata/aves/ciconiidae/mycteria ibis"


def _write_files_csv(path: Path, rows: list) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER, delimiter=";", restval="")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return path


def _row(name, directory, wfn=None):
    return {"File:FileName": name, "File:Directory": directory,
            "WindowsFileName": wfn if wfn is not None else f"{directory}/{name}",
            "UniquePictureName": Path(name).stem.lower(),
            "EXIF:DateTimeOriginal": "2025:02:25 10:00:00"}


class _Project:
    """Just enough of MyProject for engine.handling.read_file."""
    def __init__(self, project_path):
        self.files_dict = {}
        self._p = project_path

    def getProjectPath(self):
        return str(self._p)


def test_repository_root_of(tmp_path):
    master = tmp_path / "naturedb"
    assert repository_root_of(master / "metadata" / "active" / "data_files.csv") == master
    assert repository_root_of(master / "Metadata" / "Active" / "data_files.csv") == master
    assert repository_root_of(master / "metadata" / "review" / "2025-02-25" / "data_files.csv") is None
    assert repository_root_of(tmp_path / "data_files.csv") is None


def test_read_file_master_rows_resolve_against_the_master(tmp_path):
    master = tmp_path / "moved" / "naturedb"          # the master, after a move
    pictures_day = tmp_path / "CurrentPictures" / "2025" / "2025 Gambia" / "2025-02-25"
    full = "E:/Dropbox/naturedb/biota/old.ORF"
    csv_path = _write_files_csv(master / "metadata" / "active" / "data_files.csv", [
        _row("2025 Gambia-N2251344.ORF", REL),                         # relative
        _row("old.ORF", "E:/Dropbox/naturedb/biota", full),            # full, older row
    ])
    mp = _Project(pictures_day)
    read_file(mp, str(csv_path))
    rel_row = mp.files_dict["2025 Gambia-N2251344.ORF"]
    expected = master / REL.lstrip("/") / "2025 Gambia-N2251344.ORF"
    assert Path(rel_row["WindowsFileName"]) == expected
    assert Path(rel_row["File:Directory"]) == master / REL.lstrip("/")
    assert "CurrentPictures" not in rel_row["WindowsFileName"]
    assert mp.files_dict["old.ORF"]["WindowsFileName"] == full     # kept as it is


def test_read_file_day_rows_still_resolve_against_the_pictures(tmp_path):
    pictures = tmp_path / "CurrentPictures" / "2025"
    day = pictures / "2025 Gambia" / "2025-02-25"
    trip_repo = tmp_path / "trips" / "gambiadb"
    csv_path = _write_files_csv(
        trip_repo / "metadata" / "review" / "2025-02-25" / "data_files.csv",
        [_row("a.ORF", "/2025 Gambia/2025-02-25")])
    mp = _Project(day.parent)      # project path = the trip's picture folder
    read_file(mp, str(csv_path))
    assert Path(mp.files_dict["a.ORF"]["WindowsFileName"]) == \
        pictures / "2025 Gambia" / "2025-02-25" / "a.ORF"


def test_files_class_round_trip_keeps_relative(tmp_path):
    from engine.filecsv import Files
    master = tmp_path / "naturedb"
    csv_path = _write_files_csv(master / "metadata" / "active" / "data_files.csv",
                                [_row("b.ORF", REL)])
    fi = Files(None)
    fi.read_file(str(csv_path))
    assert Path(fi.files_dict["b.ORF"]["WindowsFileName"]) == \
        master / REL.lstrip("/") / "b.ORF"
    fi.write_project_files()                         # e.g. after a colour change
    with open(csv_path, encoding="utf-8", newline="") as fh:
        row = next(csv.DictReader(fh, delimiter=";"))
    assert row["WindowsFileName"] == f"{REL}/b.ORF"  # written back relative
    assert row["File:Directory"] == REL


def test_master_mutate_abs_path_relative_row(tmp_path):
    from db.master_mutate import _abs_path
    master = tmp_path / "naturedb"
    f = master / REL.lstrip("/") / "c.ORF"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"x")
    # No TargetPath on the picture: only the file row's own path can find it.
    got = _abs_path(master, {}, {"File:FileName": "c.ORF", "WindowsFileName": f"{REL}/c.ORF"})
    assert got == f


def test_trip_delete_scan_index_holds_full_paths(tmp_path, monkeypatch):
    import engine.trip_registry as tr
    from engine import trip_delete_scan as tds
    master = tmp_path / "naturedb"
    _write_files_csv(master / "metadata" / "active" / "data_files.csv", [_row("d.ORF", REL)])
    monkeypatch.setattr(tr, "load_master_index",
                        lambda root: (None, None, {"d"}, None))
    _upns, _names, index = tds.load_master_inventory(str(master))
    assert Path(index["by_name"]["d.orf"]) == master / REL.lstrip("/") / "d.ORF"


def test_admin_rebuild_relative_row_on_disk_is_neither_removed_nor_repointed(tmp_path):
    from engine.admin_rebuild import plan_rebuild
    master = tmp_path / "naturedb"
    f = master / REL.lstrip("/") / "e.ORF"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"x")
    _write_files_csv(master / "metadata" / "active" / "data_files.csv", [_row("e.ORF", REL)])
    with open(master / "metadata" / "active" / "data_pictures.csv", "w", encoding="utf-8") as fh:
        fh.write("UniquePictureName;WetSoortNaam;Files\ne;mycteria ibis;['e.ORF']\n")
    out = tmp_path / "preview"
    res = plan_rebuild(str(master), out_dir=str(out))
    assert res["ok"], res
    assert res["remove"] == 0 and res["repoint"] == 0
