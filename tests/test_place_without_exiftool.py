"""An .xmp without any place field is answered without starting ExifTool."""
from types import SimpleNamespace as NS

import pytest

from gui import geolocate

XMP = """<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF
 xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description
 xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" %s/></rdf:RDF></x:xmpmeta>"""


@pytest.fixture
def runs(monkeypatch):
    out = []

    def run(cmd, **_k):
        out.append(cmd[-1])
        return NS(stdout='[{"City": "Texel"}]')
    monkeypatch.setattr(geolocate.no_window, "run", run)
    return out


def test_no_place_no_exiftool(tmp_path, runs):
    f = tmp_path / "a.xmp"
    f.write_text(XMP % 'photoshop:Headline="Buzzard"', encoding="utf-8")
    assert not any(geolocate.read_location_fields(f).values()) and runs == []
    f.write_text(XMP % 'photoshop:City="Texel" photoshop:Headline="x"', encoding="utf-8")
    assert geolocate.read_location_fields(f)["City"] == "Texel" and len(runs) == 1


@pytest.mark.parametrize("name,data", [
    ("a.jpg", b"no place in here"), ("empty.xmp", b""),
    ("utf16.xmp", (XMP % 'photoshop:City="Texel"').encode("utf-16")),
    ("element.xmp", b"<photoshop:Country>Spain</photoshop:Country>"),
    ("lower.xmp", b"<prism:location>Spain</prism:location>")])
def test_any_doubt_goes_to_exiftool(tmp_path, runs, name, data):
    f = tmp_path / name
    f.write_bytes(data)
    geolocate.read_location_fields(f)
    assert len(runs) == 1
