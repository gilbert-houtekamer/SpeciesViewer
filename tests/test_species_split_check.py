"""tools/svr_species_split_check.py on a tiny made-up master: it finds what still
names the old species after a split, and is quiet once nothing does."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "svr_species_split_check",
    Path(__file__).resolve().parents[1] / "tools" / "svr_species_split_check.py")
chk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(chk)

H_SC = "Level;ScientificName;DutchName;EnglishName;Up;Leaves;Sequence;SubspeciesOf\n"
H_SP = "Level;ScientificName;DutchName;EnglishName;Up;Leaves;iPictureCollectionCount\n"
H_DP = "UniquePictureName;WetSoortNaam;EngSoortNaam;NLSoortNaam;Country;TargetPath;Files\n"
FAM = "biota/animalia/giraffidae"


def _master(root: Path, *, dutch_on_pictures="zuidelijke giraffe", alias=True,
            leftover=True, old_keyword=True):
    a = root / "metadata" / "active"
    a.mkdir(parents=True)
    (a / "speciescollection.csv").write_text(H_SC + "\n".join([
        "Level.SPECIES;giraffa camelopardalis;noordelijke giraffe;northern giraffe;giraffidae;[];1;",
        "Level.SPECIES;giraffa giraffa;zuidelijke giraffe;southern giraffe;giraffidae;[];2;",
    ]) + "\n", encoding="utf-8")
    (a / "species.csv").write_text(H_SP + "Level.SPECIES;giraffa giraffa;"
                                   f"{dutch_on_pictures};southern giraffe;giraffidae;[];1\n",
                                   encoding="utf-8")
    (a / "data_pictures.csv").write_text(
        H_DP + f"p1;giraffa giraffa;southern giraffe;{dutch_on_pictures};South Africa;"
        f"{FAM}/giraffa giraffa/;['p1.ORF', 'p1.xmp']\n", encoding="utf-8")
    (a / "speciesnames.csv").write_text(
        "Name;Language;PointsTo;Kind;Source;Removed;Changed\n"
        + ("giraffe;en;giraffa camelopardalis;;;;\n" if alias else ""), encoding="utf-8")
    new = root / FAM / "giraffa giraffa"
    new.mkdir(parents=True)
    kw = "giraffa camelopardalis" if old_keyword else "giraffa giraffa"
    (new / "p1.xmp").write_text(
        "<dc:subject><rdf:Bag><rdf:li>giraffa giraffa</rdf:li></rdf:Bag></dc:subject>"
        f"<lr:hierarchicalSubject><rdf:Bag><rdf:li>{kw}</rdf:li></rdf:Bag>"
        "</lr:hierarchicalSubject>", encoding="utf-8")
    old = root / FAM / "giraffa camelopardalis"
    old.mkdir()
    if leftover:
        (old / "p0-small.jpg").write_bytes(b"x")


def _run(root, albums="", trips=""):
    rep = chk.Report()
    chk.check(root, "giraffa camelopardalis", ["giraffa giraffa"], rep, trips, albums)
    return rep.todo


def test_it_finds_what_the_giraffe_split_left(tmp_path, capsys):
    _master(tmp_path, dutch_on_pictures="")
    album = tmp_path / "albums" / "safaridb" / "web"
    album.mkdir(parents=True)
    (album / "day1.html").write_text('<a href="giraffa%20camelopardalis-nl.html">', encoding="utf-8")
    assert _run(tmp_path, albums=str(tmp_path / "albums")) == 6
    out = capsys.readouterr().out
    assert "species.csv has no Dutch name" in out
    assert "Dutch name on 1 picture row" in out
    assert "1 file(s) left in the old folder" in out
    assert "lr:hierarchicalSubject 1" in out
    assert "“giraffe” (en) still means" in out
    assert "safaridb (1)" in out


def test_quiet_when_the_split_is_complete(tmp_path):
    _master(tmp_path, alias=False, leftover=False, old_keyword=False)
    assert _run(tmp_path) == 0
