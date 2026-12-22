"""Help ▸ Open the Website and Rebuild Websites open the trip index."""

from utils import site_config


def _set(monkeypatch, target, base="", webroot="/nature/"):
    values = {("websettings", "publish_target"): target,
              ("websettings", "base_url"): base,
              ("master", "masterbiotawebroot"): webroot}
    monkeypatch.setattr(site_config, "publish_target", lambda: target)

    class _Fake:                      # site_config's own view of the settings only
        @staticmethod
        def get(s, k, fallback="", **kw):
            return values.get((s, k), fallback)
    monkeypatch.setattr(site_config, "_config", _Fake)


def test_local_site_opens_trip_index(monkeypatch):
    _set(monkeypatch, site_config.LOCAL)
    monkeypatch.setattr(site_config, "local_port", lambda: 8765)
    assert site_config.front_page_url() == "http://127.0.0.1:8765/nature/tripindex-en.html"


def test_server_site_uses_its_own_address(monkeypatch):
    _set(monkeypatch, site_config.SERVER, base="example.org", webroot="/natuur/")
    assert site_config.front_page_url() == "https://example.org/natuur/tripindex-en.html"
    assert site_config.front_page_missing() is False      # cannot check a server


def test_no_website_no_address(monkeypatch):
    _set(monkeypatch, "")
    assert site_config.front_page_url() == ""


def test_local_page_not_made_yet(monkeypatch, tmp_path):
    _set(monkeypatch, site_config.LOCAL)
    monkeypatch.setattr(site_config, "local_root", lambda: tmp_path)
    assert site_config.front_page_missing() is True
    (tmp_path / "nature").mkdir()
    (tmp_path / "nature" / "tripindex-en.html").write_text("x")
    assert site_config.front_page_missing() is False
