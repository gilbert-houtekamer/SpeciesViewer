"""engine/short_genus.py: "D. jimela" finds damaliscus jimela — never a guess."""
from engine.short_genus import expand, is_short, search_text


def test_search_while_typing():
    assert search_text("D. jim", NAMES) == "damaliscus jim"
    assert search_text("p. maj", NAMES, "passer domesticus") == "passer maj"
    assert search_text("p. maj", NAMES) == " maj"           # parus or passer: both shown
    assert search_text("anas", NAMES) is None and search_text("a.", NAMES) is None


def test_the_popup_shows_the_species():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])   # noqa: F841
    from gui.widgets import ShortGenusCompleter
    shown = ["damaliscus jimela", "damaliscus lunatus", "parus major", "passer major"]
    c = ShortGenusCompleter(shown, NAMES)
    c.setCompletionPrefix("D. jim")
    m = c.completionModel()
    assert [m.index(i, 0).data() for i in range(m.rowCount())] == ["damaliscus jimela"]

NAMES = ["damaliscus lunatus", "Damaliscus jimela", "dendrocopos major",
         "parus major", "passer major", "turdus olivaceus"]


def test_short_genus():
    assert is_short("D. jimela") and is_short("d.jimela") and not is_short("damaliscus")
    assert expand("D. jimela", NAMES) == ("damaliscus jimela", ["damaliscus jimela"])
    # two genera with a P fit "P. major": the picture's own genus decides …
    assert expand("P. major", NAMES, "parus minor")[0] == "parus major"
    # … and without it nothing is guessed, but both are named
    assert expand("P. major", NAMES) == ("", ["parus major", "passer major"])
    assert expand("P. major", NAMES, "turdus olivaceus")[0] == ""
    assert expand("X. jimela", NAMES) == ("", [])
    assert expand("damaliscus jimela", NAMES) == ("", [])
