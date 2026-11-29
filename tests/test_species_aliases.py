"""Local names learned on a trip (engine/species_aliases.py, ch.6, 2026-10-26).

A guide's local name is kept as an alias of a scientific name — refused when it
would mean two species — and it travels: merging two tables is a union that
never drops or changes a row, so a name learned on the laptop reaches the master.
"""
import csv
import zipfile

import engine.projectlib  # noqa: F401  (import order: projectlib before websupport users)
from engine import trip_transfer
from engine.species_aliases import (add_alias, alias_problem, merge_alias_files,
                                    read_aliases)
from engine.speciesclassification import SpeciesClassification

HEADER = ["Level", "ScientificName", "DutchName", "EnglishName", "Up", "Leaves", "Sequence", "SubspeciesOf"]
FIELDS = ["Name", "Language", "PointsTo", "Kind", "Source"]


def _write(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(header)
        w.writerows(rows)


def _load(folder, aliases=()):
    folder.mkdir(parents=True, exist_ok=True)
    _write(folder / "speciescollection.csv", HEADER, [
        ["Level.CLASS", "aves", "vogels", "birds", "", "", "1", ""],
        ["Level.SPECIES", "coua cristata", "kuifcoua", "crested coua", "aves", "", "1", ""],
        ["Level.SPECIES", "vanga curvirostris", "haakbekvanga", "hook-billed vanga", "aves", "", "2", ""],
    ])
    _write(folder / "speciesnames.csv", FIELDS, list(aliases))
    sc = SpeciesClassification(None)
    sc.readSpeciesCollection(str(folder / "speciescollection.csv"))
    return sc


def test_a_kept_local_name_resolves_after_reload(tmp_path):
    sc = _load(tmp_path)
    assert alias_problem(sc, "tivoka", "coua cristata") == ""
    add_alias([str(tmp_path / "speciesnames.csv")], "Tivoka", "coua cristata", source="2026 Madagascar")
    again = SpeciesClassification(None)
    again.readSpeciesCollection(str(tmp_path / "speciescollection.csv"))
    assert again.getKnownSpecies("tivoka", False) == "coua cristata"


def test_a_name_that_already_means_another_species_is_refused(tmp_path):
    sc = _load(tmp_path, [["tivoka", "local", "coua cristata", "local name", ""]])
    assert alias_problem(sc, "tivoka", "vanga curvirostris")      # alias of the other bird
    assert alias_problem(sc, "kuifcoua", "vanga curvirostris")    # Dutch name of the other bird
    assert alias_problem(sc, "aves", "coua cristata")             # itself a taxon
    assert alias_problem(sc, "tivoka", "coua cristata") == ""     # the same pairing is fine


def test_adding_twice_writes_once_and_master_equal_to_local_is_written_once(tmp_path):
    _load(tmp_path)
    path = str(tmp_path / "speciesnames.csv")
    assert add_alias([path, path], "tivoka", "coua cristata") == [path]
    assert add_alias([path], "tivoka", "coua cristata") == []
    assert len(read_aliases(path)[1]) == 1


def test_merge_is_a_union_that_keeps_every_row(tmp_path):
    laptop = tmp_path / "laptop.csv"
    master = tmp_path / "master.csv"
    _write(laptop, FIELDS, [["tivoka", "local", "coua cristata", "local name", "trip"],
                            ["shared", "nl", "vanga curvirostris", "older Dutch name", ""]])
    _write(master, FIELDS, [["shared", "nl", "vanga curvirostris", "older Dutch name", ""],
                            ["only here", "en", "coua cristata", "renamed", ""]])
    assert merge_alias_files(str(laptop), str(master)) == 1
    names = [r["Name"] for r in read_aliases(str(master))[1]]
    assert names == ["shared", "only here", "tivoka"]
    assert merge_alias_files(str(laptop), str(master)) == 0       # idempotent


def test_merge_into_a_missing_table_creates_it(tmp_path):
    src = tmp_path / "src.csv"
    _write(src, FIELDS, [["tivoka", "local", "coua cristata", "local name", ""]])
    dest = tmp_path / "new" / "speciesnames.csv"
    assert merge_alias_files(str(src), str(dest)) == 1
    assert read_aliases(str(dest))[0] == FIELDS + ["Removed", "Changed"]   # new columns at the END


def test_trip_zip_carries_the_table(tmp_path):
    zpath = tmp_path / "trip.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr(trip_transfer.ALIASES_REL,
                    "Name;Language;PointsTo;Kind;Source\r\ntivoka;local;coua cristata;local name;trip\r\n")
    dest = tmp_path / "bigboy_trip"
    assert trip_transfer.merge_aliases(str(zpath), str(dest)) == 1
    assert trip_transfer.merge_aliases(str(zpath), str(dest)) == 0
    with zipfile.ZipFile(tmp_path / "old.zip", "w") as zf:
        zf.writestr("trip.ini", "")
    assert trip_transfer.merge_aliases(str(tmp_path / "old.zip"), str(dest)) is None


def test_import_puts_the_names_in_the_master_at_once(tmp_path):
    zpath = tmp_path / "trip.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr(trip_transfer.ALIASES_REL,
                    "Name;Language;PointsTo;Kind;Source\r\nboerenkip;local;gallus gallus;local name;nametestdb\r\n")
    master = tmp_path / "naturedb"
    (master / "metadata" / "active").mkdir(parents=True)
    _write(master / "metadata" / "active" / "speciesnames.csv",
           ["Name", "Language", "PointsTo", "Kind", "Source"],
           [["drijfsijs", "local", "anas platyrhynchos", "local name", "2026najaardb"]])
    assert trip_transfer.merge_aliases_to_master(str(zpath), str(master)) == 1
    assert _names(master / "metadata" / "active" / "speciesnames.csv").keys() >= {"boerenkip", "drijfsijs"}
    assert trip_transfer.merge_aliases_to_master(str(zpath), str(master)) == 0
    # no master on this machine: nothing is created
    assert trip_transfer.merge_aliases_to_master(str(zpath), str(tmp_path / "none")) is None
    assert trip_transfer.merge_aliases_to_master(str(zpath), "") is None
    assert not (tmp_path / "none").exists()


# ── removing a name (backlog 1.1): the row stays, marked; merges carry it ─────

def _names(path):
    from engine.species_aliases import is_removed
    return {r["Name"]: is_removed(r) for r in read_aliases(str(path))[1]}


def test_remove_marks_the_row_and_the_reader_skips_it(tmp_path):
    from engine.species_aliases import remove_aliases
    t = tmp_path / "speciesnames.csv"
    _write(t, FIELDS, [["drijfsijs", "local", "anas platyrhynchos", "local name", "x"]])
    assert remove_aliases([str(t)], [("drijfsijs", "local", "anas platyrhynchos")]) == 1
    assert _names(t) == {"drijfsijs": True}
    assert read_aliases(str(t))[0][-2:] == ["Removed", "Changed"]


def test_a_removal_survives_a_merge_from_an_older_copy(tmp_path):
    from engine.species_aliases import remove_aliases
    master, trip = tmp_path / "m.csv", tmp_path / "t.csv"
    row = ["drijfsijs", "local", "anas platyrhynchos", "local name", "x"]
    _write(master, FIELDS, [row])
    _write(trip, FIELDS, [row])                         # the trip still has it, unmarked
    remove_aliases([str(master)], [tuple(row[:3])])
    merge_alias_files(str(trip), str(master))           # trip comes home
    assert _names(master) == {"drijfsijs": True}        # not revived
    merge_alias_files(str(master), str(trip))           # laptop gets the master's table
    assert _names(trip) == {"drijfsijs": True}          # the removal travelled


def test_adding_a_removed_name_again_brings_it_back(tmp_path):
    import time
    from engine.species_aliases import remove_aliases
    t = tmp_path / "speciesnames.csv"
    _write(t, FIELDS, [["tivoka", "local", "coua cristata", "local name", ""]])
    remove_aliases([str(t)], [("tivoka", "local", "coua cristata")])
    time.sleep(1.1)                                     # Changed has 1 s resolution
    add_alias([str(t)], "tivoka", "coua cristata")
    assert _names(t) == {"tivoka": False}
    assert len(read_aliases(str(t))[1]) == 1            # no second row
