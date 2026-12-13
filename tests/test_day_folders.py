"""utils.day_folders: the ONE place a picture folder becomes a day and back.

INVARIANTS: today a day folder is named YYYY-MM-DD and nothing else; and no
other module carries its own copy of that rule, so the next step (the user's
own folder naming, saved with the trip) changes only utils/day_folders.py.
"""
import re
from pathlib import Path

from utils.day_folders import (day_folder, day_folders, day_of, day_or_name,
                               first_day_under, is_day, strip_to_project_root)


def test_is_day_is_exactly_yyyy_mm_dd():
    assert is_day("2016-03-17")
    for no in ("2016_03_17", "20160317", "2016-03-17 Monteverde", "iphone", "", None):
        assert not is_day(no)


def test_day_of_reads_the_folder_and_takes_a_path():
    assert day_of(Path("D:/Photos/2016/2016-03-17")) == "2016-03-17"
    assert day_of("D:/Photos/2016/2016-03-17") == "2016-03-17"
    assert day_of("D:/Photos/2016/iphone") == ""
    assert day_of("") == ""


def test_day_or_name_keeps_a_non_day_folder_by_its_name():
    assert day_or_name("D:/trip/2016-03-17") == "2016-03-17"
    assert day_or_name("D:/trip/iphone") == "iphone"


def test_day_folder_and_day_folders_go_both_ways(tmp_path):
    for name in ("2016-03-18", "2016-03-17", "iphone", ".preview_cache"):
        (tmp_path / name).mkdir()
    (tmp_path / "2016-03-19").write_text("a file, not a folder")
    found = day_folders(tmp_path)
    assert [p.name for p in found] == ["2016-03-17", "2016-03-18"]
    assert day_folder(tmp_path, "2016-03-17") == found[0]
    assert first_day_under(str(tmp_path)).endswith("2016-03-17")
    assert day_folders(tmp_path / "missing") == []


def test_strip_to_project_root_walks_past_day_and_cache_folders():
    assert strip_to_project_root("D:/t/2016-03-17/.preview_cache") == str(Path("D:/t"))
    assert strip_to_project_root("D:/t/iphone") == str(Path("D:/t/iphone"))


def test_no_other_module_keeps_its_own_day_folder_rule():
    """The YYYY-MM-DD folder rule lives in utils/day_folders.py only. A date
    pattern inside a longer one (a snapshot file name, a log message) is fine."""
    root = Path(__file__).resolve().parents[1] / "speciesviewer"
    bare = re.compile(r"""r["']\^?\\d\{4\}-\\d\{2\}-\\d\{2\}\$?["']""")
    offenders = []
    for py in root.rglob("*.py"):
        rel = py.relative_to(root).as_posix()
        if rel.startswith(("one-off/", "batch-future/")) or rel == "utils/day_folders.py":
            continue
        for n, line in enumerate(py.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if bare.search(line):
                offenders.append(f"{rel}:{n}")
    assert offenders == [], "use utils.day_folders instead: " + ", ".join(offenders)
