"""The master's Wikipedia store and the species-page block (backlog 4.4) — no network."""
from datetime import date, timedelta

import pytest

import engine.projectlib  # noqa: F401  — loads websupport the way the program does
from engine import wikipedia_info as wi


def _row(sci, found="yes", fetched=None, mapfile=""):
    return {"ScientificName": sci, "Found": found,
            "Fetched": fetched or date.today().isoformat(),
            "Title": sci.capitalize(), "Url": f"https://en.wikipedia.org/wiki/{sci.replace(' ', '_')}",
            "Html": f"<p>The <b>{sci}</b> is a bird.</p>" if found == "yes" else "",
            "MapFile": mapfile,
            "MapPage": "https://commons.wikimedia.org/wiki/File:Some_map.svg" if mapfile else "",
            "IUCN": "least concern", "ObservationOrg": "123"}


@pytest.fixture
def master(tmp_path):
    rows = {r["ScientificName"]: r for r in (
        _row("troglodytes aedon", mapfile="troglodytes-aedon.png"),
        _row("bos taurus", found="no"),
        _row("old bird", fetched=(date.today() - timedelta(days=400)).isoformat()))}
    wi.save(tmp_path, rows)
    maps = wi.store_dir(tmp_path) / "maps"
    maps.mkdir()
    (maps / "troglodytes-aedon.png").write_bytes(b"png")
    return tmp_path


def test_entry_found_and_not_found(master):
    assert wi.entry(master, "Troglodytes aedon")["Title"] == "Troglodytes aedon"
    assert wi.entry(master, "bos taurus") is None          # remembered: no article
    assert wi.entry(master, "unknown species") is None


def test_subspecies_uses_its_species(master):
    assert wi.entry(master, "troglodytes aedon musculus")["ScientificName"] == "troglodytes aedon"


def test_due_only_new_unless_old_ones_asked(master):
    names = ["troglodytes aedon", "bos taurus", "old bird", "new bird"]
    assert wi.due(master, names, older_than_days=10 ** 6) == ["new bird"]
    assert wi.due(master, names, older_than_days=365) == ["old bird", "new bird"]


def test_save_never_shrinks(master):
    with pytest.raises(ValueError):
        wi.save(master, {"troglodytes aedon": _row("troglodytes aedon")})
    assert len(wi.load(master)) == 3


def test_no_store_means_nothing(tmp_path):
    assert wi.load(tmp_path) == {}
    assert wi.entry(tmp_path, "troglodytes aedon") is None


class _Project:
    Trip = None

    def __init__(self, master):
        self._m = str(master)

    def getMasterRepository(self):
        return self._m

    def getBiotaWebRoot(self):
        return "/nature/"


def test_block_has_text_map_and_credits(master):
    from engine.webwiki import species_block
    h = species_block(_Project(master), {"ScientificName": "troglodytes aedon"})
    assert "<b>troglodytes aedon</b> is a bird" in h
    assert 'src="/nature/includes web/wikimaps/troglodytes-aedon.png"' in h
    # the map links to the article; the credit line links to the map's own page
    assert h.index('href="https://en.wikipedia.org/wiki/troglodytes_aedon"') < h.index("<img")
    assert "<a href=\"https://commons.wikimedia.org/wiki/File:Some_map.svg\">Range map</a> on Wikimedia Commons" in h
    assert "font-size:11px" not in h
    assert "CC BY-SA 4.0" in h and "least concern" in h
    assert "https://observation.org/species/123/" in h


def _png(path, w, h):
    path.write_bytes(bytes.fromhex("89504e470d0a1a0a0000000d49484452") + w.to_bytes(4, "big") + h.to_bytes(4, "big"))


def test_block_dutch_page_dutch_words_english_text(master):
    from engine.webwiki import species_block

    class _NL(_Project):
        def getLanguage(self):
            return "nl"
    h = species_block(_NL(master), {"ScientificName": "troglodytes aedon"})
    assert "Uit Wikipedia, de vrije encyclopedie" in h and "tekst onder" in h
    assert ">Verspreidingskaart</a> op Wikimedia Commons" in h
    assert "Beschermingsstatus (IUCN): least concern" in h
    assert "<b>troglodytes aedon</b> is a bird" in h          # the article stays English
    assert "From Wikipedia" not in h


def test_wide_map_wider_tall_map_capped_in_height(master):
    from engine.webwiki import species_block, MAP_WIDE, MAP_TALL
    png = wi.store_dir(master) / "maps" / "troglodytes-aedon.png"
    _png(png, 320, 160)
    h = species_block(_Project(master), {"ScientificName": "troglodytes aedon"})
    assert f'width="{MAP_WIDE}"' in h and "align-self:center" in h and "border" not in h
    _png(png, 320, 457)
    h = species_block(_Project(master), {"ScientificName": "troglodytes aedon"})
    assert f'height="{MAP_TALL}" width="140"' in h


def test_block_empty_without_article(master):
    from engine.webwiki import species_block
    assert species_block(_Project(master), {"ScientificName": "bos taurus"}) == ""
    assert species_block(_Project(master), {"ScientificName": "nobody"}) == ""


def test_put_maps_uploads_each_map(master):
    from engine.webwiki import put_maps

    class _Sftp:
        sent = []

        def remotePrefix(self):
            return "/www"

        def cachedUpload(self, src, remote, preserve_mtime=True):
            self.sent.append(remote)
            return False                    # False = sent

    s = _Sftp()
    assert put_maps(_Project(master), s) == 1
    assert s.sent == ["/www/nature/includes web/wikimaps/troglodytes-aedon.png"]


def test_put_map_for_one_species(master):
    from engine.webwiki import put_map_for

    class _Sftp:
        def __init__(self):
            self.sent = []

        def remotePrefix(self):
            return ""

        def cachedUpload(self, src, remote, preserve_mtime=True):
            self.sent.append(remote)
            return False

    s = _Sftp()
    assert put_map_for(_Project(master), s, "Troglodytes aedon") is True
    assert s.sent == ["/nature/includes web/wikimaps/troglodytes-aedon.png"]
    assert put_map_for(_Project(master), _Sftp(), "bos taurus") is False


# ── 29 Nov: a 502 from Wikipedia stopped the run ──────────────────────────────
def _http_error(code):
    import urllib.error
    return urllib.error.HTTPError("u", code, "x", {}, None)


def test_temporary_error_is_retried(monkeypatch):
    import io
    calls = []

    def fake_urlopen(req, timeout=60):
        calls.append(1)
        if len(calls) < 3:
            raise _http_error(502)
        return io.BytesIO(b'{"ok": 1}')

    monkeypatch.setattr(wi.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(wi.time, "sleep", lambda s: None)
    assert wi._get("http://x") == {"ok": 1}
    assert len(calls) == 3


def test_404_means_no_article(monkeypatch):
    def fake_urlopen(req, timeout=60):
        raise _http_error(404)
    monkeypatch.setattr(wi.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(wi.time, "sleep", lambda s: None)
    assert wi._summary("Nothing here") == {}


def test_failure_is_never_stored_as_no_article(monkeypatch, tmp_path):
    monkeypatch.setattr(wi, "_wikidata", lambda names: {n: {"en": n} for n in names})

    def summary(title):
        if title == "bad one":
            raise OSError("502 after all retries")
        return {"title": title, "html": "<p>x</p>", "url": "u"}

    monkeypatch.setattr(wi, "_summary", summary)
    rows = wi.lookup(["good one", "bad one"], tmp_path)
    assert set(rows) == {"good one"}            # "bad one" is asked again next run


def test_too_many_requests_slows_down_for_good(monkeypatch):
    import io
    calls = []

    def fake_urlopen(req, timeout=60):
        calls.append(1)
        if len(calls) == 1:
            raise _http_error(429)
        return io.BytesIO(b"{}")

    slept = []
    monkeypatch.setattr(wi.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(wi.time, "sleep", slept.append)
    monkeypatch.setitem(wi._pace, "interval", wi.MIN_INTERVAL)
    wi._get("http://x")
    assert wi._pace["interval"] == 2 * wi.MIN_INTERVAL
    assert max(slept) >= wi.TOO_MANY_PAUSE
    monkeypatch.setitem(wi._pace, "interval", wi.MIN_INTERVAL)
