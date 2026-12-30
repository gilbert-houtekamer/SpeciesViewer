"""A chosen JPG that is gone from the master: Check the Master ▸ Repair… and what
Refresh ▸ Apply leaves behind (GH, 30 Dec 2026: a warning with no way to fix it)."""
import csv
import json
from pathlib import Path

import pytest

from db import master_db as mdb, master_health as mh
from test_master_move_jpg import FUSCUS, master  # noqa: F401  (fixture)


def _edit_csv(root, name, change):
    """change(row) for every row; a row it returns False for goes."""
    path = root / "metadata" / "active" / name
    with open(path, encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh, delimiter=";")
        fields, rows = rd.fieldnames, list(rd)
    rows = [r for r in rows if change(r) is not False]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, delimiter=";")
        w.writeheader()
        w.writerows(rows)


@pytest.fixture
def lost(master, monkeypatch, request):  # noqa: F811
    """p1's chosen (and pinned) JPG has no file row any more; an older one is left —
    or, with a parameter, none at all."""
    root = master[0]
    none_left = hasattr(request, "param")

    def picture(r):
        if r["UniquePictureName"] == "p1":
            r["BestJPG"] = r["BestJPGPinned"] = "p1-JPG-2.jpg"
            if none_left:
                r["Files"] = "['p1.nef', 'p1.xmp', 'p1.mov']"

    def species(r):
        if r["BestUPN"] == "p1":
            r["BestJPG"] = "p1-JPG-2.jpg"
        if r["ScientificName"] == "larus fuscus":
            r["JPGmap"] = "['p1-JPG-2.jpg', 'p2.jpg']"
    _edit_csv(root, "data_pictures.csv", picture)
    _edit_csv(root, "species.csv", species)
    if none_left:
        _edit_csv(root, "data_files.csv", lambda r: not (
            r["UniquePictureName"] == "p1" and r["WindowsExtension"] == "jpg"))
    db = mdb.MasterDB(root)

    class Worker:                       # writes the CSVs at flush(), as the real one
        def notify(self):
            pass

        def flush(self):
            return db.checkpoint()
    monkeypatch.setattr(mdb.MasterCheckpointWorker, "get", classmethod(lambda cls, r: Worker()))
    db.rebuild()
    yield db, str(root)
    db.close()


def _one(db, sql):
    return tuple(db._connect().execute(sql).fetchone())


def _jpg_counts(db):
    return [tuple(r) for r in db._connect().execute(
        'SELECT "ScientificName","iPicturesWithJPGsCollection" FROM species ORDER BY 1')]


def test_the_picture_gets_its_other_jpg_and_the_page_follows(lost):
    db, root = lost
    before = _jpg_counts(db)
    assert [(x["upn"], x["instead"], x["on_disk"]) for x in mh.lost_jpgs(db, root)] \
        == [("p1", "p1.jpg", False)]
    r = mh.repair_lost_jpgs(root)
    assert len(r["pictures"]) == 1 and r["kept"] == []
    assert _one(db, 'SELECT "BestJPG","BestJPGPinned" FROM pictures '
                    'WHERE "UniquePictureName"="p1"') == ("p1.jpg", "")
    assert json.loads(_one(db, 'SELECT "JPGmap" FROM species WHERE '
                               '"ScientificName"="larus fuscus"')[0]) == ["p1.jpg", "p2.jpg"]
    assert _one(db, 'SELECT "BestJPG" FROM species WHERE "ScientificName"="aves"') == ("p1.jpg",)
    assert _jpg_counts(db) == before
    assert mh.lost_jpgs(db, root) == [] and mh._species_with_lost_jpgs(db) == []
    active = Path(root) / "metadata" / "active"     # and it reached the lists themselves
    for name in ("data_pictures.csv", "species.csv"):
        assert "JPG-2" not in (active / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("lost", ["no other JPG"], indirect=True)
def test_without_another_jpg_the_counters_are_not_lowered_twice(lost):
    db, root = lost
    before = _jpg_counts(db)
    assert mh.repair_lost_jpgs(root)["pictures"][0]["instead"] == ""
    assert _one(db, 'SELECT "BestJPG" FROM pictures WHERE "UniquePictureName"="p1"') == ("",)
    assert _one(db, 'SELECT "BestUPN" FROM species WHERE '
                    '"ScientificName"="larus fuscus"') == ("p2",)
    assert _jpg_counts(db) == before


def test_a_jpg_that_is_on_the_disk_after_all_is_left_alone(lost):
    db, root = lost
    (Path(root) / FUSCUS / "p1-JPG-2.jpg").write_bytes(b"x")
    r = mh.repair_lost_jpgs(root)
    assert r["pictures"] == [] and r["pages"] == 0 and r["kept"][0]["jpg"] == "p1-JPG-2.jpg"
    assert _one(db, 'SELECT "BestJPG" FROM pictures WHERE '
                    '"UniquePictureName"="p1"') == ("p1-JPG-2.jpg",)


def test_nothing_happens_when_the_drive_is_not_attached(lost, monkeypatch):
    db, root = lost
    monkeypatch.setattr("utils.drives.missing_drive", lambda p: "X")
    with pytest.raises(RuntimeError, match="not attached"):
        mh.repair_lost_jpgs(root)
    assert len(mh.lost_jpgs(db, root)) == 1


def test_the_window_offers_repair_only_when_it_can(lost, monkeypatch):
    import gui.check_master as cm
    db, root = lost
    n, _ = cm.check_read_copy(root)
    assert n and cm.check_read_copy.can_repair
    assert "BestJPG" not in cm.check_read_copy.details and "JPGmap" not in cm.check_read_copy.details
    mh.repair_lost_jpgs(root)
    cm.check_read_copy(root)
    assert not cm.check_read_copy.can_repair
