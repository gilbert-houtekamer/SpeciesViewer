"""The side panel offers the AI's OWN name when it disagrees with yours."""
from PyQt6.QtWidgets import QApplication

from gui.culling_species import ai_name_button


def test_button_offers_the_ais_name_when_it_disagrees():
    QApplication.instance() or QApplication([])
    used = []
    yours = {"name": "Brown-necked Parrot", "sci": "Poicephalus fuscicollis", "how": "exact",
             "prob": 1.0, "yours": True, "ai_said": "Cape Parrot",
             "ai_own": {"name": "Cape Parrot", "sci": "Poicephalus robustus",
                        "how": "exact", "prob": 0.71}}
    b = ai_name_button(yours, lambda sci, known: used.append((sci, known)), "Set")
    assert b.text().startswith("AI: Cape Parrot · Poicephalus robustus  71 %")
    assert "yours: Brown-necked Parrot" in b.text()
    b.click()
    assert used == [("Cape Parrot", True)]       # your list's common name


def test_button_unchanged_when_the_ai_agrees():
    QApplication.instance() or QApplication([])
    used = []
    n = {"name": "Little Greenbul", "sci": "Eurillas virens", "how": "exact", "prob": 0.98}
    b = ai_name_button(n, lambda sci, known: used.append(sci), "Set")
    assert b.text() == "AI: Little Greenbul · Eurillas virens  98 %"
    b.click()
    assert used == ["Little Greenbul"]


def test_button_gives_the_scientific_name_of_a_new_species():
    QApplication.instance() or QApplication([])
    used = []
    n = {"name": "Brown Babbler", "sci": "Turdoides plebejus", "how": "", "prob": 0.8}
    b = ai_name_button(n, lambda value, known: used.append((value, known)), "Set")
    b.click()
    assert used == [("Turdoides plebejus", False)]      # looked up online by it
