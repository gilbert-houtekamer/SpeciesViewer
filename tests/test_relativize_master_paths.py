"""tools/svr_relativize_master_paths.py — the one tool that switches a master's file list
from full paths to relative ones (docs/plans/master_relative_paths_plan.md, step 3)."""
import csv
import importlib.util
from pathlib import Path

import pytest

from engine.csv_columns import COLUMN_NAMES
from engine.handling import file_list_is_relative

_spec = importlib.util.spec_from_file_location(
    "svr_relativize_master_paths",
    Path(__file__).resolve().parents[1] / "tools" / "svr_relativize_master_paths.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

HDR = list(COLUMN_NAMES.values())


def _master(tmp_path, extra_rows=()):
    root = tmp_path / "naturedb"
    folder = root / "biota" / "aves" / "mycteria ibis"
    folder.mkdir(parents=True)
    (folder / "a.ORF").write_bytes(b"x")
    rows = [{"File:FileName": "a.ORF", "UniquePictureName": "a", "XMP:Rating": "4",
             "WindowsFileName": str(folder / "a.ORF"), "File:Directory": str(folder)},
            {"File:FileName": "gone.ORF", "UniquePictureName": "gone",
             "WindowsFileName": str(folder / "gone.ORF"), "File:Directory": str(folder)},
            *extra_rows]
    f = root / "metadata" / "active" / "data_files.csv"
    f.parent.mkdir(parents=True)
    with open(f, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=HDR, delimiter=";", restval="")
        w.writeheader()
        w.writerows(rows)
    return root, f


def _rows(f):
    with open(f, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def test_dry_run_changes_nothing(tmp_path):
    root, f = _master(tmp_path)
    before = f.read_bytes()
    src, header, rows, counts, examples, converted, missing = tool.plan(root)
    assert counts["WindowsFileName"]["full"] == 2
    assert len(converted) == 2
    assert missing == ["/biota/aves/mycteria ibis/gone.ORF"]   # reported, not "fixed"
    assert f.read_bytes() == before


def test_apply_makes_relative_keeps_the_rest_and_backs_up(tmp_path):
    root, f = _master(tmp_path)
    src, header, rows, *_ = tool.plan(root)
    backup = tool.apply(root, src, header, rows)
    assert backup.exists() and backup.name.endswith("_pre-relative.csv")
    assert tool.verify(root, src, backup) == []
    new = _rows(f)
    assert [r["WindowsFileName"] for r in new] == [
        "/biota/aves/mycteria ibis/a.ORF", "/biota/aves/mycteria ibis/gone.ORF"]
    assert new[0]["File:Directory"] == "/biota/aves/mycteria ibis"
    assert new[0]["XMP:Rating"] == "4"                         # other columns untouched
    assert file_list_is_relative(f, root)                       # the writers now keep it so
    # A second run has nothing left to do.
    assert tool.plan(root)[5] == []


def test_refuses_a_path_outside_the_master(tmp_path, monkeypatch):
    root, f = _master(tmp_path, [{"File:FileName": "old.ORF", "UniquePictureName": "old",
                                  "WindowsFileName": "Q:/olddrive/naturedb/biota/old.ORF",
                                  "File:Directory": "Q:/olddrive/naturedb/biota"}])
    before = f.read_bytes()
    monkeypatch.setattr("sys.argv", ["tool", str(root), "--apply"])
    with pytest.raises(SystemExit) as e:
        tool.main()
    assert "outside this master" in str(e.value)
    assert f.read_bytes() == before


def test_main_dry_run_then_apply(tmp_path, monkeypatch, capsys):
    root, f = _master(tmp_path)
    monkeypatch.setattr("sys.argv", ["tool", str(root)])
    tool.main()
    assert "DRY RUN" in capsys.readouterr().out
    assert not file_list_is_relative(f, root)
    monkeypatch.setattr("sys.argv", ["tool", str(root), "--apply"])
    tool.main()
    assert "Done: 2 rows" in capsys.readouterr().out
    assert file_list_is_relative(f, root)
