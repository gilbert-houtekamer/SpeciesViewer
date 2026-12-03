"""A day scan whose window is closed mid-scan must not end the program.

2026-12-03, on the Mac: a whole 3.6 TB drive was chosen as the card, the read
window closed while it scanned, and Python dropped the still-running QThread —
"QThread: Destroyed while thread is still running", Qt ended the program.
gui.sdcard_read keeps each scan (thread + worker) in _LIVE_SCANS until it ends.

Runs in a child process: without the fix the abort would kill the test runner."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SV = Path(__file__).resolve().parents[1] / "speciesviewer"

CHILD = textwrap.dedent("""
    import gc, sys, time
    if sys.platform == "darwin":
        import os
        os.abort = lambda: os._exit(134)
    sys.path.insert(0, {sv!r})
    from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    from gui import sdcard_read as sr

    class SlowWorker(QObject):
        finished = pyqtSignal()
        def run(self):
            time.sleep(0.6)            # a scan that outlives its window
            self.finished.emit()

    def start_and_forget():
        t, w = QThread(), SlowWorker()
        w.moveToThread(t)
        t.started.connect(w.run)
        w.finished.connect(t.quit)
        sr._keep_until_finished(t, w)
        t.start()
        # the window is gone: no reference left here

    start_and_forget()
    gc.collect()
    print("STARTED", len(sr._LIVE_SCANS))
    QTimer.singleShot(1500, app.quit)
    app.exec()
    print("ALIVE", len(sr._LIVE_SCANS))
""")


def test_a_running_scan_outlives_its_window():
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    r = subprocess.run([sys.executable, "-c", CHILD.format(sv=str(SV))],
                       capture_output=True, text=True, timeout=60, env=env)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "STARTED 1" in r.stdout
    assert "ALIVE 0" in r.stdout          # kept while running, let go once finished
