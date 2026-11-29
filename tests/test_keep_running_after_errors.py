"""Backlog 1.26: an error inside a Qt handler is logged and shown, the program goes on.

Runs in a child process: the old behaviour (PyQt's qFatal / os.abort) would
kill the test runner itself."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SV = Path(__file__).resolve().parents[1] / "speciesviewer"

CHILD = textwrap.dedent("""
    import sys, threading
    sys.path.insert(0, {sv!r})
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication
    from utils import logger_support as ls

    ls.enable_startup_crash_trace()
    app = QApplication(sys.argv)
    shown = []
    ls._show_error_box = lambda summary, details: shown.append(summary)   # no modal box in a test
    ls.keep_running_after_errors()

    def slot():
        raise KeyError("boom in a handler")

    def worker():
        raise ValueError("boom in a thread")

    QTimer.singleShot(0, slot)
    QTimer.singleShot(50, lambda: threading.Thread(target=worker, name="w").start())
    QTimer.singleShot(400, app.quit)
    app.exec()
    print("ALIVE", shown)
    print("LOG", open(ls.log_file("startup-crash.log"), encoding="utf-8").read().count("keeps running"))
""")


def test_error_in_handler_does_not_end_the_program():
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    r = subprocess.run([sys.executable, "-c", CHILD.format(sv=str(SV))],
                       capture_output=True, text=True, timeout=60, env=env)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "ALIVE" in r.stdout
    assert "KeyError: 'boom in a handler'" in r.stdout
    assert "ValueError: boom in a thread" in r.stdout
    assert "LOG 2" in r.stdout
