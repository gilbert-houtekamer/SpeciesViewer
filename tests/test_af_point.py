"""engine.af_point: OM System positions as recorded, Nikon names on the grid."""
import pytest

from engine import af_point as ap


def test_nikon_centre_point_is_the_middle_of_the_frame():
    for model, name in (("NIKON D7100", "C6"), ("NIKON D500", "E9 (Center)")):
        x0, y0, x1, y1 = ap.nikon_box(model, name)
        assert (x0 + x1) / 2 == pytest.approx(0.5) and (y0 + y1) / 2 == pytest.approx(0.5)


def test_nikon_rows_go_down_and_columns_right():
    c = ap.nikon_box("NIKON D7100", "C6")
    d = ap.nikon_box("NIKON D7100", "D6")         # one row lower
    c7 = ap.nikon_box("NIKON D7100", "C7")        # one column right
    assert d[1] > c[1] and d[0] == c[0]
    assert c7[0] > c[0] and c7[1] == c[1]
    assert ap.nikon_box("NIKON D90", "Center") is None      # not placed
    assert ap.nikon_box("NIKON D7100", "(none)") is None


def test_parse_info_nikon_and_om():
    nik = ap.parse_info({"Model": "NIKON D500", "PrimaryAFPoint": "E9 (Center)",
                         "AFPointsInFocus": "E7", "Orientation": 1})
    assert nik["name"] == "E9" and nik["estimated"] and len(nik["in_focus"]) == 1
    assert nik["in_focus"][0][0] < nik["box"][0]             # E7 lies left of E9
    om = ap.parse_info({"Model": "OM-1", "AFPointSelected": "(45%,52%) (45%,52%)",
                        "AISubjectTrackingMode": "Birds; Object Found", "Orientation": 1})
    assert not om["estimated"] and om["found"] is True
    assert om["box"][0] == pytest.approx(0.43)


# ── Canon: exact areas from the frame centre, Y pointing UP ─────────────────

def _canon(**kw):
    row = {"Model": "Canon EOS 6D", "Orientation": 1,
           "AFImageWidth": 1000, "AFImageHeight": 800,
           # point 0 centre, point 1 up and right, point 2 down and left
           "AFAreaXPositions": "0 200 -200", "AFAreaYPositions": "0 100 -100",
           "AFAreaWidths": "100 100 100", "AFAreaHeights": "80 80 80",
           "AFPointsInFocus": "1", "AFPointsSelected": "0,1,2"}
    row.update(kw)
    return row


def test_canon_point_above_centre_is_drawn_above_centre():
    info = ap.parse_info(_canon())
    assert info["box"] == pytest.approx((0.65, 0.325, 0.75, 0.425))
    assert info["in_focus"] == [] and not info["estimated"]


def test_canon_point_zero_counts():
    """exiftool hands point 0 over as the NUMBER 0, which is falsy."""
    info = ap.parse_info(_canon(AFPointsInFocus=0))
    assert info["box"] == pytest.approx((0.45, 0.45, 0.55, 0.55))


def test_canon_several_in_focus_first_is_the_box_rest_dashed():
    info = ap.parse_info(_canon(AFPointsInFocus="1,2"))
    assert info["box"] == pytest.approx((0.65, 0.325, 0.75, 0.425))
    assert info["in_focus"] == [pytest.approx((0.25, 0.575, 0.35, 0.675))]


def test_canon_whole_grid_selected_is_no_answer():
    """Zone AF lists every point as selected: that says nothing."""
    assert ap.parse_info(_canon(AFPointsInFocus="(none)"))["box"] is None
    info = ap.parse_info(_canon(AFPointsInFocus="(none)", AFPointsSelected="2"))
    assert info["box"] == pytest.approx((0.25, 0.575, 0.35, 0.675))


def test_canon_vertical_frame_is_turned_upright():
    info = ap.parse_info(_canon(Orientation=8))
    assert info["box"] == pytest.approx((0.325, 0.25, 0.425, 0.35))


def test_canon_without_af_record_is_none():
    assert ap.parse_info({"Model": "Canon EOS R7"})["box"] is None


# ── Sony ARW: FocusLocation "W H x y" (Y down) + FocusFrameSize "w h flag" ──

def _sony(**kw):
    row = {"Make": "SONY", "Model": "ILCE-1M2", "Orientation": 1,
           "FocusLocation": "8640 5760 4320 1440", "FocusFrameSize": "432 432 257",
           "AFAreaMode": "Animal Eye Tracking", "AFTracking": "Face tracking"}
    row.update(kw)
    return ap.parse_info(row)


def test_sony_focus_area_y_down():
    info = _sony()
    x0, y0, x1, y1 = info["box"]
    assert (x0 + x1) / 2 == pytest.approx(0.5) and (y0 + y1) / 2 == pytest.approx(0.25)
    assert x1 - x0 == pytest.approx(0.05)
    assert info["found"] is True and not info["estimated"]


def test_sony_flag_zero_is_still_shown_and_said():
    info = _sony(FocusFrameSize="2133 1536 0", FocusLocation="8640 5760 4320 2880")
    x0, _, x1, _ = info["box"]
    assert x1 - x0 == pytest.approx(2133 / 8640)
    assert info["no_area"] and info["found"] is None
    info = _sony(FocusFrameSize="0 0 0")              # no size either: a small box
    assert info["box"] is not None and info["no_area"]
    assert not _sony()["no_area"]


def test_sony_without_frame_size_gets_a_small_box():
    info = _sony(FocusFrameSize=None, AFAreaMode="Wide", AFTracking="Off")
    x0, _, x1, _ = info["box"]
    assert x1 - x0 == pytest.approx(0.03) and info["found"] is None


def test_sony_upright():
    x0, y0, x1, y1 = _sony(Orientation=6)["box"]      # turned 90° clockwise
    assert (x0 + x1) / 2 == pytest.approx(0.75) and (y0 + y1) / 2 == pytest.approx(0.5)
