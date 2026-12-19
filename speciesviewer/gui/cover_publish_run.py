"""Run engine.cover_publish off the GUI thread.

ONE JOB: after a trip's or album's picture was changed, put it on the website
in the background and show the outcome in the main window's status bar. When
the site's trip list names another picture, list the trip or album again (the
same step as Manage Publication ▸ List on the site), so the list page shows
the new one.

INVARIANT: the thread is owned by the main window (not by the dialog that
started it), so closing the dialog does not kill an upload half-way; a Python
reference is kept until the thread is finished. Listing again only happens
for a collection that is already listed (cover_publish checks that).
"""
from __future__ import annotations

import logging

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import QApplication, QLabel, QWidget

logger = logging.getLogger("speciesviewer")

_running: list = []          # keep threads alive until they finish


class _CoverThread(QThread):
    done = pyqtSignal(str, bool)

    def __init__(self, owner, root, kind, web_root, names):
        super().__init__(owner)
        self._args = (root, kind, web_root, names)

    def run(self):
        from engine.cover_publish import publish_cover
        try:
            msg, stale = publish_cover(*self._args)
        except Exception as e:                       # never let a thread die silently
            logger.warning(f"Updating the website picture failed: {e}")
            msg, stale = (f"The website could not be updated with the new "
                          f"picture ({e})."), False
        self.done.emit(msg, stale)


def _main_window(widget):
    w = widget
    while w is not None:
        if hasattr(w, "status_bar"):
            return w
        w = w.parent() if hasattr(w, "parent") else None
    for top in QApplication.topLevelWidgets():
        if hasattr(top, "status_bar"):
            return top
    return None


def _alive(widget) -> bool:
    try:
        return widget is not None and widget.isVisible()
    except RuntimeError:                 # the C++ side is gone (dialog closed)
        return False


def _relist(widget, main, kind):
    """List the active trip/album again: rewrites the trip list page (with the
    current picture name) and uploads the picture and banner."""
    from gui.batch import BatchModuleRunner
    from gui.menu import MenuSpec
    noun = "album" if kind == "album" else "trip"
    if kind == "album":
        import batch.svv5AddToMaster as job
    else:
        import batch.svr4UpdateTrips as job
    needs = ("status_label", "logger", "passed_parent")
    gui = widget if _alive(widget) and all(hasattr(widget, a) for a in needs) else None
    if gui is None:
        # The runner needs what a dialog has (a status line, the logger, the
        # main window); the dialog is closed, so a hidden stand-in gives them.
        gui = QWidget(main)
        gui.hide()
        gui.status_label = QLabel(gui)
        gui.logger = logger
        gui.passed_parent = main
    spec = MenuSpec(callback=None, batch_parms={
        "statusname":    "",
        "module_called": job.main,
        "before_msg":    f"Writing the website's trip list again, with the new {noun} picture…",
        "after_msg":     f"✅ The website's trip list shows the new {noun} picture.",
        "virttrip_mode": kind == "album",
    })
    BatchModuleRunner(gui, main).run(spec)


def publish_cover_in_background(widget, root, kind="trip", web_root=None,
                                names=None, report=None):
    """Start the upload. `report(msg)` (optional) is called with the outcome as
    well; the main window's status bar always shows it."""
    main = _main_window(widget)
    owner = main or widget
    if main is not None:
        try:
            main.status_bar.showMessage("Putting the new picture on the website…")
        except Exception:
            pass
    th = _CoverThread(owner, str(root), kind, web_root, names)

    def _say(msg):
        logger.info(msg)
        if main is not None:
            try:
                main.status_bar.showMessage(msg, 15000)
            except Exception:
                pass
        if report is not None:
            try:
                report(msg)
            except RuntimeError:        # the dialog was closed meanwhile
                pass

    def _finished(msg, stale):
        _say(msg)
        if not stale:
            return
        from engine.cover_publish import is_active
        noun, Noun = ("album", "Album") if kind == "album" else ("trip", "Trip")
        if is_active(root, kind) and main is not None:
            _relist(widget, main, kind)
        else:
            _say(f"The website's trip list still names another picture for this "
                 f"{noun}. Select the {noun}, then Manage {Noun} Publication ▸ "
                 f"List on the site.")

    th.done.connect(_finished)
    th.finished.connect(lambda: _running.remove(th) if th in _running else None)
    _running.append(th)
    th.start()
    return th
