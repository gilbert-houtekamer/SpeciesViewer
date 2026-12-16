"""The AI preload at start (engine.ai_preload) and the window watch
(utils.window_watch): when they run, when they keep quiet."""
import logging
import threading
import time

from PyQt6.QtWidgets import QApplication

_APP = QApplication.instance() or QApplication([])


def _fresh(monkeypatch):
    from engine import ai_preload
    monkeypatch.setattr(ai_preload, "_started", threading.Event())
    return ai_preload


def test_preload_is_off_when_the_setting_says_no(monkeypatch):
    from utils.config import _config
    ai_preload = _fresh(monkeypatch)
    if not _config.has_section("ai"):
        _config.add_section("ai")
    monkeypatch.setitem(_config["ai"], "preload", "no")
    assert not ai_preload.wanted()
    assert ai_preload.start() is False


def test_preload_waits_for_the_models_to_be_installed(tmp_path, monkeypatch):
    from engine import ai_models
    ai_preload = _fresh(monkeypatch)
    monkeypatch.setattr(ai_models, "ai_dir", lambda: tmp_path)       # empty: not installed
    monkeypatch.setattr(ai_preload, "wanted", lambda: True)
    assert ai_preload.start() is False


def test_preload_starts_once_and_loads_both_models(tmp_path, monkeypatch):
    from engine import ai_models
    ai_preload = _fresh(monkeypatch)
    monkeypatch.setattr(ai_preload, "wanted", lambda: True)
    monkeypatch.setattr(ai_models, "missing_files", lambda folder=None: [])
    monkeypatch.setattr(ai_models, "runtime_available", lambda: True)
    loaded = []
    done = threading.Event()
    monkeypatch.setattr(ai_models, "detector", lambda: loaded.append("detector"))
    monkeypatch.setattr(ai_models, "bioclip",
                        lambda: (loaded.append("bioclip"), done.set()))
    import sys
    import types
    monkeypatch.setitem(sys.modules, "engine.day_measure", types.ModuleType("dm"))
    assert ai_preload.start() is True
    assert ai_preload.start() is False                   # once
    assert done.wait(5)
    assert loaded == ["detector", "bioclip"]


def test_the_checkbox_saves_the_choice(monkeypatch):
    from engine import ai_preload
    from gui import ai_models_dialog
    saved = []
    monkeypatch.setattr(ai_preload, "remember", lambda on: saved.append(on))
    d = ai_models_dialog.AiModelsDialog()
    assert d._preload.isChecked() == ai_preload.wanted()
    d._preload.toggled.disconnect()
    d._preload.toggled.connect(ai_preload.remember)
    d._preload.setChecked(not d._preload.isChecked())
    assert len(saved) == 1


class _Catch(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def test_the_watch_says_where_the_window_was_busy(monkeypatch):
    from utils import window_watch
    monkeypatch.setattr(window_watch, "TICK", 0.05)
    monkeypatch.setattr(window_watch, "STALL_AFTER", 0.3)
    log = logging.getLogger("speciesviewer")
    catch = _Catch()
    old = log.level
    log.addHandler(catch)
    log.setLevel(logging.DEBUG)
    try:
        window_watch.start()
        t0 = time.monotonic()
        while time.monotonic() - t0 < 0.3:               # the window gets its turns
            _APP.processEvents()
            time.sleep(0.02)
        time.sleep(0.8)                                  # busy: no turns
        t0 = time.monotonic()
        while time.monotonic() - t0 < 0.5:
            _APP.processEvents()
            time.sleep(0.02)
    finally:
        window_watch.stop()
        log.removeHandler(catch)
        log.setLevel(old)
    busy = [l for l in catch.lines if "no turn for" in l]
    assert len(busy) == 1
    assert "test_the_watch_says_where_the_window_was_busy" in busy[0]   # the stack
    assert any("is back after" in l for l in catch.lines)


def test_the_tracklog_pass_reads_only_days_with_a_log(monkeypatch):
    """2026-12-16: 645 sidecars were read by ExifTool, on the window's thread,
    for three days without any tracklog."""
    from engine import tracklog_geotag
    from gui import geolocate, sdcard_read
    monkeypatch.setattr(tracklog_geotag, "find_day_tracklogs",
                        lambda day, root: ["log.gpx"] if day == "2016-07-18" else [])
    read = []
    monkeypatch.setattr(geolocate, "batch_datetime_gps",
                        lambda files: read.extend(files) or {})
    xmps = [("a", "x/2016-07-17/a.xmp", "2016-07-17"),
            ("b", "x/2016-07-18/b.xmp", "2016-07-18"),
            ("c", "x/2016-07-19/c.xmp", "2016-07-19")]
    summary = sdcard_read._tracklog_auto_pass(xmps, "root")
    assert read == ["x/2016-07-18/b.xmp"]
    assert summary["days_no_log"] == 2


def test_no_day_with_a_log_means_no_read_at_all(monkeypatch):
    from engine import tracklog_geotag
    from gui import geolocate, sdcard_read
    monkeypatch.setattr(tracklog_geotag, "find_day_tracklogs", lambda day, root: [])
    monkeypatch.setattr(geolocate, "batch_datetime_gps",
                        lambda files: (_ for _ in ()).throw(AssertionError("read")))
    summary = sdcard_read._tracklog_auto_pass(
        [("a", "x/2016-07-17/a.xmp", "2016-07-17")], "root")
    assert summary["days_no_log"] == 1 and summary["gps_files"] == 0
