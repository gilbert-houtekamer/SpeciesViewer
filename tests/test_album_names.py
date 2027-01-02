"""The album's picture window names a picture by the Names setting, with or
without a sidecar beside it (SVQ0006: the manual said it never did)."""
import pytest
from PIL import Image

NAMES = {"NLSoortNaam": "ijsvogel", "EngSoortNaam": "Common Kingfisher",
         "WetSoortNaam": "Alcedo atthis", "Headline": "", "subject": "Common Kingfisher"}
FIRST = {"nl_en_sci": "ijsvogel", "en_nl": "Common Kingfisher", "sci_en": "Alcedo atthis"}


@pytest.mark.parametrize("profile", FIRST)
@pytest.mark.parametrize("sidecar", [True, False])
def test_album_window_follows_the_names_setting(tmp_path, monkeypatch, profile, sidecar):
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from gui.image_viewer import ImagePreviewDialog
    folder = tmp_path / "alcedo atthis"
    folder.mkdir()
    jpg = folder / "x.jpg"
    Image.new("RGB", (60, 40)).save(jpg)
    if sidecar:
        (folder / "x.xmp").write_text("")
    dlg = ImagePreviewDialog(file_list=[jpg], source_label=str(tmp_path), mode="all",
                             readonly=True, name_hints={str(jpg): NAMES}, name_profile=profile)
    try:
        item = dlg._collection.item(0)
        assert item.display_name == FIRST[profile]
        assert item.display_lines[0][0] == FIRST[profile]
    finally:
        dlg.close()
        app.processEvents()
