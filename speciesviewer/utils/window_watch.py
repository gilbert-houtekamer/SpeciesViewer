"""A watch on the window: when it gets no turn for a while, say where it was.

ONE JOB: notice that the window's thread (the one that draws and answers
clicks) has been busy for more than STALL_AFTER seconds, and write to the
debug log WHERE it was busy — its call stack at that moment — and, once it is
back, how long it was gone. Windows calls this "Not Responding".

INVARIANT: changes nothing. A QTimer in the window's thread notes the time
every TICK seconds; a helper thread compares. Nothing is collected or written
unless the debug log is on (logger level DEBUG).

Why: a card read sometimes froze the window for a while (2026-12-16), and no
measurement here reproduced it. The next one, on the computer where it
happens, now leaves its own explanation in the log.
"""
from __future__ import annotations

import logging
import sys
import threading
import time
import traceback

logger = logging.getLogger("speciesviewer")

TICK = 0.25            # seconds between the window's notes
STALL_AFTER = 3.0      # a window gone this long is worth a line

_state = {"timer": None, "thread": None}


def _stack_of(ident: int) -> str:
    frame = sys._current_frames().get(ident)
    if frame is None:
        return "  (no stack)"
    return "".join(traceback.format_stack(frame)[-25:])


def _watch(last: list, main_ident: int, stop: threading.Event) -> None:
    stalled_since = None
    while not stop.wait(TICK):
        gone = time.monotonic() - last[0]
        if gone > STALL_AFTER and stalled_since is None:
            stalled_since = last[0]
            if logger.isEnabledFor(logging.DEBUG):
                logger.debug(f"Window watch: the window has had no turn for "
                             f"{gone:.1f} s. It is busy here:\n{_stack_of(main_ident)}")
        elif gone <= STALL_AFTER and stalled_since is not None:
            if logger.isEnabledFor(logging.DEBUG):
                logger.debug(f"Window watch: the window is back after "
                             f"{time.monotonic() - stalled_since:.1f} s.")
            stalled_since = None


def start() -> None:
    """Start the watch once; call from the window's thread, with the
    QApplication made."""
    if _state["timer"] is not None:
        return
    from PyQt6.QtCore import QTimer
    last = [time.monotonic()]
    timer = QTimer()
    timer.setInterval(int(TICK * 1000))
    timer.timeout.connect(lambda: last.__setitem__(0, time.monotonic()))
    timer.start()
    stop = threading.Event()
    th = threading.Thread(target=_watch, args=(last, threading.get_ident(), stop),
                          name="WindowWatch", daemon=True)
    th.start()
    _state.update(timer=timer, thread=th, stop=stop)


def stop() -> None:
    """For tests: stop the watch."""
    if _state.get("stop") is not None:
        _state["stop"].set()
    if _state["timer"] is not None:
        _state["timer"].stop()
    _state.update(timer=None, thread=None, stop=None)
