"""Step 5: the master's pictures get their AI measurement (MasterDB.
apply_ai_measurement, tools/svr_ai_measure_master.py): only the AI columns and
Rate change, through the journal and the checkpoint; unknown pictures skipped."""
import csv
import importlib.util
from pathlib import Path

import pytest

from db import master_db as mdb
from engine.csv_columns import DATA_FILE_FIELDS, PICTURE_FIELDS, SPECIES_FIELDS

TOOL = Path(__file__).resolve().parents[1] / "tools" / "svr_ai_measure_master.py"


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
    _write(act / "data_pictures.csv", PICTURE_FIELDS, [
        {"UniquePictureName": "a1", "Files": "['a1.ORF']", "WetSoortNaam": "panthera leo",
         "Rate": 45, "Description": "keep me"},
        {"UniquePictureName": "a2", "Files": "['a2.ORF']", "WetSoortNaam": "panthera leo", "Rate": 30}])
    _write(act / "data_files.csv", DATA_FILE_FIELDS, [])
    _write(act / "species.csv", SPECIES_FIELDS, [])

    class _NoWorker:
        def notify(self):
            pass

        def flush(self):
            pass
    monkeypatch.setattr(mdb.MasterCheckpointWorker, "get",
                        classmethod(lambda cls, r: _NoWorker()))
    db = mdb.MasterDB(str(root))
    db.ensure_fresh()
    yield root, db
    db.close()


def test_only_the_ai_columns_and_rate_change(master):
    root, db = master
    n = db.apply_ai_measurement({
        "a1": {"AIBox": "0.1 0.1 0.5 0.5", "AISharpPct": "80.0", "AIMeasured": "MDV5A/4",
               "Rate": 53, "Description": "smuggled", "WetSoortNaam": "felis catus"},
        "nobody": {"AIBox": "0 0 1 1", "AIMeasured": "MDV5A/4"}})
    assert n == 1
    db.checkpoint()
    rows = {r["UniquePictureName"]: r for r in _read(root / "metadata/active/data_pictures.csv")}
    assert len(rows) == 2
    a1 = rows["a1"]
    assert (a1["AIBox"], a1["AISharpPct"], a1["AIMeasured"], a1["Rate"]) == \
        ("0.1 0.1 0.5 0.5", "80.0", "MDV5A/4", "53")
    assert a1["Description"] == "keep me" and a1["WetSoortNaam"] == "panthera leo"
    assert rows["a2"]["AIMeasured"] == "" and rows["a2"]["Rate"] == "30"


def _tool():
    spec = importlib.util.spec_from_file_location("svr_ai_measure_master", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_raw_is_measured_before_a_jpg(tmp_path):
    tool = _tool()
    for n in ("p.ORF", "p_DxO.jpg", "p_DxO-small.jpg"):
        (tmp_path / n).write_bytes(b"x")
    files = {"p.ORF": {"WindowsExtension": "ORF", "WindowsFileName": str(tmp_path / "p.ORF")},
             "p_DxO.jpg": {"WindowsExtension": "jpg", "ImageSize": "2000x1500",
                           "WindowsFileName": str(tmp_path / "p_DxO.jpg")},
             "p_DxO-small.jpg": {"WindowsExtension": "jpg", "ImageSize": "600x450",
                                 "WindowsFileName": str(tmp_path / "p_DxO-small.jpg")}}
    assert tool.source_of(list(files), files, tmp_path).name == "p.ORF"
    del files["p.ORF"]
    assert tool.source_of(list(files), files, tmp_path).name == "p_DxO.jpg"


def test_apply_refuses_a_master_that_is_not_active(tmp_path, monkeypatch):
    tool = _tool()
    root = tmp_path / "other"
    _write(root / "metadata/active/data_pictures.csv", PICTURE_FIELDS, [])
    monkeypatch.setattr(tool, "active_master", lambda: str(tmp_path / "somewhere-else"))
    assert tool.main(["--master", str(root), "--apply"]) == 1


def test_apply_writes_the_report_with_a_backup(master, tmp_path, monkeypatch):
    root, db = master
    db.close()
    tool = _tool()
    report = tmp_path / "report.csv"
    _write(report, tool.REPORT_FIELDS, [
        {"Picture": "a2", "AIBox": "0.2 0.2 0.6 0.9", "AISharpPct": "50.0",
         "AIMeasured": "MDV5A/4", "RateBefore": 37, "RateAfter": 42, "Source": "orf"}])
    assert tool.apply(root, report) == 0
    rows = {r["UniquePictureName"]: r for r in _read(root / "metadata/active/data_pictures.csv")}
    # Rate recomputed with today's formula, not the report's 42: the picture's
    # file rows are absent here (0 for stars), AI = size 7 + sharpness 2.5 -> 10
    assert rows["a2"]["AIMeasured"] == "MDV5A/4" and rows["a2"]["Rate"] == "10"
    assert rows["a1"]["AIMeasured"] == "" and len(rows) == 2
    assert list((root / "metadata/active/backup").glob("data_pictures.before-ai-*.csv"))
