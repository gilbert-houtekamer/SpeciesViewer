"""engine.exifcache on SQLite: a day's read costs its own files.

Covers what the move from one JSON file to SQLite must keep: hits and misses,
an edited sidecar re-read, nothing written when nothing changed, an unsaved run
leaving the file as it was, the one-time import of the old JSON cache, and the
90-day sweep."""
import json
import os
import time

from engine import exifcache

FP = "abcd1234"


def _day(tmp_path):
    day = tmp_path / "pics" / "2026_01_01"
    day.mkdir(parents=True)
    (day / "P1.ORF").write_bytes(b"raw-bytes-1")
    (day / "P1.xmp").write_text("<xmp/>", encoding="utf-8")
    (day / "notes.ini").write_text("x", encoding="utf-8")       # denied
    return day


def _fresh_rows(paths):
    """What exiftool would hand back for `paths`."""
    return [{"SourceFile": p.replace("\\", "/"),
             "File:FileName": os.path.basename(p),
             "File:Directory": os.path.dirname(p).replace("\\", "/"),
             "EXIF:Model": "OM-1", "XMP:Rating": 3} for p in paths]


def _read(cache_file, day, persist=True):
    cache = exifcache.load_cache(cache_file)
    hits, misses, stats = exifcache.partition(str(day), cache, FP)
    exifcache.update(cache, _fresh_rows(misses), FP)
    wrote = exifcache.save_cache(cache_file, cache) if persist else None
    cache.close()
    return hits, misses, wrote


def test_second_read_is_all_hits_and_writes_nothing(tmp_path):
    day = _day(tmp_path)
    cache_file = str(tmp_path / "c" / "exif_cache.sqlite")
    hits, misses, wrote = _read(cache_file, day)
    assert len(misses) == 2 and not hits and wrote
    hits, misses, wrote = _read(cache_file, day)
    assert len(hits) == 2 and not misses
    assert wrote is False                       # same day, nothing changed
    raw = next(h for h in hits if h["File:FileName"] == "P1.ORF")
    assert raw["EXIF:Model"] == "OM-1"
    assert raw["SourceFile"].endswith("2026_01_01/P1.ORF")


def test_edited_sidecar_is_read_again(tmp_path):
    day = _day(tmp_path)
    cache_file = str(tmp_path / "exif_cache.sqlite")
    _read(cache_file, day)
    xmp = day / "P1.xmp"
    xmp.write_text("<xmp rating='5'/>", encoding="utf-8")
    later = time.time() + 5
    os.utime(xmp, (later, later))
    hits, misses, _ = _read(cache_file, day)
    assert [os.path.basename(m) for m in misses] == ["P1.xmp"]
    assert len(hits) == 1


def test_unsaved_run_keeps_nothing(tmp_path):
    day = _day(tmp_path)
    cache_file = str(tmp_path / "exif_cache.sqlite")
    _read(cache_file, day, persist=False)
    _, misses, _ = _read(cache_file, day)
    assert len(misses) == 2


def test_no_cache_run_is_in_memory(tmp_path):
    day = _day(tmp_path)
    cache = exifcache.new_cache()
    _, misses, _ = exifcache.partition(str(day), cache, FP)
    exifcache.update(cache, _fresh_rows(misses), FP)
    cache.close()
    assert not list(tmp_path.glob("**/*.sqlite"))


def test_fingerprint_change_is_a_miss(tmp_path):
    day = _day(tmp_path)
    cache_file = str(tmp_path / "exif_cache.sqlite")
    _read(cache_file, day)
    cache = exifcache.load_cache(cache_file)
    hits, misses, _ = exifcache.partition(str(day), cache, "other-fp")
    cache.close()
    assert len(misses) == 2 and not hits


def test_old_json_cache_is_moved_in_once_and_removed(tmp_path):
    day = _day(tmp_path)
    folder = tmp_path / "c"
    folder.mkdir()
    raw, xmp = day / "P1.ORF", day / "P1.xmp"
    st = os.stat(xmp)
    legacy = {
        "cache_version": 1,
        "immutable": {f"p1.orf|{raw.stat().st_size}":
                      {"fp": FP, "exif": {"EXIF:Model": "E-M1X"}, "seen": 1}},
        "mutable": {os.path.normcase(os.path.normpath(str(xmp))):
                    {"fp": FP, "size": st.st_size, "mtime": int(st.st_mtime),
                     "exif": {"XMP:Rating": 4}}},            # no "seen": legacy
    }
    (folder / "exif_cache.json").write_text(json.dumps(legacy), encoding="utf-8")
    (folder / "exif_cache.json.bak1").write_text("{}", encoding="utf-8")
    stale_tmp = folder / "tmpabc.tmp"
    stale_tmp.write_text("x", encoding="utf-8")
    old = time.time() - 7200
    os.utime(stale_tmp, (old, old))

    cache_file = str(folder / "exif_cache.sqlite")
    hits, misses, _ = _read(cache_file, day)
    assert not misses
    assert {h["File:FileName"]: h.get("EXIF:Model", h.get("XMP:Rating"))
            for h in hits} == {"P1.ORF": "E-M1X", "P1.xmp": 4}
    assert not (folder / "exif_cache.json").exists()
    assert not (folder / "exif_cache.json.bak1").exists()
    assert not stale_tmp.exists()


def test_prune_drops_unseen_entries_once_a_day(tmp_path):
    cache_file = str(tmp_path / "exif_cache.sqlite")
    cache = exifcache.load_cache(cache_file)
    today = exifcache._epoch_day()
    cache.put_immutable("old.orf|1", FP, {}, today - 200)
    cache.put_immutable("new.orf|1", FP, {}, today)
    assert exifcache.prune_expired(cache) == 1
    cache.put_immutable("old2.orf|1", FP, {}, today - 200)
    assert exifcache.prune_expired(cache) == 0          # already swept today
    exifcache.save_cache(cache_file, cache)
    assert cache.count() == 2
    cache.close()


def test_unreadable_file_is_set_aside(tmp_path):
    cache_file = tmp_path / "exif_cache.sqlite"
    cache_file.write_bytes(b"this is not a database" * 100)
    cache = exifcache.load_cache(str(cache_file))
    assert cache.count() == 0
    cache.close()
    assert (tmp_path / "exif_cache.sqlite.broken").exists()
