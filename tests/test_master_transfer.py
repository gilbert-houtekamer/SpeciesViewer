"""Export Master / Open Master from Folder: the description file round-trips the
master's folders relative to the collection, carries no secrets, and opening
never points at the real website."""
import configparser
import os
from pathlib import Path

from engine import master_commits, master_transfer as mt


def _demo(tmp_path) -> Path:
    base = tmp_path / "demo"
    master = base / "master"
    (master / "metadata" / "active").mkdir(parents=True)
    (master / "metadata" / "active" / "data_pictures.csv").write_text("x\n", encoding="utf-8")
    for d in ("Trips", "albums", "CurrentPictures/GPSlog"):
        (base / d).mkdir(parents=True)
    return base


def _cfg(base: Path) -> configparser.ConfigParser:
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_dict({
        "master": {"masterbiotadatabase": str(base / "master"),
                   "masterbiotawebroot": "/demo-nature/"},
        "trip": {"tripsrootdirectory": str(base / "Trips")},
        "virttrip": {"virttriprootdirectory": str(base / "albums")},
        "currentpictures": {"rootdirectory": str(base / "CurrentPictures")},
        "gpslogs": {"rootdirectory": str(base / "CurrentPictures" / "GPSlog")},
        "Global": {"names_profile": "en_nl"},
        "translate": {"google_api_key": "SECRET"},
        "websettings": {"sftppwd": "SECRET", "publish_target": "sftp"},
    })
    return cfg


def test_export_then_open_elsewhere(tmp_path):
    base = _demo(tmp_path)
    plan = mt.export_plan(_cfg(base), "Demo")
    assert not plan["problems"]
    path = mt.write_export(plan)
    text = path.read_text(encoding="utf-8")
    assert "SECRET" not in text and "../Trips" in text

    # the whole tree moves (another drive, the Mac)
    moved = tmp_path / "Volumes" / "T7 Shield" / "demo"
    moved.parent.mkdir(parents=True)
    os.rename(base, moved)
    opened = mt.open_plan(mt.find_collection(moved))     # chose the folder above master/
    assert opened["from_file"] and opened["name"] == "Demo"
    assert not opened["problems"]
    values = mt.settings_for(opened)
    assert values[("master", "masterbiotadatabase")] == str(moved / "master")
    assert values[("master", "masterbiotawebroot")] == "/demo-nature/"
    assert values[("trip", "tripsrootdirectory")] == os.path.normpath(str(moved / "Trips"))
    assert values[("currentpictures", "rootdirectory")] == os.path.normpath(str(moved / "CurrentPictures"))
    assert values[("gpslogs", "rootdirectory")] == os.path.normpath(str(moved / "CurrentPictures" / "GPSlog"))
    assert values[("Global", "names_profile")] == "en_nl"
    assert values[("websettings", "publish_target")] == "local"
    assert not any("SECRET" in v for v in values.values())


def test_export_makes_merge_record_relative(tmp_path):
    base = _demo(tmp_path)
    master = str(base / "master")
    pics = str(base / "CurrentPictures")
    os.makedirs(os.path.join(master, "admin"))
    with open(master_commits.commits_path(master), "w", encoding="utf-8") as f:
        f.write(f"picture_directory;committed_at\n{os.path.join(pics, '2026', 'Brazil')};t\n")
    mt.write_export(mt.export_plan(_cfg(base), "Demo"))
    assert master_commits.read_rows(master)[0]["picture_directory"] == "2026/Brazil"
    assert any(p.name.endswith("_pre-export.csv") for p in Path(master, "admin").iterdir())


def test_open_without_export_uses_usual_layout(tmp_path):
    base = _demo(tmp_path)
    opened = mt.open_plan(base / "master")
    assert not opened["from_file"] and opened["name"] == "demo"
    assert opened["folders"]["albums"][1] == os.path.normpath(str(base / "albums"))
    assert not opened["problems"]


def test_open_reports_missing_folder(tmp_path):
    base = _demo(tmp_path)
    mt.write_export(mt.export_plan(_cfg(base), "Demo"))
    os.rmdir(base / "albums")
    opened = mt.open_plan(base / "master")
    assert any("Albums" in p for p in opened["problems"])
    assert ("virttrip", "virttriprootdirectory") not in mt.settings_for(opened)


def test_find_collection(tmp_path):
    base = _demo(tmp_path)
    assert mt.find_collection(base / "master") == base / "master"
    assert mt.find_collection(base) == base / "master"
    assert mt.find_collection(base / "albums") is None
