"""The Window menu on the Mac.

ONE JOB: a Window menu in the Mac's menu bar, as Mac apps have, listing every
open SpeciesViewer window — dialogs included — to bring one to the front.

Why (2026-12-04): the Dock's right-click list leaves out dialogs such as the
AI window, and Ctrl+↓ (the app's windows side by side) did not work for him;
the Dock's "Show All Windows" did and was "perfect" — so that is here too, with
a key.

INVARIANT: only on the Mac (Windows has its taskbar); the list is made the
moment the menu opens, so it never shows a window that has gone.
"""
from __future__ import annotations

import logging

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QApplication, QMenu

logger = logging.getLogger("speciesviewer")

_NOT_LISTED = (Qt.WindowType.Popup, Qt.WindowType.ToolTip, Qt.WindowType.SplashScreen)

# The Dock's own "Show All Windows" (App Exposé of the app in front) is a Dock
# notification. Starting Mission Control with argument 2 did nothing here
# (macOS 27, 2026-12-04); this is what the Dock menu item sends.
_APP_EXPOSE = b"com.apple.expose.front.awake"


def show_all_windows() -> None:
    try:
        import ctypes
        cf = ctypes.cdll.LoadLibrary(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        hi = ctypes.cdll.LoadLibrary(
            "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        hi.CoreDockSendNotification.argtypes = [ctypes.c_void_p, ctypes.c_int]
        name = cf.CFStringCreateWithCString(None, _APP_EXPOSE, 0x08000100)  # UTF-8
        try:
            hi.CoreDockSendNotification(name, 0)
        finally:
            cf.CFRelease(name)
    except Exception as e:
        logger.info(f"Show All Windows: the Dock did not take it ({e})")


def open_windows() -> list:
    """The visible SpeciesViewer windows with a title, oldest first."""
    out = []
    for w in QApplication.topLevelWidgets():
        if (w.isVisible() and not isinstance(w, QMenu)
                and w.windowType() not in _NOT_LISTED
                and w.windowTitle().replace("[*]", "").strip()):
            out.append(w)
    return out


def bring_forward(w) -> None:
    if w.isMinimized():
        w.showNormal()
    w.raise_()
    w.activateWindow()


def _minimize() -> None:
    w = QApplication.activeWindow()
    if w is not None:
        w.showMinimized()


def add_to(menubar, parent) -> QMenu:
    """Put the Window menu in *menubar*, before Help when there is one."""
    menu = QMenu("Window", parent)
    menu.menuAction().setMenuRole(QAction.MenuRole.NoRole)
    fixed = []
    for text, key, fn in (("Minimize", "Ctrl+M", _minimize),
                          ("Show All Windows", "Ctrl+Alt+W", show_all_windows)):
        act = QAction(text, parent)                 # Ctrl = ⌘ on the Mac
        act.setMenuRole(QAction.MenuRole.NoRole)
        act.setShortcut(key)
        act.triggered.connect(fn)
        menu.addAction(act)
        fixed.append(act)
    menu.addSeparator()
    listed: list[QAction] = []

    def refill():
        for act in listed:
            menu.removeAction(act)
            act.deleteLater()
        listed.clear()
        active = QApplication.activeWindow()
        for w in open_windows():
            act = QAction(w.windowTitle().replace("[*]", "").strip(), menu)
            act.setMenuRole(QAction.MenuRole.NoRole)
            act.setCheckable(True)
            act.setChecked(w is active)
            act.triggered.connect(lambda _=False, w=w: bring_forward(w))
            menu.addAction(act)
            listed.append(act)

    menu.aboutToShow.connect(refill)
    menu._refill = refill                           # keep it (and for tests)
    help_act = next((a for a in menubar.actions() if a.text() == "Help"), None)
    if help_act is not None:
        menubar.insertMenu(help_act, menu)
    else:
        menubar.addMenu(menu)
    return menu
