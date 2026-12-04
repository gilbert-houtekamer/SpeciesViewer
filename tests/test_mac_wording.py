"""Key names and Finder selection on the Mac (utils.keynames, utils.open_path)."""
from utils.keynames import key_text
from utils.open_path import first_of_group


def test_keys_unchanged_off_the_mac():
    assert key_text("Ctrl+Shift+V", mac=False) == "Ctrl+Shift+V"
    assert key_text("Ctrl-A", mac=False) == "Ctrl-A"


def test_keys_as_the_mac_shows_them():
    assert key_text("Ctrl+V", mac=True) == "⌘V"
    assert key_text("Ctrl+Shift+C", mac=True) == "⇧⌘C"
    assert key_text("Ctrl-A", mac=True) == "⌘A"
    assert key_text("Ctrl+Alt+W", mac=True) == "⌥⌘W"


def test_first_of_group_picks_the_pictures_file(tmp_path):
    for name in ("2026 kreta-n3160346.xmp", "2026 Kreta-N3160346.ORF",
                 "2026 Kreta-N3160347.ORF"):
        (tmp_path / name).write_text("x")
    hit = first_of_group(tmp_path, "2026 kreta-n3160346")
    assert hit is not None and hit.name.lower().startswith("2026 kreta-n3160346")
    assert first_of_group(tmp_path, "nothing-like-it") is None
    assert first_of_group(tmp_path / "gone", "x") is None


def test_note_shows_and_replaces(qapp=None):
    from PyQt6.QtWidgets import QApplication, QWidget
    from gui.note_flash import show_note
    app = QApplication.instance() or QApplication([])
    w = QWidget()
    w.resize(400, 300)
    a = show_note(w, "Copied species: Jay", ms=50)
    b = show_note(w, "Nothing copied yet", ms=50)
    assert a is b and b.text() == "Nothing copied yet"
    assert show_note(w, "  ") is None
    w.deleteLater()
