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


# ── phase 2: the window names the master's second language ────────────────────

@pytest.fixture
def german_master(tmp_path, monkeypatch):
    L.write_setting(tmp_path, "de")
    monkeypatch.setattr(L, "_active_master", lambda: str(tmp_path))
    return tmp_path


def test_second_name_and_words(german_master):
    assert L.second_name() == "German"
    assert L.words("{L2} name") == "German name"
    assert L.words("Title ({L2S})") == "Title (DE)"
    assert L.words("no placeholder") == "no placeholder"


def test_second_name_for_dutch_and_english_only(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "_active_master", lambda: str(tmp_path))
    assert L.second_name() == "Dutch" and L.words("Title ({L2S})") == "Title (NL)"
    L.write_setting(tmp_path, L.NONE)
    assert L.second_name() == "Second language"


def test_profile_labels_follow_the_master(german_master):
    from utils import name_profile as NP
    assert NP.profile_label("en_nl") == "English / German"
    assert NP.profile_label("nl_en_sci") == "German / English / Scientific"
    assert NP.profile_short_label("sci_nl") == "Sci/DE"
    assert NP.profile_label("sci") == "Scientific / English"       # legacy alias


def test_profile_labels_unchanged_for_a_dutch_master(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "_active_master", lambda: str(tmp_path))
    from utils import name_profile as NP
    assert NP.profile_label("en_nl") == "English / Dutch"
    assert NP.profile_short_label("nl_en") == "NL/EN"
    assert NP.profile_keys()[0] == "nl_en"          # A-Z on the label, as before


def test_search_minimum(tmp_path, monkeypatch):
    from gui.widgets import species_search_min
    monkeypatch.setattr(L, "_active_master", lambda: str(tmp_path))
    assert species_search_min() == 3
    L.write_setting(tmp_path, "ja")
    assert species_search_min() == 1


@pytest.fixture
def english_only(tmp_path, monkeypatch):
    L.write_setting(tmp_path, L.NONE)
    monkeypatch.setattr(L, "_active_master", lambda: str(tmp_path))
    return tmp_path


def test_offered_follows_the_names_packs(monkeypatch):
    # Dutch first, English only last; another language once its names pack exists.
    from engine import names_pack
    monkeypatch.setattr(names_pack, "has_pack", lambda lang: lang == "de")
    assert L.offered() == [("nl", "Dutch"), ("de", "German"), (L.NONE, "English only")]
    monkeypatch.setattr(names_pack, "has_pack", lambda lang: False)
    assert L.offered() == [("nl", "Dutch"), (L.NONE, "English only")]


def test_localise_starter_list(tmp_path, monkeypatch):
    from engine import names_pack
    species = tmp_path / "speciescollection.csv"
    species.write_text("Level;ScientificName;DutchName;EnglishName\n"
                       "Level.SPECIES;numenius arquata;wulp;eurasian curlew\n"
                       "Level.SPECIES;pica pica;ekster;eurasian magpie\n", encoding="utf-8")
    aliases = tmp_path / "speciesnames.csv"
    aliases.write_text("Name;Language;PointsTo\ngrutto;nl;limosa limosa\nold;sci;pica pica\n",
                       encoding="utf-8")
    monkeypatch.setattr(names_pack, "read_pack", lambda lang: {"numenius arquata": "Großer Brachvogel"})
    names_pack.localise(species, "de", aliases)
    text = species.read_text(encoding="utf-8")
    assert "Großer Brachvogel" in text and "ekster" not in text and "wulp" not in text
    assert text.count("Level.SPECIES") == 2                       # every row stays
    assert "grutto" not in aliases.read_text(encoding="utf-8")     # Dutch aliases go
    names_pack.localise(species, "nl")                             # Dutch: untouched
    assert "Großer Brachvogel" in species.read_text(encoding="utf-8")


def test_english_only_helpers(english_only):
    assert not L.has_second()
    assert L.typed_names() == "an English or scientific name"
    cols = [("blog", "Blog"), ("title_nl", "Title ({L2S})")]
    assert L.shown_columns(cols) == [("blog", "Blog"), ("title_en", "Title (EN)")]


def test_second_language_helpers(german_master):
    assert L.has_second()
    assert L.typed_names() == "a German, English or scientific name"
    cols = [("title_nl", "Title ({L2S})")]
    assert L.shown_columns(cols) == cols


def test_english_only_name_profiles(english_only, monkeypatch):
    from utils import name_profile as NP
    assert all("nl" not in NP._chain(k) for k in NP.profile_keys())
    monkeypatch.setattr(NP, "get_setting", lambda *a, **k: "nl_en_sci")
    assert NP.global_profile() == NP.ENGLISH_ONLY_PROFILE


def test_display_name_dutch_is_capitalize(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "_active_master", lambda: str(tmp_path))      # no file: Dutch
    assert L.display_name("grote wulp", "DutchName") == "Grote wulp"
    assert L.display_name("eurasian curlew", "EnglishName") == "Eurasian curlew"
    assert L.stored_name(" Grote Wulp ") == "grote wulp"
    assert L.gbif_code() == "nld"


def test_display_name_german_keeps_capitals(german_master):
    assert L.display_name("Großer Brachvogel", "DutchName") == "Großer Brachvogel"
    assert L.display_name("großer Brachvogel", "nl") == "Großer Brachvogel"
    assert L.display_name("Eurasian Curlew", "EnglishName") == "Eurasian curlew"   # English as before
    assert L.stored_name("Großer Brachvogel") == "Großer Brachvogel"
    assert L.gbif_code() == "deu"


def test_english_only_has_no_gbif_code(english_only):
    assert L.gbif_code() == "" and not L.keeps_case()


def test_japanese_waits_for_a_first_user(monkeypatch):
    # A pack exists, but languages in other scripts are not offered (plan phase 7).
    from engine import names_pack
    monkeypatch.setattr(names_pack, "has_pack", lambda lang: True)
    codes = [c for c, _ in L.offered()]
    assert "ja" not in codes and "it" in codes
