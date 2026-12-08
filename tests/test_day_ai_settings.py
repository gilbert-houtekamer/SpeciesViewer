"""AI… remembers its settings (gui.day_ai_dialog remembered_settings /
remember_settings). The settings store is a dict here: no config is written."""

import utils.config as config
from engine.day_ai import DaySettings
from gui.day_ai_dialog import remember_settings, remembered_settings


def _store(monkeypatch):
    store = {}
    monkeypatch.setattr(config, "get_setting",
                        lambda sec, key, fallback=None: store.get((sec, key), fallback))
    monkeypatch.setattr(config, "set_setting",
                        lambda sec, key, value: store.__setitem__((sec, key), value))
    return store


def test_defaults_when_nothing_remembered(monkeypatch):
    _store(monkeypatch)
    s = remembered_settings()
    assert s == DaySettings()
    assert s.small_px == 250


def test_round_trip(monkeypatch):
    _store(monkeypatch)
    mine = DaySettings(threshold=60, sharp_cut=20, per_pose=3, small_px=400,
                       use_master=False, thin=True)
    remember_settings(mine)
    assert remembered_settings() == mine


def test_unreadable_value_keeps_the_default(monkeypatch):
    store = _store(monkeypatch)
    store[("ai", "day_too_small")] = "lots"
    store[("ai", "day_name_from")] = "55"
    s = remembered_settings()
    assert s.small_px == DaySettings().small_px
    assert s.threshold == 55


def test_yardstick_note_only_when_not_your_own():
    from gui.day_ai_dialog import yardstick_note
    assert yardstick_note({"OM-1MarkII": "yours"}) == ""
    note = yardstick_note({"OM-1MarkII": "default", "Canon R5": "general", "X": "none"})
    assert "OM-1MarkII" in note and "comes with the program" in note
    assert "Canon R5" in note and "less precise" in note
    assert "not judged" in note
