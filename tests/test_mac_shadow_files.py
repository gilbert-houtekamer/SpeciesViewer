"""macOS writes '._<name>' shadow files beside what it writes on a card or a
Windows-formatted drive. On the T7 (2026-12-03) '._2026 najaar - 2026-09-27.zip'
sorted first and was taken for the trip ZIP; a '._x.gpx' would have been
restored as a tracklog. Backup and restore listings skip them."""
import zipfile

from engine import work_backup as wb
from engine import work_restore as wr


def _backup_card(tmp_path):
    trip = tmp_path / "T7" / "2026 najaar"
    trip.mkdir(parents=True)
    with zipfile.ZipFile(trip / "2026najaardb.zip", "w") as z:     # the trip ZIP
        z.writestr("trip.ini", "[trip]\n")
    (trip / "._2026 najaar - 2026-09-27.zip").write_bytes(b"\x00\x05\x16\x07" * 1024)
    logs = trip / wb.TRACKLOG_SUBDIR
    logs.mkdir()
    (logs / "20260927.gpx").write_text("<gpx/>")
    (logs / "._20260927.gpx").write_bytes(b"\x00\x05\x16\x07")
    return tmp_path / "T7", trip


def test_a_shadow_zip_is_never_the_trip_zip(tmp_path):
    card, trip = _backup_card(tmp_path)
    found = wr.find_backups(card, "2026 najaar")
    assert [t["identity"].name for t in found["trips"]] == ["2026najaardb.zip"]


def test_a_shadow_file_is_not_restored_as_a_tracklog(tmp_path):
    card, trip = _backup_card(tmp_path)
    gps = tmp_path / "gpslogs"
    gps.mkdir()
    out = wr.restore_tracklogs(trip, gps)
    assert out["found"] == 1
    assert sorted(p.name for p in gps.rglob("*") if p.is_file()) == ["20260927.gpx"]


def test_a_folder_with_only_shadow_zips_is_not_a_trip_folder(tmp_path):
    d = tmp_path / "x"
    d.mkdir()
    (d / "._backup.zip").write_bytes(b"\x00")
    assert not wb.is_trip_folder(d)
    assert wb.is_mac_shadow("._a.zip") and not wb.is_mac_shadow(".sv_ingest_cache.json")


def test_a_folder_of_your_own_with_zips_is_not_a_trip_folder(tmp_path):
    """T7/work (2026-12-05): the trip ZIP Export Trip wrote there, plus ZIPs of
    his own, made it look like a trip folder; the backup was forced to the drive."""
    work = tmp_path / "work"
    (work / "2026 nametest").mkdir(parents=True)
    for n in ("2026najaardb.zip", "smallmaster.zip", "SpeciesViewer-0.6.1-windows.zip",
              "sv_memory_2026-12-02.zip"):
        (work / n).write_bytes(b"\x00")
    assert not wb.is_trip_folder(work)
    assert wb.card_root(str(work)) == str(work)


def test_a_day_zip_still_marks_a_trip_folder(tmp_path):
    trip = tmp_path / "card" / "2026 najaar"
    trip.mkdir(parents=True)
    (trip / "2026 najaar - 2026-09-27.zip").write_bytes(b"\x00")
    assert wb.is_trip_folder(trip)
    assert wb._day_zip_name("2026-09-27.zip")
    assert wb.card_root(str(trip)) == str(tmp_path / "card").replace("\\", "/")
