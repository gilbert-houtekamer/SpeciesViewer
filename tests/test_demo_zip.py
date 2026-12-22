"""tools/svr_demo_zip.py: one demo zip for Mac and Windows, without Mac files
or repair backups; the demo folder is only read."""
import importlib.util
import zipfile
from pathlib import Path

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "svr_demo_zip.py"
_spec = importlib.util.spec_from_file_location("svr_demo_zip", _TOOL)
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def _w(p: Path, text="x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _demo(tmp_path) -> Path:
    d = tmp_path / "SpeciesViewer Demo"
    _w(d / "Master" / "speciesviewer-master.ini")
    _w(d / "Master" / "admin" / "trip_admin.csv")
    _w(d / "Master" / "admin" / "trip_admin.csv.pre-master-fix-20261222-104933")
    _w(d / "Trips" / "madagascardb" / "trip.ini")
    _w(d / "Trips" / "madagascardb" / "trip.ini.pre-move-20261222-090000")
    _w(d / "Trips" / "madagascardb" / "admin" / "FTPcache.json")
    _w(d / "Trips" / "madagascardb" / "metadata" / "backup-relative-1" / "a.csv")
    _w(d / "Trips" / "madagascardb" / "metadata" / "active" / "data_files.csv")
    _w(d / "Trips" / "._brazildb")
    _w(d / "CurrentPictures" / "2026" / "Ä day" / "pic.ORF", "raw")
    _w(d / "CurrentPictures" / "2026" / "Ä day" / "._pic.ORF")
    _w(d / "CurrentPictures" / ".DS_Store")
    _w(d / "CurrentPictures" / "Thumbs.db")
    _w(d / "__MACOSX" / "x")
    return d


def test_plan_keeps_the_demo_and_leaves_out_mac_files_and_backups(tmp_path):
    p = tool.plan(_demo(tmp_path))
    names = sorted(arc for _p, arc in p["keep"])
    assert names == [
        "SpeciesViewer Demo/CurrentPictures/2026/Ä day/pic.ORF",
        "SpeciesViewer Demo/Master/admin/trip_admin.csv",
        "SpeciesViewer Demo/Master/speciesviewer-master.ini",
        "SpeciesViewer Demo/Trips/madagascardb/metadata/active/data_files.csv",
        "SpeciesViewer Demo/Trips/madagascardb/trip.ini",
    ]
    s = p["skipped"]
    assert len(s["Mac files"]) == 4             # ._brazildb, ._pic.ORF, .DS_Store, __MACOSX/
    assert len(s["repair backups"]) == 3
    assert s["Windows files"] == ["CurrentPictures/Thumbs.db"]
    assert s["website upload cache"] == ["Trips/madagascardb/admin/FTPcache.json"]


def test_apply_writes_a_zip_that_reads_back_and_leaves_the_demo_alone(tmp_path, capsys):
    d = _demo(tmp_path)
    before = sorted(str(x) for x in d.rglob("*"))
    out = tmp_path / "out" / "demo.zip"
    assert tool.main([str(d), "--out", str(out)]) == 0          # dry run
    assert not out.exists()
    assert tool.main([str(d), "--out", str(out), "--apply"]) == 0
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        assert len(z.infolist()) == 5
        raw = z.getinfo("SpeciesViewer Demo/CurrentPictures/2026/Ä day/pic.ORF")
        assert raw.compress_type == zipfile.ZIP_STORED
    assert not out.with_name("demo.zip.partial").exists()
    assert sorted(str(x) for x in d.rglob("*")) == before    # only read
    # an existing zip is not overwritten without --replace
    assert tool.main([str(d), "--out", str(out), "--apply"]) == 1


def test_zip_inside_the_demo_is_refused(tmp_path):
    import pytest
    d = _demo(tmp_path)
    with pytest.raises(SystemExit):
        tool.main([str(d), "--out", str(d / "x.zip")])


def test_leave_out_a_top_folder_and_github_size(tmp_path, capsys):
    d = _demo(tmp_path)
    _w(d / "Card Samples" / "DCIM" / "100OMSYS" / "P1.ORF")
    p = tool.plan(d, ["card samples"])
    assert not any("Card Samples" in arc for _p, arc in p["keep"])
    assert p["skipped"]["asked to leave out"] == ["Card Samples/"]
    tool.report(p, tmp_path / "x.zip")
    assert "GitHub: fits" in capsys.readouterr().out
    p["size"] = tool.GITHUB_LIMIT
    tool.report(p, tmp_path / "x.zip")
    assert "TOO BIG" in capsys.readouterr().out
