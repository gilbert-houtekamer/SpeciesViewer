"""One translation memory per computer + pacing (engine/translatelib.py).

No network: every live call is stubbed. Each test gets its own shared memory
file in a temporary folder, so nothing touches the real app-data."""
import threading

import pytest

from engine import translatelib
from engine.translatelib import CachedTranslate, _SharedTranslations, _read_cache_file


@pytest.fixture
def shared(tmp_path, monkeypatch):
    mem = _SharedTranslations(path=str(tmp_path / "shared" / "TransCache.csv"))
    monkeypatch.setattr(translatelib, "_shared", mem)
    monkeypatch.setattr(CachedTranslate, "_official_key", staticmethod(lambda: ""))
    monkeypatch.setattr(CachedTranslate, "_RETRY_WAITS_S", (0, 0))
    monkeypatch.setattr(CachedTranslate, "_GAP_FREE_S", 0)
    monkeypatch.setattr(CachedTranslate, "_mymemory_quota_until", 0.0)
    return mem


def _stub_live(monkeypatch, answers):
    """_live_translate returns the next answer ('' = refused); counts calls."""
    calls = []

    def fake(self, text, from_lang, to_lang):
        calls.append(text)
        out = answers.pop(0) if answers else f"<{text}>"
        if not out:
            self.last_error = "refused"
        return out
    monkeypatch.setattr(CachedTranslate, "_live_translate", fake)
    return calls


def _repo(tmp_path, name):
    root = tmp_path / name
    (root / "admin").mkdir(parents=True)
    return root


def test_text_translated_for_a_trip_is_not_asked_again_for_the_master(tmp_path, shared, monkeypatch):
    calls = _stub_live(monkeypatch, ["Een zeearend"])
    trip = CachedTranslate(str(_repo(tmp_path, "trip")))
    assert trip.cachedTranslate("A sea eagle", language="en") == "Een zeearend"
    trip.writeTranslationCache()

    master = CachedTranslate(str(_repo(tmp_path, "master")))
    assert master.cachedTranslate("A sea eagle", language="en") == "Een zeearend"
    assert calls == ["A sea eagle"]                     # asked once, for both
    master.writeTranslationCache()                      # master's own file gets it too
    assert len(_read_cache_file(str(tmp_path / "master" / "admin" / "TransCache.csv"))) == 1


def test_hand_verified_wins_in_both_directions(tmp_path, shared, monkeypatch):
    _stub_live(monkeypatch, ["machine"])
    a = CachedTranslate(str(_repo(tmp_path, "a")))
    a.cachedTranslate("tekst", language="nl")           # unverified everywhere
    b = CachedTranslate(str(_repo(tmp_path, "b")))
    b.mark_verified("tekst", corrected="checked", source_lang="nl")
    # a's own unverified entry must give way to the verified one
    assert a.cachedTranslate("tekst", language="nl") == "checked"
    assert a.is_verified("tekst")
    # a repository folded in later with an unverified entry does not downgrade it
    c_root = _repo(tmp_path, "c")
    translatelib._write_cache_file(str(c_root / "admin" / "TransCache.csv"), {
        a.getCRC32("tekst"): {'translation': 'old', 'source_lang': 'nl', 'verified': False}})
    CachedTranslate(str(c_root))
    assert shared.get(a.getCRC32("tekst"))['translation'] == "checked"


def test_save_merges_with_what_another_process_wrote(tmp_path, shared, monkeypatch):
    _stub_live(monkeypatch, ["one"])
    tr = CachedTranslate(str(_repo(tmp_path, "r")))
    tr.cachedTranslate("een", language="nl")
    shared.save()
    # another SpeciesViewer process adds a row behind our back
    rows = _read_cache_file(shared._path)
    rows[12345] = {'translation': 'theirs', 'source_lang': 'en', 'verified': True}
    translatelib._write_cache_file(shared._path, rows)
    _stub_live(monkeypatch, ["two"])
    tr.cachedTranslate("twee", language="nl")
    shared.save()
    saved = _read_cache_file(shared._path)
    assert 12345 in saved and len(saved) == 3


def test_patient_translator_retries_a_refusal(tmp_path, shared, monkeypatch):
    calls = _stub_live(monkeypatch, ["", "", "Hallo"])
    tr = CachedTranslate(str(_repo(tmp_path, "r")), patient=True)
    assert tr.cachedTranslate("Hello", language="en") == "Hallo"
    assert len(calls) == 3


def test_gui_translator_does_not_wait(tmp_path, shared, monkeypatch):
    calls = _stub_live(monkeypatch, ["", "Hallo"])
    tr = CachedTranslate(str(_repo(tmp_path, "r")))
    assert tr.cachedTranslate("Hello", language="en") == "Hello"   # original back
    assert len(calls) == 1
    assert tr.translation_cache == {}                               # nothing cached


def test_mymemory_quota_warning_is_never_cached(tmp_path, shared, monkeypatch):
    import deep_translator

    def google_down(*_a, **_k):
        raise RuntimeError("no google")
    monkeypatch.setattr(translatelib, "GoogleTranslator", google_down)
    monkeypatch.setattr(CachedTranslate, "_google_blocked_until", 0.0)
    monkeypatch.setattr(deep_translator.MyMemoryTranslator, "translate",
                        lambda self, t, **k: "MYMEMORY WARNING: YOU USED ALL AVAILABLE "
                                             "FREE TRANSLATIONS FOR TODAY")
    tr = CachedTranslate(str(_repo(tmp_path, "r")), patient=True)
    assert tr.cachedTranslate("Hello", language="en") == "Hello"
    assert tr.translation_cache == {}
    assert "daily limit" in tr.last_error


def test_a_finished_step_saves_its_translators_only(tmp_path, shared, monkeypatch):
    _stub_live(monkeypatch, [])
    gui_side = CachedTranslate(str(_repo(tmp_path, "gui")))
    gui_side.cachedTranslate("gui text", language="en")

    def step():                     # a website build: translates, never saves
        CachedTranslate(str(_repo(tmp_path, "step"))).cachedTranslate("page text", language="en")
        translatelib.save_translators()
    t = threading.Thread(target=step)
    t.start()
    t.join()
    assert (tmp_path / "step" / "admin" / "TransCache.csv").exists()
    assert not (tmp_path / "gui" / "admin" / "TransCache.csv").exists()
    assert len(_read_cache_file(shared._path)) == 2


def test_long_run_saves_along_the_way(tmp_path, shared, monkeypatch):
    _stub_live(monkeypatch, [])
    monkeypatch.setattr(CachedTranslate, "_AUTOSAVE_EVERY", 3)
    tr = CachedTranslate(str(_repo(tmp_path, "r")), patient=True)
    for i in range(4):
        tr.cachedTranslate(f"text {i}", language="en")
    assert len(_read_cache_file(str(tmp_path / "r" / "admin" / "TransCache.csv"))) == 3


# ── More than two languages (second-language plan, phase 5) ──────────────────

def _stub_live_codes(monkeypatch):
    """_live_translate answers '<to>:<text>' and records the real codes asked."""
    asked = []

    def fake(self, text, from_lang, to_lang):
        asked.append((from_lang, to_lang))
        return f"{to_lang}:{text}"
    monkeypatch.setattr(CachedTranslate, "_live_translate", fake)
    return asked


def test_each_language_pair_has_its_own_memory(tmp_path, shared, monkeypatch):
    monkeypatch.setattr(translatelib, "_pair_memories", {})
    asked = _stub_live_codes(monkeypatch)
    nl = CachedTranslate(str(_repo(tmp_path, "nl")))                 # no master: Dutch
    de = CachedTranslate(str(_repo(tmp_path, "de")), second="de")
    assert nl.cachedTranslate("A sea eagle", language="en") == "nl:A sea eagle"
    assert de.cachedTranslate("A sea eagle", language="en") == "de:A sea eagle"   # not the Dutch one
    assert asked == [("en", "nl"), ("en", "de")]                     # the services get real codes
    assert de.cachedTranslate("Ein Seeadler", language="nl") == "en:Ein Seeadler"   # slot nl = German
    nl.writeTranslationCache()
    de.writeTranslationCache()
    assert (tmp_path / "de" / "admin" / "TransCache-de.csv").exists()
    assert not (tmp_path / "de" / "admin" / "TransCache.csv").exists()
    assert len(_read_cache_file(str(tmp_path / "nl" / "admin" / "TransCache.csv"))) == 1
    assert len(_read_cache_file(shared._path)) == 1                  # the Dutch memory: Dutch only


def test_use_pair_switches_files(tmp_path, shared, monkeypatch):
    monkeypatch.setattr(translatelib, "_pair_memories", {})
    _stub_live_codes(monkeypatch)
    tr = CachedTranslate(str(_repo(tmp_path, "trip")))
    tr.use_pair("de")
    assert tr.cachefile == "TransCache-de.csv"
    assert tr.cachedTranslate("A fox", language="en") == "de:A fox"


def test_english_only_translates_nothing(tmp_path, shared, monkeypatch):
    asked = _stub_live_codes(monkeypatch)
    tr = CachedTranslate(str(_repo(tmp_path, "en")), second="")
    assert tr.cachedTranslate("A fox", language="en") == "A fox" and asked == []


def test_detection_is_limited_to_the_pair(tmp_path, shared, monkeypatch):
    class C:
        def __init__(self, lang, prob):
            self.lang, self.prob = lang, prob
    monkeypatch.setattr(translatelib, "_langdetect_langs",
                        lambda text: [C("af", 0.6), C("nl", 0.3), C("en", 0.1)])
    nl = CachedTranslate(str(_repo(tmp_path, "nl")))
    assert nl.detectLanguage("Een kleine tekst").lang == "nl"        # Afrikaans is not a choice
    de = CachedTranslate(str(_repo(tmp_path, "de")), second="de")
    assert de.detectLanguage("Een kleine tekst").lang == "en"        # of en/de only English is a candidate
    monkeypatch.setattr(translatelib, "_langdetect_langs", lambda text: [C("af", 1.0)])
    assert nl.detectLanguage("x") is None


def test_mymemory_region_comes_from_the_table():
    assert CachedTranslate._mymem_region("en") == "en-GB"
    assert CachedTranslate._mymem_region("pt") == "pt-BR"
    assert CachedTranslate._mymem_region("nl") == "nl-NL"
