"""Trip export / import carries every language pair's translation memory
(engine/trip_transfer.py) — a trip of a German master has TransCache-de.csv."""
import zipfile

from engine import trip_transfer as T

HEAD = "crctext^translatedtext^source_lang^verified\n"


def test_import_merges_each_pair_and_keeps_verified(tmp_path):
    z = tmp_path / "trip.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("admin/TransCache.csv", HEAD + "1^Een zeearend^en^0\n")
        zf.writestr("admin/TransCache-de.csv", HEAD + "1^Ein Seeadler^en^0\n2^neu^en^0\n")
    dest = tmp_path / "dest"
    (dest / "admin").mkdir(parents=True)
    (dest / "admin" / "TransCache-de.csv").write_text(HEAD + "1^Ein Seeadler (geprüft)^en^1\n",
                                                      encoding="utf-8")
    counts = T.merge_transcache(str(z), str(dest))
    assert counts["added"] == 2 and counts["kept_verified"] == 1
    de = (dest / "admin" / "TransCache-de.csv").read_text(encoding="utf-8")
    assert "geprüft" in de and "neu" in de                       # the verified one stays
    assert "zeearend" in (dest / "admin" / "TransCache.csv").read_text(encoding="utf-8")
    assert "zeearend" not in de                                   # pairs never mix


def test_pair_files_are_recognised():
    assert T._is_transcache("admin/TransCache.csv") and T._is_transcache("admin/TransCache-de.csv")
    assert not T._is_transcache("admin/trip_admin.csv")
    assert not T._is_transcache("admin/old/TransCache.csv")
