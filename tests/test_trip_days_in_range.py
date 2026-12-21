"""A trip shows only the days within its dates; a year folder with many
outings must not flood every trip (Paul, 2026-12-21)."""
from engine.trip_range import days_in_range
from utils.day_folders import set_format


def _year(tmp_path):
    root = tmp_path / "2016"
    names = ["2016_03_16", "2016_03_17", "2016_03_30", "2016_05_06", "iphone"]
    for n in names:
        (root / n).mkdir(parents=True)
    set_format(root, "YYYY_MM_DD")        # as the trip records Paul's folders
    return [root / n for n in names]


def test_only_days_within_the_dates(tmp_path):
    shown, hidden = days_in_range(_year(tmp_path), "2016-03-17", "2016-03-30")
    assert [d.name for d in shown] == ["2016_03_17", "2016_03_30", "iphone"]
    assert [d.name for d in hidden] == ["2016_03_16", "2016_05_06"]


def test_a_day_already_read_stays(tmp_path):
    shown, _ = days_in_range(_year(tmp_path), "2016-03-17", "2016-03-30",
                             read_days=["2016-05-06"])
    assert "2016_05_06" in [d.name for d in shown]


def test_no_dates_shows_everything(tmp_path):
    days = _year(tmp_path)
    assert days_in_range(days, "", "") == (days, [])
