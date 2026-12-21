"""The Editor asks every collection for a picture's RAW and JPG. The plain
file list (a day not read yet, an album's file list) must answer, or the
Sharpness tab stays empty (Paul, 0.6.3: AttributeError jpg_path)."""
from gui.preview_provider import FileListPreviewCollection


def test_file_list_answers_raw_and_jpg(tmp_path):
    raw = tmp_path / "EOS 6D6862.CR2"
    jpg = tmp_path / "EOS 6D6863.JPG"
    raw.write_bytes(b"r")
    jpg.write_bytes(b"j")
    c = FileListPreviewCollection([raw, jpg], cache_root=tmp_path / "cache")
    assert c.raw_path(str(raw)) == raw and c.jpg_path(str(raw)) is None
    assert c.jpg_path(str(jpg)) == jpg and c.raw_path(str(jpg)) is None
    assert c.raw_path(str(tmp_path / "gone.CR2")) is None
