"""A trip may not take an album's name (and the other way round): said at
the name, like a folder that already exists (2026-12-21)."""
from types import SimpleNamespace

from gui.trip_name_panel import TripNamePanel


def _panel(kind, used, slug):
    return SimpleNamespace(kind=kind, used=used, slug=lambda: slug)


def test_trip_named_like_an_album_is_refused_at_the_name():
    p = _panel("trip", {"brazil": r"the album in K:\Albums\brazildb"}, "brazil")
    note = TripNamePanel._other_kind_folder(p)
    assert note.startswith("✗ An album already has this name")
    assert r"K:\Albums\brazildb" in note


def test_album_named_like_a_trip_is_refused_at_the_name():
    p = _panel("album", {"goeree": r"the trip in E:\trips\goereedb"}, "goeree")
    assert TripNamePanel._other_kind_folder(p).startswith("✗ A trip already")


def test_same_kind_or_website_is_left_to_the_other_checks():
    used = {"test": "a trip on your website",
            "kreta": r"the trip in E:\trips\kretadb"}
    assert TripNamePanel._other_kind_folder(_panel("trip", used, "test")) == ""
    assert TripNamePanel._other_kind_folder(_panel("trip", used, "kreta")) == ""
