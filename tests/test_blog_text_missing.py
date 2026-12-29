"""A day whose blog went out without the user's own text is named (backlog 8.1):
in the bulk run, in the day table and on the trip board."""
import logging
from types import SimpleNamespace

import pytest

from utils.trip_config import trip_blog_review_state


def _ini(folder, nl, en):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "blog.ini").write_text(
        f"[blog_config]\nonly_new = False\n[blog_text]\ntitel_nl = {nl}\ntitel_en = {en}\n",
        encoding="utf-8")
    return folder / "blog.ini"


@pytest.mark.parametrize("nl, en, no_text", [
    ("Dag 2: Nederlandse Titel", "Day 2: English title", True),
    ("Standaard titel", "", True),
    ("Dag 1: Ganzen", "", False),
    ("Dag 2: Nederlandse Titel", "Day 1: Geese", False),    # an English-only master
])
def test_only_untouched_texts_count_as_no_text(tmp_path, nl, en, no_text):
    assert trip_blog_review_state(_ini(tmp_path, nl, en)) is no_text


def test_no_file_is_no_text(tmp_path):
    assert trip_blog_review_state(tmp_path / "blog.ini") is True


def test_the_bulk_run_names_the_days(caplog):
    from gui.batch import ColumnBatchRunner
    log = logging.getLogger("speciesviewer")
    bar = SimpleNamespace(setValue=lambda v: None, maximum=lambda: 0)
    said = []
    fake = SimpleNamespace(
        _spinner=SimpleNamespace(close=lambda: None), _no_blog_text=["2026-04-06", "2026-04-07"],
        _logger=SimpleNamespace(warning=said.append, info=said.append,
                                warning_counter=SimpleNamespace(count=1)),
        _before_count=0, _action_label="Write Blog", _successes=3, _errors=0,
        _main_window=SimpleNamespace(rebuild_menu=lambda: None, green_log_box=SimpleNamespace(
            verticalScrollBar=lambda: bar)),
        _on_complete=lambda: None)
    ColumnBatchRunner._all_done(fake)
    assert said[0].startswith("2 days have no blog text of your own yet: 2026-04-06, 2026-04-07.")
    fake._no_blog_text, said[:] = [], []
    ColumnBatchRunner._all_done(fake)
    assert len(said) == 1                                   # nothing missing: nothing said


def test_the_day_table_marks_it_but_not_for_a_folder_that_is_away(tmp_path, qapp=None):
    from PyQt6.QtWidgets import QApplication, QTableWidgetItem
    app = QApplication.instance() or QApplication([])        # noqa: F841
    from gui.trip_overview import _tint_write_blog_cell
    item = QTableWidgetItem("x")
    _tint_write_blog_cell(item, "Done", tmp_path)
    assert "No blog text of your own yet" in item.toolTip()
    away = QTableWidgetItem("x")
    _tint_write_blog_cell(away, "Done", tmp_path / "unplugged")
    assert away.toolTip() == ""


@pytest.mark.parametrize("title, result, warned", [
    ("Dag 2: Nederlandse Titel", None, True),
    ("Dag 1: Ganzen", None, False),
    ("Dag 2: Nederlandse Titel", "Nothing to do: no species this day", False),
])
def test_one_day_on_its_own_says_it_too(tmp_path, monkeypatch, title, result, warned):
    """2026-12-29: the run over all days said it, a single day did not."""
    import time
    from PyQt6.QtWidgets import QApplication, QDialog, QLabel
    app = QApplication.instance() or QApplication([])
    import gui.batch as b
    day = tmp_path / "2026-04-06"
    _ini(day, title, "Day 2: English title")
    monkeypatch.setattr(b, "generate_svconfig_ini", lambda **_k: None)
    monkeypatch.setattr(b, "read_ini", lambda cfg, _p: cfg.read_dict({
        "project": {"PictureDirectory": str(day)}, "repository": {"BiotaDatabase": str(tmp_path)}}))
    monkeypatch.setattr(b, "StateMachine", lambda *_a, **_k: SimpleNamespace(
        Directory=str(tmp_path), stateOKtorun=lambda _s: True,
        updateState=lambda *_a, **_k: None, writeState=lambda: None))
    said = []
    log = logging.getLogger("speciesviewer")
    monkeypatch.setattr(log, "warning_counter", SimpleNamespace(count=0), raising=False)
    host = QDialog()
    host.logger = SimpleNamespace(info=lambda _m: None, warning=said.append)
    host.status_label = QLabel()
    host.passed_parent = SimpleNamespace(status_bar=SimpleNamespace(showMessage=lambda _m: None))
    bar = SimpleNamespace(setValue=lambda _v: None, maximum=lambda: 0)
    done = []
    main = SimpleNamespace(update_trip_cell=lambda *_a: None, refresh_trip_row=lambda *_a: None,
                           rebuild_menu=lambda: done.append(1),
                           green_log_box=SimpleNamespace(verticalScrollBar=lambda: bar))
    spec = SimpleNamespace(get_batch_parms=lambda: {
        "module_called": lambda _a, _c: result, "before_msg": "x", "after_msg": "y",
        "statusname": "WriteBlog"})
    b.BatchModuleRunner(host, main).run(spec)
    end = time.time() + 10
    while not done and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    assert done
    assert [m for m in said if "2026-04-06 has no blog title of your own yet" in m] == said
    assert bool(said) is warned
