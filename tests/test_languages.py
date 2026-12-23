"""utils.languages: the second-language slot and its setting (second-language plan, phase 1)."""
import pytest

from utils import languages as L


def test_table_has_english_and_the_plan_languages():
    t = L.table()
    assert list(t)[:2] == ["en", "nl"]
    for code in ("de", "fr", "es", "it", "pt", "ja"):
        assert code in t
    assert L.info("de").gbif == "deu" and L.info("de").keep_case
    assert L.info("pt").ioc == "Portuguese (Lusophone)" and L.info("pt").ebird == "pt_BR"
    assert L.info("ja").min_letters == 1 and not L.info("nl").keep_case


def test_choices_leave_out_english():
    codes = [lang.code for lang in L.choices()]
    assert "en" not in codes and codes[0] == "nl"


def test_language_name():
    assert L.language_name("de") == "German"
    assert L.language_name("xx") == "xx"


def test_no_file_means_dutch(tmp_path):
    assert L.second(tmp_path) == "nl"
    assert L.site_languages(tmp_path) == ["nl", "en"]
    assert L.code("nl", tmp_path) == "nl" and L.code("en", tmp_path) == "en"


def test_no_master_means_dutch():
    assert L.second("") == "nl"


@pytest.mark.parametrize("value,second,sites", [
    ("de", "de", ["nl", "en"]),
    ("JA", "ja", ["nl", "en"]),
    ("none", "", ["en"]),
])
def test_setting(tmp_path, value, second, sites):
    (tmp_path / L.SETTING_FILE).write_text(f"[language]\nsecond = {value}\n", encoding="utf-8")
    assert L.second(tmp_path) == second
    assert L.site_languages(tmp_path) == sites
    assert L.code(L.L2, tmp_path) == second


@pytest.mark.parametrize("value", ["xx", "en", ""])
def test_unknown_or_empty_falls_back_to_dutch(tmp_path, value):
    (tmp_path / L.SETTING_FILE).write_text(f"[language]\nsecond = {value}\n", encoding="utf-8")
    assert L.second(tmp_path) == "nl"


def test_write_setting_round_trip(tmp_path):
    L.write_setting(tmp_path, "fr")
    assert L.second(tmp_path) == "fr"
    L.write_setting(tmp_path, L.NONE)
    assert L.second(tmp_path) == ""          # a rewritten file is read again (mtime)


@pytest.mark.parametrize("bad", ["en", "xx"])
def test_write_setting_refuses_a_non_second_language(tmp_path, bad):
    with pytest.raises(ValueError):
        L.write_setting(tmp_path, bad)
    assert not (tmp_path / L.SETTING_FILE).exists()


def test_code_refuses_a_real_code():
    with pytest.raises(ValueError):
        L.code("de", "")
