"""engine.picture_rights: what counts as set, and what a fill would write."""
import pytest

from engine import picture_rights as pr

D = {"author": "Jan Jansen", "copyright": "© {year} Jan Jansen",
     "terms": "CC BY-NC 4.0", "url": "https://example.org/a%20b"}


def test_expand_year_from_capture_date():
    assert pr.expand("© {year} J", "2014:05:01 10:00:00") == "© 2014 J"
    assert pr.expand("no year", "2014:05:01") == "no year"


def test_expand_without_date_uses_this_year():
    from datetime import date
    assert pr.expand("{year}", "") == str(date.today().year)


def test_values_own_beats_camera():
    row = {"XMP-dc:Creator": ["A", "B"], "XMP-tiff:Artist": "Cam"}
    v = pr.values_of(row)
    assert v["author"] == ("A; B", False)
    assert v["copyright"] == ("", False)


def test_camera_value_counts_as_set():
    v = pr.values_of({"IFD0:Copyright": "Cam (c)"})
    assert v["copyright"] == ("Cam (c)", True)


def test_plan_fill_only_empty_fields():
    row = {"XMP-dc:Creator": "Someone else", "XMP-tiff:Copyright": "Cam (c)",
           "XMP-exif:DateTimeOriginal": "2013:02:03 08:00:00"}
    args = pr.plan_fill(row, D)
    assert args == ["-XMP-xmpRights:UsageTerms=CC BY-NC 4.0",
                    "-XMP-xmpRights:WebStatement=https://example.org/a%20b"]


def test_plan_fill_year_and_nothing_when_full():
    args = pr.plan_fill({"ExifIFD:DateTimeOriginal": "2019:01:01 00:00:00"}, D)
    assert "-XMP-dc:Rights=© 2019 Jan Jansen" in args
    full = {"XMP-dc:Creator": "x", "XMP-dc:Rights": "x",
            "XMP-xmpRights:UsageTerms": "x", "XMP-xmpRights:WebStatement": "x"}
    assert pr.plan_fill(full, D) == []
    assert pr.plan_fill({}, {k: "" for k in pr.KEYS}) == []


def test_writable_never_raw_or_dop():
    assert pr.writable(["a.ORF", "a.xmp", "a.dop", "a.JPG", "a.heic"]) == \
        ["a.xmp", "a.JPG", "a.heic"]


def test_default_with_percent_reads_back(monkeypatch):
    import utils.config as cfg
    monkeypatch.setattr(cfg, "persist_config", lambda *a, **k: None)
    pr.save_default("url", D["url"])
    assert pr.defaults()["url"] == D["url"]


def test_standard_copyright_uses_picture_author():
    d = dict(D, copyright=pr.STANDARD_COPYRIGHT)
    row = {"XMP-tiff:Artist": "Paul X", "XMP-exif:DateTimeOriginal": "2016:07:25 09:00:00"}
    assert "-XMP-dc:Rights=© 2016 Paul X" in pr.plan_fill(row, d)
    row = {"XMP-exif:DateTimeOriginal": "2016:07:25 09:00:00"}
    assert "-XMP-dc:Rights=© 2016 Jan Jansen" in pr.plan_fill(row, d)


def test_standard_copyright_skipped_without_any_author():
    d = {"author": "", "copyright": pr.STANDARD_COPYRIGHT, "terms": "", "url": ""}
    assert pr.plan_fill({}, d) == []
