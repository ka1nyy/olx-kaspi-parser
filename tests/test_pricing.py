"""The usual price, on invented samples where the right answer is known."""

import random
from dataclasses import replace

import pytest

from olx_kaspi_parser.pricing import MIN_SELLERS, Offer, usual_prices
from olx_kaspi_parser.reading import read
from olx_kaspi_parser.words import stem, words


@pytest.fixture
def offers(make_listing):
    def factory(*prices, **fields):
        listings = [make_listing(title="iPhone 13", price=price, **fields) for price in prices]
        return [Offer(listing, read(listing)) for listing in listings]

    return factory


def usual(offers, target):
    return usual_prices(offers).get(target.listing.uid)


def test_a_few_sellers_are_not_enough(offers):
    assert usual_prices(offers(*[200_000] * (MIN_SELLERS - 1))) == {}
    assert len(usual_prices(offers(*[200_000] * MIN_SELLERS))) == MIN_SELLERS


def test_an_offer_does_not_support_its_own_price(offers):
    sample = offers(190_000, 200_000, 205_000, 210_000, 195_000, 100_000)
    target = sample[-1]
    before = usual(sample, target)
    target.listing = replace(target.listing, price=150_000)
    after = usual(sample, target)
    assert before.sellers == after.sellers == 5
    assert before.price == pytest.approx(200_000, rel=0.05)
    assert after.price == pytest.approx(before.price, rel=0.05)


def test_a_seller_with_many_offers_counts_once(offers):
    honest = offers(200_000, 200_000, 205_000, 195_000, 200_000)
    shop = offers(*[400_000] * 12, seller_key="shop")
    estimate = usual([*honest, *shop], honest[0])
    assert estimate.sellers == 5
    assert estimate.price < 250_000


def test_a_shop_that_rewords_its_adverts_counts_once(offers, make_listing):
    honest = offers(200_000, 200_000, 205_000, 195_000, 200_000)
    shop = [
        make_listing(
            title=f"iPhone 13 {colour}",
            price=400_000 + n * 5_000,
            description=f"Цвет {colour}. Магазин техники в центре города, гарантия двенадцать "
            "месяцев, доставка по городу бесплатно, рассрочка без переплат, звоните.",
        )
        for n, colour in enumerate(("синий", "белый", "черный", "розовый", "зеленый", "красный"))
    ]
    estimate = usual([*honest, *(Offer(listing, read(listing)) for listing in shop)], honest[0])
    assert estimate.sellers == 5
    assert estimate.price < 250_000


def test_more_memory_costs_more(offers, make_listing):
    def phone(memory, price):
        listing = make_listing(title=f"iPhone 13 {memory} гб", price=price)
        return Offer(listing, read(listing))

    sample = [phone(128, 180_000 + n * 2_000) for n in range(6)]
    sample += [phone(512, 260_000 + n * 2_000) for n in range(6)]
    prices = usual_prices(sample)
    small, large = prices[sample[0].listing.uid], prices[sample[-1].listing.uid]
    assert small.price == pytest.approx(185_000, rel=0.08)
    assert large.price == pytest.approx(265_000, rel=0.08)


def test_a_broken_one_is_usually_cheaper(offers):
    sample = offers(*[200_000 + n * 3_000 for n in range(6)])
    broken = offers(None, description="На запчасти")[0]
    whole = offers(None)[0]
    prices = usual_prices([*sample, broken, whole])
    assert prices[broken.listing.uid].price < 0.7 * prices[whole.listing.uid].price


def test_placeholder_prices_change_nothing(offers):
    sample = offers(*[200_000 + n * 3_000 for n in range(6)])
    target = sample[0]
    clean = usual(sample, target).price
    assert usual([*sample, *offers(1, None)], target).price == clean
    assert usual([*sample, *offers(2_000)], target).price == pytest.approx(clean, rel=0.1)


def test_the_range_covers_about_two_thirds_of_the_prices(offers):
    noise = random.Random(1)
    sample = offers(*[round(200_000 * noise.lognormvariate(0, 0.35)) for _ in range(90)])
    prices = usual_prices(sample)
    inside = sum(
        prices[o.listing.uid].low <= o.listing.price <= prices[o.listing.uid].high for o in sample
    )
    assert 0.55 <= inside / len(sample) <= 0.8


def test_prices_all_over_the_place_are_called_vague(offers):
    close = offers(*[200_000 + n * 3_000 for n in range(12)])
    scattered = offers(*[30_000 * 1.3**n for n in range(12)])
    assert not usual(close, close[0]).vague
    assert usual(scattered, scattered[0]).vague


def test_a_search_is_vague_as_a_whole(offers):
    # The cheapest and the dearest have slightly narrower ranges than the middle ones.
    sample = offers(*[round(30_000 * 1.145**n) for n in range(12)])
    prices = usual_prices(sample)
    assert sum(usual.spread > 0.55 for usual in prices.values()) < len(sample)
    assert all(usual.vague for usual in prices.values())
    # Here a third of the ranges are as wide, yet most are not.
    sample = offers(*[round(30_000 * 1.135**n) for n in range(12)])
    prices = usual_prices(sample)
    assert any(usual.spread > 0.55 for usual in prices.values())
    assert not any(usual.vague for usual in prices.values())


def test_copies_of_a_branded_thing_are_priced_apart(make_listing):
    def earbuds(price):
        listing = make_listing(title="AirPods Pro 2", price=price)
        return Offer(listing, read(listing))

    copies = [earbuds(price) for price in (14_000, 16_000, 18_000, 19_000, 21_000, 23_000)]
    originals = [earbuds(price) for price in (62_000, 66_000, 70_000, 72_000, 75_000, 80_000)]
    prices = usual_prices([*copies, *originals])
    copy, original = prices[copies[0].listing.uid], prices[originals[0].listing.uid]
    assert copy.original == pytest.approx(71_000, rel=0.05) and copy.price < 25_000
    assert original.original is None and original.price == pytest.approx(70_000, rel=0.1)
    assert not original.few


def test_originals_too_few_to_estimate_are_marked_with_what_copies_cite(make_listing):
    def earbuds(price):
        listing = make_listing(title="AirPods Pro 2", price=price)
        return Offer(listing, read(listing))

    copies = [earbuds(price) for price in (14_000, 16_000, 18_000, 19_000, 21_000, 23_000)]
    originals = [earbuds(price) for price in (66_000, 72_000, 80_000)]
    prices = usual_prices([*copies, *originals])
    copy, original = prices[copies[0].listing.uid], prices[originals[0].listing.uid]
    assert original.few and original.sellers == 3
    assert original.price == copy.original == 72_000
    assert original.discount(60_000) is None


@pytest.mark.parametrize(
    ("title", "prices"),
    [
        ("AirPods Pro 2", [round(15_000 * 1.12**n) for n in range(20)]),  # no gap between them
        ("Чайник", [15_000] * 6 + [70_000] * 6),  # not a brand that is copied
    ],
)
def test_without_two_groups_of_a_brand_nothing_is_a_copy(make_listing, title, prices):
    sample = [make_listing(title=title, price=price) for price in prices]
    found = usual_prices([Offer(listing, read(listing)) for listing in sample])
    assert not any(usual.original for usual in found.values())


def test_the_reasons_add_up_to_the_estimate(make_listing):
    def phone(title, price):
        listing = make_listing(title=title, price=price)
        return Offer(listing, read(listing))

    sample = [phone("iPhone 13 128 гб", 180_000 + n * 3_000) for n in range(6)]
    sample += [phone("iPhone 13 512 гб, разбит экран", 150_000 + n * 3_000) for n in range(6)]
    estimate = usual_prices(sample)[sample[-1].listing.uid]
    reasons = dict(estimate.reasons)
    assert reasons["storage"] > 0 > reasons["screen_broken"]
    assert estimate.base * (1 + sum(reasons.values())) == pytest.approx(estimate.price, rel=0.01)


def test_only_words_that_several_sellers_add_are_reasons(make_listing):
    def phone(title, price):
        listing = make_listing(title=title, price=price)
        return Offer(listing, read(listing))

    sample = [phone("iPhone 13", 200_000 + n * 2_000) for n in range(4)]
    sample += [phone("Смартфон 13", 170_000 + n * 2_000) for n in range(3)]
    sample += [phone("iPhone 13 Midnight", 240_000 + n * 2_000) for n in range(4)]
    sample += [phone("iPhone 13 с чехлом", 290_000 + n * 2_000) for n in range(2)]
    told = {
        name
        for usual in usual_prices(sample, words("iphone 13")).values()
        for name, _ in usual.reasons
    }
    assert "word:midnight" in told
    assert "word:" + stem("чехлом") not in told  # two sellers cannot vouch for a share
    assert "word:iphone" not in told  # every offer is an iPhone 13, whatever its title says
    assert "word:iphone" in {
        name for usual in usual_prices(sample).values() for name, _ in usual.reasons
    }
