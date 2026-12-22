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


# ---- the same rule elsewhere (Claude, 22 Dec) ---------------------------------

def _retire(monkeypatch, drive):
    """Retire Trip on a trip whose folder is not there: what does it offer?"""
    import gui.trip_retire as tr
    import gui.wait_picture as wp
    from utils.config import _config
    monkeypatch.setattr("utils.drives.missing_drive", lambda p: drive)
    monkeypatch.setattr(_config, "get", lambda s, k, fallback="": "")
    monkeypatch.setattr(wp, "run_waiting", lambda *a, **k: {"ok": False, "error": "x"})
    said, forgot = [], []
    monkeypatch.setattr(tr.QMessageBox, "information", lambda *a, **k: said.append(a[2]))
    monkeypatch.setattr(tr, "_forget_missing_trip", lambda *a: forgot.append(a[1]))
    tr.retire_trip_dialog(None, "/Volumes/T7 Shield/Demo/Trips/gonedb")
    return said, forgot


def test_retire_on_detached_drive_offers_no_removal(monkeypatch):
    said, forgot = _retire(monkeypatch, "T7 Shield")
    assert forgot == [] and "T7 Shield" in said[0] and "Nothing is lost" in said[0]


def test_retire_of_a_really_gone_trip_still_offers_removal(monkeypatch):
    said, forgot = _retire(monkeypatch, "")
    assert said == [] and forgot == ["/Volumes/T7 Shield/Demo/Trips/gonedb"]


def test_album_on_detached_drive_names_the_drive(monkeypatch):
    import gui.virttrip_overview as vo
    from utils.config import _config
    monkeypatch.setattr("utils.drives.missing_drive", lambda p: "T7 Shield")
    monkeypatch.setattr(_config, "get", lambda s, k, fallback="": (
        "/Volumes/No Such Drive sv-test/Demo/Albums/brazildb" if k == "virttripbiotadatabase" else fallback))
    shown = []
    monkeypatch.setattr(vo, "show_nothing_open", lambda self, t, head, detail: shown.append(head))
    host = SimpleNamespace(remove_existing_virttrip_tab=lambda: None)
    vo.populate_virttrip_overview(host)
    assert shown == ["This album is on the drive T7 Shield, which is not attached."]


def test_delete_trip_on_detached_drive_offers_nothing(monkeypatch):
    """Delete Trip Completely with the trips' drive unplugged: no scan (no
    "— no folder" rows to remove from the trip list), the note names the drive."""
    from PyQt6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    import gui.force_delete_dialog as fdd
    monkeypatch.setattr(fdd, "get_trips_root", lambda: "/Volumes/No Such Drive sv-test/Trips")
    monkeypatch.setattr("utils.drives.missing_drive", lambda p: "T7 Shield")
    monkeypatch.setattr(fdd, "run_waiting", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("must not scan")))
    d = fdd.DeleteTripDialog(None)
    try:
        assert d.table.rowCount() == 0 and not d.delete_btn.isEnabled()
        assert "T7 Shield" in d.note.text() and "Nothing is lost" in d.note.text()
    finally:
        d.deleteLater()


def test_clicking_a_trip_on_detached_drive_says_so(monkeypatch):
    """Clicking a (not active) trip whose drive is unplugged: trip.ini can't be
    read. Was AttributeError on None; now a message naming the drive, no switch."""
    from PyQt6.QtWidgets import QApplication, QMessageBox
    _app = QApplication.instance() or QApplication([])
    import widgets.TripInfoPanel as tip
    from utils.config import _config
    gone = Path("/Volumes/No Such Drive sv-test/Trips/ai-samplesdb")
    if not _config.has_section("trip"):
        _config.add_section("trip")
    monkeypatch.setitem(_config["trip"], "tripbiotadatabase", "/elsewhere/madagascardb")
    monkeypatch.setattr("utils.drives.missing_drive", lambda p: "T7 Shield")
    monkeypatch.setattr("engine.trip_owner.foreign_owner", lambda *a, **k: "")
    monkeypatch.setattr(tip, "record_gui_usage", lambda d: None)
    monkeypatch.setattr(tip, "persist_config", lambda: (_ for _ in ()).throw(
        AssertionError("must not switch trips")))
    said = []
    monkeypatch.setattr(QMessageBox, "information", lambda parent, title, text: said.append(text))
    item = SimpleNamespace(data=lambda col, role: gone)
    tip.TripInfoPanel.handle_trip_click(SimpleNamespace(), item, 0)
    assert "T7 Shield" in said[0] and "Nothing is lost" in said[0]
    assert _config["trip"]["tripbiotadatabase"] == "/elsewhere/madagascardb"


def test_viewer_does_not_reread_sidecars_of_an_unplugged_drive(monkeypatch):
    """Pictures' drive unplugged: a refresh would read every sidecar as empty
    (colours, ratings "lost") — it now does nothing."""
    import gui.image_viewer as iv
    monkeypatch.setattr("utils.drives.missing_drive", lambda p: "T7 Shield")
    reads = []
    coll = SimpleNamespace(supports_external_refresh=True,
                           refresh=lambda: reads.append(1) or set(), flush_csv=lambda: None)
    host = SimpleNamespace(_collection=coll, _reading_day=False,
                           image_dir="/Volumes/No Such Drive sv-test/2026/day",
                           _show_new_count=lambda: None, _rearm_sidecar_watch=lambda: None)
    iv.ImagePreviewDialog.refresh_from_disk(host)
    assert reads == []


def test_colour_on_an_unplugged_drive_changes_nothing(monkeypatch):
    """T7 unplugged, colour set in the viewer: was an exiftool error, a guess
    about file locks, and a green frame for a colour saved nowhere. Now nothing
    changes (not even in memory) and the message names the drive."""
    from gui.sidecar_provider import SidecarCollection
    monkeypatch.setattr("utils.drives.missing_drive", lambda p: "T7 Shield")
    c = SidecarCollection.__new__(SidecarCollection)
    xmp = Path("/Volumes/No Such Drive sv-test/day/P1.xmp")
    c._groups = {"P1": {"meta": xmp, "xmp": xmp}}
    c._rows = {}
    said = []
    c.on_write_error = said.append
    c.write_tag("P1", "XMP:Label", "Green", "Label")
    assert c.write_tag_many(["P1"], "XMP:Rating", "3", "Rating") == 0
    assert c._rows == {}
    assert len(said) == 2 and "T7 Shield" in said[0] and "Nothing is lost" in said[0]
