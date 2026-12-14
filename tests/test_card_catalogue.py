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
