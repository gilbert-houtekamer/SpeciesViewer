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


# ── a trip's own day-folder format (step 2) ──────────────────────────────────
import pytest

from utils.day_folders import (describe_format, duplicate_days, folder_name,
                               format_for, forget_formats, parse_day, set_format,
                               suggest_formats)


@pytest.fixture(autouse=True)
def _clean_registry():
    forget_formats()
    yield
    forget_formats()


@pytest.mark.parametrize("name,fmt,day", [
    ("2016_03_17", "YYYY_MM_DD", "2016-03-17"),
    ("2016_03_17 Monteverde", "YYYY_MM_DD", "2016-03-17"),
    ("20160317", "YYYYMMDD", "2016-03-17"),
    ("20160317_Monteverde", "YYYYMMDD", "2016-03-17"),
    ("17-03-2016", "DD-MM-YYYY", "2016-03-17"),
    ("03.17.2016", "MM.DD.YYYY", "2016-03-17"),
    ("160317", "YYMMDD", "2016-03-17"),
    ("2016-03-17 Costa Rica", "YYYY-MM-DD", "2016-03-17"),
])
def test_parse_day_reads_the_users_formats(name, fmt, day):
    assert parse_day(name, fmt) == day
    assert parse_day(folder_name(day, fmt), fmt) == day


@pytest.mark.parametrize("name,fmt", [
    ("2016_02_30", "YYYY_MM_DD"),       # no such date
    ("201603171", "YYYYMMDD"),          # a digit right after: not a date + label
    ("iphone", "YYYY_MM_DD"),
    ("17-03-2016", "MM-DD-YYYY"),       # month 17
])
def test_parse_day_refuses_what_is_not_that_date(name, fmt):
    assert parse_day(name, fmt) == ""


def test_describe_format_reads_like_a_person_wrote_it():
    assert describe_format("DD-MM-YYYY") == "17-03-2016  (day, month, year)"


def _days(root, *names):
    root.mkdir(exist_ok=True)
    for n in names:
        (root / n).mkdir()
    return root


def test_a_registered_root_reads_and_builds_its_own_names(tmp_path):
    root = _days(tmp_path / "2016", "2016_03_18", "2016_03_17 Monteverde", "iphone")
    assert day_of(root / "2016_03_18") == ""          # not registered: only ISO
    set_format(root, "YYYY_MM_DD")
    assert day_of(root / "2016_03_18") == "2016-03-18"
    assert day_or_name(root / "iphone") == "iphone"
    assert [p.name for p in day_folders(root)] == ["2016_03_17 Monteverde", "2016_03_18"]
    # existing folder first (with its label), else a new name in the format
    assert day_folder(root, "2016-03-17").name == "2016_03_17 Monteverde"
    assert day_folder(root, "2016-03-19").name == "2016_03_19"
    assert day_folder(root, "iphone").name == "iphone"
    # a YYYY-MM-DD folder is always its day, also under a format
    (root / "2016-03-20").mkdir()
    assert day_of(root / "2016-03-20") == "2016-03-20"
    assert day_folder(root, "2016-03-20").name == "2016-03-20"
    assert strip_to_project_root(str(root / "2016_03_18")) == str(root)
    assert first_day_under(str(root)).endswith("2016_03_17 Monteverde")


def test_the_registry_comes_from_trip_ini(tmp_path, monkeypatch):
    from utils.config import _config
    pics = _days(tmp_path / "pics", "17-03-2016")
    trip = tmp_path / "trips" / "costaricadb"
    trip.mkdir(parents=True)
    (trip / "trip.ini").write_text(
        f"[trip_config]\npicture_root = {pics}\nday_format = DD-MM-YYYY\n", encoding="utf-8")
    if not _config.has_section("trip"):
        _config.add_section("trip")
    old = {k: _config.get("trip", k, fallback=None)
           for k in ("tripsrootdirectory", "tripbiotadatabase")}
    try:
        _config.set("trip", "tripsrootdirectory", str(tmp_path / "trips"))
        _config.set("trip", "tripbiotadatabase", "")
        assert format_for(pics) == "DD-MM-YYYY"
        assert day_of(pics / "17-03-2016") == "2016-03-17"
    finally:
        for k, v in old.items():
            if v is None:
                _config.remove_option("trip", k)
            else:
                _config.set("trip", k, v)


def test_two_folders_for_one_day_are_found(tmp_path):
    root = _days(tmp_path / "r", "2016_03_17", "2016_03_17 b", "2016_03_18")
    assert duplicate_days(root, "YYYY_MM_DD") == {"2016-03-17": ["2016_03_17", "2016_03_17 b"]}


def test_suggest_formats_finds_the_naming(tmp_path):
    root = _days(tmp_path / "r", "2016_03_17", "2016_03_18", "2016_04_01", "iphone")
    best = suggest_formats(root)[0]
    assert best["format"] == "YYYY_MM_DD"
    assert (best["matched"], best["total"]) == (3, 4)


def test_the_pictures_settle_day_month_against_month_day(tmp_path):
    """01-02-2016 … 05-02-2016 read both ways; the pictures say February."""
    root = _days(tmp_path / "r", *[f"0{d}-02-2016" for d in range(1, 6)])
    shot = lambda folders: {f: f"2016-02-0{Path(f).name[1]}" for f in folders}
    first, second = suggest_formats(root, picture_days=shot)[:2]
    assert first["format"] == "DD-MM-YYYY" and first["agree"] == first["checked"] > 0
    assert second["format"] == "MM-DD-YYYY" and second["agree"] == 0
