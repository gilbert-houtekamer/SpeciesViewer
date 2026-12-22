"""The move tool re-points the master folder each trip/album names, only where
it is exactly the old one (tools/svr_master_into_one_folder.py)."""
import importlib.util
from pathlib import Path

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "svr_master_into_one_folder.py"
_spec = importlib.util.spec_from_file_location("svr_master_into_one_folder", _TOOL)
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

OLD = r"K:\SpeciesViewerDemo"
NEW = r"K:\SpeciesViewer Demo\Master"


def test_ini_line_exact_value_only():
    text = ("[trip_config]\r\nmaster_repository_disk = K:\\SpeciesViewerDemo\r\n"
            "other = K:\\SpeciesViewerDemo\r\n")
    out, n = tool._swap_label(text, OLD, NEW, csv_file=False)
    assert n == 1
    assert "master_repository_disk = K:\\SpeciesViewer Demo\\Master\r\n" in out
    assert "other = K:\\SpeciesViewerDemo\r\n" in out          # not a label: untouched


def test_ini_line_leaves_longer_and_other_computer_paths():
    for value in (r"K:\SpeciesViewerDemo2", "/Volumes/T7 Shield/SpeciesViewerDemo"):
        text = f"master_repository_disk = {value}\n"
        assert tool._swap_label(text, OLD, NEW, csv_file=False) == (text, 0)


def test_ini_line_case_and_slash_insensitive():
    text = "master_repository_disk = k:/speciesviewerdemo/\n"
    out, n = tool._swap_label(text, OLD, NEW, csv_file=False)
    assert n == 1 and out == f"master_repository_disk = {NEW}\n"


def test_trip_list_whole_field_only():
    text = ("trip_type;master_repository_web;master_repository_disk;trip_name\r\n"
            ";/nature/;/Volumes/T7 Shield/SpeciesViewerDemo;costa\r\n"
            ";/nature/;K:\\SpeciesViewerDemo;madagascar\r\n"
            ";/nature/;K:\\SpeciesViewerDemo2;other\r\n")
    out, n = tool._swap_label(text, OLD, NEW, csv_file=True)
    assert n == 1
    assert ";/nature/;K:\\SpeciesViewer Demo\\Master;madagascar\r\n" in out
    assert "/Volumes/T7 Shield/SpeciesViewerDemo;costa" in out
    assert "K:\\SpeciesViewerDemo2;other" in out


def test_label_files_and_where_they_end_up(tmp_path):
    data, coll, target = tmp_path / "Data", tmp_path / "Coll", tmp_path / "One"
    (data / "Trips" / "adb").mkdir(parents=True)
    (data / "Trips" / "bdb").mkdir(parents=True)
    (data / "Albums").mkdir(parents=True)
    (coll / "admin").mkdir(parents=True)
    (data / "Trips" / "adb" / "trip.ini").write_text(
        f"[trip_config]\nmaster_repository_disk = {coll}\n", encoding="utf-8")
    (data / "Trips" / "bdb" / "trip.ini").write_text(
        "[trip_config]\nmaster_repository_disk = /Volumes/X/Coll\n", encoding="utf-8")
    (coll / "admin" / "trip_admin.csv").write_text(
        f"a;master_repository_disk;b\n;{coll};x\n", encoding="utf-8")
    p = {"collection": coll, "new_collection": target / "Master", "data": data,
         "target": target, "roots": {"trips": data / "Trips", "albums": data / "Albums",
                                     "pictures": data / "CurrentPictures"}}
    found = {f.name: (after, text) for f, after, text, _n in tool.label_files(p)}
    assert set(found) == {"trip.ini", "trip_admin.csv"}        # bdb (other computer) not
    assert found["trip.ini"][0] == target / "Trips" / "adb" / "trip.ini"
    assert found["trip_admin.csv"][0] == target / "Master" / "admin" / "trip_admin.csv"
    assert str(target / "Master") in found["trip.ini"][1]
