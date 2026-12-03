"""Forms on the Mac laid out as on Windows (gui/form_style.py): the four
QFormLayout hints changed, everything else left to the style underneath."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QFormLayout, QLineEdit, QWidget

from gui.form_style import WindowsLikeForms


def test_a_form_grows_and_sits_left():
    app = QApplication.instance() or QApplication([])
    style = WindowsLikeForms(app.style().name())
    w = QWidget()
    w.setStyle(style)
    form = QFormLayout(w)
    form.addRow("Title:", QLineEdit())
    assert form.fieldGrowthPolicy() == QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
    assert form.formAlignment() == Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
    assert form.labelAlignment() == Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter


def test_other_questions_go_to_the_style_underneath():
    app = QApplication.instance() or QApplication([])
    base = app.style()
    style = WindowsLikeForms(base.name())
    from PyQt6.QtWidgets import QStyle
    hint = QStyle.StyleHint.SH_ToolTip_WakeUpDelay
    assert style.styleHint(hint) == base.styleHint(hint)
