"""Choose before copying, step 3: an XMP whose RAW is still on the card is not
a picture yet — Read & Summarize (and so every later step) leaves it out."""
from engine.waiting_pictures import split_waiting


def _row(name, folder="C:/pics/2026-12-14"):
    from engine.handling import deriveUniquePictureName
    ext = name.rsplit(".", 1)[-1].lower()
    return {"File:FileName": name, "File:Directory": folder,
            "WindowsExtension": ext, "UniquePictureName": deriveUniquePictureName(name)}


def test_an_xmp_with_its_raw_is_kept():
    rows = [_row("T - P1.ORF"), _row("T - P1.xmp")]
    kept, waiting = split_waiting(rows)
    assert kept == rows and waiting == []


def test_an_xmp_without_its_raw_is_waiting():
    rows = [_row("T - P1.ORF"), _row("T - P1.xmp"), _row("T - P2.xmp")]
    kept, waiting = split_waiting(rows)
    assert [r["File:FileName"] for r in kept] == ["T - P1.ORF", "T - P1.xmp"]
    assert [r["File:FileName"] for r in waiting] == ["T - P2.xmp"]


def test_a_day_of_only_xmps_has_no_pictures():
    rows = [_row("T - P1.xmp"), _row("T - P2.xmp")]
    kept, waiting = split_waiting(rows)
    assert kept == [] and len(waiting) == 2


def test_the_raw_in_another_day_folder_does_not_count():
    rows = [_row("T - P1.ORF", "C:/pics/2026-12-13"), _row("T - P1.xmp")]
    kept, waiting = split_waiting(rows)
    assert [r["File:FileName"] for r in waiting] == ["T - P1.xmp"]


def test_a_render_or_heic_or_video_keeps_its_xmp():
    rows = [_row("T - P1-ORF-DxO_DeepPRIME XD2.jpg"), _row("T - P1.xmp"),
            _row("IMG_1.HEIC"), _row("IMG_1.xmp"), _row("C0001.MP4"), _row("C0001.xmp")]
    kept, waiting = split_waiting(rows)
    assert waiting == [] and len(kept) == 6


def test_a_dop_is_not_judged_here():
    rows = [_row("T - P1.ORF.dop")]
    kept, waiting = split_waiting(rows)
    assert kept == rows and waiting == []


def test_case_of_the_folder_does_not_matter():
    rows = [_row("T - P1.ORF", "C:/Pics/2026-12-14"), _row("T - P1.XMP", "c:/pics/2026-12-14")]
    kept, waiting = split_waiting(rows)
    assert waiting == []


def test_the_culling_grid_shows_no_picture_for_a_waiting_xmp(tmp_path):
    """Until step 4 the grid cannot show a picture still on its card, so its
    purple delete can never reach (and trash) the XMP that is its record."""
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import gui.sidecar_provider as sp
    raw = tmp_path / "T - P1.ORF"
    raw.write_bytes(b"raw")
    waiting = tmp_path / "T - P2.xmp"
    waiting.write_text("<x:xmpmeta/>", encoding="utf-8")
    c = sp.SidecarCollection([str(raw), str(waiting)], cache_root=tmp_path / "cache")
    assert list(c.all_keys()) == ["t - p1"]
    c.delete_by_color("Purple", tmp_path / ".trash")
    assert waiting.exists()
