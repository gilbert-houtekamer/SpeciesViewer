"""A short note in a window's top-right corner that goes away by itself.

ONE JOB: show the one-line result of a key that opens nothing — "Copied
species: Jay", "Nothing copied yet — ⌘C copies a species first" — where the
user is looking, instead of only in the log.

Why (2026-12-04): ⌘V on a grid with nothing copied did nothing visible; the
message was in the log only.

INVARIANT: one note per window (a new one replaces the last); never takes the
keyboard focus and never blocks a click.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QLabel

SHOW_MS = 4000
_STYLE = ("background: rgba(40, 40, 40, 225); color: white; padding: 6px 12px;"
          " border-radius: 6px;")


def show_note(window, text: str, ms: int = SHOW_MS) -> QLabel | None:
    """Show *text* over *window* for *ms* milliseconds; returns the label."""
    text = (text or "").strip()
    if window is None or not text:
        return None
    label = getattr(window, "_sv_note", None)
    if label is None:
        label = QLabel(window)
        label.setStyleSheet(_STYLE)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        label.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        timer = QTimer(label)
        timer.setSingleShot(True)
        timer.timeout.connect(label.hide)
        label._timer = timer
        window._sv_note = label
    label.setText(text)
    label.adjustSize()
    label.move(max(0, window.width() - label.width() - 16), 12)
    label.show()
    label.raise_()
    label._timer.start(ms)
    return label
