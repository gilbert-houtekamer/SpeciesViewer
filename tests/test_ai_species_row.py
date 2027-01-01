"""AI…: one species is one row, shown under your own name, and its row stays
selected while the grid shows only that species (GH 2027-01-01)."""
from types import SimpleNamespace

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem

from engine import ai_names, day_ai
from engine.day_ai import DaySettings
from gui import sdcard_read as sr
from gui.day_ai_dialog import DayAiDialog as D
from tests.test_day_ai import pic

_APP = QApplication.instance() or QApplication([])

TAPIR = "Tapirus terrestris"


def _master(tmp_path):
    active = tmp_path / "metadata" / "active"
    active.mkdir(parents=True)
    (active / "speciescollection.csv").write_text(
        "ScientificName;DutchName;EnglishName;Level;Up\n"
        "tapirus terrestris;laaglandtapir;lowland tapir;Level.SPECIES;tapiridae\n",
        encoding="utf-8")
    return tmp_path


def _two_poses():
    """One pose you named with the scientific name, one the AI named."""
    pics = [pic(0, 0, name=(TAPIR, 0.9)), pic(1, 900, name=(TAPIR, 0.9))]
    pics[0]["yours"] = {"name": "tapirus terrestris", "sci": TAPIR, "how": "exact",
                        "prob": 1.0, "yours": True}
    return pics


def test_your_word_and_the_ais_word_are_one_row():
    pics = _two_poses()
    st = day_ai.summary(pics, day_ai.decide(pics, DaySettings()))
    assert len(st["species"]) == 1
    (row, e), = st["species"].items()
    assert e["pictures"] == 2 and sorted(e["keys"]) == sorted(p["key"] for p in pics)
    # Name on that row reaches the picture with the other word as well
    grid = SimpleNamespace(ai_can_write_species=lambda: True, ai_species_of=lambda k: "")
    me = SimpleNamespace(_grid=grid, _pics=pics, _groups_keys={f"sp:{row}": e["keys"]},
                         _row_sci={row: e["sci"].lower()})
    names, new, taken = D._row_plan(me, row)
    assert set(names) | set(new) == {p["key"] for p in pics} and taken == 0


def test_a_stored_scientific_name_is_shown_as_your_name(tmp_path):
    n = {"name": "tapirus terrestris", "sci": TAPIR, "how": "exact", "prob": 1.0, "yours": True}
    assert ai_names.shown_name(n, _master(tmp_path)) in ("lowland tapir", "laaglandtapir")
    assert n["name"] == "tapirus terrestris"            # what Accept writes: unchanged
    assert ai_names.shown_name({"name": "jabiru", "sci": "Jabiru mycteria"}, tmp_path) == "jabiru"


def test_the_shown_species_stays_selected_when_the_table_is_filled_again():
    table = QTableWidget(0, 2)
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    for r, name in enumerate(("jaguar", "giant otter", "jabiru")):
        table.insertRow(r)
        it = QTableWidgetItem(name)
        it.setData(Qt.ItemDataRole.UserRole, name)
        table.setItem(r, 0, it)
        table.setItem(r, 1, QTableWidgetItem(""))
    me = SimpleNamespace(_table=table, _species_on="sp:giant otter")
    D._select_shown_row(me)
    assert [i.row() for i in table.selectionModel().selectedRows()] == [1]
    me._species_on = None
    D._select_shown_row(me)
    assert not table.selectedItems()


def test_a_trip_of_one_day_says_its_date_once():
    assert sr._trip_span("2026-03-02", "2026-03-02") == "2 March 2026"
