"""The default button of a question box shows its whole text: the thicker border
cut the left edge off the Y of "Yes" and the W of "Write" (30 Dec 2026)."""
import pytest

pytest.importorskip("PyQt6")


@pytest.mark.parametrize("text", ["&Yes", "Write", "Keep merged master"])
def test_the_default_button_leaves_room_for_its_text(text):
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import (QApplication, QMessageBox, QStyle,
                                 QStyleOptionButton)
    from gui import theme
    app = QApplication.instance() or QApplication([])
    before = app.styleSheet()
    app.setStyleSheet(theme.build_base_qss())
    yes = QMessageBox.StandardButton.Yes
    box = QMessageBox(QMessageBox.Icon.Question, "x", "Accept?",
                      yes | QMessageBox.StandardButton.No)
    try:
        button = box.button(yes)
        button.setText(text)
        box.show()
        app.processEvents()
        assert button.isDefault()
        opt = QStyleOptionButton()
        # Filled in by hand: on a Mac PyQt refuses button.initStyleOption() for a
        # button that Qt made itself.
        opt.initFrom(button)
        opt.text = button.text()
        opt.features = (QStyleOptionButton.ButtonFeature.DefaultButton
                        | QStyleOptionButton.ButtonFeature.AutoDefaultButton)
        room = button.style().subElementRect(
            QStyle.SubElement.SE_PushButtonContents, opt, button).width()
        need = button.fontMetrics().size(
            Qt.TextFlag.TextShowMnemonic.value, text).width()
        assert room >= need + 2, (room, need)
    finally:
        box.close()
        box.deleteLater()
        app.setStyleSheet(before)
