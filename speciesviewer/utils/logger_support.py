import html
import logging
import logging.handlers
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

# How long previous sessions of speciesviewer.log are kept alongside the current one.
# One file per run, not per size: away from home the interesting log is usually
# the one from the run BEFORE the one you are staring at.
#
# By AGE, not by count (2026-09-29). It used to be the last 5 runs, and a
# morning of test restarts pushed out the one log that recorded every colour
# click of the evening the colours were lost — the only record there was.
# LOG_MIN_SESSIONS are kept whatever their age, so an idle machine still has
# its last runs.
LOG_KEEP_DAYS = 14
LOG_MIN_SESSIONS = 5


# The log was "studio.log" until 0.5.0 (a name from the first Qt version);
# files by the old name are archived and swept the same way.
LOG_STEM = "speciesviewer"
_OLD_STEMS = ("studio",)


def _archive_one(path: Path, stem: str) -> None:
    import time
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(path.stat().st_mtime))
    dest = path.with_name(f"{stem}-{stamp}.log")
    n = 1
    while dest.exists():
        dest = path.with_name(f"{stem}-{stamp}-{n}.log")
        n += 1
    path.rename(dest)


def _archive_previous_log(path: Path) -> None:
    """Move the previous session's speciesviewer.log aside as
    speciesviewer-<end time>.log, then delete archived sessions older than
    LOG_KEEP_DAYS (always keeping the newest LOG_MIN_SESSIONS). Also sweeps the
    old studio.log / studio-*.log / .log.N files.
    Never raises: a log that cannot be archived must not stop the program."""
    import time
    try:
        if path.exists() and path.stat().st_size:
            _archive_one(path, LOG_STEM)
    except OSError:
        return      # a second instance holding the file: leave it, append below
    for stem in _OLD_STEMS:
        try:
            old_current = path.with_name(f"{stem}.log")
            if old_current.exists():
                _archive_one(old_current, stem)
        except OSError:
            pass
    try:
        old = [p for p in path.parent.iterdir()
               if p.name != path.name
               and p.name.startswith((LOG_STEM,) + _OLD_STEMS)
               and (p.suffix == ".log" or ".log." in p.name)]
        old.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        cutoff = time.time() - LOG_KEEP_DAYS * 86400
        for p in old[LOG_MIN_SESSIONS:]:
            if p.stat().st_mtime < cutoff:
                p.unlink()
    except OSError:
        pass


def log_path() -> Path:
    """Absolute path of speciesviewer.log.

    It used to be the bare relative name "speciesviewer.log", which meant the file
    landed wherever SpeciesViewer happened to be launched from — the repo root
    from VS Code, somewhere else entirely from a shortcut — so there was no
    answer to "where is the log?". It now lives beside the other per-machine
    state, under the same per-OS app-data root the caches use.

    Falls back to the working directory if that root cannot be created, because
    a program that will not start because it cannot open its log file is worse
    than one with a log in an awkward place."""
    try:
        from utils.cache_paths import app_data_dir
        d = app_data_dir() / "logs"
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{LOG_STEM}.log"
    except OSError:
        return Path(f"{LOG_STEM}.log").resolve()

def log_file(name: str) -> Path:
    """Absolute path for an extra log or debug dump `name` (e.g. the Freeze
    "Species print.txt"), in the same logs folder as speciesviewer.log — never the
    working directory, which put these files in the source tree."""
    return log_path().parent / name

# Filter to suppress noisy ExifTool output
class SuppressExifToolOutput(logging.Filter):
    # pyexiftool's own chatter when it is handed our logger: start-up properties,
    # every command sent, the process start and stop. Kept with debug on.
    _CHATTER = ("Property '", "Method '")

    def filter(self, record):
        msg = record.getMessage()
        if record.name.startswith("qt.imageformats.tiff") or \
                msg.startswith("ExifToolHelper.execute: OUT stdout ="):
            return False
        if record.levelno <= logging.INFO and msg.startswith(self._CHATTER):
            return logging.getLogger("speciesviewer").isEnabledFor(logging.DEBUG)
        return True

class CapitalFirst(logging.Filter):
    """Every message the user reads starts with a capital, like a sentence
    ("northern nutcracker (…) is selected" → "Northern nutcracker …"). One rule
    here instead of a hunt through every log call. Left alone: "iPhone"-style
    words (second letter upper case) and a lower-case drive ("c:\…")."""

    def filter(self, record):
        if record.levelno < logging.INFO:
            return True
        msg = record.getMessage()
        i = len(msg) - len(msg.lstrip())       # an indented line ("   not validated: …")
        if (len(msg) > i + 1 and msg[i].islower() and not msg[i + 1].isupper()
                and msg[i + 1] != ":"):
            record.msg, record.args = msg[:i] + msg[i].upper() + msg[i + 1:], None
        return True


# Cross-thread signal carrier for the GUI handler. Kept as a SEPARATE QObject
# (composition, not inheritance) so that LogHandler itself stays a pure-Python
# logging.Handler. At interpreter exit the stdlib's logging.shutdown walks every
# handler and does getattr(h, 'flushOnClose', True); if the handler were a
# QObject whose C++ half Qt already deleted, that getattr raises
# "wrapped C/C++ object ... has been deleted". With the QObject tucked inside,
# shutdown only ever touches the Python handler — no crash on close.
class _LogEmitter(QObject):
    sig = pyqtSignal(str)


# GUI handler for QTextEdit/QTextBrowser.
# The queued signal/slot connection handles cross-thread delivery: when emit()
# is called from a worker thread, the message is posted to the main thread's
# event loop and appears in real-time.
# The log console paints on LOG_BG (a green panel), so the highlight colours have
# to come from the theme: literal "blue" on the dark theme's LOG_BG was unreadable.
try:
    from gui.theme import WARN as _WARN, ALERT as _ALERT
except Exception:      # theme unavailable (headless batch run) — sane fallbacks
    _WARN, _ALERT = "#b45309", "#b91c1c"


class LogHandler(logging.Handler):
    def __init__(self, log_widget):
        super().__init__()
        self._emitter = _LogEmitter()
        self._emitter.sig.connect(log_widget.appendHtml)

    def emit(self, record):
        msg = self.format(record)
        # Escape so literal "<-" etc. in messages don't get parsed as malformed
        # HTML tags by appendHtml (Qt's parser can silently swallow them).
        safe = html.escape(msg)

        if ("may have a typo" in msg or "correct it" in msg or "GPS missing" in msg
                or record.levelno >= logging.ERROR):
            # ERROR was the one level with no colour at all: it printed in the
            # same ink as a routine INFO line, which is the exact failure this
            # panel exists to prevent.
            safe = f'<span style="color:{_ALERT};"><b>{safe}</b></span>'
        elif record.levelno == logging.WARNING:
            safe = f'<span style="color:{_WARN};"><b>{safe}</b></span>'

        try:
            self._emitter.sig.emit(safe)
        except RuntimeError:
            # Widget/emitter torn down during shutdown — drop the late record.
            pass

# Console formatter with ANSI coloring
class ConsoleFormatter(logging.Formatter):
    def format(self, record):
        msg = super().format(record)

        if "may have a typo" in msg or "correct it" in msg or "GPS missing" in msg:
            return f"\033[91m{msg}\033[0m"  # Red
        elif record.levelno == logging.WARNING:
            return f"\033[94m{msg}\033[0m"  # Blue
        return msg
    
class WarningCounter(logging.Filter):
    def __init__(self):
        super().__init__()
        self.count = 0

    def filter(self, record):
        if record.levelno == logging.WARNING:
            self.count += 1
        return True  # Always allow the record through


# Kept open for the whole run: faulthandler writes to the raw file descriptor
# at the moment of the crash, so the file must outlive every handler reset.
_crash_trace_file = None


def _enable_crash_trace(path: Path) -> None:
    """Write a Python stack trace into speciesviewer.log when SV dies below Python.

    A crash inside Qt (2026-10-20: a stale modal window after Read SD-card)
    ends the process with no exception and no log line — the log simply stops.
    faulthandler turns that into a "Fatal Python error" plus the stack of every
    thread, in the same file. Opened once; never raises."""
    global _crash_trace_file
    if _crash_trace_file is not None:
        return
    try:
        import faulthandler
        _crash_trace_file = open(path, "a", encoding="utf-8")
        faulthandler.enable(file=_crash_trace_file, all_threads=True)
    except Exception:
        _crash_trace_file = None


_startup_trace_file = None


def enable_startup_crash_trace() -> None:
    """The same crash trace from the first line of main(), into
    logs/startup-crash.log — before the log exists. A crash right after the
    splash (the 0.5.1.dev package on the laptop, 2026-11-28) otherwise left
    nothing at all: no log, and a windowed package has no console. Once the
    log is opened, _enable_crash_trace moves the trace there. Never raises."""
    global _startup_trace_file
    if _startup_trace_file is not None:
        return
    try:
        import faulthandler
        path = log_file("startup-crash.log")
        _startup_trace_file = open(path, "w", encoding="utf-8")
        faulthandler.enable(file=_startup_trace_file, all_threads=True)
    except Exception:
        _startup_trace_file = None
        return
    _install_fatal_hooks()


def _crash_note(text: str) -> None:
    """Into startup-crash.log, the log (once it exists) and a console if any."""
    for stream in (_startup_trace_file, _crash_trace_file, sys.stderr):
        try:
            if stream is not None:
                stream.write(text if text.endswith("\n") else text + "\n")
                stream.flush()
        except Exception:
            pass


# Backlog 1.26: once the main window is up, an error nobody caught inside a
# button, menu, key or timer handler is logged and shown — the program goes on.
_keep_running = False
_notifier = None          # QObject in the GUI thread; its signal carries a message across threads
_last_shown = {}          # error text -> time.monotonic() it was last shown
_box_open = False
SAME_ERROR_QUIET = 30     # s: the same error again within this time is only logged


def keep_running_after_errors() -> None:
    """Call in the GUI thread once the main window is up (just before
    app.exec()). From then on an uncaught error no longer ends the program."""
    global _keep_running, _notifier
    try:
        from PyQt6.QtCore import QObject, pyqtSignal

        class _Notifier(QObject):
            show = pyqtSignal(str, str)

        _notifier = _Notifier()
        _notifier.show.connect(_show_error_box)   # queued when emitted from another thread
        _keep_running = True
    except Exception:
        _keep_running = False


def _show_error_box(summary: str, details: str) -> None:
    """The short message, in the GUI thread. One box at a time; the same error
    again within SAME_ERROR_QUIET seconds is only logged (a handler that fails
    on every repaint must not bury the screen in boxes)."""
    global _box_open
    import time
    now = time.monotonic()
    if _box_open or now - _last_shown.get(summary, -1e9) < SAME_ERROR_QUIET:
        return
    _last_shown[summary] = now
    try:
        from PyQt6.QtWidgets import QApplication, QMessageBox
        box = QMessageBox(QApplication.activeWindow())
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Something went wrong")
        box.setText("Something went wrong inside SpeciesViewer, so what you just did "
                    "may not have finished. SpeciesViewer keeps running.")
        box.setInformativeText(f"{summary}\n\nThe details are in the log:\n{log_path()}")
        box.setDetailedText(details)
        _box_open = True
        box.exec()
    except Exception:
        pass
    finally:
        _box_open = False


def _report_error(etype, value, tb, where: str = "") -> bool:
    """Log an uncaught error and, when the program goes on, show it.
    True = the program goes on; False = it must stop (still starting up)."""
    import traceback
    details = "".join(traceback.format_exception(etype, value, tb))
    going_on = _keep_running and _notifier is not None
    _crash_note(("Unhandled Python error" + (f" in {where}" if where else "")
                 + (" — SpeciesViewer keeps running:\n" if going_on else " — SpeciesViewer stops:\n"))
                + details)
    try:
        logging.getLogger("speciesviewer").critical(
            f"Unhandled error{' in ' + where if where else ''}, SpeciesViewer "
            f"{'keeps running' if going_on else 'stops'}: {etype.__name__}: {value}")   # the traceback: _crash_note above
    except Exception:
        pass
    if going_on:
        try:
            _notifier.show.emit(f"{etype.__name__}: {value}", details)
        except Exception:
            pass
    return going_on


def _install_fatal_hooks() -> None:
    """The ways the program ends that the crash trace cannot see:

    - a Python error nobody caught inside a Qt slot or timer — PyQt calls
      qFatal unless sys.excepthook is replaced. Ours writes the traceback to
      startup-crash.log and the log; while starting up it then ends the
      program (os.abort: a half-built window is no use), once the main window
      is up (keep_running_after_errors) it shows a short message and the
      program goes on (backlog 1.26);
    - an error that ends a Python worker thread — logged and shown the same way;
    - Qt's own fatal message — the message handler writes it first."""
    import os
    import threading

    def _hook(etype, value, tb):
        if issubclass(etype, KeyboardInterrupt):
            sys.__excepthook__(etype, value, tb)
            return
        if not _report_error(etype, value, tb):
            os.abort()

    def _thread_hook(args):
        if args.exc_type is SystemExit:
            return
        _report_error(args.exc_type, args.exc_value, args.exc_traceback,
                      where=f"background task {getattr(args.thread, 'name', '')}".strip())

    sys.excepthook = _hook
    threading.excepthook = _thread_hook
    try:
        from PyQt6.QtCore import qInstallMessageHandler, QtMsgType
        def _qt_messages(kind, context, message):
            if kind in (QtMsgType.QtFatalMsg, QtMsgType.QtCriticalMsg):
                _crash_note(f"Qt {kind.name}: {message}")
            else:
                # Qt's warnings ("Unable to set geometry", font fallbacks, …) go
                # to the debug log, not the terminal: they never reach the user
                # and look like faults there. Still searchable when one matters.
                try:
                    logging.getLogger("speciesviewer").debug(f"Qt {kind.name}: {message}")
                except Exception:
                    pass
        global _qt_handler
        _qt_handler = _qt_messages          # keep a reference for Qt's lifetime
        qInstallMessageHandler(_qt_messages)
    except Exception:
        pass


_qt_handler = None


# Logger initializer
def init_logger(log_widget):
    from utils.config import debug_enabled
    logger = logging.getLogger("speciesviewer")
    logger.setLevel(logging.DEBUG if debug_enabled() else logging.INFO)
    # Qt's own JPEG decoder complains on the terminal about pictures it still
    # shows fine ("Corrupt JPEG data: premature end of data segment"). Nothing
    # to act on, so only with debug on.
    # The SFTP library's "[chan 0] Opened sftp connection" likewise.
    if not debug_enabled():
        from PyQt6.QtCore import QLoggingCategory
        QLoggingCategory.setFilterRules("qt.gui.imageio.jpeg.warning=false")
        logging.getLogger("paramiko").setLevel(logging.WARNING)
    logger.propagate = False
    logger.handlers.clear()
    # access to global counter
    warning_counter = WarningCounter()
    logger.addFilter(warning_counter)
    logger.warning_counter = warning_counter  # Attach for easy access    

    # File output. One log file per session: speciesviewer.log is always the current
    # run, and each earlier run is kept beside it as speciesviewer-<end time>.log (see
    # _archive_previous_log). The old mode="w" wiped the file on every start, so
    # the moment you restarted to look at what went wrong, the evidence was gone.
    path = log_path()
    _archive_previous_log(path)
    fh = logging.FileHandler(str(path), mode="a", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s]: %(message)s"))
    logger.addHandler(fh)

    # Console output. The default console encoding on Windows is cp1252, which
    # raises on any emoji in a log message and prints a whole "--- Logging error
    # ---" traceback (the file handler above is already utf-8). Make the stream
    # escape un-encodable characters instead of crashing.
    import sys
    console_stream = sys.stderr
    try:
        console_stream.reconfigure(errors="backslashreplace")
    except (AttributeError, ValueError):
        pass
    sh = logging.StreamHandler(console_stream)
    sh.setFormatter(ConsoleFormatter("%(message)s"))
    logger.addHandler(sh)

    _enable_crash_trace(path)

    # GUI output
    gui_handler = LogHandler(log_widget)
    logger.addHandler(gui_handler)

    # Say where the file is, every run. The log moved out of the launch
    # directory, so this line is the only thing that makes it findable — and it
    # is the first thing you want when asking someone to send you their log.
    logger.info(f"Log file: {path}  (earlier runs kept alongside as "
                f"{LOG_STEM}-<date>.log for {LOG_KEEP_DAYS} days)")

    # Global filters
    logger.addFilter(SuppressExifToolOutput())
    logger.addFilter(CapitalFirst())

    logger.debug("Logging configured")

    return logger
