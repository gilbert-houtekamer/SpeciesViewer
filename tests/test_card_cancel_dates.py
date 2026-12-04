"""Cancel is heard while a card read reads capture dates (2026-12-04): on a
whole drive that stage ran for minutes, the window let go of the copy and Qt
ended the program. A cancelled read stops between batches."""
import logging
import shutil

import pytest

from batch import sv0ReadSDCard as card


@pytest.mark.skipif(shutil.which("exiftool") is None and not
                    __import__("pathlib").Path("/usr/local/bin/exiftool").exists(),
                    reason="needs ExifTool")
def test_a_cancelled_read_reads_no_dates(tmp_path):
    files = []
    for i in range(30):
        f = tmp_path / f"P{i:03}.JPG"
        f.write_bytes(b"")
        files.append(f)
    got = card._read_capture_datetimes(files, logging.getLogger("t"),
                                       should_cancel=lambda: True)
    assert got == {}


def test_a_stopped_scan_stops_walking(tmp_path):
    for d in range(5):
        (tmp_path / f"DCIM{d}").mkdir()
        (tmp_path / f"DCIM{d}" / "P1.NEF").write_bytes(b"")
    with pytest.raises(card.ScanStopped):
        card.scan_days(tmp_path, use_card_cache=False, should_cancel=lambda: True)
    days, total, _ = card.scan_days(tmp_path, use_card_cache=False)
    assert total == 5
