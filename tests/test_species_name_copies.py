"""The Dutch and English names copied onto the master's pictures and species
rows follow the species list (engine.species_name_copies,
MasterDB.apply_species_names) — through the journal and the checkpoint, so
the CSVs on disk change; only the name columns; never blanked."""
import csv

import pytest

from db import master_db as mdb
from engine import species_name_copies as snc
from engine.csv_columns import DATA_FILE_FIELDS, PICTURE_FIELDS, SPECIES_FIELDS

GIR = "biota/mammalia/giraffidae/giraffa giraffa"


def _write(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


@pytest.fixture
def master(tmp_path, monkeypatch):
    root = tmp_path / "master"
    act = root / "metadata" / "active"
    pics = [
        {"UniquePictureName": "g1", "Files": "['g1.ORF']", "WetSoortNaam": "giraffa giraffa", "NLSoortNaam": "",
         "EngSoortNaam": "southern giraffe", "TargetPath": GIR, "Rate": 3,
         "malefemale": "female"},
        {"UniquePictureName": "g2", "Files": "['g2.ORF']", "WetSoortNaam": "giraffa giraffa", "NLSoortNaam": "",
         "EngSoortNaam": "southern giraffe", "TargetPath": GIR, "Rate": 4},
        {"UniquePictureName": "t1", "Files": "['t1.ORF']", "WetSoortNaam": "pyrocephalus rubinus",
         "NLSoortNaam": "rode tiran", "EngSoortNaam": "vermilion flycatcher",
         "TargetPath": "biota/aves/tyrannidae/pyrocephalus rubinus", "Rate": 2},
        # the list has no Dutch name for this one: its picture keeps its own
        {"UniquePictureName": "x1", "Files": "['x1.ORF']", "WetSoortNaam": "okapia johnstoni",
         "NLSoortNaam": "okapi", "EngSoortNaam": "okapi", "TargetPath": "biota/x", "Rate": 1},
    ]
    _write(act / "data_pictures.csv", PICTURE_FIELDS, pics)
    _write(act / "data_files.csv", DATA_FILE_FIELDS, [])
    _write(act / "species.csv", SPECIES_FIELDS, [
        {"Level": "Level.SPECIES", "ScientificName": "giraffa giraffa", "DutchName": "",
         "EnglishName": "southern giraffe", "iPictureCollectionCount": 2},
        {"Level": "Level.SPECIES", "ScientificName": "pyrocephalus rubinus",
         "DutchName": "rode tiran", "EnglishName": "vermilion flycatcher",
         "iPictureCollectionCount": 1}])
    _write(act / "speciescollection.csv",
           ["Level", "ScientificName", "DutchName", "EnglishName", "Up", "Leaves"], [
               {"Level": "Level.SPECIES", "ScientificName": "giraffa giraffa",
                "DutchName": "zuidelijk giraffe", "EnglishName": "southern giraffe"},
               {"Level": "Level.SPECIES", "ScientificName": "pyrocephalus rubinus",
                "DutchName": "scharlaken tiran", "EnglishName": "vermilion flycatcher"},
               {"Level": "Level.SPECIES", "ScientificName": "okapia johnstoni",
                "DutchName": "", "EnglishName": "okapi"}])

    class _NoWorker:
        def notify(self):
            pass
    monkeypatch.setattr(mdb.MasterCheckpointWorker, "get",
                        classmethod(lambda cls, r: _NoWorker()))
    db = mdb.MasterDB(str(root))
    db.ensure_fresh()
    yield root, db
    db.close()


def test_plan_finds_only_what_differs(master):
    root, db = master
    p = snc.plan(db, root)
    assert p["pictures"] == {"g1": {"NLSoortNaam": "zuidelijk giraffe"},
                             "g2": {"NLSoortNaam": "zuidelijk giraffe"},
                             "t1": {"NLSoortNaam": "scharlaken tiran"}}
    assert p["species"] == {"giraffa giraffa": {"DutchName": "zuidelijk giraffe"},
                            "pyrocephalus rubinus": {"DutchName": "scharlaken tiran"}}
    assert ("giraffa giraffa", "NLSoortNaam", "", "zuidelijk giraffe", 2) in p["changes"]
    only = snc.plan(db, root, only={"Giraffa giraffa"})
    assert set(only["pictures"]) == {"g1", "g2"} and set(only["species"]) == {"giraffa giraffa"}


def test_apply_reaches_the_csvs_and_touches_nothing_else(master):
    root, db = master
    act = root / "metadata" / "active"
    before = {r["UniquePictureName"]: r for r in _read(act / "data_pictures.csv")}
    assert snc.apply(db, snc.plan(db, root)) == (3, 2)
    db.checkpoint()
    after = {r["UniquePictureName"]: r for r in _read(act / "data_pictures.csv")}
    assert after["g1"]["NLSoortNaam"] == "zuidelijk giraffe"
    assert after["t1"]["NLSoortNaam"] == "scharlaken tiran"
    assert after["x1"]["NLSoortNaam"] == "okapi"                  # never blanked
    for upn in before:                                            # only the name changed
        for col, v in before[upn].items():
            if col != "NLSoortNaam":
                assert after[upn][col] == v, (upn, col)
    sp = {r["ScientificName"]: r for r in _read(act / "species.csv")}
    assert sp["giraffa giraffa"]["DutchName"] == "zuidelijk giraffe"
    assert sp["giraffa giraffa"]["iPictureCollectionCount"] == "2"
    assert snc.plan(db, root)["changes"] == []                    # nothing left


def test_only_the_name_columns_can_be_written(master):
    root, db = master
    assert db.apply_species_names({"g1": {"WetSoortNaam": "okapia johnstoni"}},
                                  {"giraffa giraffa": {"iPictureCollectionCount": 99}}) == (0, 0)
    assert db.apply_species_names({"nope": {"NLSoortNaam": "x"}}, {}) == (0, 0)
