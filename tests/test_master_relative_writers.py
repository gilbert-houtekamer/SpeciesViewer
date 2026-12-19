"""Master file paths: the WRITERS (docs/plans/master_relative_paths_plan.md, step 2).

THE RULE: a repository file list is written in the form it is already in. Full stays full,
relative ("/biota/…") stays relative, a new empty list starts relative. Only the conversion
tool switches a full list — the master lives in Dropbox, and an older SpeciesViewer on
another machine must never meet relative rows it cannot read.
"""
import csv
from pathlib import Path

from db import master_mutate as mm
from engine.csv_columns import COLUMN_NAMES, DATA_FILE_FIELDS
from engine.handling import file_list_is_relative
from utils.paths import relative_to_root

from test_master_move_jpg import master, PICTURES, FUSCUS  # noqa: F401  (fixture)


def _rows(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def _make_relative(root: Path):
    """Turn the fixture master's file list relative, as the conversion tool will."""
    f = root / "metadata" / "active" / "data_files.csv"
    rows = _rows(f)
    for r in rows:
        for col in ("WindowsFileName", "File:Directory"):
            r[col] = relative_to_root(r[col], root)
    with open(f, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=DATA_FILE_FIELDS, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return f


# ── the helpers ───────────────────────────────────────────────────────────────

def test_relative_to_root():
    root = "E:/Dropbox/naturedb"
    assert relative_to_root("E:/Dropbox/naturedb/biota/aves/a.ORF", root) == "/biota/aves/a.ORF"
    assert relative_to_root("e:\\dropbox\\NATUREDB\\biota\\aves", root) == "/biota/aves"
    assert relative_to_root("E:/Dropbox/naturedb", root) == "/"
    assert relative_to_root("D:/CurrentPictures/2025/a.ORF", root) == "D:/CurrentPictures/2025/a.ORF"
    assert relative_to_root("E:/Dropbox/naturedb2/biota/a.ORF", root) == "E:/Dropbox/naturedb2/biota/a.ORF"
    assert relative_to_root("/biota/aves/a.ORF", root) == "/biota/aves/a.ORF"   # already relative
    mac = "/Users/me/svdata/master"
    assert relative_to_root("/Users/me/svdata/master/biota/a.ORF", mac) == "/biota/a.ORF"
    assert relative_to_root("", root) == ""


def test_file_list_is_relative(tmp_path):
    root = tmp_path / "naturedb"
    (root / "biota").mkdir(parents=True)
    f = root / "metadata" / "active" / "data_files.csv"
    assert file_list_is_relative(f, root)                       # no file yet: new = relative
    f.parent.mkdir(parents=True)
    f.write_text(";".join(COLUMN_NAMES.values()) + "\n", encoding="utf-8")
    assert file_list_is_relative(f, root)                       # header only: relative
    hdr = list(COLUMN_NAMES.values())

    def one(wfn):
        with open(f, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=hdr, delimiter=";", restval="")
            w.writeheader()
            w.writerow({"File:FileName": "a.ORF", "WindowsFileName": wfn})
    one("/biota/aves/a.ORF")
    assert file_list_is_relative(f, root)
    one(str(root / "biota" / "aves" / "a.ORF"))
    assert not file_list_is_relative(f, root)
    one("E:/Dropbox/naturedb/biota/aves/a.ORF")                 # full, another machine's drive
    assert not file_list_is_relative(f, root)


# ── the master cache's write-back (all master edits go through it) ────────────

def test_full_master_stays_full_after_a_move(master):
    root, db = master
    target = next(t for t in mm.collection_species_targets(db, root))
    mm.move_picture_to_species(db, root, "p1", target)
    db.checkpoint()
    rows = _rows(root / "metadata" / "active" / "data_files.csv")
    assert rows and all(Path(r["WindowsFileName"]).is_absolute() for r in rows)


def test_relative_master_stays_relative_after_a_move(master):
    root, db = master
    _make_relative(root)
    db.rebuild()
    target = next(t for t in mm.collection_species_targets(db, root))
    mm.move_picture_to_species(db, root, "p1", target)
    db.checkpoint()
    rows = _rows(root / "metadata" / "active" / "data_files.csv")
    assert rows and all(r["WindowsFileName"].startswith("/biota/") for r in rows), \
        [r["WindowsFileName"] for r in rows if not r["WindowsFileName"].startswith("/biota/")]
    moved = [r for r in rows if r["UniquePictureName"] == "p1"]
    assert moved and all(FUSCUS not in r["File:Directory"] for r in moved)
    for r in rows:                                    # and every row finds its file
        assert (root / r["WindowsFileName"].lstrip("/")).exists(), r["WindowsFileName"]


# ── Freeze: the frozen list Commit copies onto the master ─────────────────────

class _FakeProject:
    """Just enough of MyProject for sv6Freeze.AppendChangedFileData."""
    def __init__(self, repo, files):
        self._repo = repo
        self.files_dict = {f["File:FileName"]: f for f in files}
        self.UniquePictureName_dict = {}

        class _Sp:
            species_dict = {}
        self.sp = _Sp()

    def getRepositoryPath(self):
        return str(self._repo)

    def getMetaDir(self):
        return str(self._repo / "metadata") + "/"

    def ReviewFrozen(self):
        return str(self._repo / "metadata" / "review" / "frozen")

    def isMasterRepository(self):
        return True


def _freeze_rows(tmp_path, active_rows):
    from batch.sv6Freeze import AppendChangedFileData
    repo = tmp_path / "naturedb"
    (repo / "biota" / "aves").mkdir(parents=True)
    hdr = list(COLUMN_NAMES.values())
    active = repo / "metadata" / "active" / "data_files.csv"
    active.parent.mkdir(parents=True)
    with open(active, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=hdr, delimiter=";", restval="")
        w.writeheader()
        w.writerows(active_rows)
    # In memory every path is full (the readers resolve); one file is outside.
    files = [{"File:FileName": "a.ORF", "UniquePictureName": "a",
              "File:Directory": str(repo / "biota" / "aves"),
              "WindowsFileName": str(repo / "biota" / "aves" / "a.ORF")},
             {"File:FileName": "x.ORF", "UniquePictureName": "x",
              "File:Directory": "D:/CurrentPictures/2025/day",
              "WindowsFileName": "D:/CurrentPictures/2025/day/x.ORF"}]
    mp = _FakeProject(repo, files)
    AppendChangedFileData(mp, firstNewFile=len(files))      # all existing rows
    return {r["File:FileName"]: r for r in _rows(Path(mp.ReviewFrozen()) / "frozen_data_files.csv")}


def test_freeze_keeps_a_relative_list_relative(tmp_path):
    out = _freeze_rows(tmp_path, [{"File:FileName": "a.ORF",
                                   "WindowsFileName": "/biota/aves/a.ORF",
                                   "File:Directory": "/biota/aves"}])
    assert out["a.ORF"]["WindowsFileName"] == "/biota/aves/a.ORF"
    assert out["a.ORF"]["File:Directory"] == "/biota/aves"
    assert out["x.ORF"]["WindowsFileName"] == "D:/CurrentPictures/2025/day/x.ORF"  # outside: full


def test_freeze_keeps_a_full_list_full(tmp_path):
    full = str(tmp_path / "naturedb" / "biota" / "aves" / "a.ORF")
    out = _freeze_rows(tmp_path, [{"File:FileName": "a.ORF", "WindowsFileName": full,
                                   "File:Directory": str(Path(full).parent)}])
    assert Path(out["a.ORF"]["WindowsFileName"]) == Path(full)


def test_freeze_into_a_new_master_writes_relative(tmp_path):
    out = _freeze_rows(tmp_path, [])                         # empty list: a new master
    assert out["a.ORF"]["WindowsFileName"] == "/biota/aves/a.ORF"


# ── Refresh Master Database: a repointed row ──────────────────────────────────

def test_heal_repoints_in_the_lists_form(tmp_path):
    from engine.admin_rebuild import plan_rebuild, execute_heal
    root = tmp_path / "naturedb"
    real = root / "biota" / "aves" / "new" / "e.ORF"        # moved by hand
    real.parent.mkdir(parents=True)
    real.write_bytes(b"x")
    hdr = list(COLUMN_NAMES.values())
    f = root / "metadata" / "active" / "data_files.csv"
    f.parent.mkdir(parents=True)
    with open(f, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=hdr, delimiter=";", restval="")
        w.writeheader()
        w.writerow({"File:FileName": "e.ORF", "UniquePictureName": "e",
                    "WindowsFileName": "/biota/aves/old/e.ORF", "File:Directory": "/biota/aves/old"})
    (root / "biota" / "aves" / "old").mkdir(parents=True)
    with open(root / "metadata" / "active" / "data_pictures.csv", "w", encoding="utf-8") as fh:
        fh.write("UniquePictureName;WetSoortNaam;Files;TargetPath\ne;new;['e.ORF'];biota/aves/new/\n")
    plan = plan_rebuild(str(root))
    assert plan["repoint"] == 1, plan
    res = execute_heal(str(root), do_remove=False, do_species=False)
    assert res["repointed"] == 1, res
    row = _rows(f)[0]
    assert row["WindowsFileName"] == "/biota/aves/new/e.ORF"
    assert row["File:Directory"] == "/biota/aves/new"
