"""engine.species_split — the work behind Master ▸ Split a Species….

Uses the small master of test_master_move_jpg: "larus fuscus" (p1, p2) is
split into "larus argentatus" (in the master) and "rynchops niger" (only in
the species list). The moves are ONE undo group; the Lightroom keyword fields
follow; the other names are decided from where the pictures went."""
import json

import pytest

from db import master_mutate as mm
from engine import species_split as ss
from test_master_move_jpg import master, ARGENT, FUSCUS  # noqa: F401  (fixture)


def test_rule_per_country_and_by_hand():
    by_place = {"South Africa": [{"upn": "a"}, {"upn": "b"}], "Tanzania": [{"upn": "c"}],
                ss.NO_COUNTRY: [{"upn": "d"}]}
    moves = ss.plan_moves(by_place, {"South Africa": "giraffa giraffa",
                                     "Tanzania": "giraffa tippelskirchi"},
                          {"b": "", "d": "giraffa giraffa"})
    assert sorted(moves) == [("a", "giraffa giraffa"), ("c", "giraffa tippelskirchi"),
                             ("d", "giraffa giraffa")]          # b stays, by hand


def test_split_moves_as_one_group_and_one_undo_puts_all_back(master, monkeypatch):  # noqa: F811
    root, db = master
    monkeypatch.setattr(ss, "fix_lightroom_keywords", lambda paths, old, new: (0, []))
    assert ss.species_count(db) == 3
    by_place = ss.pictures_by_place(db, "larus fuscus")
    assert {p["upn"] for p in by_place[ss.NO_COUNTRY]} == {"p1", "p2"}
    moves = ss.plan_moves(by_place, {ss.NO_COUNTRY: "larus argentatus"},
                          {"p2": "rynchops niger"})
    seen = []
    r = ss.move_pictures(db, root, moves, "larus fuscus",
                         progress=lambda i, n, upn, t: seen.append((i, n)))
    assert r["moved"] == {"larus argentatus": 1, "rynchops niger": 1} and not r["failed"]
    assert seen == [(1, 2), (2, 2)]
    assert db.picture("p1")["TargetPath"] == ARGENT
    assert db.picture("p2")["WetSoortNaam"] == "rynchops niger"
    assert db.picture("p2")["NLSoortNaam"] == "amerikaanse schaarbek"   # from the list
    assert ss.species_count(db) == 3                # fuscus gone, rynchops new
    last = mm.last_move_batch(root)
    assert set(last["upns"]) == {"p1", "p2"}        # ONE action to undo
    for b in last["batches"]:
        mm.undo_move(db, root, b)
    assert db.picture("p1")["TargetPath"] == FUSCUS
    assert db.picture("p2")["WetSoortNaam"] == "larus fuscus"


def test_lightroom_fields_get_the_new_name_and_are_read_back(tmp_path, monkeypatch):
    f = tmp_path / "p1.xmp"
    f.write_text("x", encoding="utf-8")
    store = {"HierarchicalSubject": ["animals|Giraffa camelopardalis", "safari"],
             "WeightedFlatSubject": "giraffa camelopardalis"}
    import engine.exif_writer as ew

    class _Res:
        def __init__(self, out):
            self.stdout = out

    monkeypatch.setattr(ew, "run_exiftool_files", lambda args, files: _Res(json.dumps(
        [{"SourceFile": str(f), **store}])))
    written = []

    def fake_write(path, args):
        # As real ExifTool does on a list field, seen on the giraffe sidecars:
        # the first non-empty -TAG=v of a command replaces the list, later ones
        # add; an empty -TAG= followed by -TAG+=v does NOT clear — it adds.
        written.append(args)
        for tag in ("HierarchicalSubject", "WeightedFlatSubject"):
            cur = store[tag] if isinstance(store[tag], list) else [store[tag]]
            replaced = False
            for a in args:
                if a.startswith(f"-XMP-lr:{tag}+="):
                    cur = cur + [a.split("+=", 1)[1]]
                elif a.startswith(f"-XMP-lr:{tag}=") and a.split("=", 1)[1]:
                    cur = (cur if replaced else []) + [a.split("=", 1)[1]]
                    replaced = True
            store[tag] = cur
    monkeypatch.setattr(ew, "exiftool_write", fake_write)
    assert ss.fix_lightroom_keywords([f, tmp_path / "p1.ORF"], "giraffa camelopardalis",
                                     "giraffa giraffa") == (1, [])
    assert store["HierarchicalSubject"] == ["animals|giraffa giraffa", "safari"]
    assert store["WeightedFlatSubject"] == ["giraffa giraffa"]
    # nothing to change → no write at all
    written.clear()
    assert ss.fix_lightroom_keywords([f], "giraffa camelopardalis", "giraffa giraffa") == (0, [])
    assert written == []


@pytest.fixture
def names(tmp_path):
    a = tmp_path / "metadata" / "active"
    a.mkdir(parents=True)
    (a / "speciesnames.csv").write_text(
        "Name;Language;PointsTo;Kind;Source;Removed;Changed\n"
        "giraffe;en;giraffa camelopardalis;;;;\n"
        "noordelijke giraffe;nl;giraffa camelopardalis;;;;\n"
        "okapi-ish;en;okapia johnstoni;;;;\n", encoding="utf-8")
    return tmp_path


def test_name_suggestions(names):
    one = ss.name_suggestions(names, "giraffa camelopardalis", {"giraffa giraffa": 112}, 0)
    assert [s["suggest"] for s in one] == ["giraffa giraffa", "giraffa giraffa"]   # 100 %
    two = ss.name_suggestions(names, "giraffa camelopardalis",
                              {"giraffa giraffa": 112, "giraffa tippelskirchi": 18}, 0)
    assert {s["suggest"] for s in two} == {ss.REMOVE}
    some_stay = ss.name_suggestions(names, "giraffa camelopardalis", {"giraffa giraffa": 5}, 3)
    assert {s["suggest"] for s in some_stay} == {ss.REMOVE}
    none = ss.name_suggestions(names, "giraffa camelopardalis", {}, 3)
    assert {s["suggest"] for s in none} == {ss.KEEP}


def test_apply_names_never_deletes_a_row(names):
    sugg = ss.name_suggestions(names, "giraffa camelopardalis",
                               {"giraffa giraffa": 1, "giraffa tippelskirchi": 1}, 0)
    choice = {"giraffe": ss.REMOVE, "noordelijke giraffe": "giraffa camelopardalis"}
    for s in sugg:
        s["choice"] = ss.KEEP if s["name"] == "noordelijke giraffe" else choice[s["name"]]
    sugg.append({"name": "okapi-ish", "language": "en", "points_to": "okapia johnstoni",
                 "choice": "giraffa giraffa"})
    r = ss.apply_names(names, sugg)
    assert r == {"removed": 1, "repointed": 1}
    text = (names / "metadata" / "active" / "speciesnames.csv").read_text(encoding="utf-8")
    lines = text.strip().splitlines()
    assert len(lines) == 1 + 3 + 1                   # nothing deleted, one added
    assert any(l.startswith("giraffe;en;giraffa camelopardalis;") and ";20" in l for l in lines)
    assert any(l.startswith("okapi-ish;en;giraffa giraffa;") for l in lines)
