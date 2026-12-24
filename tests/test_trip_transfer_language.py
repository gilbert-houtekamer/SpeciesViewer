"""Trip export / import between masters with different second languages
(engine/trip_transfer.py): the target master's names win, a German name never
lands in a Dutch master's name column."""
import zipfile

from engine import trip_transfer as T

HEAD = "Level;ScientificName;DutchName;EnglishName;Up;Leaves;Sequence;SubspeciesOf\n"


def _list(*rows):
    return HEAD + "".join(f"species;{sci};{name};{en};;;;\n" for sci, name, en in rows)


def _zip(tmp_path, language=None, collection="", aliases=""):
    z = tmp_path / "trip.zip"
    with zipfile.ZipFile(z, "w") as zf:
        manifest = "[export]\nformat = 1\n[trip]\ntrip_id = x\n"
        if language is not None:
            manifest += f"second_language = {language}\n"
        zf.writestr(T.MANIFEST_NAME, manifest)
        if collection:
            zf.writestr(T.COLLECTION_REL, collection)
        if aliases:
            zf.writestr(T.ALIASES_REL, aliases)
    return str(z)


def _write(folder, text):
    path = folder / T.COLLECTION_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _names(path):
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        cols = line.split(";")
        out[cols[1].lower()] = cols[2]
    return out


def test_zip_language_old_exports_are_dutch(tmp_path):
    assert T.zip_language(_zip(tmp_path)) == "nl"
    assert T.zip_language(_zip(tmp_path, "de")) == "de"
    assert T.zip_language(_zip(tmp_path, "none")) == ""


def test_same_language_zip_wins_as_before(tmp_path):
    z = _zip(tmp_path, "nl", _list(("Turdus merula", "merel (zip)", "blackbird")))
    dest = tmp_path / "trip"
    _write(dest, _list(("Turdus merula", "merel", "blackbird")))
    result = T.merge_species_collection(z, str(dest), backup=False, target_language="nl")
    assert result["other_language"] is None
    assert _names(dest / T.COLLECTION_REL)["turdus merula"] == "merel (zip)"


def test_other_language_keeps_the_target_names(tmp_path):
    z = _zip(tmp_path, "de", _list(("Turdus merula", "Amsel", "blackbird"),
                                   ("Pica pica", "Elster", "magpie")))
    dest, master = tmp_path / "trip", tmp_path / "master"
    _write(dest, _list(("Turdus merula", "merel", "blackbird")))
    _write(master, _list(("Turdus merula", "merel", "blackbird"),
                         ("Pica pica", "ekster", "magpie")))
    result = T.merge_species_collection(z, str(dest), backup=False,
                                        target_language="nl", master_root=str(master))
    assert result["other_language"] == "de"
    names = _names(dest / T.COLLECTION_REL)
    assert names["turdus merula"] == "merel"          # the trip's own name
    assert names["pica pica"] == "ekster"             # from the target master
    assert "Amsel" not in (dest / T.COLLECTION_REL).read_text(encoding="utf-8")


def test_dutch_aliases_stay_out_of_a_german_master(tmp_path):
    aliases = ("Name;Language;PointsTo;Kind;Source;Removed;Changed\n"
               "zwarte lijster;nl;turdus merula;old name;IOC;;\n"
               "merle;local;turdus merula;local name;trip;;\n")
    z = _zip(tmp_path, "nl", aliases=aliases)
    dest = tmp_path / "trip"
    (dest / "metadata" / "active").mkdir(parents=True)
    T.merge_aliases(z, str(dest), target_language="de")
    text = (dest / T.ALIASES_REL).read_text(encoding="utf-8")
    assert "merle" in text and "zwarte lijster" not in text
