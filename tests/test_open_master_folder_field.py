"""Open Master from Folder: the folder can be typed or pasted, and Choose
Folder starts where the typed path is (23 Dec 2026)."""
import pytest

pytest.importorskip("PyQt6")


_APP = []


@pytest.fixture
def dlg():
    from PyQt6.QtWidgets import QApplication
    _APP.append(QApplication.instance() or QApplication([]))   # kept: a dropped one crashes
    from gui.master_transfer_dialog import OpenMasterDialog
    d = OpenMasterDialog(None)
    yield d
    d.deleteLater()


def test_the_field_can_be_typed_in(dlg):
    assert not dlg.folder.isReadOnly()


def test_a_folder_that_does_not_exist_says_so(dlg, tmp_path):
    dlg.folder.setText(str(tmp_path / "no such folder"))
    dlg._typed()
    assert "There is no folder" in dlg.report.toPlainText()
    assert not dlg.open_btn.isEnabled() and dlg._plan is None


def test_a_typed_folder_without_a_master_is_read(dlg, tmp_path):
    dlg.folder.setText(f'"{tmp_path}"')                 # pasted with quotes
    dlg._typed()
    assert "No master found" in dlg.report.toPlainText()
    assert not dlg.open_btn.isEnabled()


def test_choose_folder_starts_at_the_typed_path(dlg, tmp_path, monkeypatch):
    import utils.start_folder as sf
    from PyQt6.QtWidgets import QFileDialog
    seen = {}
    monkeypatch.setattr(sf, "start_folder", lambda *c: seen.setdefault("c", c) and str(tmp_path))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                        staticmethod(lambda *a, **k: ""))   # cancelled
    dlg.folder.setText(str(tmp_path / "Master"))
    dlg._browse()
    assert seen["c"] == (str(tmp_path / "Master"),)
