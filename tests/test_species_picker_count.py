"""The species picker shows each match's picture count (backlog 3.3), and the
count is never searched."""
import pytest

pytest.importorskip("PyQt6")


@pytest.fixture(scope="module")
def app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _picker(app, counts):
    from PyQt6.QtWidgets import QComboBox
    from gui.widgets import species_picker
    combo = QComboBox()
    for name in ("aalscholver", "bengaalse stern"):
        combo.addItem(name, name)
    names = {"aalscholver": ["aalscholver", "great cormorant", "Phalacrocorax carbo"],
             "bengaalse stern": ["bengaalse stern", "lesser crested tern"]}
    p = species_picker(combo)
    p.set_names(lambda n: names[n], counts)
    return combo, p


def test_popup_row_ends_with_the_picture_count(app):
    _combo, p = _picker(app, lambda n: {"aalscholver": 412, "bengaalse stern": 1}[n])
    rows = dict(p._matches("aals"))
    assert any(t.endswith("—  412 pictures") for t in rows.values())
    assert any(t.endswith("—  1 picture") for t in rows.values())


def test_count_is_not_searched(app):
    _combo, p = _picker(app, lambda n: 412)
    assert p._matches("412") == []


def test_without_counts_rows_are_unchanged(app):
    _combo, p = _picker(app, None)
    assert [t for _r, t in p._matches("aals")][0] == \
        "aalscholver · great cormorant · Phalacrocorax carbo"
