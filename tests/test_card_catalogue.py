"""Choose before copying, step 1: the card catalogue and its previews."""
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

import engine.card_catalogue as cc
from PyQt6.QtWidgets import QApplication

# Kept for the whole module: a QApplication made inside a test and dropped
# crashes Qt when this file runs on its own (exit 127).
_APP = QApplication.instance() or QApplication([])


@pytest.fixture
def card(tmp_path, monkeypatch):
    """A card with two days of JPGs, a trip folder, and a private preview cache."""
    src = tmp_path / "card" / "DCIM" / "100CANON"
    src.mkdir(parents=True)
    files = {}
    for day, names in (("2026-12-13", ["IMG_0001.JPG", "IMG_0002.JPG"]),
                       ("2026-12-14", ["IMG_0003.JPG"])):
        for n in names:
            p = src / n
            Image.new("RGB", (4000, 3000), (40, 90, 40)).save(p, "JPEG")
            files.setdefault(day, []).append(p)
    trip = tmp_path / "trips" / "testdb"
    trip.mkdir(parents=True)
    cache = tmp_path / "cardcache"
    monkeypatch.setattr(cc, "preview_root", lambda: cache)
    monkeypatch.setattr(cc, "card_identity",
                        lambda s: {"id": "EOS_DIGITAL 1234-ABCD",
                                   "label": "EOS_DIGITAL", "serial": "1234-ABCD"})
    times = {f: datetime(2026, 12, int(d[-2:]), 10, i)
             for d, fs in files.items() for i, f in enumerate(fs)}

    def fake_times(fs, log, should_cancel, progress=None):
        from batch.sv0ReadSDCard import _norm
        return {_norm(f): times[f] for f in fs}
    monkeypatch.setattr(cc, "_capture_times", fake_times)
    return tmp_path / "card", trip, files, cache


def test_the_ticked_days_are_catalogued_with_a_preview(card):
    source, trip, files, cache = card
    s = cc.catalogue_card(source, trip, "test", files, ["2026-12-13"], workers=1)
    assert s["pictures"] == 2 and s["new"] == 2 and s["previews"] == 2
    data = cc.load(trip)
    assert len(data["pictures"]) == 2          # the unticked day is not in it
    pic = next(iter(data["pictures"].values()))
    assert pic["card"] == "EOS_DIGITAL 1234-ABCD"
    assert pic["day"] == "2026-12-13" and pic["folder"] == "DCIM/100CANON"
    prev = cache / "test" / pic["preview"]
    with Image.open(prev) as im:
        assert max(im.size) == cc.FULL_EDGE
    assert s["card_bytes"] == sum(p.stat().st_size for p in (cache / "test").iterdir())


def test_the_card_is_never_written_to(card):
    source, trip, files, _ = card
    before = sorted(p for p in source.rglob("*"))
    cc.catalogue_card(source, trip, "test", files, list(files), workers=1)
    assert sorted(p for p in source.rglob("*")) == before


def test_the_previews_stay_when_the_card_is_out(card):
    source, trip, files, cache = card
    cc.catalogue_card(source, trip, "test", files, list(files), workers=1)
    import shutil
    shutil.rmtree(source)                      # the card goes back in the bag
    [line] = cc.cards(trip, "test")
    assert line["pictures"] == 3 and line["previews"] == 3
    assert line["days"] == ["2026-12-13", "2026-12-14"]
    for pic in cc.load(trip)["pictures"].values():
        assert (cache / "test" / pic["preview"]).exists()


def test_cataloguing_twice_makes_nothing_twice(card):
    source, trip, files, _ = card
    cc.catalogue_card(source, trip, "test", files, list(files), workers=1)
    again = cc.catalogue_card(source, trip, "test", files, list(files), workers=1)
    assert again["new"] == 0 and again["previews"] == 0 and again["pictures"] == 3
    assert len(cc.load(trip)["pictures"]) == 3


def test_smaller_previews(card, monkeypatch):
    source, trip, files, cache = card
    monkeypatch.setattr(cc, "preview_edge", lambda: 2300)
    s = cc.catalogue_card(source, trip, "test", files, ["2026-12-14"], workers=1)
    assert s["edge"] == 2300
    pic = next(iter(cc.load(trip)["pictures"].values()))
    with Image.open(cache / "test" / pic["preview"]) as im:
        assert im.size == (2300, 1725)


def test_the_cameras_own_size_is_kept(card, monkeypatch):
    source, trip, files, cache = card
    monkeypatch.setattr(cc, "preview_edge", lambda: cc.CAMERA_OWN)
    cc.catalogue_card(source, trip, "test", files, ["2026-12-14"], workers=1)
    pic = next(iter(cc.load(trip)["pictures"].values()))
    with Image.open(cache / "test" / pic["preview"]) as im:
        assert im.size == (4000, 3000)


@pytest.mark.parametrize("value, edge", [
    ("", 3200), ("full", 3200), ("half", 2300), ("4500", 4500), ("6400", 6400),
    ("camera", 0), ("3000", 3200), ("1600", 2300), ("20000", 6400), ("rubbish", 3200)])
def test_the_preview_size_setting(value, edge, monkeypatch):
    from utils.config import _config
    monkeypatch.setattr(_config, "get", lambda s, k, fallback="": value
                        if (s, k) == ("cardcatalogue", "preview_size") else fallback)
    assert cc.preview_edge() == edge


def test_releasing_a_card_drops_its_previews_and_keeps_the_record(card):
    source, trip, files, cache = card
    cc.catalogue_card(source, trip, "test", files, list(files), workers=1)
    n, freed = cc.release_card(trip, "test", "EOS_DIGITAL 1234-ABCD")
    assert n == 3 and freed > 0
    assert not list((cache / "test").glob("*.jpg"))
    data = cc.load(trip)
    assert len(data["pictures"]) == 3
    assert all(p["preview"] == "" for p in data["pictures"].values())
    [line] = cc.cards(trip, "test")
    assert line["pictures"] == 3 and line["previews"] == 0 and line["bytes"] == 0


def test_the_same_name_on_two_cards_is_two_pictures():
    a = cc.picture_key("DSC_0001.ARW", 1000, datetime(2026, 1, 1, 9, 0, 0))
    b = cc.picture_key("DSC_0001.ARW", 1000, datetime(2026, 3, 1, 9, 0, 0))
    c = cc.picture_key("DSC_0001.ARW", 2000, datetime(2026, 1, 1, 9, 0, 0))
    assert len({a, b, c}) == 3


def test_an_unreadable_catalogue_is_not_overwritten(card):
    source, trip, files, _ = card
    path = cc.catalogue_path(trip)
    path.parent.mkdir(parents=True)
    path.write_text("{ not json", encoding="utf-8")
    with pytest.raises(ValueError):
        cc.catalogue_card(source, trip, "test", files, list(files), workers=1)
    assert path.read_text(encoding="utf-8") == "{ not json"


def test_the_card_identity_of_a_folder_has_a_name(tmp_path):
    ident = cc.card_identity(tmp_path)
    assert ident["id"]


def test_a_card_is_recognised_by_its_serial_under_another_name(card, monkeypatch):
    source, trip, files, _ = card
    cc.catalogue_card(source, trip, "test", files, ["2026-12-13"], workers=1)
    monkeypatch.setattr(cc, "card_identity",
                        lambda s: {"id": "card 1234-ABCD", "label": "",
                                   "serial": "1234-ABCD"})
    cc.catalogue_card(source, trip, "test", files, ["2026-12-14"], workers=1)
    [line] = cc.cards(trip, "test")
    assert line["id"] == "EOS_DIGITAL 1234-ABCD" and line["pictures"] == 3


def test_a_card_without_a_label_is_not_named_after_its_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(cc.sys, "platform", "win32")
    monkeypatch.setattr(cc, "_windows_volume", lambda root: ("", "3037-6638"))
    assert cc.card_identity(tmp_path / "DCIM" / "100OMSYS")["id"] == "card 3037-6638"


# ── step 2: the XMPs in the trip ─────────────────────────────────────────────

@pytest.fixture
def raw_card(tmp_path, monkeypatch):
    """A card with three (fake) RAWs and a JPG on one day; ExifTool replaced
    by a writer that makes the file each -o pattern names."""
    src = tmp_path / "card" / "DCIM" / "100OMSYS"
    src.mkdir(parents=True)
    files = []
    for i, n in enumerate(["P1.ORF", "P2.ORF", "P3.ORF"]):
        (src / n).write_bytes(b"x" * (100 + i))
        files.append(src / n)
    jpg = src / "P4.JPG"
    Image.new("RGB", (40, 30)).save(jpg, "JPEG")
    files.append(jpg)
    trip = tmp_path / "trips" / "testdb"
    pics = tmp_path / "pics"
    pics.mkdir()
    monkeypatch.setattr(cc, "preview_root", lambda: tmp_path / "cardcache")
    monkeypatch.setattr(cc, "card_identity",
                        lambda s: {"id": "OM 1", "label": "OM", "serial": "1"})
    monkeypatch.setattr(cc, "_preview_bytes", lambda src, edge: b"jpeg")

    def fake_times(fs, log, should_cancel, progress=None):
        from batch.sv0ReadSDCard import _norm
        return {_norm(f): datetime(2026, 12, 14, 9, i) for i, f in enumerate(fs)}
    monkeypatch.setattr(cc, "_capture_times", fake_times)
    calls = []

    def fake_exiftool(jobs):
        for args, fs in jobs:
            pattern = args[args.index("-o") + 1]
            for f in fs:
                out = Path(pattern.replace("%f", Path(f).stem).replace("%%", "%"))
                if "FAIL" not in out.name:
                    out.write_text("xmp", encoding="utf-8")
                calls.append(out)
        return []
    import engine.exif_writer as ew
    monkeypatch.setattr(ew, "run_exiftool_groups_parallel", fake_exiftool)
    return tmp_path / "card", trip, pics, {"2026-12-14": files}, calls


def _go(raw_card, prefix="2026 Test"):
    source, trip, pics, files, _ = raw_card
    return cc.catalogue_card(source, trip, "test", files, ["2026-12-14"], workers=1,
                             pictures_root=pics, prefix=prefix)


def test_each_raw_gets_its_xmp_in_the_trip_day_folder(raw_card):
    _, trip, pics, _, _ = raw_card
    s = _go(raw_card)
    assert s["xmps"] == 3 and s["xmp_failed"] == []
    day = pics / "2026-12-14"
    assert sorted(p.name for p in day.iterdir()) == [
        "2026 Test - P1.xmp", "2026 Test - P2.xmp", "2026 Test - P3.xmp"]
    pics_ = {p["name"]: p for p in cc.load(trip)["pictures"].values()}
    assert pics_["P1.ORF"]["target"] == "2026 Test - P1.ORF"
    assert pics_["P1.ORF"]["xmp"] == "2026-12-14/2026 Test - P1.xmp"
    assert "xmp" not in pics_["P4.JPG"]         # a JPG carries its own metadata


def test_no_raw_is_put_in_the_trip(raw_card):
    _, _, pics, _, _ = raw_card
    _go(raw_card)
    assert not [p for p in pics.rglob("*") if p.suffix.lower() in (".orf", ".jpg")]


def test_a_second_read_writes_no_xmp_again(raw_card):
    calls = raw_card[4]
    _go(raw_card)
    n = len(calls)
    again = _go(raw_card)
    assert again["xmps"] == 0 and len(calls) == n


def test_a_name_taken_by_another_picture_gets_a_letter(raw_card):
    _, trip, pics, _, _ = raw_card
    day = pics / "2026-12-14"
    day.mkdir()
    (day / "2026 Test - P1.ORF").write_bytes(b"another camera's P1, other size")
    _go(raw_card)
    assert (day / "2026 Test - P1 B.xmp").exists()
    assert not (day / "2026 Test - P1.xmp").exists()
    p1 = next(p for p in cc.load(trip)["pictures"].values() if p["name"] == "P1.ORF")
    assert p1["target"] == "2026 Test - P1 B.ORF"


def test_a_raw_copied_before_gets_no_new_xmp(raw_card):
    source, _, pics, _, _ = raw_card
    day = pics / "2026-12-14"
    day.mkdir()
    (day / "2026 Test - P2.ORF").write_bytes((source / "DCIM/100OMSYS/P2.ORF").read_bytes())
    s = _go(raw_card)
    assert s["xmps"] == 2 and not (day / "2026 Test - P2.xmp").exists()


def test_an_existing_xmp_is_never_overwritten(raw_card):
    _, _, pics, _, _ = raw_card
    day = pics / "2026-12-14"
    day.mkdir()
    (day / "2026 Test - P3.xmp").write_text("mine", encoding="utf-8")
    _go(raw_card)
    assert (day / "2026 Test - P3.xmp").read_text(encoding="utf-8") == "mine"


def test_a_failed_xmp_is_reported_not_recorded(raw_card):
    _, trip, _, _, _ = raw_card
    s = _go(raw_card, prefix="FAIL")
    assert sorted(s["xmp_failed"]) == ["P1.ORF", "P2.ORF", "P3.ORF"]
    assert not any(p.get("xmp") for p in cc.load(trip)["pictures"].values())


def test_without_a_prefix_the_camera_name_is_kept(raw_card):
    _, _, pics, _, _ = raw_card
    _go(raw_card, prefix="")
    assert (pics / "2026-12-14" / "P1.xmp").exists()


def test_day_counts_are_per_card(raw_card):
    source, trip, _, _, _ = raw_card
    _go(raw_card)
    assert cc.day_counts(trip, source) == {"2026-12-14": 4}


# ── step 4a: culling a picture still on its card ─────────────────────────────

@pytest.fixture
def kept_day(raw_card, monkeypatch, tmp_path):
    """raw_card catalogued into an open trip with real previews."""
    source, trip, pics, files, _ = raw_card

    def jpeg(src, edge):
        from io import BytesIO
        out = BytesIO()
        Image.new("RGB", (64, 48), (200, 30, 30)).save(out, "JPEG")
        return out.getvalue()
    monkeypatch.setattr(cc, "_preview_bytes", jpeg)
    cc.catalogue_card(source, trip, "test", files, ["2026-12-14"], workers=1,
                      pictures_root=pics, prefix="T")
    monkeypatch.setattr(cc, "open_trip", lambda: (trip, "test", pics))
    return source, trip, pics, pics / "2026-12-14"


def test_waiting_in_lists_the_xmps_whose_raw_is_on_the_card(kept_day):
    source, _, _, day = kept_day
    got = cc.waiting_in(day)
    assert sorted(p.name for p in got) == ["T - P1.xmp", "T - P2.xmp", "T - P3.xmp"]
    info = got[day / "T - P1.xmp"]
    assert info["card"] == "OM" and info["preview"].exists()
    assert cc.card_file_if_in(info) == source / "DCIM" / "100OMSYS" / "P1.ORF"


def test_a_copied_raw_is_no_longer_waiting(kept_day):
    source, _, _, day = kept_day
    (day / "T - P2.ORF").write_bytes((source / "DCIM/100OMSYS/P2.ORF").read_bytes())
    assert sorted(p.name for p in cc.waiting_in(day)) == ["T - P1.xmp", "T - P3.xmp"]


def test_the_card_file_is_not_offered_when_the_card_is_out(kept_day):
    import shutil
    source, _, _, day = kept_day
    info = cc.waiting_in(day)[day / "T - P1.xmp"]
    shutil.rmtree(source)
    assert cc.card_file_if_in(info) is None
    assert cc.waiting_in(day)[day / "T - P1.xmp"]["preview"].exists()


def test_the_culling_grid_shows_a_picture_still_on_its_card(kept_day, tmp_path):
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import gui.sidecar_provider as sp
    from gui.card_layout import render_datum
    _, _, _, day = kept_day
    c = sp.SidecarCollection(sorted(cc.waiting_in(day)), cache_root=tmp_path / "c")
    assert sorted(c.all_keys()) == ["t - p1", "t - p2", "t - p3"]
    assert sorted(c.waiting_keys()) == ["t - p1", "t - p2", "t - p3"]
    item = c.item_for_key("t - p1")
    assert item.on_card == "OM" and render_datum("format", item) == "ON CARD"
    assert c.raw_path("t - p1") is None                  # nothing to write a .dop for
    assert c._source_file("t - p1").parent == tmp_path / "cardcache" / "test"


def test_purple_on_a_picture_still_on_its_card_trashes_nothing(kept_day, tmp_path):
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import gui.sidecar_provider as sp
    _, _, _, day = kept_day
    c = sp.SidecarCollection(sorted(cc.waiting_in(day)), cache_root=tmp_path / "c")
    for key in c.all_keys():
        xmp = c._groups[key]["xmp"]
        c._rows.setdefault(sp._norm(xmp), {})["Label"] = "Purple"
    total, protected, deleted = c.delete_by_color("Purple", tmp_path / ".trash")
    assert deleted == 0 and protected == total == 3
    assert c.trash_upn("t - p1", tmp_path / ".trash") is None
    assert len(list(day.glob("*.xmp"))) == 3 and not (tmp_path / ".trash").exists()


def test_an_album_viewer_does_not_show_pictures_on_a_card(kept_day, tmp_path):
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import gui.sidecar_provider as sp
    _, _, _, day = kept_day
    c = sp.SidecarCollection(sorted(cc.waiting_in(day)), readonly=True,
                             cache_root=tmp_path / "c")
    assert c.all_keys() == []


# ── step 4b: the AI on the cached previews ───────────────────────────────────

def test_the_catalogue_keeps_where_the_camera_focused(raw_card, monkeypatch):
    import engine.af_point as af
    seen = []

    def fake_read(paths):
        seen.extend(paths)
        return {af._key(p): {"box": [0.4, 0.4, 0.1, 0.1], "model": "OM-1",
                             "native": 5184} for p in paths if p.suffix == ".ORF"}
    monkeypatch.setattr(af, "read", fake_read)
    _, trip, _, _, _ = raw_card
    _go(raw_card)
    pics = {p["name"]: p for p in cc.load(trip)["pictures"].values()}
    assert pics["P1.ORF"]["af"]["model"] == "OM-1" and "af" not in pics["P4.JPG"]
    n = len(seen)
    _go(raw_card)                                  # read once, not on every read
    assert len(seen) == n


def test_the_ai_gets_the_preview_and_the_camera_data(kept_day, tmp_path):
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import gui.sidecar_provider as sp
    from gui.day_ai_dialog import day_pictures
    _, trip, _, day = kept_day
    data = cc.load(trip)
    for p in data["pictures"].values():
        p["af"] = {"model": "OM-1", "native": 5184, "box": None}
    cc.save(trip, data)
    c = sp.SidecarCollection(sorted(cc.waiting_in(day)), cache_root=tmp_path / "c")

    class Grid:
        _collection = c

        @staticmethod
        def _base_keys():
            return c.all_keys()
    pics, _region = day_pictures(Grid())
    assert len(pics) == 3
    for p in pics:
        assert p["src"].parent == tmp_path / "cardcache" / "test"
        assert p["af"]["model"] == "OM-1" and p["card_raw"] is not None


# ── step 5: copy the keepers ─────────────────────────────────────────────────

@pytest.fixture
def keepers(kept_day, monkeypatch):
    """kept_day with the colour labels of its XMPs set by name."""
    labels = {}

    def fake_labels(xmps):
        import os
        return {os.path.normcase(os.path.normpath(str(x))): labels.get(Path(x).name, "")
                for x in xmps}
    monkeypatch.setattr(cc, "_labels", fake_labels)
    return (*kept_day, labels)


def _states(trip):
    return {p["name"]: p["state"] for p in cc.load(trip)["pictures"].values()}


def test_the_keepers_land_next_to_their_xmp_and_blue_and_purple_stay(keepers):
    source, trip, pics, day, labels = keepers
    labels["T - P2.xmp"] = "Purple"
    labels["T - P3.xmp"] = "Blue"                   # a person's own "not this one"
    plan = cc.keeper_plan(source)
    assert sorted(f.name for _, f, _ in plan["copy"]) == ["P1.ORF", "P4.JPG"]
    assert len(plan["stay"]) == 2 and plan["missing"] == []
    s = cc.copy_keepers(plan)
    assert s["copied"] == 2 and s["failed"] == 0 and s["stayed"] == 2
    assert (day / "T - P1.ORF").read_bytes() == (source / "DCIM/100OMSYS/P1.ORF").read_bytes()
    assert not (day / "T - P2.ORF").exists() and not (day / "T - P3.ORF").exists()
    st = _states(trip)
    assert st["P1.ORF"] == st["P4.JPG"] == cc.COPIED
    assert st["P2.ORF"] == st["P3.ORF"] == cc.STAYED
    assert (day / "T - P4.JPG").exists()            # nothing to choose: copied as usual
    # Still shown in the day (from the card cache), so the colour can change.
    assert sorted(p.name for p in cc.waiting_in(day)) == ["T - P2.xmp", "T - P3.xmp"]


def test_a_picture_that_stayed_comes_back_with_another_colour(keepers):
    source, trip, _, day, labels = keepers
    labels["T - P2.xmp"] = "Purple"
    labels["T - P3.xmp"] = "Blue"
    cc.copy_keepers(cc.keeper_plan(source))
    assert cc.waiting_days() == []                  # all decided: nothing to do
    labels["T - P2.xmp"] = "Green"                  # changed my mind
    rows = cc.waiting_days()
    assert [(r["day"], r["keepers"], r["stay"]) for r in rows] == [("2026-12-14", 1, 1)]
    plan = cc.keeper_plan(source)
    assert [f.name for _, f, _ in plan["copy"]] == ["P2.ORF"]
    s = cc.copy_keepers(plan)
    assert s["copied"] == 1 and (day / "T - P2.ORF").exists()
    st = _states(trip)
    assert st["P2.ORF"] == cc.COPIED and st["P3.ORF"] == cc.STAYED
    assert [p.name for p in cc.waiting_in(day)] == ["T - P3.xmp"]


def test_a_plain_read_still_sees_the_day_while_pictures_stayed(keepers):
    source, trip, _, _, labels = keepers
    labels["T - P3.xmp"] = "Blue"
    cc.copy_keepers(cc.keeper_plan(source))
    assert cc.day_counts(trip, source) == {"2026-12-14": 1}
    ov = cc.day_overview(trip)["2026-12-14"]
    assert (ov["waiting"], ov["stayed"], ov["done"]) == (0, 1, 3)


def test_copying_the_keepers_deletes_nothing_on_the_card(keepers):
    source, _, _, _, labels = keepers
    labels["T - P1.xmp"] = "Purple"
    before = sorted(source.rglob("*"))
    cc.copy_keepers(cc.keeper_plan(source))
    assert sorted(source.rglob("*")) == before


def test_a_second_run_has_nothing_to_do(keepers):
    source, _, _, _, _ = keepers
    cc.copy_keepers(cc.keeper_plan(source))
    again = cc.keeper_plan(source)
    assert again["copy"] == [] and again["stay"] == []


def test_a_picture_not_on_this_card_waits(keepers):
    source, trip, _, day, _ = keepers
    (source / "DCIM/100OMSYS/P3.ORF").unlink()
    plan = cc.keeper_plan(source)
    assert len(plan["missing"]) == 1
    cc.copy_keepers(plan)
    assert _states(trip)["P3.ORF"] == cc.CATALOGUED
    assert [p.name for p in cc.waiting_in(day)] == ["T - P3.xmp"]


def test_only_the_chosen_days_are_copied(keepers):
    source, _, _, _, _ = keepers
    assert cc.keeper_plan(source, days={"2026-12-15"})["copy"] == []
    assert len(cc.keeper_plan(source, days={"2026-12-14"})["copy"]) == 4


def test_a_cancelled_copy_marks_nothing_purple_and_can_be_finished(keepers):
    source, trip, _, day, labels = keepers
    labels["T - P3.xmp"] = "Purple"
    plan = cc.keeper_plan(source)
    s = cc.copy_keepers(plan, should_cancel=lambda: True)
    assert s["copied"] == 0 and s["stayed"] == 0
    assert set(_states(trip).values()) == {cc.CATALOGUED}
    s = cc.copy_keepers(cc.keeper_plan(source))
    assert s["copied"] == 3 and s["stayed"] == 1


def test_a_raw_already_in_the_day_is_not_copied_again(keepers):
    source, trip, _, day, _ = keepers
    (day / "T - P1.ORF").write_bytes((source / "DCIM/100OMSYS/P1.ORF").read_bytes())
    plan = cc.keeper_plan(source)
    assert sorted(f.name for _, f, _ in plan["copy"]) == ["P2.ORF", "P3.ORF", "P4.JPG"]
    assert len(plan["here"]) == 1
    cc.copy_keepers(plan)
    assert _states(trip)["P1.ORF"] == cc.COPIED     # no longer holds the day back
    assert cc.day_counts(trip, source) == {}


def test_a_jpg_from_an_older_catalogue_gets_the_raws_prefix(keepers):
    source, trip, _, day, _ = keepers
    data = cc.load(trip)
    for pic in data["pictures"].values():
        if pic["name"] == "P4.JPG":
            pic.pop("target")
    cc.save(trip, data)
    plan = cc.keeper_plan(source)
    assert day / "T - P4.JPG" in [t for _, _, t in plan["copy"]]


def test_a_name_taken_during_the_copy_is_recorded_and_said(keepers, caplog):
    source, trip, _, day, _ = keepers
    plan = cc.keeper_plan(source)
    (day / "T - P1.ORF").write_bytes(b"something else, put there in between")
    s = cc.copy_keepers(plan)
    assert s["moved_name"] == ["P1.ORF"]
    p1 = next(p for p in cc.load(trip)["pictures"].values() if p["name"] == "P1.ORF")
    assert p1["state"] == cc.COPIED and p1["landed_as"].startswith("T - P1 ")
    assert (day / "T - P1.ORF").read_bytes() == b"something else, put there in between"


# ── step 5: the Copy the keepers window ──────────────────────────────────────

def _wait(dlg, app, seconds=10):
    import time
    end = time.time() + seconds
    while dlg._thread is not None and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert dlg._thread is None


def test_the_window_lists_the_days_and_copies_the_ticked_ones(keepers, monkeypatch):
    from PyQt6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication([])
    source, trip, pics, day, labels = keepers
    labels["T - P2.xmp"] = "Purple"
    monkeypatch.setattr(cc, "card_sources", lambda trip_root, roots=None: {"OM 1": source})
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    from gui.keepers_window import KeepersDialog, KEEP_COL, STAY_COL
    dlg = KeepersDialog(None, days={"2026-12-14"})
    _wait(dlg, app)
    assert dlg.table.rowCount() == 1
    assert dlg.table.item(0, KEEP_COL).text() == "3"        # P1, P3 and the JPG
    assert dlg.table.item(0, STAY_COL).text() == "1"
    assert dlg.copy_btn.isEnabled() and dlg.copy_btn.text() == "Copy 3 keeper(s)"
    dlg._on_copy()
    _wait(dlg, app)
    _wait(dlg, app)                                         # the reload after it
    assert dlg.copied_days == {"2026-12-14"}
    assert (day / "T - P1.ORF").exists() and not (day / "T - P2.ORF").exists()
    assert dlg.table.rowCount() == 0
    assert "Copied 3 picture(s)" in dlg.status.text()
    assert cc.day_overview(trip)["2026-12-14"] == {"waiting": 0, "stayed": 1, "done": 3,
                                                   "cards": ["OM"]}


def test_a_card_that_is_not_in_is_left_for_later(keepers, monkeypatch):
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(cc, "card_sources", lambda trip_root, roots=None: {"OM 1": None})
    from gui.keepers_window import KeepersDialog
    dlg = KeepersDialog(None)
    _wait(dlg, app)
    assert dlg.table.rowCount() == 1
    assert not dlg.copy_btn.isEnabled()                     # nothing ticked: card out
    assert "Not in the computer: OM" in dlg.status.text()


def test_the_card_is_found_by_its_serial_under_another_letter(keepers, monkeypatch, tmp_path):
    source, trip, _, _, _ = keepers
    data = cc.load(trip)
    data["cards"]["OM 1"]["source"] = "E:/DCIM/100OMSYS"
    new_root = tmp_path / "otherdrive"
    (new_root / "DCIM" / "100OMSYS").mkdir(parents=True)
    monkeypatch.setattr(cc, "card_identity",
                        lambda p: {"id": "OM 1", "label": "OM", "serial": "1"}
                        if str(p).startswith(str(new_root)) else
                        {"id": "X", "label": "X", "serial": "9"})
    assert cc.card_source(data, "OM 1", roots=[new_root]) == new_root / "DCIM" / "100OMSYS"
    assert cc.card_source(data, "OM 1", roots=[]) is None


def test_the_colour_label_is_read_from_the_xmp_text(tmp_path, monkeypatch):
    import os
    a, b, c = tmp_path / "a.xmp", tmp_path / "b.xmp", tmp_path / "c.xmp"
    a.write_text('<rdf:Description xmp:Label="Purple" xmp:Rating="1"/>', encoding="utf-8")
    b.write_text("<rdf:Description><xmp:Label>Blue</xmp:Label></rdf:Description>",
                 encoding="utf-8")
    c.write_text('<rdf:Description xmp:Rating="3"/>', encoding="utf-8")
    import engine.exif_writer as ew
    monkeypatch.setattr(ew, "run_exiftool_files",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no exiftool")))
    got = cc._labels([a, b, c])
    key = lambda p: os.path.normcase(os.path.normpath(str(p)))
    assert (got[key(a)], got[key(b)], got[key(c)]) == ("Purple", "Blue", "")


def test_the_pictures_cell_counts_the_pictures_still_on_a_card():
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from gui.trip_overview import _format_total_files_item
    status = {"waiting": 0, "stayed": 297, "done": 31, "cards": ["card 3037-6638"]}
    item = _format_total_files_item(31, (0, 0, 0), status)
    assert item.text() == "31 + 297 on card  ✅"
    assert "297 blue or purple, left there" in item.toolTip()
    assert _format_total_files_item(0, None, {"waiting": 328, "stayed": 0,
                                              "cards": ["OM"]}).text() == "328 on card"
    assert _format_total_files_item(31, None, {"waiting": 0, "stayed": 0,
                                               "done": 31, "cards": []}).text() == "31"
    assert _format_total_files_item(5, None).text() == "5"


# ── Settings ▸ Cards ─────────────────────────────────────────────────────────

def test_out_of_sight_hides_what_stayed_and_switching_back_returns_it(keepers, monkeypatch):
    source, trip, _, day, labels = keepers
    labels["T - P2.xmp"] = "Purple"
    monkeypatch.setattr(cc, "stayed_shown", lambda: False)
    cc.copy_keepers(cc.keeper_plan(source))
    assert cc.waiting_in(day) == {}                 # out of sight
    labels["T - P2.xmp"] = "Green"
    assert cc.keeper_plan(source)["copy"] == []     # and out of every copy
    assert cc.waiting_days() == []
    monkeypatch.setattr(cc, "stayed_shown", lambda: True)
    assert [p.name for p in cc.waiting_in(day)] == ["T - P2.xmp"]   # nothing forgotten
    assert [f.name for _, f, _ in cc.keeper_plan(source)["copy"]] == ["P2.ORF"]


def test_the_pictures_cell_leaves_out_what_is_out_of_sight(monkeypatch):
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from gui.trip_overview import _format_total_files_item
    monkeypatch.setattr(cc, "stayed_shown", lambda: False)
    item = _format_total_files_item(31, None, {"waiting": 0, "stayed": 297, "done": 31,
                                               "cards": ["OM"]})
    assert item.text() == "31" and "out of sight" in item.toolTip()


def test_all_cards_lists_every_trip_and_previews_of_a_trip_that_is_gone(kept_day, monkeypatch):
    source, trip, pics, day = kept_day
    monkeypatch.setattr(cc, "trip_id_of", lambda t: "test")
    gone = cc.preview_root() / "old-trip"
    gone.mkdir(parents=True)
    (gone / "x.jpg").write_bytes(b"12345")
    rows = cc.all_cards(trip.parent, roots=[])
    mine = [r for r in rows if r["trip_root"] is not None]
    assert len(mine) == 1 and mine[0]["label"] == "OM" and mine[0]["waiting"] == 4
    assert mine[0]["previews"] == 4 and mine[0]["first_day"] == "2026-12-14"
    old = [r for r in rows if r["trip_root"] is None]
    assert [(r["trip_id"], r["previews"], r["bytes"]) for r in old] == [("old-trip", 1, 5)]
    assert cc.release_gone_trip("old-trip") == (1, 5) and not gone.exists()
    assert cc.release_gone_trip("..") == (0, 0)     # never outside the cache


def test_the_cards_settings_page_shows_the_cards_and_saves_its_choices(kept_day, monkeypatch):
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    _, trip, _, _ = kept_day
    saved = {}
    import utils.config as uc
    monkeypatch.setattr(uc, "set_setting", lambda s, k, v: saved.__setitem__((s, k), v))
    monkeypatch.setattr(uc, "get_trips_root", lambda: str(trip.parent))
    monkeypatch.setattr(cc, "mounted_roots", lambda: [])
    monkeypatch.setattr(cc, "trip_id_of", lambda t: "test")
    from settings.cardsettings import CardSettingsDialog
    dlg = CardSettingsDialog(None)
    assert dlg.table.rowCount() == 1
    assert dlg.table.item(0, 0).text() == "OM" and dlg.table.item(0, 3).text() == "4"
    assert dlg.size_box.currentData() == 3200       # the default
    dlg.size_box.setCurrentIndex(dlg.size_box.findData(4500))
    dlg.size_box.setCurrentIndex(dlg.size_box.findData(cc.CAMERA_OWN))
    dlg._hidden.setChecked(True)
    assert saved == {("cardcatalogue", "preview_size"): "camera",
                     ("cardcatalogue", "stayed"): "hidden"}


# ── the Read card window tells the same story as the trip ───────────────────

def test_the_card_day_overview_is_per_card_and_counts_what_stayed(keepers, monkeypatch):
    source, trip, _, _, labels = keepers
    labels["T - P2.xmp"] = "Purple"
    assert cc.card_day_overview(trip, source)["2026-12-14"]["waiting"] == 4
    cc.copy_keepers(cc.keeper_plan(source))
    st = cc.card_day_overview(trip, source)["2026-12-14"]
    assert (st["waiting"], st["stayed"], st["done"]) == (0, 1, 3)
    monkeypatch.setattr(cc, "card_identity",
                        lambda s: {"id": "Other 2", "label": "Other", "serial": "2"})
    assert cc.card_day_overview(trip, source) == {}


def _read_window_table(trip, source, dest, rows):
    """ReadSDCardDialog._fill_choose_column on a stub window with a real table."""
    from types import SimpleNamespace
    from PyQt6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem
    from PyQt6.QtCore import Qt
    from gui import sdcard_read as sr
    global _READ_APP
    _READ_APP = QApplication.instance() or QApplication([])   # kept alive
    table = QTableWidget(0, 10)
    for day, files, copied in rows:
        r = table.rowCount()
        table.insertRow(r)
        item = QTableWidgetItem(day)
        item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        item.setCheckState(Qt.CheckState.Checked)
        table.setItem(r, sr.DAY_COL, item)
        table.setItem(r, sr.FILES_COL, QTableWidgetItem(str(files)))
        table.setItem(r, sr.COPIED_COL, QTableWidgetItem(copied))
    import logging
    stub = SimpleNamespace(
        days_table=table, _catalogue_ok=True,
        _catalogue_trip=lambda: (trip, "test"),
        source_field=SimpleNamespace(get_path=lambda: str(source)),
        dest_field=SimpleNamespace(get_path=lambda: str(dest)),
        logger=logging.getLogger("test"),
        _refresh_all_days_checkbox=lambda: None,
        _on_card_text=sr.ReadSDCardDialog._on_card_text,
        _on_card_tip=sr.ReadSDCardDialog._on_card_tip)
    sr.ReadSDCardDialog._fill_choose_column(stub)
    return stub, table


def test_the_read_window_shows_a_day_not_chosen_yet_unticked(keepers):
    source, trip, pics, _, _ = keepers
    from gui import sdcard_read as sr
    from PyQt6.QtCore import Qt
    stub, t = _read_window_table(trip, source, pics, [("2026-12-14", 4, "")])
    assert t.item(0, sr.CHOOSE_COL).text() == "📇 4"
    assert t.item(0, sr.DAY_COL).checkState() == Qt.CheckState.Unchecked
    assert "Copy the keepers" in stub._chosen_note


def test_the_read_window_counts_copied_then_deleted_and_what_stayed(keepers, monkeypatch):
    source, trip, pics, day, labels = keepers
    from gui import sdcard_read as sr
    from PyQt6.QtCore import Qt
    labels["T - P2.xmp"] = "Purple"
    cc.copy_keepers(cc.keeper_plan(source))
    (day / "T - P1.ORF").unlink()                     # deleted after the copy
    import batch.sv0ReadSDCard as sv0
    monkeypatch.setattr(sv0, "pictures_on_disk_by_day", lambda d: {"2026-12-14": 2})
    monkeypatch.setattr(cc, "stayed_shown", lambda: True)
    _, t = _read_window_table(trip, source, pics, [("2026-12-14", 4, "2 of 4")])
    assert t.item(0, sr.COPIED_COL).text() == "3 ✓"
    assert "1 of them were deleted since" in t.item(0, sr.COPIED_COL).toolTip()
    assert t.item(0, sr.CHOOSE_COL).text() == "✅ 1 left on the card"
    assert t.item(0, sr.DAY_COL).checkState() == Qt.CheckState.Unchecked


def test_the_read_window_hides_what_stayed_when_out_of_sight(keepers, monkeypatch):
    source, trip, pics, _, labels = keepers
    from gui import sdcard_read as sr
    labels["T - P2.xmp"] = "Purple"
    cc.copy_keepers(cc.keeper_plan(source))
    monkeypatch.setattr(cc, "stayed_shown", lambda: False)
    stub, t = _read_window_table(trip, source, pics, [("2026-12-14", 4, "")])
    assert t.item(0, sr.CHOOSE_COL).text() == "✅"
    assert stub._chosen_note == ""


def test_the_read_window_leaves_a_day_read_the_usual_way_alone(keepers):
    source, trip, pics, _, _ = keepers
    from gui import sdcard_read as sr
    from PyQt6.QtCore import Qt
    _, t = _read_window_table(trip, source, pics, [("2026-12-15", 7, "")])
    assert t.item(0, sr.CHOOSE_COL).text() == ""
    assert t.item(0, sr.DAY_COL).checkState() == Qt.CheckState.Checked


def test_a_card_with_new_pictures_on_a_chosen_day_stays_ticked(keepers):
    source, trip, pics, _, _ = keepers
    from gui import sdcard_read as sr
    from PyQt6.QtCore import Qt
    _, t = _read_window_table(trip, source, pics, [("2026-12-14", 6, "")])
    assert t.item(0, sr.CHOOSE_COL).text() == "📇 4"
    assert t.item(0, sr.DAY_COL).checkState() == Qt.CheckState.Checked


# ── the Mac: every card is "Untitled"; the serial tells them apart ───────────

def test_a_mac_card_gets_its_serial_from_the_volume_uuid(monkeypatch):
    from pathlib import PurePosixPath
    monkeypatch.setattr(cc.sys, "platform", "darwin")
    monkeypatch.setattr(cc, "Path", PurePosixPath)
    monkeypatch.setattr(cc, "_mac_volume_serial",
                        lambda root: "3037-6638" if str(root) == "/Volumes/Untitled" else "")
    ident = cc.card_identity("/Volumes/Untitled/DCIM/100OMSYS")
    assert ident == {"id": "Untitled 3037-6638", "label": "Untitled", "serial": "3037-6638"}
    assert cc.volume_root("/Volumes/Untitled/DCIM") == PurePosixPath("/Volumes/Untitled")


def test_a_mac_card_read_before_it_had_a_serial_keeps_its_pictures():
    data = {"cards": {"Untitled": {"label": "Untitled", "serial": ""}}}
    card = {"id": "Untitled 3037-6638", "label": "Untitled", "serial": "3037-6638"}
    assert cc.resolve_card(data, card) == "Untitled"
    data["cards"]["Untitled"]["serial"] = "3037-6638"          # adopted at the next read
    other = {"id": "Untitled 9999-0000", "label": "Untitled", "serial": "9999-0000"}
    assert cc.resolve_card(data, other) == "Untitled 9999-0000"   # a second card: its own


def test_a_mac_card_is_found_again_under_another_mount_name(tmp_path, monkeypatch):
    """Two "Untitled" cards in at once: macOS mounts the second as "Untitled 1"."""
    monkeypatch.setattr(cc, "volume_root", lambda p: tmp_path / "Volumes" / "Untitled")
    (tmp_path / "Volumes" / "Untitled 1" / "DCIM").mkdir(parents=True)
    data = {"cards": {"Untitled 3037-6638": {
        "serial": "3037-6638", "source": str(tmp_path / "Volumes" / "Untitled" / "DCIM")}}}
    monkeypatch.setattr(cc, "card_identity", lambda root: {
        "serial": "3037-6638" if Path(root).name == "Untitled 1" else "1111-2222"})
    roots = [tmp_path / "Volumes" / "Untitled", tmp_path / "Volumes" / "Untitled 1"]
    found = cc.card_source(data, "Untitled 3037-6638", roots=roots)
    assert found == tmp_path / "Volumes" / "Untitled 1" / "DCIM"


def test_two_cards_with_the_same_label_show_their_serial():
    data = {"cards": {"Untitled": {"label": "Untitled", "serial": "3037-6638"}}}
    assert cc.card_label(data, "Untitled") == "Untitled"            # the only one
    data["cards"]["Untitled 9999-0000"] = {"label": "Untitled", "serial": "9999-0000"}
    assert cc.card_label(data, "Untitled") == "Untitled 3037-6638"
    assert cc.card_label(data, "Untitled 9999-0000") == "Untitled 9999-0000"
