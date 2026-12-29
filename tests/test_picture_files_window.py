"""Files of this picture: what it shows, what may go, and where it goes."""
import json
from pathlib import Path

import pytest
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication, QMessageBox, QPushButton

_APP = QApplication.instance() or QApplication([])

from engine import picture_files as pf  # noqa: E402
from engine import trip_trash  # noqa: E402
from gui import picture_files_dialog as pd  # noqa: E402
from gui.picture_provider import VIEW_ONLY, PictureCollection  # noqa: E402

CAM = {"MakerNotes:SerialNumber": "1"}


class Col(PictureCollection):
    def __init__(self, folder, block=""):
        self.folder, self.block, self.forgot = Path(folder), block, []

    def __len__(self): return 1
    def item(self, i): return None
    def index_of(self, k): return 0
    def file_directory(self, k): return str(self.folder)
    def jpg_path(self, k): return Path(pf.best_jpg(pf.files_of(self.folder, k).jpgs))
    def jpg_delete_block(self, k): return self.block
    def forget_jpg(self, k, names, best): self.forgot.append((k, names, best.name))


@pytest.fixture
def day(tmp_path, monkeypatch):
    d = tmp_path / "2026-03-19"
    d.mkdir()
    for n in ("N1.jpg", "N1_DxO.jpg", "N1_DxO-small.jpg", "N10_DxO.jpg"):
        im = QImage(60, 40, QImage.Format.Format_RGB32)
        im.fill(0x808080)
        assert im.save(str(d / n))
    for n in ("N1.ORF", "N1.xmp", "N1.ORF.dop", "N1_DxO.jpg.dop", "blog.ini"):
        (d / n).write_text(n)
    monkeypatch.setattr(pd, "read_tags", lambda paths: {
        "N1.jpg": CAM, "N1_DxO.jpg": {"EXIF:Software": "DxO PhotoLab 9", **CAM}})
    monkeypatch.setattr(pd, "raw_with_crop", lambda *a, **k: None)
    return d


def _dlg(day, col=None, **kw):
    kw.setdefault("trash_dir", lambda j: trip_trash.day_trash_dir(j.parent))
    return pd.PictureFilesDialog(None, Col(day) if col is None else col, "n1", **kw)


def _deletes(d):
    return [b for b in d.findChildren(QPushButton) if b.text().startswith("Delete")
            and not b.isHidden() and d._area.widget().isAncestorOf(b)]


def _names(folder):
    return sorted(p.name for p in Path(folder).iterdir())


def test_lists_only_this_picture_without_web_copies(day):
    f = pf.files_of(day, "n1")
    assert [p.name for p in f.jpgs] == ["N1.jpg", "N1_DxO.jpg"]
    assert [p.name for p in f.originals] == ["N1.ORF"]
    assert {p.name for p in f.edits} == {"N1.xmp", "N1.ORF.dop", "N1_DxO.jpg.dop"}


def test_the_used_jpg_may_go_and_can_come_back(day, monkeypatch):
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: (
        asked.append(a[2]), QMessageBox.StandardButton.Yes)[1])
    col = Col(day)
    d = _dlg(day, col, blog_names=lambda: {"N1_DxO.jpg"})
    assert len(_deletes(d)) == 2
    before = _names(day)
    d._delete(day / "N1_DxO.jpg")
    for part in ("N1_DxO.jpg", "N1_DxO-small.jpg", "N1_DxO.jpg.dop", "will then use N1.jpg",
                 "The RAW picture and the other JPG stay.",
                 "in a blog"):
        assert part in asked[0]
    assert "N1.ORF" not in asked[0]
    assert d.changed and col.forgot[0][2] == "N1.jpg"
    assert "N1_DxO.jpg" not in _names(day) and "N1.ORF" in _names(day)
    assert _deletes(d) == []                                  # one JPG left: it stays
    (pic, files), = trip_trash.trash_pictures(day.parent, day.name)
    assert pic.name == "n1" and len(files) == 3
    trip_trash.restore_picture(pic, day)
    assert _names(day) == before


def test_no_answer_deletes_nothing(day, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: QMessageBox.StandardButton.Cancel)
    before = _names(day)
    _dlg(day)._delete(day / "N1.jpg")
    assert _names(day) == before


@pytest.mark.parametrize("kw,block", [({}, VIEW_ONLY), ({"frozen": True}, "")])
def test_view_only(day, monkeypatch, kw, block):
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: pytest.fail("asked"))
    before = _names(day)
    d = _dlg(day, Col(day, block), **kw)
    assert _deletes(d) == [] and d._block
    assert bool(d._note.text()) == bool(kw)                   # looking only: no words
    assert d._delete_part(day / "N1.jpg") is None             # nor in Compare
    d._delete(day / "N1.jpg")                                 # also when called directly
    assert _names(day) == before


def test_a_jpg_that_became_the_last_one_stays(day, monkeypatch):
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: pytest.fail("asked"))
    d = _dlg(day)
    (day / "N1.jpg").unlink()                                 # gone behind our back
    d._delete(day / "N1_DxO.jpg")
    assert (day / "N1_DxO.jpg").exists()


def test_a_locked_file_is_reported_and_nothing_moves(day, monkeypatch):
    from utils import safe_move
    real, said = safe_move.os.rename, []

    def rename(a, b):
        if str(a).endswith("-small.jpg"):
            raise PermissionError(13, "in use")
        real(a, b)
    monkeypatch.setattr(safe_move.os, "rename", rename)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: said.append(a[2]))
    before, col = _names(day), Col(day)
    _dlg(day, col)._delete(day / "N1_DxO.jpg")
    assert _names(day) == before and col.forgot == []
    assert "Nothing was deleted" in said[0]
    assert trip_trash.trash_pictures(day.parent, day.name) == []


def test_same_name_twice_in_the_trash(day):
    root = trip_trash.day_trash_dir(day)
    for text in ("one", "two"):
        (day / "N1.jpg").write_text(text)
        trip_trash.trash_files([day / "N1.jpg"], root, "n1")
    assert [(p.name, f[0].read_text()) for p, f in
            trip_trash.trash_pictures(day.parent, day.name)] == [("n1", "one"), ("n1 (2)", "two")]


def test_without_a_raw_the_original_stays():
    f = pf.PictureFiles(jpgs=[Path("P.jpg"), Path("P-JPG-1.jpg"), Path("P_DxO.jpg")])
    makers = {"P.jpg": pf.CAMERA, "P-JPG-1.jpg": pf.OURS, "P_DxO.jpg": "PhotoLab"}
    assert pf.keep_reason(Path("P.jpg"), f, makers)
    assert pf.keep_reason(Path("P_DxO.jpg"), f, makers)       # stars live in the used one
    assert pf.keep_reason(Path("P-JPG-1.jpg"), f, makers) == ""
    makers["P.jpg"] = "Lightroom"
    assert all(pf.keep_reason(p, f, makers) for p in f.jpgs)


@pytest.mark.parametrize("name,tags,maker", [
    ("a.jpg", {"EXIF:Software": "SpeciesViewer Make JPG"}, "Make JPG"),
    ("a.jpg", {"EXIF:Software": "Ver.1.0", **CAM}, "Camera"),
    ("a.jpg", {"XMP:CreatorTool": "Adobe Photoshop Lightroom Classic", **CAM}, "Lightroom"),
    ("a_DxO.jpg", {}, "PhotoLab"), ("a.jpg", {}, "Unknown")])
def test_maker(name, tags, maker):
    assert pf.maker_of(name, tags) == maker


def test_blog_list(tmp_path):
    assert pf.blog_jpgs(tmp_path) == set()
    (tmp_path / "admin").mkdir()
    f = tmp_path / "admin" / "blog_admin.csv"
    f.write_text("Day;BestJPGs\n1;\"['a.jpg', 'b.jpg']\"\n", encoding="utf-8")
    assert pf.blog_jpgs(tmp_path) == {"a.jpg", "b.jpg"}
    f.write_text("Day;BestJPGs\n1;[broken\n", encoding="utf-8")
    assert pf.blog_jpgs(tmp_path) is None


def test_lists_follow():
    row = {"Files": ["N1.ORF", "N1.jpg", "N1_DxO.jpg"], "BestJPG": "N1_DxO.jpg", "JPGSize": "9x9"}
    files = {"N1.ORF": {}, "N1.jpg": {"ImageSize": "6x4"}, "N1_DxO.jpg": {"ImageSize": "9x9"}}
    pf.drop_jpgs(row, files, ["n1_dxo.JPG"], Path("N1.jpg"))
    assert row == {"Files": ["N1.ORF", "N1.jpg"], "BestJPG": "N1.jpg", "JPGSize": "6x4"}
    assert set(files) == {"N1.ORF", "N1.jpg"}


def test_real_culling_collection(day, tmp_path):
    from gui.sidecar_provider import SidecarCollection
    c = SidecarCollection(sorted(p for p in day.iterdir() if p.suffix != ".ini"),
                          cache_root=tmp_path / "cache")
    assert c.jpg_delete_block("n1") == "" and c.jpg_path("n1").name == "N1_DxO.jpg"
    (day / "N1_DxO.jpg").unlink()
    c.forget_jpg("n1", ["N1_DxO.jpg"], day / "N1.jpg")
    assert c.jpg_path("n1").name == "N1.jpg"
    assert SidecarCollection([day / "N1.ORF"], cache_root=tmp_path / "cache",
                             readonly=True).jpg_delete_block("n1")


def _trip(day, saved):
    from types import SimpleNamespace as NS
    names = ["N1.ORF", "N1.jpg", "N1_DxO.jpg"]
    files = {n: {"File:FileName": n, "WindowsFileName": str(day / n), "ImageSize": "6x4",
                 "WindowsExtension": n.rsplit(".", 1)[1].lower()} for n in names}
    rows = {"n1": {"Files": names, "BestJPG": "N1_DxO.jpg", "Label": "", "Rating": ""}}
    return NS(fi=NS(files_dict=files, write_project_files=lambda: saved.append("files")),
              upn=NS(UniquePictureName_dict=rows,
                     write_project_summary=lambda: saved.append("pictures")))


def _yes(monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)


def test_real_day_grid(day, monkeypatch):
    from gui.preview_provider import PreviewCollection
    _yes(monkeypatch)
    saved = []
    c = PreviewCollection(_trip(day, saved))
    assert c.jpg_path("n1").name == "N1_DxO.jpg"
    _dlg(day, c)._delete(day / "N1_DxO.jpg")
    assert c.jpg_path("n1").name == "N1.jpg"
    assert c.fpr.upn.UniquePictureName_dict["n1"]["Files"] == ["N1.ORF", "N1.jpg"]
    assert c.fpr.upn.UniquePictureName_dict["n1"]["BestJPG"] == "N1.jpg"
    assert set(saved) == {"files", "pictures"}
    c.read_only = True
    assert "frozen" in c.jpg_delete_block("n1")


def test_real_trip_species_viewer(day, monkeypatch):
    from gui.rating_provider import RatingEditorCollection
    _yes(monkeypatch)
    saved = []
    fpr = _trip(day, saved)
    from types import SimpleNamespace as NS
    own = NS(files_dict=dict(fpr.fi.files_dict), write_project_files=lambda: saved.append("f"))
    objects = {day.name: (own, NS(write_project_summary=lambda: saved.append("p")))}
    c = RatingEditorCollection(fpr, objects, {"n1": day.name})
    _dlg(day, c)._delete(day / "N1_DxO.jpg")
    assert c.jpg_path("n1").name == "N1.jpg"
    assert "N1_DxO.jpg" not in own.files_dict and "N1_DxO.jpg" not in fpr.fi.files_dict
    assert saved == ["p", "f"]                               # the day's own lists only
    c._frozen_days = {day.name}
    assert "frozen" in c.jpg_delete_block("n1")
    c._master_keys = {"n1"}
    assert c.jpg_delete_block("n1") == VIEW_ONLY


@pytest.mark.parametrize("module,cls", [("gui.image_viewer", "ImagePreviewDialog"),
                                        ("gui.rating_editor", "RatingEditorDialog")])
def test_j_opens_it_for_the_focused_picture(module, cls):
    """The key handler itself, on a stand-in: J opens, Ctrl+J does not."""
    import importlib
    from types import SimpleNamespace as NS
    from PyQt6.QtCore import QEvent, Qt
    from PyQt6.QtGui import QKeyEvent
    viewer, opened = getattr(importlib.import_module(module), cls), []
    host = NS(_order=["n1"], _last_clicked_key="n1", columns=1, _collection=NS(item_for_key=None),
              open_picture_files=opened.append)
    for name in ("_cull_set_cursor", "_cull_refresh_key", "_cull_open_species", "_play_video",
                 "_cull_open_rating", "_cull_quick_species", "_cull_clipboard",
                 "_cull_after_key_edit"):
        setattr(host, name, lambda *a, **k: None)
    viewer.keyPressEvent(host, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_J,
                                         Qt.KeyboardModifier.NoModifier))
    assert opened == ["n1"]


def test_add_to_master_review_is_view_only():
    from gui.add_to_master import MicroTripReviewDialog
    assert MicroTripReviewDialog.picture_files_trash is None


def _compare(d):
    c = pd._Compare(d, d._files.jpgs, d._delete_part)
    return c, [b for b in c.findChildren(QPushButton) if b.text().startswith("Delete")]


def test_delete_from_compare(day, monkeypatch):
    answers = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: answers.pop(0))
    d = _dlg(day)
    c, buttons = _compare(d)
    assert len(buttons) == 2
    c.show()
    buttons[0].click()                                        # cancelled: still comparing
    assert c.isVisible() and (day / "N1.jpg").exists()
    buttons[0].click()
    assert not c.isVisible() and not (day / "N1.jpg").exists()
    assert (day / "N1_DxO.jpg").exists() and d.changed


def test_title_is_the_picture_not_one_of_its_jpgs(day):
    assert _dlg(day).windowTitle().endswith("— N1")


def test_grid_shows_the_jpg_the_website_uses(day):
    """A second export made after Read & Summarize must not take over the card."""
    from gui.preview_provider import PreviewCollection
    (day / "N1_DxO-1.jpg").write_bytes((day / "N1.jpg").read_bytes())
    c = PreviewCollection(_trip(day, []))
    assert c._extra_jpgs["n1"].name == "N1_DxO-1.jpg"
    assert c._display_source("n1").name == "N1_DxO.jpg" == c.jpg_path("n1").name


def _photo(w=1600, h=1200):
    """Something with detail everywhere, the same each time."""
    import numpy as np
    from PIL import Image
    rng, out = np.random.default_rng(5), np.zeros((h, w))
    for cell in (400, 100, 25, 8):
        small = Image.fromarray(rng.integers(0, 255, (h // cell + 1, w // cell + 1)).astype("uint8"))
        out += np.asarray(small.resize((w, h), Image.BICUBIC), dtype=float)
    return Image.fromarray((out / 4).astype("uint8"))


A = {"left": 0.3, "top": 0.35, "width": 0.4, "height": 0.4}
B = {"left": 0.45, "top": 0.3, "width": 0.15, "height": 0.3}


def test_crop_found_in_the_raw():
    from PIL import ImageEnhance

    from engine.crop_geometry import cut_pil, same
    from engine.crop_match import find_crop
    raw = _photo()
    for crop in (A, B):
        jpg = ImageEnhance.Contrast(cut_pil(raw, crop)).enhance(1.4)
        assert same(find_crop(jpg, raw), crop, tol=0.01)
    assert find_crop(raw, raw) == {}                          # not cropped
    assert find_crop(cut_pil(raw.rotate(180), A), raw) is None
    tilted = dict(A, angle=3.0)
    assert find_crop(cut_pil(raw, tilted), raw, tilted) == tilted


def test_a_box_per_crop_and_the_words(day, monkeypatch, tmp_path):
    from engine.crop_geometry import cut_pil
    raw = _photo()
    raw.save(tmp_path / "raw.jpg")
    names = {"N1.jpg": A, "N1_DxO.jpg": A, "N1_DxO-1.jpg": B}
    for n, crop in names.items():
        cut_pil(raw, crop).save(day / n)
    jpgs = [day / n for n in names]
    crops = pd.crops_of(jpgs, tmp_path / "raw.jpg", None)
    assert [n for _c, n in crops] == [["N1.jpg", "N1_DxO.jpg"], ["N1_DxO-1.jpg"]]
    assert pd.crops_of([], tmp_path / "raw.jpg", A) == [(A, [])]
    assert pd.crops_of([], tmp_path / "raw.jpg", None) == []

    d = _dlg(day)
    about = pd.wrapped("Original")
    d._show_crops(about, crops)
    assert about.text() == "Original, the coloured boxes show the crops"
    assert pd.BOX_COLOURS[0] in d._pics["N1.jpg"].styleSheet()
    assert pd.BOX_COLOURS[1] in d._pics["N1_DxO-1.jpg"].styleSheet()
    d._show_crops(about, crops[:1])
    assert about.text() == "Original, the yellow box shows the crop"


def test_no_delete_jpg_in_the_master_menu():
    from gui.master_ops import ALL_OPS
    assert "pin" in ALL_OPS and "delete_jpg" not in ALL_OPS


def test_compare_never_enlarges(day):
    big = QImage(6000, 4000, QImage.Format.Format_RGB32)
    big.fill(0x808080)
    assert big.save(str(day / "N1_DxO.jpg"))
    c, _buttons = _compare(_dlg(day))
    c.show()
    small, large = (label.pixmap() for label in c._labels)
    assert (small.width(), small.height()) == (60, 40)        # its own pixels
    assert 200 < large.width() < 6000                         # made to fit
