from dataclasses import replace

import pytest

from olx_kaspi_parser.matching import assess
from olx_kaspi_parser.models import Criterion, Fact, SearchPlan, Usual
from olx_kaspi_parser.reading import read
from olx_kaspi_parser.scoring import another_thing, score

USUAL = Usual(price=400_000, low=340_000, high=470_000, sellers=9)
VAGUE = Usual(price=100_000, low=40_000, high=250_000, sellers=9)


@pytest.fixture
def rate(make_listing):
    def factory(usual=USUAL, criteria=(), **fields):
        listing = make_listing(**fields)
        plan = SearchPlan(title="macbook air m2", max_price=450_000, criteria=list(criteria))
        return score(listing, assess(plan, listing, read(listing)), usual)

    return factory


def points(score):
    return {part.name: part.earned for part in score.parts}


def test_the_usual_price_earns_half_of_the_points(rate):
    assert points(rate(price=400_000))["price"] == 3
    assert points(rate(price=340_000))["price"] == pytest.approx(5, abs=0.1)
    assert points(rate(price=449_000))["price"] < 2


def test_an_unlikely_bargain_is_capped_and_flagged(rate):
    result = rate(price=200_000)
    assert result.value == 5 and result.flags == ("suspiciously_cheap",)


def test_vague_prices_earn_less_and_raise_no_suspicion(rate):
    result = rate(usual=VAGUE, price=45_000)
    assert points(result)["price"] <= 2 and not result.flags


def test_where_prices_are_vague_the_condition_and_any_difference_count(rate):
    new = replace(VAGUE, reasons=(("new", 0.15),))
    broken = replace(VAGUE, reasons=(("cracked", -0.15), ("storage", 0.3)))
    assert points(rate(usual=new))["condition"] > 1.5
    assert points(rate(usual=broken))["condition"] < 0.5
    assert rate(usual=VAGUE, price=50_000).value > rate(usual=VAGUE, price=70_000).value


def test_a_probable_copy_earns_nothing_for_its_price(rate):
    assert points(rate(usual=replace(USUAL, original=900_000), price=300_000))["price"] == 0


def test_originals_too_few_to_compare_are_scored_as_unknown(rate):
    few = Usual(price=900_000, low=900_000, high=900_000, sellers=2, few=True)
    result = rate(usual=few, price=300_000)
    assert points(result)["price"] == 2 and not result.flags


def test_without_a_usual_price_or_a_price(rate):
    assert points(rate(usual=None))["price"] == 2
    unpriced = rate(price=None)
    assert points(unpriced)["price"] == 0 and unpriced.flags == ("no_price",)


def test_what_does_not_fit_scores_zero(rate):
    assert rate(price=500_000).value == 0
    assert rate(title="Чехол для MacBook Air M2").value == 0


def test_an_unknown_requirement_costs_points_but_does_not_reject(rate):
    battery = Criterion(field="battery", op="gte", value=85.0, label="батарея от 85%")
    unknown, good = rate(criteria=[battery]), rate(criteria=[battery], description="АКБ 90%")
    bad = rate(criteria=[battery], description="АКБ 70%")
    assert bad.value == 0 < unknown.value < good.value


def test_five_times_cheaper_is_another_thing(make_listing):
    assert another_thing(make_listing(price=30_000), USUAL)
    assert not another_thing(make_listing(price=200_000), USUAL)
    assert not another_thing(make_listing(price=15_000), VAGUE)
    assert not another_thing(make_listing(price=None), USUAL)


@pytest.mark.parametrize(
    ("op", "value", "actual", "state"),
    [
        ("gte", 16.0, 16.0, "pass"),
        ("gte", 16.0, 8.0, "fail"),
        ("lte", 200.0, 143.0, "pass"),
        ("eq", True, False, "fail"),
        ("eq", "new", "new", "pass"),
        ("eq", True, None, "unknown"),
    ],
)
def test_criteria(make_listing, op, value, actual, state):
    criterion = Criterion(field="thing", op=op, value=value, label="x")
    listing = make_listing()
    facts = read(listing) | ({} if actual is None else {"thing": Fact(actual)})
    checks = assess(SearchPlan(title="macbook", criteria=[criterion]), listing, facts).checks
    assert checks[-1].state == state


@pytest.mark.parametrize("brand", ["самсунг", "samsung"])
def test_an_excluded_brand_is_recognized_in_either_alphabet(make_listing, brand):
    listing = make_listing(title="Телефон Samsung A54")
    plan = SearchPlan(title="телефон", exclude=[brand])
    assert assess(plan, listing, read(listing)).verdict == "reject"
