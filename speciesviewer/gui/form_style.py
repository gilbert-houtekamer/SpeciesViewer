"""Forms laid out the same on the Mac as on Windows.

ONE JOB: a thin layer over the app's Qt style that changes only how a form
(QFormLayout) is laid out, nothing else of the look.

Why (2026-12-03): the native macOS style makes every form keep its fields at
their natural size and centres the whole form — the Configure Blog Post window
showed its explanation and its title field in a narrow column in the middle of
a wide window. Windows (and Fusion, used in dark mode) let fields grow to the
width of the window and keep the form on the left. These are the four hints
QFormLayout asks its style for; here they get the Windows answers.

INVARIANT: only the form-layout hints change; every other question goes to the
style underneath, untouched. A form that sets its own policy keeps it.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFormLayout, QProxyStyle, QStyle

_SH = QStyle.StyleHint
_ANSWERS = {
    _SH.SH_FormLayoutFieldGrowthPolicy:
        QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow.value,
    _SH.SH_FormLayoutFormAlignment:
        (Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop).value,
    _SH.SH_FormLayoutLabelAlignment:
        (Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter).value,
    _SH.SH_FormLayoutWrapPolicy: QFormLayout.RowWrapPolicy.DontWrapRows.value,
}


class WindowsLikeForms(QProxyStyle):
    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint in _ANSWERS:
            return int(_ANSWERS[hint])
        return super().styleHint(hint, option, widget, returnData)


def apply(app) -> None:
    """Put the layer over the app's current style (call after any setStyle,
    before setStyleSheet). Only on macOS; elsewhere forms already behave so."""
    import sys
    if sys.platform != "darwin":
        return
    base = app.style().name()
    app.setStyle(WindowsLikeForms(base))
