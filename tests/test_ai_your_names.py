"""Your word beats the AI's: a species you set on one frame names the other
frames of that animal (engine.day_ai.decide), and the AI window says where it
had said otherwise (gui.day_ai_dialog.said_instead)."""
from __future__ import annotations

from engine import ai_names, day_ai
from engine.day_ai import DaySettings
from tests.test_day_ai import pic

PYGMY = {"name": "dwergaalscholver", "sci": "Microcarbo pygmaeus", "how": "exact",
         "prob": 1.0, "yours": True}


def test_one_frame_named_by_you_names_the_whole_animal():
    pics = [pic(i, i, name=("Phalacrocorax carbo", 0.9)) for i in range(5)]
    pics[2]["yours"] = PYGMY
    day_ai.decide(pics, DaySettings())
    assert {p["name"]["sci"] for p in pics} == {"Microcarbo pygmaeus"}
    assert all(p["sure"] for p in pics)
    assert all(p["ai_name"]["sci"] == "Phalacrocorax carbo" for p in pics)
    st = day_ai.summary(pics, day_ai.decide(pics, DaySettings()))
    assert list(st["species"]) == ["dwergaalscholver"]


def test_a_not_sure_or_too_small_pose_takes_your_name():
    pics = [pic(i, i, px=100, name=("Larus ponticus", 0.3)) for i in range(3)]
    pics[0]["yours"] = dict(PYGMY)
    day_ai.decide(pics, DaySettings(small_px=300))
    assert all(p["name"] and p["name"]["sci"] == "Microcarbo pygmaeus" for p in pics)
    assert not any(p["small_pose"] for p in pics)


def test_another_pose_keeps_the_ai_name():
    pics = [pic(0, 0), pic(1, 1), pic(2, 900), pic(3, 901)]
    pics[0]["yours"] = PYGMY
    day_ai.decide(pics, DaySettings())
    assert pics[1]["name"]["sci"] == "Microcarbo pygmaeus"
    assert pics[3]["name"]["sci"] == "Buteo buteo"


def test_the_tag_says_yours_only_where_the_ai_disagreed():
    from gui.day_ai_dialog import said_instead
    pics = [pic(0, 0, name=("Phalacrocorax carbo", 0.9)), pic(1, 900,
            name=("Microcarbo pygmaeus", 0.9))]
    pics[0]["yours"] = PYGMY
    pics[1]["yours"] = PYGMY
    day_ai.decide(pics, DaySettings())
    assert said_instead(pics[0]) == "Phalacrocorax carbo"
    assert said_instead(pics[1]) == ""


def test_from_subject_finds_your_species_in_any_of_its_names(tmp_path):
    active = tmp_path / "metadata" / "active"
    active.mkdir(parents=True)
    (active / "speciescollection.csv").write_text(
        "ScientificName;DutchName;EnglishName;Level;Up\n"
        "microcarbo pygmaeus;dwergaalscholver;pygmy cormorant;Level.SPECIES;phalacrocoracidae\n"
        "phalacrocoracidae;aalscholvers;cormorants;Level.FAMILY;\n", encoding="utf-8")
    for subject in ("dwergaalscholver", "Pygmy Cormorant", "dwergaalscholver, juv",
                    "['dwergaalscholver', 'female']", "microcarbo pygmaeus"):
        n = ai_names.from_subject(subject, tmp_path)
        assert n and n["sci"] == "Microcarbo pygmaeus" and n["yours"], subject
    assert ai_names.from_subject("aalscholvers", tmp_path) is None     # not a species
    assert ai_names.from_subject("", tmp_path) is None
    assert ai_names.from_subject("landschap", tmp_path) is None


def test_an_open_name_of_another_class_is_compared_fairly():
    """GH 2026-12-13: a giraffe (52 % among all) beats a marabou stork that
    has 84 % within the US list but ~1 % among all; a close relative from
    elsewhere does not beat the list's own species that way."""
    from engine.ai_measure import _open_wins

    class Clip:
        group = {"Giraffa tippelskirchi": ("mammalia", "giraffidae"),
                 "Leptoptilos crumenifer": ("aves", "ciconiidae"),
                 "Bembix lunata": ("insecta", "crabronidae"),
                 "Bembix rostrata": ("insecta", "crabronidae")}
    giraffe = ("Giraffa tippelskirchi", "", 0.52)
    stork = ("Leptoptilos crumenifer", "", 0.84)
    assert _open_wins(Clip, giraffe, stork, mass=0.012)
    assert not _open_wins(Clip, ("Bembix lunata", "", 0.21),
                          ("Bembix rostrata", "", 0.99), mass=0.08)
    assert _open_wins(Clip, ("Bembix lunata", "", 0.6), ("Bembix rostrata", "", 0.5), 0.5)
    assert _open_wins(Clip, giraffe, None, 0.0)
