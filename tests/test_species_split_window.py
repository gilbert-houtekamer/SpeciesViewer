"""Master ▸ Split a Species… builds, offers the master's species, and turns a
rule per country plus per-picture choices into moves — on the small master of
test_master_move_jpg (offscreen; nothing is moved here)."""
from PyQt6.QtWidgets import QApplication

from engine import species_split as ss
from test_master_move_jpg import master  # noqa: F401  (fixture)


def test_window_plans_the_moves(master, monkeypatch):  # noqa: F811
    root, db = master
    app = QApplication.instance() or QApplication([])   # keep it: freed = Qt aborts  # noqa: F841
    # An error inside a Qt slot must FAIL this test, not abort the whole run
    # (PyQt's qFatal when no hook is set).
    import sys
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda t, v, tb: errors.append((t, v, tb)))
    from gui import species_split_window as sw
    w = sw.SpeciesSplitWindow(None, str(root))
    # A species the master does not have: step 2 says so instead of an empty page
    w._old_edit.setText("no such bird")
    w._steps.setCurrentRow(1)
    assert "no pictures of “no such bird”" in w._where_sum.text()
    w._steps.setCurrentRow(0)
    w._old_edit.setText("larus fuscus — — / —")
    # typed by its English name (as Gilbert typed a Dutch one), found all the same
    assert w._to_sci("Black Skimmer") == "rynchops niger"
    assert w._to_sci("amerikaanse schaarbek") == "rynchops niger"
    for sci in ("larus argentatus", "Black skimmer"):
        w._new_edit.setText(sci)
        w._add_new()
    assert w.old == "larus fuscus" and w.new == ["larus argentatus", "rynchops niger"]
    w._steps.setCurrentRow(1)                              # loads the places
    assert not errors, __import__("traceback").format_exception(*errors[0])
    assert w._place_table.rowCount() == 1                  # the fixture has no countries
    assert w._pic_table.rowCount() == 2                    # → decided per picture
    w._pic_table.cellWidget(0, 3).setCurrentIndex(
        w._pic_table.cellWidget(0, 3).findData("larus argentatus"))
    moves = w._moves()
    assert len(moves) == 1 and moves[0][1] == "larus argentatus"
    assert "1 → larus argentatus" in w._where_sum.text() and "1 stay" in w._where_sum.text()
    w._steps.setCurrentRow(2)
    assert "1 picture(s) will move" in w._move_text.text()
    # step 5: the update for THIS split — the old species and the new ones
    w._steps.setCurrentRow(4)
    assert w._web_species() == ["larus fuscus", "larus argentatus", "rynchops niger"]
    assert w._web_btn.isEnabled()
    assert "larus fuscus, larus argentatus, rynchops niger" in w._web_text.text()
    # the last step has no next step; going back enables it again
    assert w._next_btn.isEnabled()
    w._steps.setCurrentRow(5)
    assert not w._next_btn.isEnabled()
    w._steps.setCurrentRow(3)
    assert w._next_btn.isEnabled()
    w.close()
    import traceback
    assert not errors, "".join(traceback.format_exception(*errors[0]))
