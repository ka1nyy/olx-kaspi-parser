import pytest

from olx_kaspi_parser.words import fold, stem, words


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Айфон 13 Про Макс", "iphone 13 pro max"),
        ("iPhone13 Pro", "iphone 13 pro"),
        ("Макбук Эйр М2", "macbook air m2"),
        ("Mac Book Air", "macbook air"),
        ("ПС 5", "ps5"),
        ("Play Station 5", "ps5"),
        ("RTX 3060 Ti", "rtx3060 ti"),
        ("Самсунг С23 ультра", "samsung s23 ultra"),
        ("нинтендо свич", "nintendo switch"),
        ("Айфон 8 плюс 64гб", "iphone 8 plus 64 гб"),
        ("iPhone 8+ черный", "iphone 8 plus черный"),
        ("Canon EOS R50 плюс объектив", "canon eos r50 и объектив"),
        ("PS5 + 2 джойстика", "ps5 2 джойстика"),
    ],
)
def test_russian_spellings_and_codes(text, expected):
    assert " ".join(words(text)) == expected


def test_fold_reads_kazakh_letters_as_plain_cyrillic():
    assert fold("Жағдайы ЖАҚСЫ — «өте»\n") == "жагдайы жаксы - «оте»"


def test_stem_joins_the_forms_of_a_word():
    assert stem("скрипку") == stem("скрипка") == stem("скрипки")
    assert stem("macbook") == "macbook"
