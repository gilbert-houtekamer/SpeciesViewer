"""The cards of a picture grid keep their shape when the window changes size. From
2026-12-17: the row height was that of BEFORE the resize, and only the first card got one,
so pictures were cut off after a maximize."""
import time

import pytest
from PIL import Image
from PyQt6.QtWidgets import QApplication

from gui import image_viewer as iv

_APP = QApplication.instance() or QApplication([])


def _settle(seconds=.35):
    end = time.time() + seconds
    while time.time() < end:
        _APP.processEvents()
        time.sleep(.01)


@pytest.fixture
def viewer(tmp_path, monkeypatch):
    for name in ("set_setting", "save_window"):
        if hasattr(iv, name):
            monkeypatch.setattr(iv, name, lambda *a, **k: None)
    day = tmp_path / "2026-03-14"
    day.mkdir()
    for i in range(6):
        size = (60, 40) if i % 2 else (40, 60)
        Image.new("RGB", size, (40 * i, 90, 60)).save(day / f"a{i}.jpg")
    v = iv.ImagePreviewDialog(None, image_dir=str(day), trip_root_dir=str(day), mode="all")
    v.columns = 4
    v.resize(1400, 800)
    v.show()
    _settle()
    yield v
    v._suppress_rerun = True
    v.close()


def _assert_fits(v):
    cards = list(v._bound.values())
    assert len(cards) == 6
    assert {c.height() for c in cards} == {v._card_h}
    for c in cards:
        assert c.sizeHint().height() <= v._card_h      # nothing cut off
        assert c.height() - c._thumb.height() < 160    # and no tall empty card


def test_cards_fit_after_every_resize(viewer):
    _assert_fits(viewer)
    first = viewer._card_h
    for size in ((900, 900), (2400, 1200), (1400, 800)):
        viewer.resize(*size)
        _settle()
        _assert_fits(viewer)
    assert viewer._card_h == first


def test_cards_fit_after_another_number_per_row(viewer):
    viewer.on_column_changed(2)
    _assert_fits(viewer)
    viewer.on_column_changed(5)
    _assert_fits(viewer)
