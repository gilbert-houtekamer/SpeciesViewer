"""tools/svr_fill_country.py: an empty country comes from the place, then the
day, then the neighbours in time — and only when they agree."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "svr_fill_country", Path(__file__).resolve().parents[1] / "tools" / "svr_fill_country.py")
fc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fc)


def _r(upn, when, country="", place=""):
    return {"UniquePictureName": upn, "DateTimeOriginal": when, "Country": country,
            "Location": place}


def test_place_then_day_then_time():
    rows = [
        _r("k1", "2025:11:06 08:00:00", "Kenya", "Amboseli"),
        _r("p", "2025:11:09 10:00:00", "", "Amboseli"),        # place beats the day
        _r("t1", "2025:11:09 09:00:00", "Tanzania"),
        _r("d", "2025:11:09 11:00:00"),                        # the day: Tanzania
        # a border day: Kenya in the morning, Tanzania in the afternoon
        _r("b1", "2025:11:08 08:00:00", "Kenya"),
        _r("b2", "2025:11:08 09:00:00"),                       # between two Kenyas
        _r("b3", "2025:11:08 10:00:00", "Kenya"),
        _r("b4", "2025:11:08 12:00:00"),                       # Kenya before, Tanzania after
        _r("b5", "2025:11:08 14:00:00", "Tanzania"),
        _r("x", "2025:11:30 10:00:00"),                        # nothing near
    ]
    todo, held = fc.plan(rows)
    assert {u: (c, how) for u, c, how in todo} == {
        "p": ("Kenya", "place"), "d": ("Tanzania", "day"), "b2": ("Kenya", "time")}
    assert {u for u, _ in held} == {"b4", "x"}
