"""BioCLIP and the names load alongside the animal step (2026-12-03): the
helper's error surfaces where it always did, and the detector is never held
up while BioCLIP loads."""
import threading

import pytest

from engine import ai_models
from engine.day_measure import start_early


def test_a_load_that_worked_is_not_done_again():
    calls = []
    wait = start_early(lambda: calls.append(threading.current_thread().name))
    wait()
    assert calls == ["ai-names-early"]


def test_a_load_that_failed_is_tried_again_here_and_raises_here():
    calls = []

    def load():
        calls.append(threading.current_thread().name)
        raise RuntimeError("no model")
    wait = start_early(load)
    with pytest.raises(RuntimeError, match="no model"):
        wait()
    assert calls == ["ai-names-early", threading.current_thread().name]


def test_a_loaded_detector_does_not_wait_for_bioclip_loading(monkeypatch):
    loaded = object()
    monkeypatch.setattr(ai_models, "_detector", loaded)
    got = []
    with ai_models._bioclip_lock:                   # BioCLIP is loading
        t = threading.Thread(target=lambda: got.append(ai_models.detector()))
        t.start()
        t.join(timeout=2)
    assert got == [loaded]


def test_a_slow_start_says_so_once(monkeypatch):
    from engine import day_measure
    monkeypatch.setattr(day_measure, "SLOW_AFTER", 0.05)
    go = threading.Event()
    notes = []
    wait = start_early(lambda: go.wait(2))
    threading.Timer(0.3, go.set).start()
    wait(note=lambda: notes.append("slow"))
    assert notes == ["slow"]


def test_a_quick_start_says_nothing():
    notes = []
    wait = start_early(lambda: None)
    wait(note=lambda: notes.append("slow"))
    assert notes == []


def test_the_note_names_the_mac_graphics_only_on_a_mac(monkeypatch):
    from engine import day_measure
    monkeypatch.setattr(day_measure.sys, "platform", "darwin")
    assert "Mac's graphics chip" in day_measure.slow_note("the species names")
    monkeypatch.setattr(day_measure.sys, "platform", "win32")
    assert day_measure.slow_note("the species names") == "Getting the species names ready"
