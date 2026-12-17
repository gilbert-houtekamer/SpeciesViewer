"""Crops of a turned picture (horizon correction): the geometry, the sidecars, the cut.

The numbers come from real files, measured 2026-12-17 by matching the JPGs of
PhotoLab 9, Canon's DPP and Lightroom to the full frame."""
import math

import numpy as np
import pytest
from PIL import Image
from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from engine import crop_geometry as g
from engine import sidecarlib
from gui.crop_overlay import CropOverlay

_APP = QApplication.instance() or QApplication([])

PL_6D = {"left": .25696840882301331, "top": .27007550001144409,
         "width": .50757449865341187, "height": .5074353814125061, "angle": 5.0}


@pytest.fixture(autouse=True)
def _close_exiftool():
    yield
    from engine.exif_writer import close_persistent_writer
    close_persistent_writer()


def test_photolab_crop_lands_where_photolab_exported_it():
    cx, cy, w, h = g.in_picture(PL_6D, 5472, 3648)
    assert (w, h) == pytest.approx((2928, 2086), abs=1)         # the JPG's own size
    assert (cx, cy) == pytest.approx((2805, 1915), abs=5)


def test_lightroom_corners_give_its_exported_crop():
    crop = g.from_adobe(.056, .091467, .867664, .980167, 2.41195, 5568, 3712)
    assert g.angle_of(crop) == pytest.approx(-2.41195)
    cx, cy, w, h = g.in_picture(crop, 5568, 3712)
    assert (cx, cy) == pytest.approx((2572, 1989), abs=2)
    assert w / h == pytest.approx(800 / 534, abs=.003)


@pytest.mark.parametrize("orientation,w,h", [(1, 5472, 3648), (3, 5472, 3648),
                                             (6, 3648, 5472), (8, 3648, 5472)])
@pytest.mark.parametrize("angle", [5.0, -12.5])
def test_there_and_back(orientation, w, h, angle):
    crop = PL_6D | {"angle": angle}
    x = g.to_adobe(crop, w, h, orientation)
    back = g.from_adobe(x["left"], x["top"], x["right"], x["bottom"], x["angle"],
                        w, h, orientation)
    assert g.same(back, crop, 1e-9)


def test_lightroom_keeps_a_vertical_crop_as_the_sensor_has_it():
    # 2016 Nikon D500, Orientation 6: crs 0.494-0.939 x 0-1; the exported JPG is the
    # full width of the upright picture.
    crop = g.from_adobe(.494498, 0, .938942, 1, 0.001, 3712, 5568, 6)
    assert crop["width"] == pytest.approx(1, abs=.001)
    assert (crop["top"], crop["height"]) == pytest.approx((.494498, .444444), abs=.001)


XMP = ("<x:xmpmeta xmlns:x='adobe:ns:meta/'><rdf:RDF xmlns:rdf="
       "'http://www.w3.org/1999/02/22-rdf-syntax-ns#'><rdf:Description rdf:about='' "
       "xmlns:exif='http://ns.adobe.com/exif/1.0/' xmlns:tiff='http://ns.adobe.com/tiff/1.0/' "
       "exif:PixelXDimension='5472' exif:PixelYDimension='3648' tiff:Orientation='{o}'/>"
       "</rdf:RDF></x:xmpmeta>")
DOP = ("Sidecar = {\nSource = {\nItems = {\n{\nSettings = {\nBase = {\nCropActive = false,\n"
       "KeystoningHorizon = 0,\n}\n,\nOverrides = {\nExposureActive = false,\n}\n,\n}\n,\n}\n"
       ",\n}\n,\n}\n,\n}\n")


def _picture(tmp_path, dop=True, orientation=1):
    raw = tmp_path / "a.CR2"
    raw.write_bytes(b"raw")
    raw.with_suffix(".xmp").write_text(XMP.format(o=orientation), encoding="utf-8")
    if dop:
        (tmp_path / "a.CR2.dop").write_text(DOP, encoding="utf-8")
    return raw


@pytest.fixture
def no_photolab(monkeypatch):
    monkeypatch.setattr("utils.photolab_process.photolab_running", lambda: False)


@pytest.mark.parametrize("orientation", [1, 8])
def test_both_sidecars_give_the_crop_back(tmp_path, no_photolab, orientation):
    from gui.picture_provider import crop_for, verify_crop_written
    raw = _picture(tmp_path, orientation=orientation)
    res = sidecarlib.suggest_crop(str(raw), PL_6D)
    assert res["dop"] and res["xmp"]
    assert g.same(sidecarlib.read_dop_overrides(str(raw) + ".dop")["crop"], PL_6D, 1e-9)
    assert g.same(crop_for(raw), PL_6D, 1e-6)
    assert verify_crop_written(raw, PL_6D, res)
    assert sidecarlib.handover_to_photolab([raw]) == {"done": [], "waiting": []}


def test_a_straight_crop_takes_the_turning_out_again(tmp_path, no_photolab):
    raw = _picture(tmp_path)
    sidecarlib.suggest_crop(str(raw), PL_6D)
    straight = {"left": .1, "top": .1, "width": .5, "height": .5}
    sidecarlib.suggest_crop(str(raw), straight)
    text = (tmp_path / "a.CR2.dop").read_text(encoding="utf-8")
    assert "KeystoningHorizonActive" not in text
    assert "angle" not in sidecarlib.read_dop_overrides(str(raw) + ".dop")["crop"]
    assert "angle" not in sidecarlib.read_xmp_edits(str(raw.with_suffix(".xmp")))["crop"]


def test_an_old_copy_of_photolabs_numbers_means_what_photolab_means(tmp_path, no_photolab):
    raw = _picture(tmp_path)
    sidecarlib.write_dop_edits(str(raw) + ".dop", crop=PL_6D)
    from engine.exif_writer import exiftool_write
    c = PL_6D
    exiftool_write(str(raw.with_suffix(".xmp")), [      # as 0.6.4b2 and older did
        f"-XMP-crs:CropLeft={c['left']}", f"-XMP-crs:CropTop={c['top']}",
        f"-XMP-crs:CropRight={c['left'] + c['width']}",
        f"-XMP-crs:CropBottom={c['top'] + c['height']}",
        "-XMP-crs:CropAngle=-5", "-XMP-crs:HasCrop=True"])
    assert g.same(sidecarlib.read_xmp_edits(str(raw.with_suffix(".xmp")))["crop"], c)


def test_turned_crop_without_a_picture_size_is_reported_not_guessed(tmp_path):
    xmp = tmp_path / "b.xmp"
    xmp.write_text(XMP.format(o=1).replace("exif:PixelXDimension='5472' ", ""),
                   encoding="utf-8")
    assert sidecarlib.write_xmp_edits(str(xmp), crop=PL_6D) is False
    assert "Crop" not in xmp.read_text(encoding="utf-8")


def _sloping_line():
    """A 1200x800 picture with a horizon that slopes 6 degrees down to the right."""
    y, x = np.mgrid[0:800, 0:1200]
    edge = 400 + (x - 600) * math.tan(math.radians(6))
    return Image.fromarray(np.where(y < edge, 220, 40).astype("uint8")).convert("RGB")


def _horizon(a):
    """The row of the edge, at the left and the right side of the cut picture."""
    return [int(np.argmax(a[:, c] < 130)) for c in (5, a.shape[1] - 6)]


def test_both_cutters_level_the_horizon_and_agree():
    from PyQt6.QtGui import QImage
    from gui.picture_provider import apply_crop
    im = _sloping_line()
    crop = g.from_picture(600, 400, 600, 400, 1200, 800, -6.0)
    cut = np.asarray(g.cut_pil(im, crop).convert("L"))
    assert cut.shape == (400, 600)
    left, right = _horizon(cut)
    assert left == pytest.approx(200, abs=2) and right == pytest.approx(200, abs=2)
    q = QImage(im.tobytes(), 1200, 800, 3600, QImage.Format.Format_RGB888)
    out = apply_crop(q, crop).convertToFormat(QImage.Format.Format_Grayscale8)
    b = out.constBits(); b.setsize(out.sizeInBytes())
    qa = np.frombuffer(b, "uint8").reshape(out.height(), out.bytesPerLine())[:, :out.width()]
    assert qa.shape == cut.shape
    assert np.abs(qa.astype(int) - cut).mean() < 1.5


# ── the crop tool ────────────────────────────────────────────────────────────
def _inside(ov):
    r = ov._rect.normalized()
    pw, ph = ov._picture()
    for p in (r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()):
        x, y = ov._to_picture(p)
        assert -.01 <= x <= pw + .01 and -.01 <= y <= ph + .01


def _turn(ov, angle, w=900, h=600):
    cw, ch = g.canvas(w, h, angle)
    ov.set_frame(0, 0, round(cw), round(ch), angle, w / h)


@pytest.fixture
def ov():
    o = CropOverlay()
    o.set_aspect(1.5)
    o.set_full_size(6000, 4000)
    _turn(o, 0.0)
    yield o
    o.deleteLater()


def test_turning_never_shows_an_empty_corner_and_turns_back(ov):
    ov.fill_largest()
    for a in (3, 10, 45, -20):
        _turn(ov, a)
        _inside(ov)
    _turn(ov, 0.0)
    assert ov.is_whole_frame()
    small = {"left": .6, "top": .05, "width": .35, "height": .35}
    ov.set_normalized(small)
    for a in (8, 30, -8):
        _turn(ov, a)
        _inside(ov)
    _turn(ov, 0.0)
    assert g.same(ov.normalized(), small, .002)


def test_the_crop_stays_on_its_subject_and_keeps_its_size(ov):
    ov.set_normalized({"left": .4, "top": .3, "width": .2, "height": .2})
    size = ov.crop_pixels()
    _turn(ov, 7.0)
    crop = ov.normalized()
    assert crop["angle"] == 7.0
    assert ov.crop_pixels() == pytest.approx(size, abs=8)
    cx, cy, _, _ = g.in_picture(crop, 900, 600)
    assert (cx, cy) == pytest.approx((450, 240), abs=2)


@pytest.mark.parametrize("aspect", [1.5, None])
def test_drawing_and_dragging_stay_on_the_turned_picture(ov, aspect):
    ov.set_aspect(aspect)
    _turn(ov, 15.0)
    L = Qt.MouseButton.LeftButton
    W, H = ov.width(), ov.height()
    for start, end in (((W // 2, H // 2), (W - 2, H - 2)), ((W // 2, H // 2), (3, H - 3)),
                       ((2, 2), (W // 2, H // 2)), ((W // 2, H // 2), (W - 3, 3))):
        ov.set_normalized(None)
        QTest.mousePress(ov, L, pos=QPoint(*start))
        QTest.mouseMove(ov, QPoint(*end))
        QTest.mouseRelease(ov, L, pos=QPoint(*end))
        assert ov.has_crop()
        _inside(ov)
        c = ov._rect.center().toPoint()                  # now push it to a corner
        QTest.mousePress(ov, L, pos=c)
        QTest.mouseMove(ov, QPoint(*start))
        QTest.mouseRelease(ov, L, pos=QPoint(*start))
        _inside(ov)


@pytest.mark.parametrize("line,more", [((200, 300, 700, 350), -5.71),
                                       ((700, 350, 200, 300), -5.71),
                                       ((400, 100, 430, 500), 4.29)])
def test_a_line_along_the_horizon_tells_how_far_to_turn(ov, line, more):
    got = []
    ov.levelled.connect(got.append)
    ov.fill_largest()
    before = ov.normalized()
    ov.start_level()
    L = Qt.MouseButton.LeftButton
    QTest.mousePress(ov, L, pos=QPoint(*line[:2]))
    QTest.mouseMove(ov, QPoint(*line[2:]))
    QTest.mouseRelease(ov, L, pos=QPoint(*line[2:]))
    assert got == [pytest.approx(more, abs=.1)]
    assert not ov.levelling() and ov.normalized() == before


def test_the_panel_shows_an_angle_and_reports_yours(monkeypatch):
    import gui.crop_panel as cp
    monkeypatch.setattr(cp, "_set_output_size", lambda s: None)
    p, got = cp.CropPanel(), []
    p.angle_changed.connect(got.append)
    p.show_angle(27.58)                    # beyond the slider, rounded on show
    assert not got and p.angle_slider.value() == 150
    p.angle_slider.setValue(-23)
    p.straight_btn.click()
    assert got == [-2.3, 0.0] and p.angle_slider.value() == 0


def test_the_size_of_a_vertical_crop_counts_the_upright_picture(tmp_path):
    from types import SimpleNamespace
    from gui.large_image_view import _cropped_size_text
    item = SimpleNamespace(crop_rect={"left": 0, "top": 0, "width": .5, "height": .25},
                           exif=SimpleNamespace(dimensions="5472x3648"))
    raw = _picture(tmp_path, orientation=8)
    assert _cropped_size_text(item, raw) == "1824x1368"
    raw = _picture(tmp_path, orientation=1)
    assert _cropped_size_text(item, raw) == "2736x912"
