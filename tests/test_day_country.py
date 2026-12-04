"""A day without places: the AI asks its country once (2026-12-04). The answer
is kept per day in app-data; Cancel keeps nothing; the last country is offered
first next time."""
from PyQt6.QtWidgets import QApplication

from engine import day_country
from gui import day_country_dialog as dcd


def test_answers_are_kept_per_day(tmp_path):
    store = tmp_path / "c.json"
    assert day_country.get("/a/day1", path=store) is None
    day_country.put("/a/day1", "NL", path=store)
    day_country.put("/a/day2", "", path=store)          # go on without
    assert day_country.get("/a/day1", path=store) == "NL"
    assert day_country.get("/a/day2", path=store) == ""
    assert day_country.last(path=store) == "NL"


def _fake_dialog(monkeypatch, answer, iso="NL"):
    shown = []

    class Fake:
        def __init__(self, parent, suggest, recent=()):
            shown.append(suggest)
            self.answer = answer

        def exec(self):
            return 0

        def region(self):
            return iso
    monkeypatch.setattr(dcd, "DayCountryDialog", Fake)
    return shown


def test_asked_once_then_remembered(monkeypatch, tmp_path):
    monkeypatch.setattr(day_country, "_path", lambda: tmp_path / "c.json")
    shown = _fake_dialog(monkeypatch, dcd.USE)
    assert dcd.ask_day_country(None, "/x/eempolder") == (True, "NL")
    assert dcd.ask_day_country(None, "/x/eempolder") == (True, "NL")
    assert len(shown) == 1


def test_cancel_stops_and_keeps_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(day_country, "_path", lambda: tmp_path / "c.json")
    _fake_dialog(monkeypatch, dcd.CANCEL)
    assert dcd.ask_day_country(None, "/x/day") == (False, "")
    assert day_country.get("/x/day") is None


def test_use_needs_a_real_country():
    app = QApplication.instance() or QApplication([])
    dlg = dcd.DayCountryDialog(None, "")
    assert not dlg._use.isEnabled()
    dlg._combo.setCurrentIndex(dlg._combo.findData("NL"))
    assert dlg._use.isEnabled() and dlg.region() == "NL"
    dlg2 = dcd.DayCountryDialog(None, "NL")              # the last one, offered
    assert dlg2.region() == "NL"
    dlg.deleteLater(); dlg2.deleteLater()
    app.processEvents()


def test_recent_newest_first_no_doubles_at_most_four(tmp_path):
    store = tmp_path / "c.json"
    for i, iso in enumerate(["NL", "KE", "TZ", "NL", "BR", "MG"]):
        day_country.put(f"/d{i}", iso, path=store)
    day_country.put("/d9", "", path=store)               # without: no change
    assert day_country.recent(path=store) == ["MG", "BR", "NL", "TZ"]


def test_a_recent_button_uses_its_country_in_one_click():
    app = QApplication.instance() or QApplication([])
    dlg = dcd.DayCountryDialog(None, "NL", ["NL", "KE"])
    assert [b.text() for b in dlg.recent_buttons][1].startswith("Kenya")
    dlg.recent_buttons[1].click()
    assert dlg.answer == dcd.USE and dlg.region() == "KE"
    dlg.deleteLater()
    app.processEvents()
