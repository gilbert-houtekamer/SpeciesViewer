"""Which window comes forward when one closes.

ONE JOB: when a SpeciesViewer window closes and the main window comes up in its
place, bring forward the window you came from instead: the one that opened it
(the Editor's grid), or else the one you used last.

Why (GH, 30 Dec 2026): open a grid, open the Editor, close the Editor — on a Mac
the main window came up and the grid was behind it. Nothing told the system which
window should follow, so the system chose.

INVARIANT: it only acts right after a window closed, and only when the MAIN
window came up — or, on Windows, no window of ours at all. A window you click, a window just opened, a message that waits
for an answer, and coming back from another program are left alone. It listens to
Qt's "the active window changed" and nothing else: no event filter.
"""
from __future__ import annotations

import logging
import sys

from PyQt6 import sip
from PyQt6.QtCore import QObject, Qt, QTimer
from PyQt6.QtWidgets import QApplication, QMainWindow

logger = logging.getLogger("speciesviewer")

_PASSING = (Qt.WindowType.Popup, Qt.WindowType.ToolTip, Qt.WindowType.SplashScreen)
_SETTLE_MS = 20
_ASK_AGAIN_MS = (60, 120)       # Windows does not always listen the first time
_KEEP = 20                      # windows remembered; more are never open


def _alive(w) -> bool:
    return w is not None and not sip.isdeleted(w)


def _open(w) -> bool:
    """On the screen: not closed, not deleted, not minimised."""
    return _alive(w) and w.isVisible() and not w.isMinimized()


def _is_main(w) -> bool:
    return isinstance(w, QMainWindow)


def where_to(closed, opener, used: list):
    """The window to go back to. *used*: the windows in the order they were last
    active, newest last. The opener, unless that is the main window or it is no
    longer on the screen; then the one used last (the main window, if it was)."""
    if _open(opener) and not _is_main(opener):
        return opener
    for w in reversed(used):
        if w is not closed and _open(w):
            return w
    return None


class _WindowReturn(QObject):
    def __init__(self, app: QApplication):
        super().__init__(app)
        self._current = None            # the active window, until another one is
        self._opener = None             # who opened it: asked now, it may be deleted later
        self._used: list = []
        app.focusWindowChanged.connect(self._changed)

    def _changed(self, _qwindow):
        # A moment later: a closing window is then really closed, and a window
        # that hides and shows itself (its own taskbar button) is back.
        QTimer.singleShot(0, self._look)

    def _look(self):
        now = QApplication.activeWindow()
        if now is None:
            # Another program is in front, unless a window is just closing.
            if _open(self._current):
                self._current = self._opener = None
            elif self._current is not None and sys.platform == "win32":
                # Closed, and nothing of ours came up: Windows may hand the screen to
                # the next program in line. Ask again when the change has settled.
                QTimer.singleShot(_SETTLE_MS, self._look_after_close)
            return
        if now is self._current or now.windowType() in _PASSING:
            return
        closed, opener = self._current, self._opener
        if (closed is not None and _is_main(now)
                and not (_alive(closed) and closed.isVisible())
                and QApplication.activeModalWidget() is None):
            back = where_to(closed, opener, self._used)
            if back is not None and back is not now:
                logger.debug(f"A window closed: back to {back.windowTitle()!r}")
                self._note(back)
                back.raise_()
                back.activateWindow()
                return
        self._note(now)

    def _look_after_close(self):
        """Our window closed and another PROGRAM came up in its place (GH, 30 Dec
        2026, Windows): bring back the window you came from."""
        if QApplication.activeWindow() is not None or self._current is None \
                or _open(self._current):
            return
        back = where_to(self._current, self._opener, self._used)
        if back is None:
            self._current = self._opener = None
            return
        logger.debug(f"A window closed and another program came up: back to "
                     f"{back.windowTitle()!r}")
        self._note(back)
        self._bring(back, _ASK_AGAIN_MS)

    def _bring(self, w, again):
        """Bring `w` forward, and ask again while no window of ours is active."""
        w.raise_()
        w.activateWindow()
        if again:
            QTimer.singleShot(again[0], lambda: self._bring(w, again[1:])
                              if _open(w) and QApplication.activeWindow() is None else None)

    def _note(self, w):
        self._current = w
        parent = w.parentWidget()
        self._opener = parent.window() if parent is not None else None
        self._used = [u for u in self._used if _alive(u) and u is not w][-_KEEP:] + [w]


_watcher = None         # keep a reference: Qt does not


def install(app: QApplication) -> None:
    """Once, at start-up."""
    global _watcher
    if _watcher is None:
        _watcher = _WindowReturn(app)
