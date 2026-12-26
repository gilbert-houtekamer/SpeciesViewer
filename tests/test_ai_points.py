"""AI points: size 0-9 (penalty above 90 % of the frame), sharpness 0-5,
neutral 7 when not measured or a plant, 3 when no animal was found; never more than 14."""
from engine.ai_points import MAX_POINTS, NEUTRAL, NO_ANIMAL, ai_points, size_points


def row(box="", pct="", measured="md/4"):
    return {"AIBox": box, "AISharpPct": pct, "AIMeasured": measured}


def test_size_rises_to_nine_at_ninety_percent():
    assert size_points(0.5) == 5
    assert abs(size_points(0.9) - 9) < 1e-9


def test_above_ninety_percent_gives_penalty_points():
    assert abs(size_points(0.95) - (9 - 0.05 / 0.015)) < 1e-9     # 5.7
    assert abs(size_points(1.0) - (9 - 0.10 / 0.015)) < 1e-9      # 2.3


def test_the_longer_side_of_the_box_counts():
    # a tall bird: 30 % of the width, 80 % of the height -> 8 for size
    assert ai_points(row("0.35 0.1 0.65 0.9", 0)) == 8


def test_sharpness_adds_up_to_five():
    assert ai_points(row("0.1 0.1 0.6 0.4", 100)) == 10      # 5 + 5
    assert ai_points(row("0.1 0.1 0.6 0.4", 40)) == 7        # 5 + 2


def test_never_more_than_fourteen():
    assert ai_points(row("0.05 0.05 0.95 0.5", 100)) == MAX_POINTS


def test_not_measured_is_neutral_and_no_animal_a_little_less():
    assert ai_points(row(measured="")) == NEUTRAL
    assert ai_points({}) == NEUTRAL
    assert ai_points(row(box="", pct=80)) == NO_ANIMAL
    assert ai_points(row(box="garbage")) == NO_ANIMAL


def test_plants_and_fungi_are_never_ranked_by_the_ai():
    for kingdom in ("plantae", "Fungi"):
        assert ai_points({**row(box="", pct=80), "Kingdom": kingdom}) == NEUTRAL
        assert ai_points({**row("0.1 0.1 0.9 0.9", 100), "Kingdom": kingdom}) == NEUTRAL
    assert ai_points({**row(box="", pct=80), "Kingdom": "animalia"}) == NO_ANIMAL


def test_unknown_sharpness_counts_as_the_middle():
    assert ai_points(row("0.1 0.1 0.5 0.3", "")) == 7         # 4 + 2.5 = 6.5, rounded up
