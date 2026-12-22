"""A background thread whose window is closed meanwhile must not crash Python
(McClaude, 22 Dec: a full test run on the Mac died about one in five times)."""
import threading
import time
import weakref

from PyQt6 import sip
from PyQt6.QtCore import QThread
from PyQt6.QtWidgets import QApplication, QWidget

_APP = QApplication.instance() or QApplication([])


class _View(QWidget):
    def __init__(self):
        super().__init__()
        self.got = []

    def _on_distance_read(self, item, text):
        self.got.append((item, text))


def _emit_from_a_thread(ref, text):
    import gui.large_image_view as liv
    bridge = liv._distance_bridge()
    t = threading.Thread(target=lambda: bridge.read.emit(ref, "item", text))
    t.start()
    t.join()
    for _ in range(5):
        _APP.processEvents()


def test_distance_reaches_an_open_window():
    v = _View()
    _emit_from_a_thread(weakref.ref(v), "12.5 m")
    assert v.got == [("item", "12.5 m")]


def test_distance_for_a_closed_window_is_dropped():
    v = _View()
    ref = weakref.ref(v)
    sip.delete(v)                       # the window is freed, the wrapper is not
    _emit_from_a_thread(ref, "3 m")     # no crash, nothing delivered
    assert sip.isdeleted(v) and v.got == []


def test_sharpness_view_lets_a_busy_measurement_go():
    from gui import sharpness_view as sv

    class _Slow(QThread):
        def run(self):
            time.sleep(0.3)

    v = sv.SharpnessView()
    t = _Slow(v)
    t.wait = lambda *_a: False          # "still running after the wait"
    v._threads.append(t)
    t.start()
    v.stop()
    assert t.parent() is None and t in sv._LEFT_RUNNING
    sip.delete(v)                       # the view goes; the thread lives on
    QThread.wait(t)
    for _ in range(5):
        _APP.processEvents()
    assert t not in sv._LEFT_RUNNING
