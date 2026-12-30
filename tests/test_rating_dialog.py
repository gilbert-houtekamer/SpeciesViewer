"""Set rating / color: shows what the pictures share, and changes only what was
touched. The grids wrote 0 stars to a selection that was only given a colour."""
from types import SimpleNamespace as NS

import pytest
from PyQt6.QtWidgets import QApplication, QDialog, QWidget

from gui import rating_dialog as rd


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def _dlg(*pics):
    return rd.RatingColorDialog(None, [NS(rating=r, color=c) for r, c in pics])


def test_one_picture_shows_what_it_has_and_changes_nothing_by_itself():
    d = _dlg((4, "Green"))
    assert d.stars.rating == 4 and d.colors.color == "Green"
    assert d.chosen() == (None, None)
    assert d._stars_note.isHidden() and d._color_note.isHidden()


def test_each_row_is_filled_only_when_all_pictures_agree():
    d = _dlg((3, "Green"), (3, "Red"))
    assert d.stars.rating == 3 and d.colors.color == ""
    assert d._stars_note.isHidden() and not d._color_note.isHidden()
    d.colors._on_click("Yellow")
    assert d.chosen() == (None, "Yellow")          # the stars are left alone
    assert "yellow" in d._color_note.text()


def test_clearing_works_for_equal_and_for_different_pictures():
    d = _dlg((3, "Green"), (5, "Green"))
    d.no_stars.click()
    d.no_color.click()
    assert d.chosen() == (0, "")
    d = _dlg((0, ""))
    d.no_stars.click()                             # there was nothing to clear
    assert d.chosen() == (None, None)


def test_changed_and_changed_back_is_no_change():
    d = _dlg((2, "Red"))
    d.stars._on_click(4)
    d.stars._on_click(3)
    assert d.stars.rating == 2 and d.chosen() == (None, None)


class _Pictures:
    """A collection that takes the batch write, one that only has apply(), and one
    that only has items."""
    def __init__(self, kind):
        self.items = {k: NS(rating=5, color="", key=k) for k in "ab"}
        self.wrote = []
        if kind == "many":
            self.apply_many = lambda keys, *, new_stars=None, new_color=None, progress=None: \
                self.wrote.extend((k, new_stars, new_color) for k in keys)
        elif kind == "apply":
            self.apply = lambda k, *, new_stars=None, new_color=None: \
                self.wrote.append((k, new_stars, new_color))
        for k, item in self.items.items():
            item.set_rating = lambda n, k=k: self.wrote.append((k, n, None))
            item.set_color = lambda c, k=k: self.wrote.append((k, None, c))

    def item_for_key(self, k):
        return self.items[k]

    def index_of(self, k):
        return k

    item = item_for_key


@pytest.mark.parametrize("where, kind", [
    ("image_viewer", "many"), ("image_viewer", "items"),
    ("rating_editor", "apply"), ("rating_editor", "items")])
def test_a_colour_for_a_selection_keeps_its_stars(monkeypatch, where, kind):
    import importlib
    mod = importlib.import_module("gui." + where)
    cls = next(c for c in vars(mod).values()
               if isinstance(c, type) and "_open_batch_rate_dialog" in vars(c))
    pics = _Pictures(kind)

    class Grid(QWidget):
        _collection, _bound, _asking = pics, {}, None
        _notify_large_view = _resort_if_needed = lambda self, *a, **k: None

    def answer(dlg):
        dlg.colors._on_click("Green")
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(rd.RatingColorDialog, "exec", answer)
    cls._open_batch_rate_dialog(Grid(), {"a", "b"})
    assert sorted(pics.wrote) == [("a", None, "Green"), ("b", None, "Green")]


def test_a_wait_box_belongs_to_the_window_on_top(monkeypatch):
    from gui import wait_picture as wp
    main, check = QWidget(), QDialog()
    monkeypatch.setattr(wp.QApplication, "activeModalWidget", staticmethod(lambda: check))
    seen = []
    real = wp.wait_layout
    monkeypatch.setattr(wp, "wait_layout",
                        lambda box, *a: (seen.append(box.parentWidget()), real(box, *a))[1])
    assert wp.run_waiting(main, "One moment…", lambda: 7) == 7
    assert seen == [check]


def test_a_row_that_differs_looks_grey_until_it_is_used():
    d = _dlg((3, "Green"), (3, "Red"))
    assert d.stars.graphicsEffect() is None and d.no_stars.graphicsEffect() is None
    assert d.colors.graphicsEffect() and d.no_color.graphicsEffect()
    assert d.colors.isEnabled() and d.no_color.isEnabled()
    d.colors._on_click("Green")
    assert d.colors.graphicsEffect() is None and d.no_color.graphicsEffect() is None
