"""A trip's name stays taken while the trip exists on disk or on the website;
a row left in the master's trip list by a deleted draft no longer blocks it
when the website is known (Paul, 2026-12-21)."""
from engine.trip_naming import used_web_names


def _admin(tmp_path, *names):
    p = tmp_path / "trip_admin.csv"
    p.write_text("trip_name;web_slug\n" + "".join(f"{n};\n" for n in names),
                 encoding="utf-8")
    return str(p)


def test_without_site_every_master_row_counts(tmp_path):
    used = used_web_names("", "", _admin(tmp_path, "costa-rica"))
    assert "costa-rica" in used
    assert "website" not in used["costa-rica"]       # not claimed to be online


def test_deleted_draft_frees_its_name_when_site_is_known(tmp_path):
    used = used_web_names("", "", _admin(tmp_path, "costa-rica", "gambia"),
                          site_names={"gambia"})
    assert "costa-rica" not in used
    assert used["gambia"] == "a trip on your website"


def test_trip_on_disk_still_counts(tmp_path):
    trips = tmp_path / "Trips"
    (trips / "costa-ricadb").mkdir(parents=True)
    (trips / "costa-ricadb" / "trip.ini").write_text(
        "[trip_config]\ntrip_name = costa-rica\n", encoding="utf-8")
    used = used_web_names(str(trips), "", _admin(tmp_path), site_names=set())
    assert "costa-rica" in used
