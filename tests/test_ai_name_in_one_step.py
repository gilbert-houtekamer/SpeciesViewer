"""AI… ▸ Name (or N) on a species row: the AI's name on that species' pictures
in one step — names only, also one not in your list yet, never over a species
already set, recorded as an Accept so Undo puts it back."""
from types import SimpleNamespace

import pytest

import gui.day_ai_dialog as d

D = d.DayAiDialog

WAXBILL = {"name": "blue waxbill", "sci": "uraeginthus angolensis", "how": "exact", "prob": .9}
NEW = {"name": "", "sci": "uraeginthus bengalus", "how": "", "prob": .8}


def _me(species=None, can_name=True):
    species = species or {"a": "", "b": "", "c": "red-billed firefinch", "d": "", "e": ""}
    pics = [{"key": "a", "name": dict(WAXBILL), "verdict": "purple"},
            {"key": "b", "name": dict(WAXBILL), "verdict": "keep"},
            {"key": "c", "name": dict(WAXBILL)},                  # already has a species
            {"key": "d", "name": None},                           # below the threshold
            {"key": "e", "name": dict(NEW)}]
    written = {}
    grid = SimpleNamespace(
        ai_can_write_species=lambda: can_name,
        ai_species_of=lambda k: species.get(k, ""),
        ai_learn_species=lambda scis, progress=None: {s.lower(): f"learned {s}" for s in scis})
    me = SimpleNamespace(
        _grid=grid, _pics=pics, _writing=False,
        _groups_keys={"sp:blue waxbill": ["a", "b", "c", "d"],
                      "sp:uraeginthus bengalus": ["e"]},
        _bar=SimpleNamespace(hide=lambda: None), _bar_text=SimpleNamespace(setText=lambda t: None),
        _note=SimpleNamespace(text="", setText=lambda t: setattr(me._note, "text", t)),
        written=written, after=[])

    def write_accept(names, colours, bar, status):
        written.update(names=names, colours=colours)
        return "Written.", set()
    me._write_accept = write_accept
    me._after_write = lambda text, failed, warn=True: me.after.append((text, failed, warn))
    me._row_plan = lambda key: D._row_plan(me, key)
    return me


def test_names_only_that_species_and_never_over_yours():
    me = _me()
    names, new, taken = D._row_plan(me, "blue waxbill")
    assert names == {"a": ["", "blue waxbill"], "b": ["", "blue waxbill"]}
    assert new == {} and taken == 1


def test_one_step_writes_names_and_no_colour():
    me = _me()
    D._name_species(me, "blue waxbill")
    assert me.written["names"] == {"a": ["", "blue waxbill"], "b": ["", "blue waxbill"]}
    assert me.written["colours"] == {}
    text, failed, warn = me.after[0]
    assert "Named 2 pictures blue waxbill" in text and "1 already had a species" in text
    assert "Undo the last accept" in text and not me._writing


def test_a_name_not_in_your_list_is_learned_first():
    me = _me()
    D._name_species(me, "uraeginthus bengalus")
    assert me.written["names"] == {"e": ["", "learned uraeginthus bengalus"]}


def test_nothing_to_name_writes_nothing():
    me = _me(species={k: "set" for k in "abcde"})
    D._name_species(me, "blue waxbill")
    assert "names" not in me.written
    assert "already have a species" in me._note.text


def test_a_day_with_its_own_species_step_names_nothing():
    me = _me(can_name=False)
    assert D._row_plan(me, "blue waxbill")[:2] == ({}, {})


def test_the_row_button_says_what_it_does():
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])     # noqa: F841 kept: a dropped one crashes
    me = _me()
    me._name_species = lambda k: me.after.append(("clicked", k))
    b = D._name_button(me, "blue waxbill", "Blue waxbill")
    assert b.text() == "Name 2" and b.isEnabled()
    b.click()
    assert me.after[-1] == ("clicked", "blue waxbill")
    done = _me(species={k: "set" for k in "abcde"})
    b2 = D._name_button(done, "blue waxbill", "Blue waxbill")
    assert b2.text() == "✓ named" and not b2.isEnabled()
