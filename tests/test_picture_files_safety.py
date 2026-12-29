"""One JPG of a picture deleted and put back: what must stay true around it."""
import shutil

import pytest

from db import master_mutate as mm
from engine.picture_files import best_jpg
from test_master_move_jpg import _species, master  # noqa: F401  (fixture)

FUSCUS = "biota/aves/laridae/larus fuscus"


@pytest.fixture
def three(master):
    """p2 with three JPGs: p2.jpg (1200x800, used), and two smaller ones."""
    root, db = master
    for name in ("p2_DxO.jpg", "p2-JPG-1.jpg"):
        shutil.copy(root / FUSCUS / "p2.jpg", root / FUSCUS / name)
        row = dict(db.files_for_upns(["p2"])["p2.jpg"])
        row.update({"File:FileName": name, "ImageSize": "100x100",
                    "WindowsFileName": str(root / FUSCUS / name)})
        assert db.apply_add_file("p2", row)
    return root, db


def _agree(root, db, upn="p2", folder=FUSCUS):
    listed = set(db.picture(upn)["Files"])
    rows = set(db.files_for_upns([upn]))
    disk = {f.name for f in (root / folder).iterdir() if f.name.startswith(upn)}
    assert listed == rows == disk
    return listed


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_two_deletes_restored_in_either_order(three, order):
    root, db = three
    batches = [mm.delete_jpg(db, root, "p2", n)["batch"]
               for n in ("p2_DxO.jpg", "p2-JPG-1.jpg")]
    for i in order:
        mm.undo_delete(db, root, batches[i])
        _agree(root, db)
    assert _agree(root, db) == {"p2.nef", "p2.jpg", "p2_DxO.jpg", "p2-JPG-1.jpg"}


def test_restore_keeps_the_colour_given_since(three):
    root, db = three
    batch = mm.delete_jpg(db, root, "p2", "p2_DxO.jpg")["batch"]
    db.apply_rating("p2", label="Red", rate=9, file_updates={})
    mm.undo_delete(db, root, batch)
    assert (db.picture("p2")["Label"], int(db.picture("p2")["Rate"])) == ("Red", 9)


def test_restore_of_the_used_jpg_is_used_again_everywhere(three):
    root, db = three
    mm.delete_picture(db, root, "p1", allow_jpg=True)          # p2 now leads the species
    batch = mm.delete_jpg(db, root, "p2", "p2.jpg")["batch"]
    assert _species(db, "larus fuscus")["BestJPG"] == "p2_DxO.jpg"
    mm.undo_delete(db, root, batch)
    assert db.picture("p2")["BestJPG"] == "p2.jpg"
    assert _species(db, "larus fuscus")["BestJPG"] == "p2.jpg"
    assert _species(db, "larus fuscus")["JPGmap"] == ["p2.jpg"]


def test_restore_brings_your_choice_back(three):
    root, db = three
    db.apply_pin_jpg("p2", "p2-JPG-1.jpg")
    batch = mm.delete_jpg(db, root, "p2", "p2-JPG-1.jpg")["batch"]
    assert db.picture("p2")["BestJPG"] == "p2.jpg"
    mm.undo_delete(db, root, batch)
    assert db.picture("p2")["BestJPGPinned"] == db.picture("p2")["BestJPG"] == "p2-JPG-1.jpg"
    assert "p2-JPG-1.jpg" in _species(db, "larus fuscus")["JPGmap"]
    assert "p2.jpg" not in _species(db, "larus fuscus")["JPGmap"]


def test_restore_never_overwrites(three):
    root, db = three
    batch = mm.delete_jpg(db, root, "p2", "p2_DxO.jpg")["batch"]
    (root / FUSCUS / "p2_DxO.jpg").write_bytes(b"a newer export")
    with pytest.raises(mm.MasterMutateError):
        mm.undo_delete(db, root, batch)
    assert (root / FUSCUS / "p2_DxO.jpg").read_bytes() == b"a newer export"


def test_restore_follows_a_picture_that_moved(three, monkeypatch):
    root, db = three
    monkeypatch.setattr(mm, "_write_keyword", lambda *a, **k: [])
    monkeypatch.setattr(mm, "fix_lightroom_keywords", lambda *a, **k: ([], []))
    batch = mm.delete_jpg(db, root, "p2", "p2_DxO.jpg")["batch"]
    mm.move_picture_to_species(db, root, "p2", {
        "sci": "sterna hirundo", "target_path": "biota/aves/sternidae/sterna hirundo"})
    mm.undo_delete(db, root, batch)
    assert "p2_DxO.jpg" in _agree(root, db, folder="biota/aves/sternidae/sterna hirundo")
    assert db.picture("p2")["WetSoortNaam"] == "sterna hirundo"


def test_a_file_that_cannot_move_changes_nothing(three, monkeypatch):
    root, db = three
    before = db.picture("p2")

    def locked(*_a):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(mm, "_move_to_trash", locked)
    with pytest.raises(mm.MasterMutateError, match="Nothing was deleted"):
        mm.delete_jpg(db, root, "p2", "p2.jpg")
    _agree(root, db)
    after = db.picture("p2")
    assert (after["BestJPG"], after["JPGSize"]) == (before["BestJPG"], before["JPGSize"])
    assert _species(db, "larus fuscus")["JPGmap"] == ["p1.jpg", "p2.jpg"]


def test_one_trashed_jpg_is_not_a_deleted_picture(tmp_path):
    from engine.work_restore import _trashed_pictures
    day = tmp_path / "2026-03-19"
    day.mkdir()
    (day / "N1.ORF").touch()
    (day / "N2.xmp").touch()                              # only a sidecar left behind
    for upn, name in (("n1", "N1_DxO.jpg"), ("n2", "N2.ORF")):
        d = tmp_path / ".trash" / day.name / upn
        d.mkdir(parents=True)
        (d / name).touch()
    assert _trashed_pictures(day) == {"n2"}


def test_one_rule_whatever_the_order():
    names = ["N1.jpg", "N1_DxO.jpg", "N1_DxO-1.jpg", "N1_DxO_2-small.jpg", "N1.ORF"]
    assert best_jpg(names) == best_jpg(reversed(names)) == "N1_DxO.jpg"
    assert best_jpg(["N1.jpg", "N1-JPG-1.jpg"]) == "N1-JPG-1.jpg"
    assert best_jpg(["N1-small.jpg", "N1.ORF"]) == ""


def test_two_changes_in_one_millisecond_get_their_own_batch(monkeypatch):
    """A fast Mac deleted and moved within one millisecond: both got the same
    batch, and undoing the delete tried to put back the move's files too."""
    monkeypatch.setattr(mm.time, "time", lambda: 1798552043.367)
    ids = [mm._new_batch("2026-12-29") for _ in range(3)]
    assert len(set(ids)) == 3
    assert all(i.startswith("2026-12-29_") for i in ids)
