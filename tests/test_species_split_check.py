"""tools/svr_species_split_check.py on a tiny made-up master: it finds what still
names the old species after a split, and is quiet once nothing does."""
from pathlib import Path

from engine import species_split as ss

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
    lines = ss.check(root, "giraffa camelopardalis", ["giraffa giraffa"], trips, albums)
    print(ss.check_text(lines))
    return sum(1 for _, level, _ in lines if level == ss.TODO)


def test_it_finds_what_the_giraffe_split_left(tmp_path, capsys):
    _master(tmp_path, dutch_on_pictures="")
    album = tmp_path / "albums" / "safaridb" / "web"
    album.mkdir(parents=True)
    (album / "day1.html").write_text('<a href="giraffa%20camelopardalis-nl.html">', encoding="utf-8")
    assert _run(tmp_path, albums=str(tmp_path / "albums")) == 6
    out = capsys.readouterr().out
    assert "species.csv has no Dutch name" in out
    assert "Dutch name on 1 picture row(s) is not the species list" in out
    assert "1 file(s) in the old folder belong to no picture" in out
    assert "lr:hierarchicalSubject 1" in out
    assert "“giraffe” (en) still means" in out
    assert "safaridb (1)" in out


def test_quiet_when_the_split_is_complete(tmp_path):
    _master(tmp_path, alias=False, leftover=False, old_keyword=False)
    assert _run(tmp_path) == 0


def test_a_picture_that_stays_on_the_old_species_is_not_a_fault(tmp_path, capsys):
    # The weaver split: the Gambian ones moved, the Kenyan one stays — the old
    # name is still a species. Its picture, its counter and the album that shows
    # it are right; an album naming it WITHOUT showing that picture is not.
    _master(tmp_path, alias=False, leftover=False, old_keyword=False)
    a = tmp_path / "metadata" / "active"
    with open(a / "data_pictures.csv", "a", encoding="utf-8") as f:
        f.write(f"2025 kenya-k1;giraffa camelopardalis;northern giraffe;noordelijke giraffe;"
                f"Kenya;{FAM}/giraffa camelopardalis/;['2025 Kenya-K1.ORF']\n")
    with open(a / "species.csv", "a", encoding="utf-8") as f:
        f.write("Level.SPECIES;giraffa camelopardalis;noordelijke giraffe;northern giraffe;"
                "giraffidae;[];1\n")
    albums = tmp_path / "albums"
    for name, html in (("kenyadb", 'giraffa camelopardalis <img src="2025 Kenya-K1_DxO.jpg">'),
                       ("safaridb", '<a href="giraffa%20camelopardalis-nl.html">')):
        (albums / name / "web").mkdir(parents=True)
        (albums / name / "web" / "p.html").write_text(html, encoding="utf-8")
    assert _run(tmp_path, albums=str(albums)) == 1          # only safaridb
    out = capsys.readouterr().out
    assert "keeps 1 picture(s): Kenya 1 — it is still a species" in out
    assert "show a picture that stays giraffa camelopardalis: kenyadb" in out
    assert "still name it: safaridb (1)" in out
    assert "species.csv counts" not in out


def test_a_wrong_counter_on_the_old_species_is_reported(tmp_path, capsys):
    _master(tmp_path, alias=False, leftover=False, old_keyword=False)
    with open(tmp_path / "metadata" / "active" / "species.csv", "a", encoding="utf-8") as f:
        f.write("Level.SPECIES;giraffa camelopardalis;;;giraffidae;[];5\n")
    assert _run(tmp_path) == 1
    assert "species.csv counts 5 picture(s) for giraffa camelopardalis, the master has 0" \
        in capsys.readouterr().out
