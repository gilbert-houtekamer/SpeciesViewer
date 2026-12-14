"""The CROP section: shapes, your own shapes, and the overlay following them."""
import pytest
from PyQt6.QtWidgets import QApplication


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def cache(monkeypatch):
    """The GUI cache in memory — a test never writes the real one."""
    import utils.gui_config as gc
    store = {}
    monkeypatch.setattr(gc, "get_cache_gui_section",
                        lambda s, k: store.get(s, {}).get(k, ""))
    monkeypatch.setattr(gc, "update_cache_gui_section",
                        lambda s, k, v: store.setdefault(s, {}).__setitem__(k, v))
    return store


def test_ratio_text_and_parse():
    from gui.crop_panel import parse_ratio, ratio_text
    assert ratio_text(1.5) == "3:2"
    assert ratio_text(16 / 9) == "16:9"
    assert ratio_text(2.39) == "2.39:1"
    assert parse_ratio("5:4") == 1.25
    assert parse_ratio("4 x 5") == 1.25          # either way round
    assert parse_ratio("3240×2160") == 1.5
    assert parse_ratio("2,39") == pytest.approx(2.39)
    for bad in ("", "abc", "0:3", "1:2:3", "50:1"):
        assert parse_ratio(bad) is None


def test_panel_starts_on_the_shape_used_last(app, cache):
    from gui.crop_panel import CropPanel
    p = CropPanel()
    p.start(4 / 3)
    assert p.ratio() == pytest.approx(4 / 3)          # Original by default
    assert p.shape_combo.currentText() == "Original (4:3)"
    cache["crop"] = {"shape": "16:9"}
    p.start(4 / 3)
    assert p.ratio() == pytest.approx(16 / 9)
    cache["crop"] = {"shape": "free"}
    p.start(4 / 3)
    assert p.ratio() is None


def test_panel_follows_an_existing_crop(app, cache):
    from gui.crop_panel import CropPanel
    p = CropPanel()
    p.start(1.5, existing=2 / 3, portrait=True)       # a 3:2 crop, upright
    assert p.shape_combo.currentText().startswith("Original")
    assert p.portrait()
    p.start(1.5, existing=1.8)                        # matches nothing listed
    assert p.ratio() is None


def test_your_own_shape_is_remembered(app, cache, monkeypatch):
    from gui.crop_panel import CropPanel, OWN
    p = CropPanel()
    p.start(1.5)
    monkeypatch.setattr(p, "_ask_own", lambda: 65 / 24)
    seen = []
    p.shape_changed.connect(lambda: seen.append(p.ratio()))
    p._on_activated(p._find(OWN))
    assert seen and seen[-1] == pytest.approx(65 / 24)
    assert cache["crop"]["own_shapes"] == "65:24"
    assert cache["crop"]["shape"] == "65:24"
    p.start(1.5)                                      # next time: still listed
    assert p.shape_combo.currentText() == "65:24"


def test_square_has_no_orientation(app, cache):
    from gui.crop_panel import CropPanel
    p = CropPanel()
    cache["crop"] = {"shape": "1:1"}
    p.start(1.5)
    p.set_portrait(False)
    assert not p.portrait_btn.isEnabled()


def _overlay(app):
    from gui.crop_overlay import CropOverlay
    o = CropOverlay()
    o.resize(600, 400)
    o.set_full_size(6000, 4000)
    return o


def test_overlay_free_draws_any_rectangle(app):
    from PyQt6.QtCore import QPointF
    o = _overlay(app)
    o.set_aspect(None)
    r = o._rect_from_anchor(QPointF(100, 100), QPointF(400, 150))
    assert (r.width(), r.height()) == (300, 50)
    r = o._rect_from_anchor(QPointF(100, 100), QPointF(900, -50))   # clamped
    assert (r.left(), r.top(), r.right(), r.bottom()) == (100, 0, 600, 100)


def test_overlay_reshape_keeps_centre_and_fits(app):
    o = _overlay(app)
    o.set_aspect(1.5)
    o.set_normalized({"left": 0.25, "top": 0.25, "width": 0.5, "height": 0.5})
    o.set_aspect(16 / 9, reshape=True)
    r = o._rect.normalized()
    assert r.width() / r.height() == pytest.approx(16 / 9)
    assert r.center().x() == pytest.approx(300) and r.center().y() == pytest.approx(200)
    o.set_aspect(1 / 4, reshape=True)               # tall: shrunk to the frame
    r = o._rect.normalized()
    assert r.height() <= 400 and r.width() / r.height() == pytest.approx(0.25)


def test_overlay_free_turns_the_rectangle(app):
    o = _overlay(app)
    o.set_aspect(None)
    o.set_normalized({"left": 0.25, "top": 0.25, "width": 0.5, "height": 0.25})
    assert not o.is_portrait()
    o.toggle_orientation()
    assert o.is_portrait()
    r = o._rect.normalized()
    assert (r.width(), r.height()) == (pytest.approx(100), pytest.approx(300))


def test_overlay_tells_the_panel(app):
    o = _overlay(app)
    seen = []
    o.changed.connect(lambda: seen.append(o.crop_pixels()))
    o.set_aspect(1.5)
    o.set_normalized({"left": 0, "top": 0, "width": 0.5, "height": 0.5})
    assert seen[-1] == (3000, 2000)


# ── Size: As drawn · 100 % · a print size for Make JPG ──────────────────────

@pytest.fixture
def settings(monkeypatch):
    """[createjpg] output_size in memory — a test never persists config."""
    import utils.config as cfg
    store = {}
    monkeypatch.setattr(cfg, "get_setting",
                        lambda s, k, fallback="": store.get((s, k), fallback))
    monkeypatch.setattr(cfg, "set_setting",
                        lambda s, k, v: store.__setitem__((s, k), v))
    return store


def test_parse_size():
    from gui.crop_panel import parse_size
    assert parse_size("3240×2160") == (3240, 2160)
    assert parse_size("1080 x 1920") == (1080, 1920)
    for bad in ("", "3240", "3240x", "50x50", "a x b"):
        assert parse_size(bad) is None


def test_a_print_size_sets_the_shape_and_make_jpg(app, cache, settings):
    from gui.crop_panel import CropPanel, SNAP, AS_DRAWN
    p = CropPanel()
    p.start(4 / 3)
    assert p.size_mode() == AS_DRAWN
    i = p._find_size((3240, 2160))
    p.size_combo.setCurrentIndex(i)
    p._on_size_activated(i)
    assert p.size_mode() == (3240, 2160)
    assert p.ratio() == pytest.approx(1.5)
    assert not p.shape_combo.isEnabled() and not p.portrait()
    assert settings[("createjpg", "output_size")] == "3240x2160"
    p.show_size((1200, 800))
    assert "enlarged" in p.size_lbl.text()
    i = p._find_size((1440, 2160))                   # a portrait print size
    p.size_combo.setCurrentIndex(i)
    p._on_size_activated(i)
    assert p.portrait() and not p.portrait_btn.isEnabled()
    p.size_combo.setCurrentIndex(1)                   # 100 %: shape is yours again
    p._on_size_activated(1)
    assert p.size_mode() == SNAP and p.shape_combo.isEnabled()
    assert settings[("createjpg", "output_size")] == ""
    assert p.ratio() == pytest.approx(4 / 3)          # back to Original


def test_make_jpg_fits_the_print_size():
    from PIL import Image
    from gui.preview_extract import fit_to_size
    assert fit_to_size(Image.new("RGB", (1500, 1000)), (3240, 2160)).size == (3240, 2160)
    assert fit_to_size(Image.new("RGB", (1601, 1000)), (3240, 2160)).size == (3240, 2024)
    assert fit_to_size(Image.new("RGB", (6000, 4000)), (1440, 2160)).size == (1440, 960)


def test_our_bake_is_recognised(tmp_path):
    from PIL import Image
    from engine.exif_writer import exiftool_write
    from gui.preview_extract import is_our_bake, MAKE_JPG_SOFTWARE
    ours, old, other = (tmp_path / n for n in ("a.jpg", "b.jpg", "c.jpg"))
    for f in (ours, old, other):
        Image.new("RGB", (64, 48)).save(f)
    exiftool_write(ours, [f"-Software={MAKE_JPG_SOFTWARE}"])
    exiftool_write(other, ["-Software=DxO PhotoLab 8"])
    try:
        assert is_our_bake(ours)
        assert is_our_bake(old)          # an older bake: no Software, no MakerNotes
        assert not is_our_bake(other)
    finally:
        import gui.preview_extract as pe   # not left for interpreter shutdown
        from engine.exif_writer import close_persistent_writer
        with pe._lock:
            pe._drop_helper()
        close_persistent_writer()


def test_overlay_starts_with_the_largest_crop(app):
    o = _overlay(app)
    o.set_aspect(16 / 9)
    o.fill_largest()
    r = o._rect.normalized()
    assert r.width() == pytest.approx(600) and r.height() == pytest.approx(337.5)
    assert not o.is_whole_frame()
    o.set_aspect(1.5)
    o.fill_largest()
    assert o.is_whole_frame()            # Original on a 3:2 frame: nothing to crop


def test_overlay_100_percent_never_more_than_2000(app):
    o = _overlay(app)
    o.set_aspect(1.5)
    o.fill_largest()                     # 6000 × 4000 px
    assert o.snap_to_standard() is None  # the button: too big, left alone
    assert o.snap_to_standard(shrink=True) == 2000
    assert o.crop_pixels() == (2000, 1333)


def test_culling_crop_tool_draws_on_the_raw_not_our_jpg(app, tmp_path, monkeypatch):
    """After Make JPG the picture's JPG IS the old crop; drawing a new crop on
    it showed the saved crop the wrong size and saved a new one elsewhere."""
    from PIL import Image
    import gui.sidecar_provider as sp
    import gui.thumb_cache as tc
    raw, jpg = tmp_path / "a.ARW", tmp_path / "a.jpg"
    raw.write_bytes(b"raw")
    Image.new("RGB", (40, 30)).save(jpg)               # a 4:3 crop of the frame
    frame = tmp_path / "frame.jpg"
    Image.new("RGB", (60, 40)).save(frame)             # the RAW's 3:2 frame
    monkeypatch.setattr(sp, "cached_jpg_for",
                        lambda src, _d: frame if src.suffix == ".ARW" else src)
    monkeypatch.setattr(tc, "cached_thumb_request",
                        lambda _c, _l, _k, _w, _s, produce, on_ready, **kw: on_ready(produce()))
    c = sp.SidecarCollection([str(raw), str(jpg)], cache_root=tmp_path / "cache")
    stem = next(iter(c._groups))
    got = []
    c.request_image(stem, None, got.append, crop=False)
    assert (got[-1].width(), got[-1].height()) == (60, 40)
    c.request_image(stem, None, got.append)            # the cull view: our JPG
    assert (got[-1].width(), got[-1].height()) == (40, 30)
