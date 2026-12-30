"""The wait windows: every drawing named in the code exists, their texts use
plain words, and Create JPG shows its count and stops when asked."""
import re
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication, QProgressDialog, QWidget

ROOT = Path(__file__).resolve().parent.parent / "speciesviewer"
CODE = [(p, p.read_text(encoding="utf-8")) for p in ROOT.rglob("*.py")]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_every_named_drawing_exists():
    named = set()
    for _p, text in CODE:
        named |= set(re.findall(r'(?:picture_column|picture_label|picture_text|picture_heading)\(\s*(?:\w+,\s*)?"(\w+)"', text))
        named |= set(re.findall(r'''wait_picture['"]?\s*[:=]\s*"(\w+)"''', text))
        named |= set(re.findall(r'(?:picture=|PICTURE = )"(\w+)"', text))
    assert {"quail", "orchid", "hummingbird", "martial_eagle", "golden_macaws",
            "oxpeckers", "frigatebird", "tree_frog"} <= named
    missing = [n for n in named if not (ROOT / "assets" / f"wait_{n}.jpg").is_file()]
    assert missing == []


def test_wait_texts_have_no_internal_words():
    bad = re.compile(r"\b(DOP|XMP|metadata|meta data|directory|freez\w+|frozen|artifact|"
                     r"CSVs?|commit\w*|synchroni\w+)\b", re.I)
    found = []
    for p, text in CODE:
        for m in re.finditer(r"""['"]before(?:_msg)?['"]\s*:\s*f?"([^"]+)\"""", text):
            if bad.search(m.group(1)):
                found.append(f"{p.name}: {m.group(1)}")
    assert found == []


def test_text_below_the_words_with_and_without_a_drawing():
    from gui.wait_picture import picture_text
    assert "<br>" in picture_text("quail", "Looking", below="1 of 2: a&b")
    assert "a&amp;b" in picture_text("quail", "Looking", below="1 of 2: a&b")
    assert picture_text("no_such_drawing", "Looking", below="1 of 2") == "Looking\n1 of 2"


class _Collection:
    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def create_blog_jpg(self, key):
        self.asked.append(key)
        st = self.answers[key]
        return {"status": st, "jpg": f"{key}.jpg"}


def test_create_jpgs_counts_each_kind(app):
    from gui.create_jpg_result import create_jpgs
    col = _Collection({"a": "created", "b": "exists", "c": "no_raw",
                       "d": "already_jpg", "e": "error", "f": "skipped"})
    parent = QWidget()
    assert create_jpgs(parent, col, list("abcdef")) == (["a.jpg"], ["a"], 2, 1, 1, 1)


def test_create_jpgs_stops(app, monkeypatch):
    from gui.create_jpg_result import create_jpgs
    col = _Collection({"a": "created", "b": "created"})
    monkeypatch.setattr(QProgressDialog, "wasCanceled", lambda self: bool(col.asked))
    parent = QWidget()
    paths, made, *_ = create_jpgs(parent, col, ["a", "b"])
    assert (paths, made, col.asked) == (["a.jpg"], ["a"], ["a"])


def test_each_drawing_shows_itself(app):
    """Given a bare Windows path Qt drew the first picture for all later ones."""
    from PyQt6.QtWidgets import QLabel
    from gui.wait_picture import picture_text
    seen = []
    for name in ("quail", "orchid", "peccary"):
        label = QLabel(picture_text(name, "x"))
        label.resize(300, 140)
        seen.append(label.grab().toImage().pixelColor(40, 30).name())
    assert len(set(seen)) == 3


def test_the_ai_models_tab_of_settings_has_its_own_drawing(app):
    from PyQt6.QtWidgets import QDialog
    from gui.wait_picture import change_picture, picture_column
    d = QDialog()
    picture_column(d, "albatross")
    before = d.side_picture.pixmap().toImage()
    change_picture(d, "tree_frog")
    assert d.side_picture.pixmap().toImage() != before
    change_picture(d, "albatross")
    assert d.side_picture.pixmap().toImage() == before


def test_stop_reaches_a_worker_that_is_busy(app, monkeypatch, tmp_path):
    """Cancel waited behind all 360 decodes, and the window came back each time."""
    import time
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QPushButton
    from gui import fullres
    done, seen = [], []

    def slow(raw, _cache, **_k):
        time.sleep(0.05)
        done.append(raw)
        return raw
    monkeypatch.setattr(fullres, "ensure_fullres_jpeg", slow)
    parent = QWidget()

    def press():
        dlg = parent.findChild(QProgressDialog)
        button = dlg.findChild(QPushButton)
        assert button.text() == "Stop"
        button.click()
        seen.append((dlg.isVisible(), button.text(), button.isEnabled()))
    QTimer.singleShot(250, press)
    fullres.run_fullres_batch(parent, [f"{i}.orf" for i in range(100)], tmp_path)
    assert 0 < len(done) < 40
    assert seen == [(True, "Stopping…", False)]
    assert not parent.findChild(QProgressDialog).isVisible()


def test_no_cancel_goes_straight_to_a_worker_on_another_thread():
    bad = [p.name for p, t in CODE if re.search(r"canceled\.connect\((worker|thread)\.", t)]
    assert bad == []


def test_both_ai_tabs_of_settings_show_the_frog(app, monkeypatch):
    from settings import settings_window as sw
    shown = []
    monkeypatch.setattr(sw, "change_picture", lambda _d, name: shown.append(name))
    monkeypatch.setattr(sw.SettingsWindow, "_build", lambda self, holder: None)
    w = sw.SettingsWindow(None, tab="AI species lists")
    assert shown[-1] == "tree_frog"
    w.tabs.setCurrentIndex(0)
    assert shown[-1] == "albatross"
