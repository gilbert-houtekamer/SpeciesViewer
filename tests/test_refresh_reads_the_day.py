"""The Refresh button of the Image Viewer reads the day again. From 2026-12-17: three
pictures copied into a day after its Read & Summarize were missing without a word."""
from pathlib import Path

import pytest
from PIL import Image
from PyQt6.QtWidgets import QApplication, QWidget

from gui import image_viewer as iv

_APP = QApplication.instance() or QApplication([])


def _jpg(folder: Path, name: str) -> Path:
    p = folder / name
    Image.new("RGB", (60, 40), (40, 90, 60)).save(p, "JPEG")
    return p


@pytest.fixture
def day(tmp_path):
    d = tmp_path / "2026-03-13"
    d.mkdir()
    _jpg(d, "a1.jpg")
    return d


@pytest.fixture
def viewer(day, monkeypatch):
    for name in ("set_setting", "save_window"):
        if hasattr(iv, name):
            monkeypatch.setattr(iv, name, lambda *a, **k: None)
    made = []

    def make(main_window=None):
        v = iv.ImagePreviewDialog(main_window, image_dir=str(day),
                                  trip_root_dir=str(day), mode="all")
        made.append(v)
        _APP.processEvents()
        return v
    yield make
    for v in made:
        v._suppress_rerun = True
        v.close()


def test_new_pictures_are_counted_on_the_button_and_come_in(day, viewer):
    v = viewer()
    assert v.fpr is None and v.refresh_button.text() == "🔄 Refresh"
    _jpg(day, "a2.jpg")
    _jpg(day, "a2-small.jpg")          # a website copy, not a picture
    (day / "a2.xmp.tmp").write_text("x")
    v.refresh_from_disk("watch")       # what the folder watcher does
    assert v.refresh_button.text() == "🔄 Refresh (1 new)"
    v.refresh_day()
    assert set(v._collection.all_keys()) == {"a1", "a2"}
    assert v.refresh_button.text() == "🔄 Refresh"
    assert "a2" in v._order


def test_nothing_new_changes_nothing(day, viewer):
    v = viewer()
    assert v._collection.add_new_files([day / "a1.jpg"]) == set()
    v.refresh_day()
    assert v._collection.all_keys() == ["a1"]


class _Main(QWidget):
    def __init__(self):
        super().__init__()
        self.runs = []

    def rerun_read_summarize_day(self, day, **kw):
        self.runs.append((day, kw))


def _as_trip_day(v, monkeypatch, active):
    from utils.config import _config
    if not _config.has_section("trip"):
        _config.add_section("trip")
    monkeypatch.setitem(_config["trip"], "tripbiotadatabase", str(active))
    monkeypatch.setattr(v, "fpr", object())


def test_a_trip_day_runs_read_and_summarize_once(day, viewer, monkeypatch):
    main = _Main()
    v = viewer(main)
    _as_trip_day(v, monkeypatch, day)
    v.refresh_day()
    v.refresh_day()                    # a second click while it runs
    assert [r[0] for r in main.runs] == ["2026-03-13"]
    assert main.runs[0][1]["parent"] is v and main.runs[0][1]["confirm"] is False
    # while it runs, this window must not write its older lists over the new ones
    monkeypatch.setattr(v._collection, "refresh",
                        lambda: pytest.fail("refreshed during Read & Summarize"))
    v.refresh_from_disk("watch")


def test_a_day_that_failed_to_read_stays_as_it_was(day, viewer, monkeypatch):
    main = _Main()
    v = viewer(main)
    _as_trip_day(v, monkeypatch, day)
    v._day_edited = True
    v.refresh_day()
    main.runs[0][1]["on_done"]()       # no step is marked done
    assert v._order == ["a1"] and v._day_edited and not v._reading_day


@pytest.mark.parametrize("frozen, other_trip", [(True, False), (False, True)])
def test_a_committed_day_or_another_trip_is_not_read_again(
        day, viewer, monkeypatch, tmp_path, frozen, other_trip):
    main = _Main()
    v = viewer(main)
    _as_trip_day(v, monkeypatch, tmp_path if other_trip else day)
    v._day_frozen = frozen
    v.refresh_day()
    assert main.runs == [] and not v._reading_day


def test_an_open_editor_follows(day, viewer):
    _jpg(day, "a0.jpg")
    v = viewer()
    v._open_large_view("a1")
    editor = v._live_editor()
    assert editor is not None
    _jpg(day, "a2.jpg")
    v.refresh_day()
    assert "a2" in v._order and v._live_editor() is editor
    assert editor._keys[editor._index] == "a1"
    editor.close()
