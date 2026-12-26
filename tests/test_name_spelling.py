"""One name, several spellings: GBIF's "Lowe" and "Leao" are Löwe and Leão."""
from utils.name_spelling import merge_spellings, plain


def test_spellings_of_one_name_merge_with_their_accents():
    assert merge_spellings({"Leao": 2, "Leão": 1}) == ["Leão"]
    assert merge_spellings({"Lowe": 1, "Loewe": 1, "Afrikanischer Löwe": 1, "Löwe": 1})[0] == "Löwe"
    assert plain("Schwarzschwanz-Seidenäffchen") == plain("Schwarzschwanzseidenaffchen")


def test_different_words_stay_different_names():
    assert merge_spellings({"lion": 2, "lionne": 1}) == ["lion", "lionne"]


def test_most_often_first_counting_all_spellings():
    assert merge_spellings({"Leeuw": 2, "Afrikaanse leeuw": 3, "leeuw": 2}) == ["Leeuw", "Afrikaanse leeuw"]
