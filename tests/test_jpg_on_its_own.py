"""A JPG without a RAW shows what is inside it and keeps what is set on it
(SVQ0002, 2027-01-02). It showed no name, colour or stars, and a mark went to an
.xmp that neither PhotoLab nor Lightroom looks at beside a JPG."""
import os
import shutil
from pathlib import Path

import pytest
from PIL import Image

from engine.exif_writer import run_exiftool_files
from engine.jpeg_same import same_picture
from engine.sidecar_cache import read_xmp_rows
from engine.exif_writer import exiftool_exe

pytestmark = pytest.mark.skipif(not shutil.which(exiftool_exe()), reason="needs exiftool")


def _tag(path, *args):
    run_exiftool_files([*args, "-overwrite_original"], [str(path)])


def _jpg(path, colour=(90, 120, 40)):
    Image.new("RGB", (60, 40), colour).save(path)
    return path


def _inside(path) -> dict:
    return read_xmp_rows([Path(path)])[0]


@pytest.fixture
def day(tmp_path):
    d = tmp_path / "2026-05-01"
    d.mkdir()
    _tag(_jpg(d / "a.jpg"), "-XMP:Subject=Common Kingfisher", "-XMP:Label=Red", "-XMP:Rating=4",
         "-XMP:Description=at the pond", "-GPSLatitude=52", "-GPSLongitude=5",
         "-GPSLatitudeRef=N", "-GPSLongitudeRef=E", "-XMP:City=Delft")
    _tag(_jpg(d / "b.jpg"), "-IPTC:Keywords=Merel")
    return d


def _open(day, **kw):
    from gui.sidecar_provider import SidecarCollection
    return SidecarCollection(sorted(day.iterdir()), **kw)


def test_shows_what_is_inside(day):
    c = _open(day)
    a = c.item_for_key("a")
    assert (a.species, a.color, a.rating, a.description) == (
        "Common Kingfisher", "Red", 4, "at the pond")
    assert a.has_gps and a.place_fields["City"] == "Delft"
    assert c.item_for_key("b").species == "Merel"
    assert c.find_keys("kingfisher") == ["a"] and c.color_keys({"red"}) == ["a"]


def test_a_mark_is_stored_in_the_jpg_and_the_rest_stays(day):
    c = _open(day)
    before = (day / "a.jpg").read_bytes()
    (day / "copy.jpg").write_bytes(before)
    c.item_for_key("a").set_color("Blue")
    c.apply_many(["a", "b"], new_stars=2)
    c.item_for_key("b").set_species("Common Blackbird")
    assert not list(day.glob("*.xmp"))
    a, b = _inside(day / "a.jpg"), _inside(day / "b.jpg")
    assert (a["Label"], a["Rating"], a["Subject"]) == ("Blue", 2, "Common Kingfisher")
    assert (b["Rating"], b["Subject"]) == (2, "Common Blackbird")
    assert same_picture(day / "a.jpg", day / "copy.jpg")
    again = _open(day).item_for_key("a")
    assert (again.color, again.rating, again.species) == ("Blue", 2, "Common Kingfisher")
    assert c.refresh() == set()                 # our own write is no new picture


def test_an_edit_made_elsewhere_is_seen(day):
    c = _open(day)
    _tag(day / "a.jpg", "-XMP:Label=Green")
    assert c.refresh() == {"a"} and c.item_for_key("a").color == "Green"


def test_an_older_sidecar_and_the_jpg_agree_after_an_edit(day):
    _tag(day / "a.xmp", "-XMP:Label=Yellow")     # as an earlier version made it
    os.utime(day / "a.xmp", (4e9, 4e9))
    c = _open(day)
    a = c.item_for_key("a")
    assert (a.color, a.species, a.rating) == ("Yellow", "Common Kingfisher", 4)
    a.set_color("")
    assert not _inside(day / "a.jpg").get("Label") and not _inside(day / "a.xmp").get("Label")
    assert _open(day).item_for_key("a").color == ""


def test_a_raw_beside_it_keeps_the_sidecar(day):
    (day / "a.ORF").write_bytes(b"raw")
    _tag(day / "a.xmp", "-XMP:Label=Yellow")
    before = (day / "a.jpg").read_bytes()
    for files in (None, [day / "a.jpg"]):        # an album on its JPGs only, too
        from gui.sidecar_provider import SidecarCollection
        c = _open(day) if files is None else SidecarCollection(files)
        assert c.item_for_key("a").color == "Yellow"
        c.item_for_key("a").set_rating(3)
    assert (day / "a.jpg").read_bytes() == before
    assert _inside(day / "a.xmp")["Rating"] == 3


def test_a_failed_write_is_told(day, monkeypatch):
    c, told = _open(day), []
    c.on_write_error = told.append

    def refuse(*_a, **_k):
        raise RuntimeError("locked")
    monkeypatch.setattr("gui.sidecar_provider.exiftool_write", refuse)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    c.item_for_key("a").set_species("Merel")
    assert len(told) == 1 and "species" in told[0]


def test_the_folder_read_again_brings_no_second_copy(tmp_path, day):
    from batch.sv0ReadSDCard import copy_card
    dest = tmp_path / "trip"
    dest.mkdir()
    _jpg(day / "c.jpg")
    copy_card(day, dest, use_card_cache=False, write_sidecars=False)
    _tag(dest / "c.jpg", "-XMP:Label=Blue")
    s = copy_card(day, dest, use_card_cache=False, write_sidecars=False)
    assert (s["copied"], s["skipped"], s["renamed"]) == (0, 3, 0)
    assert len(list(dest.glob("*.jpg"))) == 3 and _inside(dest / "c.jpg")["Label"] == "Blue"
    _jpg(day / "c.jpg", (10, 10, 200))           # another picture under that name
    s = copy_card(day, dest, use_card_cache=False, write_sidecars=False)
    assert (s["copied"], s["renamed"]) == (1, 1)


def test_same_picture_refuses_what_it_cannot_read(tmp_path):
    for n in ("x.jpg", "y.jpg"):
        (tmp_path / n).write_bytes(b"\xff\xd8" + b"same" * 50)
    assert not same_picture(tmp_path / "x.jpg", tmp_path / "y.jpg")


def test_an_older_cache_keeps_its_sidecar_entries():
    from engine.sidecar_cache import _usable
    assert _usable({"version": 6, "files": {"a.xmp": {}, "b.jpg": {}}}) == {"a.xmp": {}}
    assert _usable({"version": 5, "files": {"a.xmp": {}}}) is None


def test_a_card_of_marked_jpgs_can_be_emptied(tmp_path):
    from batch.sv0ReadSDCard import copy_card
    from engine import card_empty as ce
    card, trip, keeper = tmp_path / "card", tmp_path / "trip", tmp_path / "keeper"
    for d in (card, trip, keeper):
        d.mkdir()
    for n, c in (("a", (200, 0, 0)), ("b", (0, 200, 0))):
        _tag(_jpg(card / f"{n}.jpg", c), "-DateTimeOriginal=2026:05:01 10:00:00")
    copy_card(card, trip, bucket_by_date=True, write_sidecars=False)
    here = trip / "2026-05-01"
    c = _open(here)
    c.item_for_key("a").set_color("Green")

    def verdicts():
        return {f["name"]: f["verdict"] for f in ce.classify_card(card, trip)["files"]}
    assert verdicts() == {"a.jpg": ce.KEEPER, "b.jpg": ce.UNJUDGED}
    c.item_for_key("b").set_color("Red")
    report = ce.classify_card(card, trip)
    assert ce.can_empty(report)
    assert not ce.plan_delete(card, report, keeper, "t", "c")["delete"]   # not copied yet
    ce.consolidate(report, keeper, "t", "c")
    plan = ce.plan_delete(card, report, keeper, "t", "c")
    assert len(plan["delete"]) == 2 and not plan["unverified"]
    _jpg(here / "b.jpg", (0, 0, 200))            # another picture under that name
    assert verdicts()["b.jpg"] == ce.MISMATCH
