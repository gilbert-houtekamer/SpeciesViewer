"""A JPG whose RAW is gone keeps the RAW's .xmp beside it. That crop is not the JPG's:
the demo set's pictures were cropped twice (GH, 2026-12-29)."""
import importlib.util
import shutil
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication

_APP = QApplication.instance() or QApplication([])

from engine import sidecarlib  # noqa: E402
from gui import picture_provider as pp  # noqa: E402
from gui.preview_provider import PreviewCollection  # noqa: E402

CROP = {"left": 0.25, "top": 0.25, "width": 0.5, "height": 0.5}
XMP = """<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF
 xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description
 xmlns:crs="http://ns.adobe.com/camera-raw-settings/1.0/"
 xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" photoshop:City="Texel"
 crs:HasCrop="True" crs:CropLeft="0.25" crs:CropTop="0.25"
 crs:CropRight="0.75" crs:CropBottom="0.75" crs:CropAngle="0"/></rdf:RDF></x:xmpmeta>"""


@pytest.fixture
def day(tmp_path):
    im = QImage(80, 60, QImage.Format.Format_RGB32)
    im.fill(0x808080)
    assert im.save(str(tmp_path / "N1.jpg"))
    (tmp_path / "N1.xmp").write_text(XMP, encoding="utf-8")
    return tmp_path


def _collection(day, *names):
    files = {n: {"File:FileName": n, "WindowsFileName": str(day / n), "ImageSize": "80x60",
                 "WindowsExtension": n.rsplit(".", 1)[1].lower()} for n in names}
    rows = {"n1": {"Files": list(names), "BestJPG": "N1.jpg", "Label": "", "Rating": ""}}
    return PreviewCollection(NS(fi=NS(files_dict=files), upn=NS(UniquePictureName_dict=rows)))


def test_the_raws_crop_is_not_the_jpgs(day):
    (day / "N1.ORF").write_bytes(b"raw")
    assert pp.crop_for(day / "N1.ORF") == pytest.approx(CROP)
    assert pp.crop_for(day / "N1.jpg") is None
    assert pp.crop_for(day / "N1.jpg", day / "N1.xmp") is None
    assert _collection(day, "N1.ORF", "N1.jpg", "N1.xmp").crop_rect("n1") == pytest.approx(CROP)
    (day / "N1.ORF").unlink()
    assert _collection(day, "N1.jpg", "N1.xmp").crop_rect("n1") is None


def test_the_jpg_is_shown_whole(day):
    c, got = _collection(day, "N1.jpg", "N1.xmp"), []
    c.request_image("n1", None, got.append)
    end = time.time() + 5
    while not got and time.time() < end:
        _APP.processEvents()
        time.sleep(0.005)
    assert (got[0].width(), got[0].height()) == (80, 60)
    assert not c.jpg_out_of_date("n1")


def test_a_crop_made_on_the_jpg_itself_still_counts(day, monkeypatch):
    (day / "N1.jpg.dop").write_text("dop")
    monkeypatch.setattr(sidecarlib, "read_dop_overrides",
                        lambda p: {"crop": CROP, "exposure": 0.5, "mtime": 1})
    assert pp.crop_for(day / "N1.jpg") == CROP and pp.exposure_for(day / "N1.jpg") == 0.5


@pytest.fixture
def tool():
    path = Path(__file__).resolve().parent.parent / "tools" / "svr_demo_jpg_crops.py"
    spec = importlib.util.spec_from_file_location("svr_demo_jpg_crops", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_demo_tool_finds_only_pictures_without_their_raw(day, tool, capsys):
    for n in ("N2.ORF", "N2.jpg", "N2_DxO.jpg", "N3.jpg", "N3_DxO.jpg"):
        (day / n).write_bytes(b"x")
    for n in ("N2.xmp", "N2_DxO.xmp", "N3_DxO.xmp", "alone.xmp"):
        shutil.copy(day / "N1.xmp", day / n)
    before = {p.name: p.read_bytes() for p in day.iterdir()}
    assert [p.name for p in tool.find(day)] == ["N1.xmp", "N3_DxO.xmp"]
    assert tool.main([str(day)]) == 0 and "Dry run" in capsys.readouterr().out
    assert {p.name: p.read_bytes() for p in day.iterdir()} == before


def test_demo_tool_puts_back_what_went_wrong(day, tool, tmp_path_factory, monkeypatch):
    backup, before = tmp_path_factory.mktemp("b"), (day / "N1.xmp").read_bytes()
    monkeypatch.setattr(tool, "_exiftool", lambda *a: [])      # ExifTool did nothing
    assert tool.strip([day / "N1.xmp"], day, backup) == [day / "N1.xmp"]
    assert (day / "N1.xmp").read_bytes() == before == (backup / "N1.xmp").read_bytes()
