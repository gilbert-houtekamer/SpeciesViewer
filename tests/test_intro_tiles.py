"""The intro page shows a tile only for groups the site has pictures of, and an
album gets the "no photos of this group yet" pages a trip gets."""
import re
from types import SimpleNamespace

import pytest

from engine.projectlib import _without_empty_tiles
from engine.webtemplates import TEMPLATES, template_lines


TEMPLATE = [
    "<p>top</p>\n",
    "\t<!-- group: aves -->\n", "\t<div>birds tile</div>\n", "\t<!-- /group -->\n",
    "\t<!-- group: plantae -->\n", "\t<div>plants tile</div>\n", "\t<!-- /group -->\n",
    "\t<!-- group: odonata -->\n", "\t<div>dragonflies tile</div>\n", "\t<!-- /group -->\n",
    "<p>bottom</p>\n",
]


def _project(groups):
    return SimpleNamespace(menu_groups=set(groups), introTaxonName=lambda bare: "003 " + bare)


def test_a_group_without_pictures_loses_its_tile():
    out = "".join(_without_empty_tiles(_project({"aves"}), TEMPLATE))
    assert "birds tile" in out
    assert "plants tile" not in out and "dragonflies tile" not in out
    assert "top" in out and "bottom" in out
    assert "<!--" not in out


def test_the_order_tile_follows_the_list_name():
    out = "".join(_without_empty_tiles(_project({"003 odonata"}), TEMPLATE))
    assert "dragonflies tile" in out and "birds tile" not in out


def test_no_species_tree_keeps_every_tile():
    project = SimpleNamespace(sp=None, introTaxonName=lambda bare: bare)
    out = "".join(_without_empty_tiles(project, TEMPLATE))
    assert all(t in out for t in ("birds tile", "plants tile", "dragonflies tile"))


#: Every language the website has a word list for, so no visitor gets an English page first.
LANGUAGES = sorted(p.stem for p in (TEMPLATES / "words").glob("*.ini"))


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_intro_page_marks_its_seven_tiles(lang):
    text = (TEMPLATES / f"intro-{lang}.html").read_text(encoding="utf-8")
    assert text.count("<!-- group: ") == 7 == text.count("<!-- /group -->")


@pytest.mark.parametrize("lang", [code for code in LANGUAGES if code != "en"])
def test_every_intro_page_links_like_the_english_one(lang):
    """Same tokens and links as the English page, each to its own language."""
    def links(slot, second):
        lines = template_lines(f"intro-{slot}.html", second, lambda s: "en" if s == "en" else second)
        text = "".join(lines)
        assert f'<html lang="{second if slot == "nl" else "en"}">' in text
        assert f">{second.upper()}</a>" in text and ">EN</a>" in text
        found = re.findall(r'(?:href|src)="([^"]+)"', text)
        return [x for x in found if "wikipedia.org" not in x], sorted(re.findall(r"%%\d+%%", text))
    own, own_tokens = links("nl", lang)
    english, english_tokens = links("en", lang)
    assert own_tokens == english_tokens
    switch = [f"%%90%%intro-{lang}.html", "%%90%%intro-en.html"]
    assert [x for x in own if x not in switch] == [
        x.replace("-en.html", f"-{lang}.html") for x in english if x not in switch]
    assert own.count("%%90%%intro-en.html") == 1                 # only the EN button


def test_an_album_gets_stand_in_pages_but_keeps_real_ones(tmp_path):
    from batch.svv4BuildWebsite import _place_standin_pages
    web, frozen = tmp_path / "web", tmp_path / "frozen"
    web.mkdir()
    (web / "intro-link-en.html").write_text("stand-in", encoding="utf-8")
    real = frozen / "biota" / "animalia" / "chordata" / "aves" / "aves-en.html"
    real.parent.mkdir(parents=True)
    real.write_text("real birds page", encoding="utf-8")
    project = SimpleNamespace(getBiotaDir=lambda: str(web) + "/", ReviewFrozen=lambda: str(frozen) + "/",
                              site_suffixes=lambda: ["en"], introTaxonName=lambda bare: bare)
    placed = _place_standin_pages(project)
    assert (frozen / "biota" / "plantae" / "plantae-en.html").read_text(encoding="utf-8") == "stand-in"
    assert (frozen / "biota" / "animalia" / "arthropoda" / "insecta" / "odonata" / "odonata-en.html").is_file()
    assert real.read_text(encoding="utf-8") == "real birds page"
    assert placed == 9
