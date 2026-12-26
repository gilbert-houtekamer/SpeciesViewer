"""The AI's measurement is saved in the day folder and reaches the picture row."""
from pathlib import Path
from types import SimpleNamespace

import engine.ai_saved as ai_saved
from engine.ai_points import ai_points
from engine.projectlib import Project


def _pic(day: Path, name: str, box=(0.1, 0.2, 0.5, 0.6), pct=80.0):
    src = day / name
    src.write_bytes(b"x")
    return {"src": src, "box": box, "sharp_pct": pct}


def test_save_and_load_by_picture_name(tmp_path):
    n = ai_saved.save([_pic(tmp_path, "P1010001.ORF"),
                       _pic(tmp_path, "P1010002.ORF", box=None, pct=0.0)])
    assert n == 2
    rows = ai_saved.load(tmp_path)
    assert rows["p1010001"]["AIBox"] == "0.1000 0.2000 0.5000 0.6000"
    assert rows["p1010001"]["AISharpPct"] == "80.0"
    assert rows["p1010001"]["AIMeasured"] == ai_saved.measured_by()
    assert rows["p1010002"]["AIBox"] == ""          # looked, no animal
    assert rows["p1010002"]["AISharpPct"] == ""


def test_measuring_again_replaces_one_row_and_keeps_the_rest(tmp_path):
    ai_saved.save([_pic(tmp_path, "a.ORF"), _pic(tmp_path, "b.ORF")])
    ai_saved.save([_pic(tmp_path, "a.ORF", pct=10.0)])
    rows = ai_saved.load(tmp_path)
    assert set(rows) == {"a", "b"}
    assert rows["a"]["AISharpPct"] == "10.0"
    assert not list(tmp_path.glob("*.tmp"))


def test_not_saved_on_the_card_failed_or_unmeasured(tmp_path):
    on_card = {**_pic(tmp_path, "c.jpg"), "card_raw": None}
    failed = {**_pic(tmp_path, "d.ORF", box=None), "ai_failed": True}
    unmeasured = {"src": tmp_path / "e.ORF"}
    assert ai_saved.save([on_card, failed, unmeasured]) == 0
    assert not (tmp_path / ai_saved.DAY_FILE).exists()


def test_update_picture_copies_the_row_and_never_blanks(tmp_path):
    day = tmp_path / "day"
    day.mkdir()
    ai_saved.save([_pic(day, "P1.ORF")])
    proj = SimpleNamespace(files_dict={
        "P1.ORF": {"File:Directory": str(day), "WindowsFileName": str(day / "P1.ORF")},
        "Q1.ORF": {"File:Directory": str(tmp_path), "WindowsFileName": str(tmp_path / "Q1.ORF")}})
    upn = {"UniquePictureName": "p1", "AIBox": "", "AISharpPct": "", "AIMeasured": ""}
    Project._copy_ai_measurement(proj, upn, ["P1.ORF"])
    assert upn["AIBox"].startswith("0.1000") and upn["AIMeasured"]
    assert ai_points(upn) == 8                      # 40% wide → 4, 80% sharp → 4

    kept = {"UniquePictureName": "q1", "AIBox": "0 0 1 1", "AISharpPct": "50", "AIMeasured": "x"}
    Project._copy_ai_measurement(proj, kept, ["Q1.ORF"])   # folder without a saved file
    assert kept["AIBox"] == "0 0 1 1" and kept["AIMeasured"] == "x"
