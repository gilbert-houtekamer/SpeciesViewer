"""A Python error inside a Qt timer during startup ends the program in Qt6Core
(qFatal, 0xC0000409) — in the package with no console and no log. The startup
trace must write the traceback into logs/startup-crash.log first (2026-11-28,
the laptop package died after the splash and left nothing)."""
import os
import subprocess
import sys
from pathlib import Path

SV = Path(__file__).resolve().parents[1] / "speciesviewer"

SCRIPT = r"""
import sys
if sys.platform == "darwin":
    # A real abort makes macOS show "Python quit unexpectedly" on the desktop at
    # every test run; end with the same non-zero code without the crash report.
    import os
    os.abort = lambda: os._exit(134)
sys.path.insert(0, r"%s")
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer
from utils.logger_support import enable_startup_crash_trace
enable_startup_crash_trace()
app = QApplication(sys.argv)
def boom():
    raise RuntimeError("broken on purpose")
QTimer.singleShot(0, boom)
QTimer.singleShot(3000, app.quit)
app.exec()
print("still running")
""" % SV


def test_an_error_in_a_qt_timer_is_written_before_the_end(tmp_path):
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path), HOME=str(tmp_path),
               XDG_DATA_HOME=str(tmp_path), QT_QPA_PLATFORM="offscreen")
    p = subprocess.run([sys.executable, "-c", SCRIPT], env=env, capture_output=True,
                       text=True, timeout=60)
    assert p.returncode != 0                              # it still stops, as before
    assert "still running" not in p.stdout
    logs = list(tmp_path.rglob("startup-crash.log"))
    assert len(logs) == 1
    text = logs[0].read_text(encoding="utf-8")
    assert "RuntimeError: broken on purpose" in text
    assert "def boom" in text or "boom" in text
