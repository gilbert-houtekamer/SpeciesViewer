"""The whole menu builds — a broken name inside build_menu_spec (e.g. an
`import batch.x` inside the function, which makes `batch` local and breaks every
earlier `batch.…` line) stopped the program right after the splash, 29 Nov."""
import pytest

pytest.importorskip("PyQt6")


def test_build_menu_spec(qtbot=None):
    from PyQt6.QtWidgets import QApplication, QMainWindow
    app = QApplication.instance() or QApplication([])  # noqa: F841
    import gui.menuspec as ms
    spec = ms.build_menu_spec(QMainWindow())
    assert "Get Wikipedia Texts…" in spec["Master"]
