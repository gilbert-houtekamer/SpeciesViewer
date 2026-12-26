"""The picture score (Rate) in one place: stars, colours, size, AI, extras."""
from engine.ai_points import NEUTRAL
from engine.picture_rate import picture_rate


def f(ext, rating="", label="", size=""):
    return {"WindowsExtension": ext, "XMP:Rating": rating, "XMP:Label": label, "ImageSize": size}


def test_stars_from_the_xmp():
    files = {"a.orf": f("orf"), "a.xmp": f("xmp", "2")}
    assert picture_rate({"Files": list(files)}, files) == 45 + NEUTRAL


def test_a_colour_without_stars_counts_as_stars():
    files = {"a.orf": f("orf"), "a.xmp": f("xmp", "0", "Red")}
    assert picture_rate({"Files": list(files)}, files) == 75 + NEUTRAL


def test_cropped_jpg_bonus_and_extras():
    files = {"a.orf": f("orf"), "a.xmp": f("xmp", "", "Yellow"), "a.dop": f("dop"),
             "a_DxO.jpg": f("jpg", "", "Yellow", "2000x1333")}
    row = {"Files": list(files), "ImageSize": "5184x3888", "Description": "nice"}
    assert picture_rate(row, files) == 67 + NEUTRAL + 8 + 15


def test_scoring_changes_nothing():
    files = {"a.xmp": f("xmp", "0", "Green")}
    picture_rate({"Files": ["a.xmp"]}, files)
    assert files["a.xmp"]["XMP:Rating"] == "0"


def test_the_file_with_the_most_stars_counts_whatever_the_order():
    files = {"a.orf": f("orf"), "a.xmp": f("xmp", "2"), "a.jpg": f("jpg", "", "", "1500x1000")}
    for order in (["a.orf", "a.xmp", "a.jpg"], ["a.jpg", "a.xmp", "a.orf"]):
        assert picture_rate({"Files": order}, files) == 45 + NEUTRAL


def test_the_ai_points_are_added_to_the_stars():
    files = {"a.orf": f("orf"), "a.xmp": f("xmp", "2")}
    row = {"Files": list(files), "AIBox": "0.1 0.1 0.5 0.5", "AISharpPct": "100",
           "AIMeasured": "MDV5A/4"}
    assert picture_rate(row, files) == 45 + 4 + 5          # size 4, sharpness 5
