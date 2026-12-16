"""Canon DPP's crop: read from the RAW, written only where there is none."""
from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QApplication

from engine import raw_crop, sidecarlib
from engine.raw_crop import Found, crop_from_tags

_APP = QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _close_exiftool():
    yield
    from engine.exif_writer import close_persistent_writer
    close_persistent_writer()


def _row(x, y, w, h, W=6960, H=4640, cw=None, ch=None, angle=0, **extra):
    t = {"CropActive": 1, "CropX": x, "CropY": y, "CropWidth": w, "CropHeight": h,
         "CropOriginalWidth": W, "CropOriginalHeight": H, "CropRotation": angle,
         "CropRotatedOriginalWidth": cw or W, "CropRotatedOriginalHeight": ch or H}
    return {f"CanonDR4:{k}": v for k, v in t.items()} | {"IFD0:Orientation": 1} | extra


def test_straight_crop_counts_from_the_top_left():
    f = crop_from_tags(_row(2814, 934, 3000, 2000))
    assert f.state == "crop" and not f.turned
    assert f.crop == pytest.approx({"left": 2814 / 6960, "top": 934 / 4640,
                                    "width": 3000 / 6960, "height": 2000 / 4640})


def test_turned_crop_lands_where_dpp_exported_it():
    f = crop_from_tags(_row(1134, 155, 3900, 2600, 5472, 3648, 5474, 3681, 0.6))
    assert f.turned
    # centre measured by matching DPP's own JPG to the full frame
    assert (f.crop["left"] + f.crop["width"] / 2) * 5472 == pytest.approx(3082, abs=5)
    assert (f.crop["top"] + f.crop["height"] / 2) * 3648 == pytest.approx(1432, abs=5)


def test_vertical_and_turned_crop_lands_where_dpp_exported_it():
    f = crop_from_tags(_row(2373, 2871, 2956, 4434, 8192, 5464, 8636, 9791, 27.58)
                       | {"IFD0:Orientation": 8, "CanonDR4:Rotation": 270})
    assert f.state == "crop"
    assert (f.crop["left"] + f.crop["width"] / 2) * 5464 == pytest.approx(2408, abs=3)
    assert (f.crop["top"] + f.crop["height"] / 2) * 8192 == pytest.approx(4481, abs=3)
    assert f.crop["width"] * 5464 == pytest.approx(2956)


def test_a_crop_drawn_back_to_the_edges_is_no_crop(tmp_path):
    raw = _raw_with_xmp(tmp_path, "a.CR3")
    sidecarlib.suggest_crop(str(raw), {"left": .0008, "top": 0, "width": .9985, "height": 1})
    assert not raw_crop.has_crop(raw)
    sidecarlib.suggest_crop(str(raw), {"left": .1, "top": 0, "width": .9, "height": 1})
    assert raw_crop.has_crop(raw)


def test_what_was_not_measured_is_left_alone():
    assert crop_from_tags({}).state == "none"
    assert crop_from_tags({"CanonDR4:CropActive": 0}).state == "none"
    assert crop_from_tags({"CanonDR4:CropActive": 0, "CanonVRD:CropActive": 1}).state == "old"
    assert crop_from_tags(_row(1, 1, 300, 200) | {"IFD0:Orientation": 8}).state == "rotated"
    assert crop_from_tags(_row(1, 1, 300, 200) | {"CanonDR4:Rotation": 90}).state == "rotated"
    assert crop_from_tags(_row(0, 0, 6960, 4640)).state == "none"       # whole picture
    assert crop_from_tags(_row(5000, 0, 3000, 2000)).state == "none"    # off the canvas


def _raw_with_xmp(tmp_path, name):
    raw = tmp_path / name
    raw.write_bytes(b"raw")
    raw.with_suffix(".xmp").write_text(
        sidecarlib.XMP_TEMPLATE.format(name=name) if hasattr(sidecarlib, "XMP_TEMPLATE")
        else "<x:xmpmeta xmlns:x='adobe:ns:meta/'><rdf:RDF xmlns:rdf="
             "'http://www.w3.org/1999/02/22-rdf-syntax-ns#'><rdf:Description rdf:about=''/>"
             "</rdf:RDF></x:xmpmeta>", encoding="utf-8")
    return raw


def test_fill_writes_the_crop_and_keeps_an_existing_one(tmp_path, monkeypatch):
    new, own = _raw_with_xmp(tmp_path, "a.CR3"), _raw_with_xmp(tmp_path, "b.CR2")
    mine = {"left": .1, "top": .1, "width": .5, "height": .5}
    canon = {"left": .25, "top": .25, "width": .25, "height": .25}
    sidecarlib.suggest_crop(str(own), mine)
    asked = []

    def read(paths):
        asked.extend(map(str, paths))
        return {p: Found("crop", canon) for p in asked}
    monkeypatch.setattr(raw_crop, "read", read)
    assert raw_crop.fill_missing([new, own, tmp_path / "c.NEF"]) == 1
    assert asked == [str(new)]
    crop = lambda p: sidecarlib.read_xmp_edits(str(p.with_suffix(".xmp")))["crop"]
    assert crop(new) == pytest.approx(canon) and crop(own) == pytest.approx(mine)
    assert new.read_bytes() == b"raw"


def test_unreadable_sidecar_counts_as_a_crop(tmp_path):
    raw = tmp_path / "a.CR3"
    raw.write_bytes(b"raw")
    raw.with_suffix(".xmp").write_text("not xml")
    assert raw_crop.has_crop(raw)


def test_summary_says_everything():
    from gui.raw_crop_dialog import summary_text
    box = {"left": 0, "top": 0, "width": .5, "height": .5}
    text = summary_text({1: Found("crop", box, True), 2: Found("none"),
                         3: Found("rotated"), 4: Found("unread")}, 2, 1)
    for part in ("1 picture has a crop made", "straightened", "1 picture has no crop",
                 "2 pictures already have", "1 picture has a different", "cannot read yet", "could not be read"):
        assert part in text


def test_menu_action_writes_after_apply(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    from gui import raw_crop_dialog as d
    raw = _raw_with_xmp(tmp_path, "a.CR3")
    box = {"left": .2, "top": .2, "width": .5, "height": .5}
    monkeypatch.setattr(raw_crop, "read", lambda paths: {p: Found("crop", box) for p in paths})
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    col = SimpleNamespace(raw_path=lambda k: raw, calls=[])
    col.set_crop = lambda k, c: col.calls.append((k, c)) or {"xmp": True}
    seen = []
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: None)
    assert d.get_crops(None, col, ["a"], seen.append) == 0 and not col.calls
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: self.defaultButton())
    assert d.get_crops(None, col, ["a"], seen.append) == 1
    assert col.calls == [("a", box)] and seen == ["a"]


def test_another_crop_is_replaced_only_when_ticked(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    from gui import raw_crop_dialog as d
    raw = _raw_with_xmp(tmp_path, "a.CR3")
    sidecarlib.suggest_crop(str(raw), {"left": .1, "top": .1, "width": .3, "height": .3})
    box = {"left": .2, "top": .2, "width": .5, "height": .5}
    monkeypatch.setattr(raw_crop, "read", lambda paths: {p: Found("crop", box) for p in paths})
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: self.defaultButton())
    col = SimpleNamespace(raw_path=lambda k: raw)
    col.set_crop = lambda k, c: sidecarlib.suggest_crop(str(raw), c)
    tick = []

    def run(self):
        assert not self.defaultButton().isEnabled()
        self.checkBox().setChecked(bool(tick))
        assert self.defaultButton().isEnabled() == bool(tick)
        return 0
    monkeypatch.setattr(QMessageBox, "exec", run)
    assert d.get_crops(None, col, ["a"], lambda k: None) == 0
    tick.append(1)
    assert d.get_crops(None, col, ["a"], lambda k: None) == 1
    assert raw_crop.own_crop(raw) == pytest.approx(box)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)   # now the same crop
    assert d.get_crops(None, col, ["a"], lambda k: None) == 0
