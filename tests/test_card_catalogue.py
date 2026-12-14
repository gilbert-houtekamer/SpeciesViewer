"""Choose before copying, step 1: the card catalogue and its previews."""
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

import engine.card_catalogue as cc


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


def test_half_size_previews(card, monkeypatch):
    source, trip, files, cache = card
    monkeypatch.setattr(cc, "preview_edge", lambda: cc.HALF_EDGE)
    s = cc.catalogue_card(source, trip, "test", files, ["2026-12-14"], workers=1)
    assert s["edge"] == cc.HALF_EDGE
    pic = next(iter(cc.load(trip)["pictures"].values()))
    with Image.open(cache / "test" / pic["preview"]) as im:
        assert im.size == (1600, 1200)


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
