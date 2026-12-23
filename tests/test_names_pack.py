"""tools/svr_names_pack.py: the GBIF rules that decide a name (see docs/names/README.md)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import svr_names_pack as P  # noqa: E402


def test_book_scan_sources_are_left_out():
    assert P._book_scan("Thylacomyidae") and P._book_scan("Macroscelididae")
    assert not P._book_scan("Catalogue of Life")
    assert not P._book_scan("Taxon list of animals with German names (worldwide) compiled at the SMNS")


def test_gbif_counts_separate_sources_not_entries():
    found = {"Grof": ["Catalogue of Life"],
             "Großer Kaninchen-Nasenbeutler": ["Catalogue of Life", "SMNS list"],
             "Großer Kaninchennasenbeutler": ["Catalogue of Life"]}
    name, n, others = P.gbif_pick(found, keep_case=True)
    assert name == "Großer Kaninchen-Nasenbeutler" and n == 2 and "Grof" in others


def test_gbif_case_folds_and_lowers_when_asked():
    found = {"Kleine vuurvlinder": ["a", "b"], "kleine vuurvlinder": ["c"]}
    assert P.gbif_pick(found, keep_case=False) == ("kleine vuurvlinder", 3, [])
    assert P.gbif_pick({}, True) is None


def test_notes_for_flags_doubtful_names():
    assert P.notes_for("okapia johnstoni", "okapi", "Okapi") == [
        "same as the English name", "starts like the scientific name"]
    assert "more than one name?" in P.notes_for("lycaena phlaeas", "", "Cuivré commun (Le)")
