import pytest

from olx_kaspi_parser.typos import correct
from olx_kaspi_parser.words import fold


@pytest.mark.parametrize(
    ("typed", "meant"),
    [
        ("самсунк а54", "самсунг а54"),
        ("айфоон 13 прро", "айфон 13 про"),
        ("микраволнофка", "микроволновка"),
        ("велосипет", "велосипед"),
        ("ноутпук леново", "ноутбук леново"),
        ("fqajy 13", "айфон 13"),
        ("ьфсищщл air", "macbook air"),
    ],
)
def test_a_known_name_is_restored(typed, meant):
    text, corrections = correct(fold(typed))
    assert text == meant and corrections


@pytest.mark.parametrize(
    "text",
    [
        "тепловизор",
        "ботинок зимний",
        "скрипка 4/4",
        "шины 205/55 r16",
        "xbox series s",
        "гитара ибанез",
        "карагандинский завод",
        "canyon велосипед",
    ],
)
def test_words_of_their_own_are_left_alone(text):
    assert correct(fold(text)) == (fold(text), [])


def test_a_word_in_quotes_is_searched_as_typed():
    assert correct('"самсунк" а54') == ("самсунк а54", [])
