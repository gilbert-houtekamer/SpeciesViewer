"""A trip on a drive that is not attached is not a removed trip (2026-12-22):
with the T7 unplugged the trip panel said "not on this machine" and offered
Remove this trip from this machine…."""
import logging
from pathlib import Path
from types import SimpleNamespace

from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QTabWidget

import gui.trip_overview as to

_APP = QApplication.instance() or QApplication([])


def _panel(monkeypatch, drive):
    monkeypatch.setattr("utils.drives.missing_drive", lambda p: drive)
    monkeypatch.setattr("utils.config.get_currentpictures_root", lambda: "/pics")
    host = SimpleNamespace(yellow_tabs=QTabWidget(), logger=logging.getLogger("t"),
                           sync_yellow_to_mode=lambda: None)
    trip = Path("/Volumes/T7 Shield/Demo/Trips/madagascardb")
    to._show_trip_not_ready(host, Path("/nowhere/pics"), trip / "metadata" / "review", trip)
    w = host.yellow_tabs.widget(0)
    texts = [l.text() for l in w.findChildren(QLabel)]
    buttons = [b.text() for b in w.findChildren(QPushButton)]
    return texts, buttons


def test_detached_drive_offers_nothing_to_remove(monkeypatch):
    texts, buttons = _panel(monkeypatch, "T7 Shield")
    assert any("T7 Shield" in t and "not attached" in t for t in texts)
    assert buttons == []


def test_a_trip_that_is_really_gone_still_offers_remove(monkeypatch):
    texts, buttons = _panel(monkeypatch, "")
    assert any("not on this machine" in t for t in texts)
    assert "Remove this trip from this machine…" in buttons
