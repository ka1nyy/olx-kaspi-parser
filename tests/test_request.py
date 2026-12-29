"""Requests as people type them; `requests.txt` tells how each should be read."""

from pathlib import Path

import pytest

from olx_kaspi_parser.request import Request, model_only, parse_request, wider
from olx_kaspi_parser.words import stem, words

LINES = (Path(__file__).parent / "requests.txt").read_text("utf-8").splitlines()
TABLE = [
    [cell.strip() for cell in line.split("|")]
    for line in LINES
    if line and not line.startswith("#")
]


def name(text: str) -> list[str]:
    return sorted(stem(word) for word in words(text) if word not in ("с", "для"))


def expected(names: str, rest: str) -> tuple[list[list[str]], dict[str, str]]:
    asked = dict(pair.lower().split("=") for pair in rest.split())
    return [name(part) for part in names.split("+")], asked


def reading(request: Request) -> tuple[list[list[str]], dict[str, str]]:
    """The names and everything else, in the form of the table."""
    plan = request.plans[0]
    asked = {
        "city": plan.city,
        "min": plan.min_price,
        "max": plan.max_price,
        "not": ",".join(word for part in plan.exclude for word in words(part)),
        **{criterion.field: criterion.value for criterion in plan.criteria},
    }
    stated = {
        field: str(value).lower().removesuffix(".0")
        for field, value in asked.items()
        if value not in ("", None)
    }
    return [name(plan.title) for plan in request.plans], stated


@pytest.mark.parametrize(("text", "names", "rest"), TABLE, ids=[row[0] for row in TABLE])
def test_a_request_is_understood(text, names, rest):
    assert reading(parse_request(text)) == expected(names, rest)


@pytest.mark.parametrize("text", ["до 100 000 в Астане", "привет", "Салем!", "", "как дела?", "👍"])
def test_a_request_without_an_item_is_rejected(text):
    with pytest.raises(ValueError, match="какую вещь"):
        parse_request(text)


def test_a_budget_in_dollars_is_not_guessed():
    with pytest.raises(ValueError, match="в тенге"):
        parse_request("macbook до 500$")


@pytest.mark.parametrize(
    ("text", "typed", "meant"),
    [
        ("Самсунк а54 до 90к", "самсунк", "самсунг"),
        ("fqajy 13 lj 200", "fqajy 13 lj 200", "айфон 13 до 200"),
    ],
)
def test_a_correction_is_reported_and_can_be_undone(text, typed, meant):
    request = parse_request(text)
    assert request.corrections == ((typed, meant),)
    again = parse_request(request.as_typed(text))
    assert again.corrections == ()
    assert typed.split()[0] in again.plans[0].title


def test_two_names_and_two_cities_are_searched_separately():
    plans = parse_request("iphone 13 или 14 в Алматы или Астане").plans
    assert [(plan.title, plan.city) for plan in plans] == [
        ("iphone 13", "Алматы"),
        ("iphone 13", "Астана"),
        ("iphone 14", "Алматы"),
        ("iphone 14", "Астана"),
    ]


@pytest.mark.parametrize(
    ("title", "phrases"),
    [
        ("зимние шины 205/55 r16", ["зимние шины", "шины"]),
        ("стиральная машина узкая 6 кг", ["стиральная машина узкая", "стиральная машина"]),
        ("телевизор 55 дюймов", ["телевизор"]),
        ("диван угловой", ["диван"]),
        ("iphone 13", []),
        ("playstation 4 pro с двумя джойстиками", ["playstation 4 pro"]),
        ("смартфон с камерой", ["смартфон"]),
        ("велосипед 29 дюймов алюминиевая рама", ["велосипед алюминиевая рама", "велосипед"]),
        ("игровой ноутбук rtx 3050", ["ноутбук rtx 3050"]),
        ("ноутбук игровой rtx 4060", ["ноутбук rtx 4060"]),
        ("детская коляска 3 в 1", ["детская коляска", "коляска"]),
    ],
)
def test_wider_phrases(title, phrases):
    assert wider(title) == phrases


@pytest.mark.parametrize(
    ("title", "model"),
    [
        ("фотоаппарат sony a6400", "sony a6400"),
        ("робот пылесос dyson v11", "dyson v11"),
        ("ноутбук игровой rtx 4060", ""),  # without «ноутбук» it is a graphics card
        ("чехол samsung s23", ""),
        ("фотоаппарат зеркальный nikon d3500", ""),  # the adjective could matter
        ("пылесос dyson", ""),  # no model to stand for the vacuum cleaner
        ("sony a6400", ""),
    ],
)
def test_model_only(title, model):
    assert model_only(title) == model
