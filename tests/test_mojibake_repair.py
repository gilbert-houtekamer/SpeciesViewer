"""tools/svr_mojibake_repair.py: decodes the old lower-cased Latin-1 garble and
nothing else (a real "são" stays)."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "svr_mojibake_repair", Path(__file__).resolve().parents[1] / "tools" / "svr_mojibake_repair.py")
mr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mr)


def _garble(s: str) -> str:
    return s.encode("utf-8").decode("latin-1").lower()


def test_garbled_names_come_back():
    for name in ("feeënhoningzuiger", "koël", "oriëntaalse", "tuíparkiet",
                 "tapajósheremietkolibrie", "marañónwinterkoning", "zullich´s",
                 "bowerbirds, turnagra"):
        assert mr.repair(_garble(name)) == name
    assert mr.repair("Feeã«nhoningzuiger") == "Feeënhoningzuiger"
    assert mr.repair("swinhoe’s".encode("utf-8").decode("cp1252")) == "swinhoe’s"   # â€™


def test_real_text_is_left_alone():
    for s in ("são tomé", "adéliepinguïn", "böhm's", "pão;ã;â", "crème"):
        assert mr.repair(s) == s
        assert mr.garbled(s) == 0


def test_apply_zips_first_and_keeps_line_endings(tmp_path):
    repo = tmp_path / "gambiadb"
    day = repo / "metadata" / "review" / "2025-02-18"
    day.mkdir(parents=True)
    f = day / "data_pictures.csv"
    f.write_bytes("a;NLSoortNaam\r\n1;feeã«nhoningzuiger\r\n2;são\r\n".encode("utf-8"))
    (repo / "metadata" / "ok.csv").write_text("nothing to do\n", encoding="utf-8")

    assert mr.main([str(repo)]) == 0                       # dry run
    assert "ã«" in f.read_text(encoding="utf-8")
    assert mr.main([str(repo), "--apply"]) == 0
    assert f.read_bytes() == "a;NLSoortNaam\r\n1;feeënhoningzuiger\r\n2;são\r\n".encode("utf-8")
    zips = list((repo / ".trash").glob("mojibake_repair_*.zip"))
    assert len(zips) == 1
    import zipfile
    with zipfile.ZipFile(zips[0]) as z:
        assert z.namelist() == ["metadata/review/2025-02-18/data_pictures.csv"]
        assert "ã«" in z.read(z.namelist()[0]).decode("utf-8")
