"""The 1 MB reserve (.sv_ingest_reserve) belongs on a camera's card only, and is
made by a read — not by looking at what a card was read into before."""
from datetime import datetime

from batch import sv0ReadSDCard as sv0

RESERVE = sv0._CardCache._RESERVE


def _picture(folder):
    folder.mkdir(parents=True, exist_ok=True)
    from PIL import Image
    Image.new("RGB", (8, 8)).save(folder / "N1010001.jpg")


def test_an_ordinary_folder_gets_no_reserve(tmp_path):
    src = tmp_path / "pictures"
    _picture(src)
    sv0.scan_days(src)
    sv0.copy_card(src, tmp_path / "dest")
    assert not list(tmp_path.rglob(RESERVE))


def test_saving_the_cache_of_an_ordinary_folder_makes_no_reserve(tmp_path):
    _picture(tmp_path)
    cache = sv0._CardCache(tmp_path)
    cache.remember_date(tmp_path / "N1010001.jpg", datetime(2027, 1, 2).isoformat())
    cache.save()
    assert (tmp_path / cache._FILENAME).exists()
    assert not (tmp_path / RESERVE).exists()


def test_looking_at_a_card_writes_nothing(tmp_path):
    _picture(tmp_path / "DCIM" / "100OLYMP")
    assert sv0.card_history(tmp_path) == []
    assert [p.name for p in tmp_path.iterdir()] == ["DCIM"]


def test_reading_a_card_lays_down_the_reserve(tmp_path):
    card = tmp_path / "card"
    _picture(card / "DCIM" / "100OLYMP")
    sv0.scan_days(card)
    assert (card / RESERVE).stat().st_size == sv0._CardCache._RESERVE_BYTES


def test_a_full_card_spends_the_reserve_to_save(tmp_path, monkeypatch):
    (tmp_path / "DCIM").mkdir()
    cache = sv0._CardCache(tmp_path)
    assert cache._make_reserve()
    answers = iter([False, True])            # full, then room after spending it
    seen = []
    monkeypatch.setattr(cache, "_write", lambda: (
        seen.append((tmp_path / RESERVE).exists()), next(answers))[1])
    cache._dirty = True
    cache.save()
    assert seen == [True, False]             # there at first, spent for the retry
