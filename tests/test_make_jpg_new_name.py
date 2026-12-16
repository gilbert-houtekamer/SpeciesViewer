"""Make JPG ▸ New file name: a second JPG beside the RAW that is still the same
picture, and never a silent replace (2026-12-16: the culling viewer replaced a
JPG it had made earlier in the same session)."""
from pathlib import Path

from engine.handling import deriveUniquePictureName
from gui.preview_provider import next_free_jpg


def test_a_new_name_for_a_raw_is_the_same_picture(tmp_path):
    raw = tmp_path / "EOS R7_090488.CR3"
    raw.write_bytes(b"r")
    first = next_free_jpg(raw)
    assert first.name == "EOS R7_090488-JPG-1.jpg"
    assert deriveUniquePictureName(first.name) == deriveUniquePictureName(raw.name)
    first.write_bytes(b"j")
    assert next_free_jpg(raw).name == "EOS R7_090488-JPG-2.jpg"


def test_a_heic_keeps_its_own_marker(tmp_path):
    src = tmp_path / "IMG_6706.HEIC"
    assert next_free_jpg(src).name == "IMG_6706-HEIC-2.jpg"


def _collection(tmp_path, monkeypatch):
    from gui import preview_extract, sidecar_provider
    raw = tmp_path / "EOS R7_090488.CR3"
    raw.write_bytes(b"r")
    jpg = raw.with_suffix(".jpg")
    jpg.write_bytes(b"j")
    c = object.__new__(sidecar_provider.SidecarCollection)
    key = "eos r7_090488"
    c._groups = {key: {"raw": raw, "jpg": jpg}}
    c._created_blog_jpgs = {key}                    # made earlier in this session
    c._jpg_dims_cache, c._image_sigs = {}, {}
    monkeypatch.setattr(c, "raw_path", lambda k: str(raw), raising=False)
    monkeypatch.setattr(c, "jpg_path", lambda k: c._groups[k]["jpg"], raising=False)
    monkeypatch.setattr(c, "_crop_for", lambda k: None, raising=False)
    monkeypatch.setattr(c, "_image_sig", lambda k: 1, raising=False)
    monkeypatch.setattr(c, "_drop_thumb_caches", lambda k: None, raising=False)
    monkeypatch.setattr(preview_extract, "is_our_bake", lambda p: False)
    written = []
    monkeypatch.setattr(preview_extract, "bake_blog_jpg",
                        lambda src, out, crop: (written.append(Path(out)), (10, 10))[1])
    return c, key, jpg, written


def test_new_file_name_does_not_replace_a_jpg_made_this_session(tmp_path, monkeypatch):
    c, key, jpg, written = _collection(tmp_path, monkeypatch)
    res = c.create_blog_jpg(key, new_name=True)
    assert res["status"] == "created"
    assert written == [tmp_path / "EOS R7_090488-JPG-1.jpg"]


def test_a_jpg_made_this_session_is_asked_about_not_replaced(tmp_path, monkeypatch):
    c, key, jpg, written = _collection(tmp_path, monkeypatch)
    assert c.create_blog_jpg(key)["status"] == "exists"
    assert written == []
    assert c.create_blog_jpg(key, overwrite=True)["status"] == "created"
    assert written == [jpg]
