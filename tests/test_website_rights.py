"""The "Photos © name" line on web pages, and the rights in the small copies."""
import subprocess
from types import SimpleNamespace

import pytest
from PIL import Image

import engine.projectlib
from engine import picture_rights as pr
from engine.websupport import jpgResizeCopy
from engine.webtemplates import TEMPLATES, words

PAGE = ["<body>\n", "text\n", "</body>\n", "</html>\n"]


def _settings(monkeypatch, **values):
    monkeypatch.setattr("utils.config.get_setting",
                        lambda section, key, fallback=None: values.get(key, fallback))


def _lines(language="en", second="nl"):
    project = engine.projectlib.Project.__new__(engine.projectlib.Project)
    project.word = lambda key, lang, **gaps: (
        words("en" if lang == "en" else second)[key].replace("{name}", gaps["name"]))
    return "".join(project._with_rights_line(list(PAGE), language))


def test_no_line_unless_asked_for_and_named(monkeypatch):
    _settings(monkeypatch, author="Jan Jansen")
    assert _lines() == "".join(PAGE)                       # off by default
    _settings(monkeypatch, on_website="yes")
    assert _lines() == "".join(PAGE)                       # no name, no line


def test_the_line_in_the_language_of_the_page(monkeypatch):
    _settings(monkeypatch, on_website="yes", author="Jan & Zoë 100%%12%%")
    page = _lines()
    assert "Photos © Jan &amp; Zoë" in page and "%%" not in page
    assert page.index("©") < page.index("</body>")
    assert "Foto's © Jan" in _lines("nl") and "Fotos © Jan" in _lines("nl", "de")


def test_every_word_list_and_page_can_hold_it():
    for ini in (TEMPLATES / "words").glob("*.ini"):
        assert "© {name}" in words(ini.stem)["photos_by"], ini.stem
    for page in TEMPLATES.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        if "</body>" in text:
            assert sum(ln.strip() == "</body>" for ln in text.splitlines()) == 1, page.name


def _tags(path):
    from utils.exiftool_path import exe
    return subprocess.run([exe(), "-s", "-a", "-G1", "-charset", "utf8", str(path)],
                          capture_output=True).stdout.decode("utf-8")


def test_a_small_copy_keeps_the_rights_but_not_the_place(tmp_path):
    from utils.exiftool_path import exe
    big, args = tmp_path / "a.jpg", tmp_path / "args"
    Image.new("RGB", (800, 600), "green").save(big)
    args.write_text("\n".join([
        "-charset", "utf8", "-overwrite_original", "-IFD0:Copyright=© 2027 Zoë", "-IFD0:Artist=Zoë",
        "-XMP-dc:Creator=Zoë & Jan", "-XMP-dc:Rights=© 2027 Zoë", "-XMP-xmpRights:UsageTerms=CC BY-NC 4.0",
        "-XMP-xmpRights:WebStatement=https://x.org/?a=1&b=2", "-XMP-exif:GPSLatitude=52.1",
        "-GPSLatitude=52.1", "-GPSLatitudeRef=N", "-XMP-photoshop:City=Secret", str(big)]), encoding="utf-8")
    try:
        done = subprocess.run([exe(), "-@", str(args)], capture_output=True)
    except OSError:
        pytest.skip("no ExifTool here")
    assert done.returncode == 0, done.stderr
    jpgResizeCopy(str(big))
    tags = _tags(tmp_path / "a-small.jpg")
    for text in ("© 2027 Zoë", "Zoë & Jan", "CC BY-NC 4.0", "https://x.org/?a=1&b=2"):
        assert text in tags, text
    assert tags.count("© 2027 Zoë") == 2                   # EXIF and XMP
    assert "GPS" not in tags and "Secret" not in tags


def test_a_picture_without_rights_still_gets_its_small_copy(tmp_path):
    big = tmp_path / "a.jpg"
    Image.new("RGB", (800, 600), "green").save(big)
    assert pr.carry_into_copy(Image.open(big)) == {}
    jpgResizeCopy(str(big))
    assert SimpleNamespace(size=Image.open(tmp_path / "a-small.jpg").size).size == (600, 450)
