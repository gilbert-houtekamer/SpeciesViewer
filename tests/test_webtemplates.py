"""The website template engine: one template + word lists (engine.webtemplates)."""
import engine.webtemplates as wt


def _render(lines, slot_lang, words, **kw):
    args = dict(words=words, page=slot_lang, other="en" if slot_lang == "nl" else "nl",
                slot="nl", slot_label="DE")
    args.update(kw)
    return wt.render_lines(lines, slot_lang, **args)


def test_gaps_are_filled():
    out = _render(["<a href='x-%%page%%.html'>%%SLOT%%</a> %%w:hi%% %%t:3:4%%\n"], "nl", {"hi": "Hallo"})
    assert out == ["<a href='x-nl.html'>DE</a> Hallo %%3%%\n"]
    out = _render(["%%t:3:4%% %%other%%\n"], "en", {})
    assert out == ["%%4%% nl\n"]


def test_a_word_may_hold_gaps():
    out = _render(["%%w:link%%\n"], "nl", {"link": "<a href='t-%%page%%.html'>%%t:1:2%%</a>"})
    assert out == ["<a href='t-nl.html'>%%1%%</a>\n"]


def test_only_lines_keep_one_side():
    lines = ["  %%only:slot%%<td>slot</td>\n", "  %%only:en%%<td>en</td>\n"]
    assert _render(lines, "nl", {}) == ["  <td>slot</td>\n"]
    assert _render(lines, "en", {}) == ["  <td>en</td>\n"]


def test_empty_word_line_is_left_out_and_fallback_used():
    lines = ["%%w:gone%%\n", "%%w:missing%%\n"]
    assert _render(lines, "nl", {"gone": ""}, fallback={"missing": "English"}) == ["English\n"]


def test_resolution_order(tmp_path, monkeypatch):
    (tmp_path / "words").mkdir()
    (tmp_path / "words" / "de.ini").write_text("[words]\nhi = Hallo\n", encoding="utf-8")
    (tmp_path / "words" / "en.ini").write_text("[words]\nhi = Hello\n", encoding="utf-8")
    (tmp_path / "page.html").write_text("%%w:hi%% %%page%%\n", encoding="utf-8")
    (tmp_path / "intro-en.html").write_text("English intro\n", encoding="utf-8")
    monkeypatch.setattr(wt, "TEMPLATES", tmp_path)
    wt.words.cache_clear()
    try:
        same = lambda s: s
        assert wt.template_lines("page-nl.html", "de", same) == ["Hallo nl\n"]
        assert wt.template_lines("page-en.html", "de", same) == ["Hello en\n"]
        assert wt.template_lines("intro-nl.html", "de", same) == ["English intro\n"]   # fallback
        (tmp_path / "page-de.html").write_text("Eigene Seite\n", encoding="utf-8")
        assert wt.template_lines("page-nl.html", "de", same) == ["Eigene Seite\n"]     # copy wins
    finally:
        wt.words.cache_clear()


def test_shipped_word_lists_cover_dutch():
    nl = wt.words("nl")
    assert nl
    for code in ("en", "de"):
        assert set(wt.words(code)) == set(nl), code


def test_page_suffix_is_the_real_code(tmp_path):
    from utils import languages as L
    de, nl = tmp_path / "de", tmp_path / "nl"
    de.mkdir(); nl.mkdir()
    L.write_setting(de, "de")
    assert L.page_suffix("nl", de) == "de" and L.page_suffix("en", de) == "en"
    assert L.page_suffix("nl", nl) == "nl"                 # no setting file: Dutch, as always
    assert L.site_suffixes(de) == ["de", "en"] and L.first_suffix(de) == "de"


def test_copy_written_for_dutch_names_the_real_pages():
    lines = ['<html lang="en">\n', '<a href="%%90%%intro-nl.html">NL</a>\n', '<a href="x-en.html">EN</a>\n']
    assert wt._copy_lines(lines, "de", "de", "de") == [
        '<html lang="de">\n', '<a href="%%90%%intro-de.html">DE</a>\n', '<a href="x-en.html">EN</a>\n']
    assert wt._copy_lines(lines, "nl", "nl", "nl")[1:] == lines[1:]     # a Dutch site: as written


def test_word_fills_gaps_and_falls_back_to_english():
    assert "{" not in wt.word("de", "photo_taken").replace("{details}", "")
    assert wt.word("xx", "map_title") == wt.word("en", "map_title")       # no list: English
    assert wt.word("en", "no_such_key") == "no_such_key"
