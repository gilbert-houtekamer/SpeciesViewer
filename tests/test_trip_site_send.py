"""Rebuild Websites sends a trip's already-built pages (engine.trip_site_send)."""
import os

from engine.localsite import LocalSite
from engine.trip_site_send import trip_site_files, send_trip, is_built


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _trip(tmp_path):
    t = tmp_path / "gambiadb"
    _w(str(t / "trip.ini"), "[trip_config]\ntrip_name = gambia\n")
    _w(str(t / "web" / "intro-en.html"), "intro")
    _w(str(t / "web" / "intro-link-en.html"), "link")
    _w(str(t / "web" / "biota" / "biota-en.html"), "web group page")
    _w(str(t / "web" / "biotablog" / "day1-en.html"), "blog")
    rv = t / "metadata" / "review"
    _w(str(rv / "2026-01-01" / "frozen" / "biota" / "biota-en.html"), "day 1")
    _w(str(rv / "2026-01-01" / "frozen" / "biota" / "aves" / "a.jpg"), "jpg1")
    _w(str(rv / "2026-01-02" / "frozen" / "biota" / "biota-en.html"), "day 2")
    _w(str(rv / "2026-01-02" / "frozen" / "biota" / "._a.jpg"), "mac shadow")
    _w(str(t / "admin" / "blog_admin.csv"), "a;b")
    _w(str(t / "biota" / "loose.jpg"), "unlinked")
    return t


def test_files_later_day_wins_and_no_loose_pictures(tmp_path):
    t = _trip(tmp_path)
    files = trip_site_files(t)
    with open(files["biota/biota-en.html"], encoding="utf-8") as f:
        assert f.read() == "day 2"              # frozen over web/, later day wins
    assert "biota/aves/a.jpg" in files
    assert "biotablog/day1-en.html" in files
    assert files["admin/blog_admin.csv"].endswith("blog_admin.csv")
    # no species summary yet: the link page stands in, as Create Trip does
    assert files["summaries/all biota species-en.html"].endswith("intro-link-en.html")
    assert not any("loose" in k or "._" in k for k in files)
    assert is_built(t)


def test_send_twice_second_time_nothing(tmp_path):
    t = _trip(tmp_path)
    site = LocalSite(tmp_path / "site")
    sent, same, bad = send_trip(site, t, "/trips/gambia/")
    assert (same, bad) == (0, 0) and sent == len(trip_site_files(t))
    page = tmp_path / "site" / "trips" / "gambia" / "biota" / "aves" / "a.jpg"
    assert page.is_file()
    assert send_trip(site, t, "/trips/gambia/") == (0, sent, 0)


def test_trip_dirs_skips_unbuilt_and_mac_shadows(tmp_path):
    import batch.svrRebuildAllWebsites as sweep
    _trip(tmp_path)
    _w(str(tmp_path / "newdb" / "trip.ini"), "[trip_config]\ntrip_name = new\n")
    (tmp_path / "._gambiadb").write_text("x")
    assert [os.path.basename(d) for d in sweep._trip_dirs(str(tmp_path))] == ["gambiadb"]
    assert sweep._trip_identity(str(tmp_path / "gambiadb")) == ("gambia", "gambia")


def test_sweep_sends_only_listed_trips(tmp_path, monkeypatch):
    import batch.svrRebuildAllWebsites as sweep
    import engine.publish_index as pi
    import engine.sftplib as sl
    import engine.cover_publish as cp
    _trip(tmp_path / "trips")
    other = tmp_path / "trips" / "otherdb"
    _w(str(other / "trip.ini"), "[trip_config]\ntrip_name = other\n")
    _w(str(other / "web" / "intro-en.html"), "x")
    site_root = tmp_path / "site"
    monkeypatch.setattr(pi, "advertised_rows", lambda *a, **k: {"gambia": {}})
    monkeypatch.setattr(sl, "open_site", lambda **k: LocalSite(site_root))
    monkeypatch.setattr(cp, "publish_cover", lambda *a, **k: ("cover sent", False))
    ok, failed = [], []
    sweep._send_trips(sweep._trip_dirs(str(tmp_path / "trips")), "/trips",
                      _Cfg(), ok, failed)
    assert ok == ["trip gambia"] and failed == []
    assert (site_root / "trips" / "gambia" / "intro-en.html").is_file()
    assert not (site_root / "trips" / "other").exists()


class _Cfg:
    def get(self, section, key, fallback=""):
        return fallback
