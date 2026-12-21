"""A trip retired to an album must not overwrite the album's row in the master's
trip list when a step is re-run on the kept trip (Brazil, 2026-12-21: the album
card lost its picture and text)."""
import csv
import os

import engine.triplib as triplib

HEAD = ['master_repository_web', 'master_repository_disk', 'trip_banner',
        'trip_picture', 'created', 'trip_name', 'fromdate', 'todate',
        'oneblog', 'title_nl', 'message_nl', 'title_en', 'message_en']


class _MP:
    def __init__(self, trip_root, master):
        self.trip_root, self.master = trip_root, master

    def getRepositoryPath(self):
        return self.trip_root

    def getMasterRepository(self):
        return self.master

    def getBiotaWebRoot(self):
        return "/trips/brazil/"


def _setup(tmp_path, retired):
    master = tmp_path / "master"
    (master / "admin").mkdir(parents=True)
    with open(master / "admin" / "trip_admin.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HEAD, delimiter=";")
        w.writeheader()
        w.writerow(dict.fromkeys(HEAD, "") | {
            "trip_name": "brazil", "trip_picture": "album.jpg",
            "message_nl": "De tekst van het album"})
    trip = tmp_path / "brazildb"
    trip.mkdir()
    flag = "retired_to_album = 2026-12-01 10:00\n" if retired else ""
    (trip / "trip.ini").write_text(
        "[trip_config]\n" + flag +
        "master_repository_web = /nature/\nmaster_repository_disk = x\n"
        "trip_banner = b.jpg\ntrip_picture = tripimage.jpg\ncreated = 2026-08-01 10:00\n"
        "trip_name = brazil\nfromdate = 2026-08-28\ntodate = 2026-09-10\noneblog = day\n"
        "[trip_text]\ntitle_nl = Brazil\nmessage_nl = \ntitle_en = Brazil\nmessage_en = \n",
        encoding="utf-8")
    t = object.__new__(triplib.Trip)
    t.mp = _MP(str(trip), str(master))
    t.trip_dict = {}
    t.master_repository_web = "/nature/"
    t.master_repository_disk = str(master)
    return t, master / "admin" / "trip_admin.csv"


def _row(path):
    with open(path, newline="", encoding="utf-8") as f:
        return next(r for r in csv.DictReader(f, delimiter=";") if r["trip_name"] == "brazil")


def test_retired_trip_leaves_album_row(tmp_path):
    t, admin = _setup(tmp_path, retired=True)
    t.readAndWriteTripAdmin()
    row = _row(admin)
    assert row["trip_picture"] == "album.jpg"
    assert row["message_nl"] == "De tekst van het album"


def test_active_trip_still_registers(tmp_path):
    t, admin = _setup(tmp_path, retired=False)
    t.readAndWriteTripAdmin()
    assert _row(admin)["trip_picture"] == "tripimage.jpg"
