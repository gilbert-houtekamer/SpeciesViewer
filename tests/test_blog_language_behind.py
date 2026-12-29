"""Before Write Blog on one day: which language is behind the other (GH, Mac
test 6 of beta 6: a Dutch title typed, Translate forgotten, nothing said)."""
from utils.trip_config import blog_language_behind

EXAMPLE = {"titel_nl": "Dag 2: Nederlandse Titel", "message_nl": "Nederlandse omschrijving van de post",
           "titel_en": "Day 2: English title", "message_en": "English description for the post"}
DONE = {"titel_nl": "Dag 3: Texel", "message_nl": "Veel steltlopers.",
        "titel_en": "Day 3: Texel", "message_en": "Many waders."}


def _with(base, **kw):
    return {**base, **kw}


def test_nothing_changed_nothing_asked():
    assert blog_language_behind(DONE, DONE) == ""
    assert blog_language_behind(EXAMPLE, EXAMPLE) == ""


def test_dutch_typed_translate_forgotten():
    now = _with(EXAMPLE, titel_nl="Dag 3: Texel", message_nl="Veel steltlopers.")
    assert blog_language_behind(EXAMPLE, now) == "en"


def test_english_still_empty_even_when_opened_like_that():
    now = _with(DONE, titel_en="", message_en="")
    assert blog_language_behind(now, now) == "en"


def test_english_typed_dutch_empty():
    now = _with(DONE, titel_nl="", message_nl="")
    assert blog_language_behind(now, now) == "nl"


def test_dutch_changed_later_english_not():
    now = _with(DONE, message_nl="Veel steltlopers en een slechtvalk.")
    assert blog_language_behind(DONE, now) == "en"


def test_both_changed_by_hand():
    now = _with(DONE, message_nl="Regen.", message_en="Rain.")
    assert blog_language_behind(DONE, now) == ""


def test_checking_the_translation_is_not_asked():
    now = _with(DONE, titel_en="Day 3: Texel island")
    assert blog_language_behind(DONE, now, translated_from="nl") == ""


def test_source_changed_after_translate_is_asked():
    now = _with(DONE, message_nl="Toch nog een slechtvalk.")
    assert blog_language_behind(DONE, now, translated_from="nl") == "en"
    now = _with(DONE, message_en="A peregrine after all.")
    assert blog_language_behind(DONE, now, translated_from="en") == "nl"
