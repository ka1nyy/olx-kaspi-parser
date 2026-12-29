"""Words that narrow a vague search, on invented offers."""

import pytest

from olx_kaspi_parser.narrowing import narrowers
from olx_kaspi_parser.pricing import Offer, usual_prices
from olx_kaspi_parser.reading import read
from olx_kaspi_parser.words import words


@pytest.fixture
def search(make_listing):
    def factory(*titled_prices):
        listings = [make_listing(title=title, price=price) for title, price in titled_prices]
        offers = [Offer(listing, read(listing)) for listing in listings]
        return narrowers(offers, usual_prices(offers), words("объектив canon"))

    return factory


def test_a_word_that_keeps_prices_together_is_offered(search):
    lenses = [("Объектив Canon RF 24-105", 480_000 + n * 10_000) for n in range(5)]
    lenses += [(f"Объектив Canon {name}", price) for name, price in _MIXED]
    found = search(*lenses)
    assert found[0].word == "rf" and found[0].sellers == 5
    assert found[0].price == pytest.approx(500_000, rel=0.05)


def test_prices_that_agree_need_no_words(search):
    assert search(*[(f"Объектив Canon {n} мм", 100_000 + n * 1_000) for n in range(12)]) == []


_MIXED = [
    ("EF 50 1.8", 45_000),
    ("EF 50 1.8 STM", 52_000),
    ("EF-S 18-55", 25_000),
    ("EF 70-200 L", 350_000),
    ("EF 85 1.4", 260_000),
    ("EF-S 55-250", 60_000),
    ("16-35 L", 400_000),
    ("100 macro", 180_000),
    ("10-18", 80_000),
    ("24 2.8", 30_000),
    ("EF 300 4 L", 520_000),
    ("40 STM", 70_000),
    ("135 2 L", 380_000),
]
