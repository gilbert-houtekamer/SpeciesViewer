"""The AI window looks for the day's country in at most 24 pictures, spread
over the day (gui/day_ai_dialog.country_sample): a day without any place no
longer reads every picture's file while the screen waits (2026-12-04)."""
from gui.day_ai_dialog import COUNTRY_LOOKS, country_sample


def test_a_big_day_is_sampled_over_the_whole_day():
    pics = list(range(363))
    got = country_sample(pics)
    assert len(got) == COUNTRY_LOOKS
    assert got[0] == 0 and got[-1] > 330          # the evening too
    assert got == sorted(set(got))


def test_a_small_day_is_looked_at_whole():
    assert country_sample(list(range(10))) == list(range(10))
