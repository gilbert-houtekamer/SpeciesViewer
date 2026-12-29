"""Coming back to SpeciesViewer re-reads GPS of the pictures without it, and never
makes the window wait for it (GH, 2026-12-29: the Editor took 15 s to open)."""
import json
import os
import threading
import time
from types import SimpleNamespace as NS

import pytest
from PyQt6.QtWidgets import QApplication, QDialog

_APP = QApplication.instance() or QApplication([])

from engine import exif_writer  # noqa: E402
from gui import image_viewer as iv  # noqa: E402


@pytest.fixture
def host(tmp_path, monkeypatch):
    """The real methods on a small stand-in window, with a fake ExifTool."""
    for n in ("a.ORF", "a.xmp", "b.ORF", "b.xmp"):
        (tmp_path / n).write_text(n)
    calls, gps, go = [], {}, threading.Event()
    go.set()

    def exiftool(args, files, **_k):
        go.wait(5)
        calls.append(sorted(os.path.basename(f) for f in files))
        return NS(returncode=0, stderr="", stdout=json.dumps(
            [{"SourceFile": f.replace("\\", "/"), **gps.get(os.path.basename(f), {})}
             for f in files]))
    monkeypatch.setattr(exif_writer, "run_exiftool_files", exiftool)

    class Host(QDialog):
        _no_gps_read = iv.pyqtSignal(object)
        _files_of = iv.ImagePreviewDialog._files_of
        _refresh_no_gps_from_disk = iv.ImagePreviewDialog._refresh_no_gps_from_disk
        _on_no_gps_read = iv.ImagePreviewDialog._on_no_gps_read
        _apply_no_gps_read = iv.ImagePreviewDialog._apply_no_gps_read
    h = Host()
    h._no_gps_read.connect(h._on_no_gps_read)
    h._no_gps_seen, h._no_gps_busy, h._no_gps_again = {}, False, False
    h.no_gps_only, h._reading_day, h._bound, h._order = True, False, {}, ["a", "b"]
    h.saved = []
    h.fpr = NS(
        fi=NS(files_dict={f"{k}.ORF": {"WindowsFileName": str(tmp_path / f"{k}.ORF")}
                          for k in "ab"},
              write_project_files=lambda: h.saved.append("files")),
        upn=NS(UniquePictureName_dict={k: {"Files": [f"{k}.ORF"]} for k in "ab"},
               write_project_summary=lambda: h.saved.append("pictures")))
    h.show()
    return NS(h=h, calls=calls, gps=gps, go=go, folder=tmp_path)


def _wait(h):
    end = time.time() + 5
    while h._no_gps_busy and time.time() < end:
        _APP.processEvents()
        time.sleep(0.005)
    assert not h._no_gps_busy


def test_the_window_does_not_wait(host):
    host.go.clear()                                   # ExifTool is still busy
    t = time.time()
    host.h._refresh_no_gps_from_disk()
    assert time.time() - t < 1 and host.h._no_gps_busy
    host.h._refresh_no_gps_from_disk()                # again meanwhile: not a second run
    host.go.set()
    _wait(host.h)
    assert len(host.calls) == 1


def test_only_changed_files_are_read_and_the_gps_arrives(host):
    host.h._refresh_no_gps_from_disk()
    _wait(host.h)
    assert host.calls == [["a.ORF", "a.xmp", "b.ORF", "b.xmp"]] and host.h.saved == []
    host.h._refresh_no_gps_from_disk()
    _wait(host.h)
    assert len(host.calls) == 1                       # nothing changed: nothing read
    (host.folder / "b.xmp").write_text("Lightroom wrote a place")
    host.gps["b.xmp"] = {"Composite:GPSPosition": "52 5", "XMP:GPSLatitude": "52"}
    host.h._refresh_no_gps_from_disk()
    _wait(host.h)
    assert host.calls[1] == ["b.xmp"]
    files, pics = host.h.fpr.fi.files_dict, host.h.fpr.upn.UniquePictureName_dict
    assert files["b.ORF"]["Composite:GPSPosition"] == "52 5" == pics["b"]["GPSPosition"]
    assert "GPSPosition" not in pics["a"] and host.h.saved == ["files", "pictures"]


def test_an_answer_for_a_day_being_read_again_is_dropped(host):
    host.gps["a.xmp"] = {"Composite:GPSPosition": "1 1"}
    host.h._refresh_no_gps_from_disk()
    host.h._reading_day = True                        # Read & Summarize started meanwhile
    _wait(host.h)
    assert host.h.saved == [] and host.h._no_gps_seen == {}
    host.h._reading_day = False
    host.h._refresh_no_gps_from_disk()                # so the next look finds it
    _wait(host.h)
    assert host.h.saved == ["files", "pictures"]


def test_exiftool_failing_is_not_remembered(host, monkeypatch):
    monkeypatch.setattr(exif_writer, "run_exiftool_files",
                        lambda *a, **k: NS(returncode=1, stderr="no", stdout=""))
    host.h._refresh_no_gps_from_disk()
    _wait(host.h)
    assert host.h._no_gps_seen == {}
