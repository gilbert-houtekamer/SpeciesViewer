"""tools/svr_master_keywords_repair.py: which keywords it rewrites and to what —
the folder species with the sex/age words kept; never a subspecies keyword,
never an "other" you did not name."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "svr_master_keywords_repair",
    Path(__file__).resolve().parents[1] / "tools" / "svr_master_keywords_repair.py")
kr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kr)
kc = kr.kc


class FakeList:
    known = {"rallus obsoletus", "butorides atricapilla", "ophrys scolopax",
             "cygnus cygnus", "bucephala clangula", "cygnus cygnus islandicus"}
    names = {"wilde zwaan": "cygnus cygnus", "brilduiker": "bucephala clangula"}
    sc_dict = {"cygnus cygnus islandicus": {"SubspeciesOf": "cygnus cygnus"}}

    def getKnownSpecies(self, name, *a, **k):
        return name if name in self.known else self.names.get(name, "")


def test_the_plan():
    rows = [
        ("a", "rallus obsoletus", "['Clapper Rail', 'juvenile']", kc.NO_SPECIES, ""),
        ("b", "rallus obsoletus", "Clapper Rail", kc.NO_SPECIES, ""),
        ("c", "ophrys scolopax", "ophrys scolopax ssp heldreichii", kc.NO_SPECIES, ""),
        ("d", "butorides atricapilla", "Striated Heron, adult", kc.OTHER, "butorides striata"),
        ("e", "calidris pugnax", "Grutto", kc.OTHER, "limosa limosa"),
        ("f", "rallus obsoletus", "rallus obsoletus", kc.OK, "rallus obsoletus"),
        ("g", "gone species", "vogel", kc.NO_SPECIES, ""),
    ]
    todo, held = kr.plan(rows, FakeList(), other=["striated heron"])
    got = {t["upn"]: t["new"] for t in todo}
    assert got == {"a": "rallus obsoletus, juvenile", "b": "rallus obsoletus",
                   "d": "butorides atricapilla, adult"}
    assert {h["upn"]: h["why"] for h in held} == {
        "c": "names a subspecies (ssp)",
        "g": "the folder species is not in the species list"}
    # without --other the striated heron stays for the report
    todo, _ = kr.plan(rows, FakeList())
    assert "d" not in {t["upn"] for t in todo}


def test_lightroom_fix_matches_whole_words_only(monkeypatch, tmp_path):
    from engine import species_split as ss
    import engine.exif_writer as ew
    f = tmp_path / "p.xmp"
    f.write_text("x")
    store = {"HierarchicalSubject": ["Vogels|vogel"], "WeightedFlatSubject": ["Vogels"]}
    writes = []
    monkeypatch.setattr(ew, "exiftool_read_json", lambda opts, files: [
        {"SourceFile": str(f), **store}])
    monkeypatch.setattr(ew, "exiftool_write", lambda p, args: writes.append(args))
    ss.fix_lightroom_keywords([f], "vogel", "aves")
    assert writes == [["-XMP-lr:HierarchicalSubject=Vogels|aves"]]


def test_two_species_keep_the_folder_species_only():
    sc = FakeList()
    assert kr.folder_only(sc, "['brilduiker', 'wilde zwaan', 'male', 'vogel']",
                          "cygnus cygnus") == ("cygnus cygnus, male, vogel",
                                               ["brilduiker", "wilde zwaan"])
    # a subspecies of the folder species stays; one species twice is not two
    assert kr.folder_only(sc, "wilde zwaan, cygnus cygnus islandicus, brilduiker",
                          "cygnus cygnus")[0] == "cygnus cygnus, cygnus cygnus islandicus"
    assert kr.folder_only(sc, "wilde zwaan, cygnus cygnus, male", "cygnus cygnus") is None
    # the folder species not named at all: not this case (a misfiling?)
    assert kr.folder_only(sc, "brilduiker, rallus obsoletus", "cygnus cygnus") is None
    rows = [("x", "cygnus cygnus", "brilduiker, wilde zwaan", kc.OTHER, "bucephala clangula"),
            ("y", "cygnus cygnus", "wilde zwaan, brilduiker", kc.OK, "cygnus cygnus")]
    todo, _ = kr.plan(rows, sc)
    assert todo == []                                    # only with --two-species
    todo, _ = kr.plan(rows, sc, two_species=True)
    assert [t["new"] for t in todo] == ["cygnus cygnus", "cygnus cygnus"]
