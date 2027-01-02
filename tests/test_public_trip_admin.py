"""The trip list on the website holds no folder of the user's own computer."""
import csv
from types import SimpleNamespace

from engine.triplib import Trip

HEAD = ["master_repository_web", "master_repository_disk", "trip_banner", "trip_name",
        "picture_root", "title_nl", "message_nl"]


def test_the_published_trip_list_names_no_local_folder(tmp_path):
    admin = tmp_path / "master" / "admin" / "trip_admin.csv"
    admin.parent.mkdir(parents=True)
    with open(admin, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(HEAD)
        w.writerow(["/nature/", "C:\\Users\\Jan Jansen\\Master", "b.jpg", "kenya", "",
                    "Kenia", "Één; twee\nregels"])
        w.writerow(["/nature/", "/Users/jan/Master", "", "texel", "/Users/jan/Pictures", "", ""])
    before = admin.read_bytes()
    sent = {}

    class Site:
        def remotePrefix(self):
            return "/www"

        def upload(self, source, target):
            sent[target] = open(source, "rb").read()

    trip = Trip.__new__(Trip)
    trip.mp = SimpleNamespace(getMasterRepository=lambda: str(tmp_path / "master"))
    trip.uploadTripAdmin(Site(), "/nature/includes web/trip_admin.csv")

    text = sent["/www/nature/includes web/trip_admin.csv"].decode("utf-8")
    assert "jan" not in text.lower()
    rows = list(csv.DictReader(text.splitlines(keepends=True), delimiter=";"))
    assert list(rows[0]) == HEAD and [r["trip_name"] for r in rows] == ["kenya", "texel"]
    assert rows[0]["message_nl"] == "Één; twee\nregels" and rows[0]["trip_banner"] == "b.jpg"
    assert admin.read_bytes() == before                      # the collection's own copy stays
