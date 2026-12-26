"""Small fixes of 2026-12-26: the AI window says what MOST names were chosen
from; the taxon breadcrumb has one slash between trip and taxon path."""
from types import SimpleNamespace


def test_summary_names_the_list_most_pictures_used():
    from gui.day_ai_dialog import among_line
    nl = "eBird's list for NL (588 bird species)"
    open_ = "everything the AI knows (nothing on the list fits)"
    pics = [{"among": open_}] + [{"among": nl}] * 13 + [{}]
    line = among_line(pics)
    assert line.startswith(nl)
    assert "1 picture from everything the AI knows" in line
    assert among_line([{"among": nl}] * 3) == nl
    assert among_line([{"among": open_}]) == open_
    assert among_line([]) == ""


def test_breadcrumb_has_one_slash_between_trip_and_taxon():
    from enum import Enum
    from engine.breadcrumb import Breadcrumb

    class Level(Enum):
        CLASS = 3

    mp = SimpleNamespace(sfx=lambda *a: "en", getLanguage=lambda: "en",
                         sp=SimpleNamespace(species_dict={}))
    bc = Breadcrumb(mp)
    bc.clearBreadCrumb()
    aves = {"Up": "", "TargetPath": "/biota/animalia/chordata/aves/", "ScientificName": "aves",
            "Level": Level.CLASS, "EnglishName": "Birds", "DutchName": "Vogels"}
    bc.appendLevelBC(aves, "/trips/carddemo/")
    assert bc.breadcrumb["Aves"][0] == "/trips/carddemo/biota/animalia/chordata/aves/aves-en.html"


def test_all_species_page_counts_only_species_with_a_photo(monkeypatch):
    """CardDemo: 8 species, 6 with a JPG — the page shows 6 cards, and the
    sentence must say so."""
    import engine.projectlib  # noqa: F401  (loads websupport without the import circle)
    import engine.websupport as ws
    from engine.specieslib import Level
    monkeypatch.setattr(ws, "_folded_subspecies", lambda mp, name: False)

    def sp(name, level, jpg, leaves=()):
        return {"ScientificName": name, "Level": level, "Leaves": list(leaves),
                "iPicturesWithJPGsCollection": 0, "iPicturesWithJPGsThisRun": 1 if jpg else 0,
                "BestJPG": "x.jpg" if jpg else "", "BestJPGPathName": "/x.jpg" if jpg else ""}
    d = {"biota": sp("biota", Level.FAMILY, True, ["anatidae"]),
         "anatidae": sp("anatidae", Level.FAMILY, True, ["anser", "branta", "cygnus"]),
         "anser": sp("anser", Level.SPECIES, True),
         "branta": sp("branta", Level.SPECIES, False),
         "cygnus": sp("cygnus", Level.SPECIES, False)}
    mp = SimpleNamespace(sp=SimpleNamespace(species_dict=d), orderedLeaves=lambda l: l,
                         getSpecies=lambda n: d[n])
    assert ws.countSpeciesWithPhoto(mp, "biota") == 1
