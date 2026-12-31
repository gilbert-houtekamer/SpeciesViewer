"""PhotoLab's .dop and the .xmp hold a different crop: which one counts, what is
handed over, and what Sync does. Never may our older crop replace PhotoLab's."""
import os

import pytest

from engine import held_edits, sidecarlib as s
from engine.crop_geometry import same
from gui.picture_provider import crop_for, exposure_for
from test_crop_turned import DOP, XMP

A = {"left": .1, "top": .1, "width": .5, "height": .5}
B = {"left": .2, "top": .3, "width": .4, "height": .4, "angle": 5.0}
C = {"left": .3, "top": .2, "width": .3, "height": .3}


@pytest.fixture(autouse=True)
def _close_exiftool():
    yield
    from engine.exif_writer import close_persistent_writer
    close_persistent_writer()


@pytest.fixture
def photolab(monkeypatch):
    state = {"on": False}
    monkeypatch.setattr("utils.photolab_process.photolab_running_lately",
                        lambda: state["on"])
    monkeypatch.setattr("utils.photolab_process.photolab_running", lambda: state["on"])
    return state


@pytest.fixture
def raw(tmp_path, monkeypatch):
    monkeypatch.setattr(held_edits, "_entries", {})
    monkeypatch.setattr(held_edits, "_file", lambda: tmp_path / "app" / "held.json")
    day = tmp_path / "day"
    day.mkdir()
    p = day / "a.CR2"
    p.write_bytes(b"raw")
    p.with_suffix(".xmp").write_text(XMP.format(o=1), encoding="utf-8")
    (day / "a.CR2.dop").write_text(DOP, encoding="utf-8")
    return p


def _dop(raw):
    return s.read_dop_overrides(str(raw) + ".dop")


def _xmp(raw):
    return s.read_xmp_edits(str(raw.with_suffix(".xmp")))


def _newer(path):
    t = os.path.getmtime(path) + 100
    os.utime(path, (t, t))


def _crop_in_photolab(raw, crop):
    s.write_dop_edits(str(raw) + ".dop", crop=crop)


def test_a_crop_made_again_in_photolab_counts_even_after_a_star_here(raw, photolab):
    s.suggest_crop(str(raw), A)
    _crop_in_photolab(raw, B)
    _newer(raw.with_suffix(".xmp"))            # a rating or colour renewed the .xmp
    assert same(crop_for(raw), B)
    assert s.handover_to_photolab([raw])["done"] == []
    assert same(_dop(raw)["crop"], B)
    assert s.sync_sidecars(str(raw)) == "DOP->XMP: crop, angle=5.00"
    assert same(_xmp(raw)["crop"], B)
    assert s.sync_sidecars(str(raw)) is None   # and then there is nothing left to do


def test_a_held_crop_counts_and_is_handed_over_once(raw, photolab):
    s.suggest_crop(str(raw), A)
    photolab["on"] = True
    assert s.suggest_crop(str(raw), B)["dop_held"]
    _newer(str(raw) + ".dop")                  # PhotoLab rewrote it after a colour
    assert same(crop_for(raw), B) and same(_dop(raw)["crop"], A)
    held_edits._entries = None                 # SpeciesViewer was closed and opened
    assert same(crop_for(raw), B)
    assert s.handover_to_photolab([raw])["done"] == [(str(raw), ["crop"])]
    assert same(_dop(raw)["crop"], B)
    _crop_in_photolab(raw, A)                  # undone in PhotoLab: that stays
    assert same(crop_for(raw), A)
    assert s.handover_to_photolab([raw])["done"] == []


def test_photolabs_later_crop_beats_a_held_one(raw, photolab):
    s.suggest_crop(str(raw), A)
    photolab["on"] = True
    s.suggest_crop(str(raw), B)
    _crop_in_photolab(raw, C)
    assert same(crop_for(raw), C)
    assert s.handover_to_photolab([raw])["done"] == []
    assert same(_dop(raw)["crop"], C)


def test_a_held_crop_travels_with_a_copy(raw, photolab, tmp_path):
    s.suggest_crop(str(raw), A)
    photolab["on"] = True
    s.suggest_crop(str(raw), B)
    master = tmp_path / "master"
    master.mkdir()
    for f in raw.parent.iterdir():
        (master / f.name).write_bytes(f.read_bytes())
    s.handover_to_photolab([raw])
    assert same(crop_for(master / raw.name), B)
    assert len(s.handover_to_photolab([master / raw.name])["done"]) == 1


def test_a_recipe_made_after_our_crop_gets_it(raw, photolab):
    photolab["on"] = True
    s.suggest_crop(str(raw), B)                # its .dop holds no crop yet
    assert same(crop_for(raw), B)
    assert s.handover_to_photolab([raw])["done"] == [(str(raw), ["crop"])]


def test_lightrooms_newer_crop_counts_but_not_its_exposure_zero(raw, photolab):
    s.suggest_crop(str(raw), A)
    s.write_dop_edits(str(raw) + ".dop", exposure=-.5)
    x = raw.with_suffix(".xmp")
    s.write_xmp_edits(str(x), crop=C, exposure=0.0)
    text = x.read_text(encoding="utf-8")
    start = text.index("<x:xmpmeta")
    end = text.index(">", start)
    x.write_text(text[:start] + "<x:xmpmeta xmlns:x='adobe:ns:meta/' "
                 "x:xmptk='Adobe XMP Core 7.0'" + text[end:], encoding="utf-8")
    _newer(x)
    assert same(crop_for(raw), C)
    assert exposure_for(raw) == -.5
    assert s.sync_sidecars(str(raw)) == "DOP->XMP: exposure=-0.5; XMP->DOP: crop"


def test_a_held_exposure(raw, photolab):
    s.suggest_exposure(str(raw), -1.0)
    photolab["on"] = True
    s.suggest_exposure(str(raw), .33)
    assert exposure_for(raw) == pytest.approx(.33)
    assert s.handover_to_photolab([raw])["done"] == [(str(raw), ["exposure"])]
    assert _dop(raw)["exposure"] == pytest.approx(.33)


def test_a_thumbnail_on_disk_belongs_to_one_crop(tmp_path):
    from gui.thumb_cache import disk_thumb_path, drop_disk_thumbs, stem_for_crop
    assert stem_for_crop("a", None) == "a"
    names = {stem_for_crop("a", c) for c in (A, B, B | {"angle": 4.0})}
    assert len(names) == 3
    for n in names:
        disk_thumb_path(tmp_path, n, 400).write_bytes(b"x")
    drop_disk_thumbs(tmp_path, "a")
    assert not list(tmp_path.iterdir())


def _crop_removed_in_photolab(raw):
    dop = str(raw) + ".dop"
    with open(dop, encoding="utf-8", newline="") as f:
        text = f.read()
    with open(dop, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace("CropActive = true", "CropActive = false"))


def test_a_crop_removed_in_photolab_stays_removed(raw, photolab):
    s.suggest_crop(str(raw), A)                # .dop and .xmp both get ours
    _crop_removed_in_photolab(raw)
    assert _dop(raw)["crop"] is None and same(_xmp(raw)["crop"], A)
    assert crop_for(raw) is None
    held_edits._entries = None                 # also after a restart
    assert crop_for(raw) is None
    assert s.handover_to_photolab([raw])["done"] == []   # not put back
    s.sync_sidecars(str(raw))
    assert _dop(raw)["crop"] is None


def test_a_handed_over_crop_removed_in_photolab_stays_removed(raw, photolab):
    photolab["on"] = True
    s.suggest_crop(str(raw), B)                # held: .xmp only
    assert s.handover_to_photolab([raw])["done"] == [(str(raw), ["crop"])]
    _crop_removed_in_photolab(raw)
    assert crop_for(raw) is None
    assert s.handover_to_photolab([raw])["done"] == []


def test_a_crop_the_dop_never_had_still_counts(raw, photolab):
    s.write_xmp_edits(str(raw.with_suffix(".xmp")), crop=C)   # e.g. Lightroom / camera
    assert _dop(raw)["crop"] is None
    assert same(crop_for(raw), C)
    assert s.handover_to_photolab([raw])["done"] == [(str(raw), ["crop"])]


def test_a_new_crop_after_a_removal_counts_again(raw, photolab):
    s.suggest_crop(str(raw), A)
    _crop_removed_in_photolab(raw)
    photolab["on"] = True
    s.suggest_crop(str(raw), C)                # held: a new crop of ours
    assert same(crop_for(raw), C)
    assert s.handover_to_photolab([raw])["done"] == [(str(raw), ["crop"])]


def test_the_editor_can_tell_what_photolab_does_not_have_yet(raw, photolab):
    done = s.suggest_crop(str(raw), A)
    assert s.waiting_for_photolab(raw) == [] and "PhotoLab and Lightroom" in s.saved_where(done)
    photolab["on"] = True
    held = s.suggest_crop(str(raw), B)
    s.suggest_exposure(str(raw), 1.0)
    assert s.waiting_for_photolab(raw) == ["crop", "exposure"]
    assert "does not have it yet" in s.saved_where(held)
    s.handover_to_photolab([raw])
    assert s.waiting_for_photolab(raw) == []
    s.suggest_crop(str(raw), A)
    _crop_in_photolab(raw, C)                  # PhotoLab's own later crop counts
    assert s.waiting_for_photolab(raw) == []


def test_a_crop_without_a_dop_waits_until_it_is_handed_over(raw, photolab):
    dop = raw.with_name(raw.name + ".dop")
    recipe = dop.read_text(encoding="utf-8")
    dop.unlink()
    photolab["on"] = True
    assert s.waiting_for_photolab(raw) == []   # nothing changed here
    s.suggest_crop(str(raw), B)
    s.suggest_exposure(str(raw), 1.0)
    assert s.waiting_for_photolab(raw) == ["crop", "exposure"]
    photolab["on"] = False                     # no PhotoLab: no line at every crop
    assert s.waiting_for_photolab(raw) == []
    photolab["on"] = True
    dop.write_text(recipe, encoding="utf-8")   # saved in PhotoLab, without our crop
    assert s.waiting_for_photolab(raw) == ["crop", "exposure"]
    s.handover_to_photolab([raw])
    assert s.waiting_for_photolab(raw) == []
    _crop_removed_in_photolab(raw)             # taken out there: nothing waits
    assert "crop" not in s.waiting_for_photolab(raw)


def test_the_orange_line_says_what_to_do_first():
    from gui.large_image_view import waiting_text
    assert waiting_text([], mac=True) == ""
    assert waiting_text(["crop"], mac=False).startswith("Click PL above")
    assert "Import" not in waiting_text(["crop"], mac=False)
    mac = waiting_text(["crop", "exposure"], mac=True)
    assert mac.startswith("Click PL above") and "Sidecars ▸ Import" in mac
    assert "crop and exposure" in mac
    assert waiting_text(["crop"], has_recipe=False, mac=True).startswith("First save")


@pytest.mark.parametrize("how", ["sync", "read"])
def test_a_crop_removed_in_photolab_does_not_come_back_in_a_copy(raw, photolab, tmp_path, how):
    s.suggest_crop(str(raw), B)
    s.suggest_exposure(str(raw), 1.0)
    _crop_removed_in_photolab(raw)
    if how == "sync":
        assert "crop removed" in s.sync_sidecars(str(raw))
        assert s.sync_sidecars(str(raw)) is None
    else:
        from batch.sv2ReadDirExif import _drop_crops_removed_in_photolab
        _drop_crops_removed_in_photolab(str(raw.parent), True)
    assert _xmp(raw)["crop"] is None and _xmp(raw)["exposure"] == 1.0
    master = tmp_path / "master"
    master.mkdir()
    for f in raw.parent.iterdir():
        (master / f.name).write_bytes(f.read_bytes())
    assert crop_for(master / raw.name) is None
    assert s.handover_to_photolab([master / raw.name])["done"] == []
    photolab["on"] = True                      # the very same crop, made here again
    s.suggest_crop(str(raw), B)
    assert same(crop_for(raw), B) and s.waiting_for_photolab(raw) == ["crop"]


def test_reading_leaves_a_crop_photolab_never_had(raw, photolab):
    s.write_xmp_edits(str(raw.with_suffix(".xmp")), crop=C)   # e.g. Lightroom
    assert s.drop_taken_out(str(raw)) == []
    assert same(_xmp(raw)["crop"], C)


def test_sync_keeps_the_name_of_the_xmp(raw, photolab):
    s.suggest_crop(str(raw), A)
    _crop_in_photolab(raw, C)
    assert s.sync_sidecars(str(raw)).startswith("DOP->XMP")
    assert [f.name for f in raw.parent.iterdir() if f.suffix.lower() == ".xmp"] == ["a.xmp"]


def test_photolabs_own_crop_taken_over_by_sync_and_then_removed(raw, photolab):
    s.suggest_crop(str(raw), A)
    _crop_in_photolab(raw, C)
    s.sync_sidecars(str(raw))                  # the .xmp has PhotoLab's crop now
    _crop_removed_in_photolab(raw)
    assert crop_for(raw) is None
    assert s.handover_to_photolab([raw])["done"] == []
    assert s.drop_taken_out(str(raw)) == ["crop"]
    assert _xmp(raw)["crop"] is None


def _photolab_saves(raw, base="true"):
    """PhotoLab saves the recipe itself: a switch that is the same in its Base is left
    out of Overrides (PhotoLab 9.15 and 10.4 on the Mac)."""
    dop = str(raw) + ".dop"
    with open(dop, encoding="utf-8") as f:
        text = f.read()
    text = text.replace("CropActive = true,\n", "")
    text = text.replace("CropActive = false", f"CropActive = {base}")
    with open(dop, "w", encoding="utf-8") as f:
        f.write(text)


def test_a_crop_photolab_saved_without_its_switch_is_still_a_crop(raw, photolab):
    s.suggest_crop(str(raw), A)
    _photolab_saves(raw)
    assert same(_dop(raw)["crop"], A)
    assert s.drop_taken_out(str(raw)) == []     # it was taken for removed in PhotoLab
    assert same(_xmp(raw)["crop"], A)
    assert same(crop_for(raw), A)


def test_the_base_decides_only_when_overrides_does_not_say(raw, photolab):
    s.suggest_crop(str(raw), A)
    _photolab_saves(raw, base="false")
    assert _dop(raw)["crop"] is None            # off in Base, not said in Overrides
    dop = str(raw) + ".dop"
    with open(dop, encoding="utf-8") as f:
        text = f.read()
    text = text.replace("CropActive = false", "CropActive = true")
    with open(dop, "w", encoding="utf-8") as f:
        f.write(text.replace("Overrides = {", "Overrides = {\nCropActive = false,"))
    assert _dop(raw)["crop"] is None            # switched off in Overrides


def test_a_crop_removed_in_photolab_stays_removed_with_crop_on_in_the_base(raw, photolab):
    s.suggest_crop(str(raw), A)
    dop = str(raw) + ".dop"
    with open(dop, "w", encoding="utf-8") as f:     # no rectangle in Overrides any more
        f.write(DOP.replace("CropActive = false", "CropActive = true"))
    assert _dop(raw)["crop"] is None
    assert s.drop_taken_out(str(raw)) == ["crop"]
    assert _xmp(raw)["crop"] is None
