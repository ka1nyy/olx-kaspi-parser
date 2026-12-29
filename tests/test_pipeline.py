"""Whole scans against an invented marketplace."""

from __future__ import annotations

from dataclasses import replace

import pytest

from olx_kaspi_parser.models import Listing
from olx_kaspi_parser.pipeline import Scanner, ScanReport
from olx_kaspi_parser.request import parse_request
from olx_kaspi_parser.sources import Blocked, Gone, Page, RateLimited, SourceError

PLAN = parse_request("macbook air m2 до 450 тыс").plans[0].on(["kaspi"])


class FakeSource:
    """Serves the listings in pages of `page_size`; `fail` is raised by every search."""

    def __init__(self, listings=(), *, fail: Exception | None = None, page_size: int = 100) -> None:
        self.listings = list(listings)
        self.fail = fail
        self.page_size = page_size
        self.searches: list[tuple[str, int, str]] = []
        self.details: list[str] = []
        self.detail_error: Exception | None = None

    def search(self, query: str, page: int, city: str) -> Page:
        self.searches.append((query, page, city))
        if self.fail:
            raise self.fail
        end = page * self.page_size
        return Page(self.listings[end - self.page_size : end], has_next=end < len(self.listings))

    def detail(self, listing: Listing) -> Listing:
        self.details.append(listing.uid)
        if self.detail_error:
            raise self.detail_error
        full = f"{listing.description} Батарея 91%, без ремонта."
        return replace(listing, description=full, detail_complete=True)


def scan(store, source, *, plan=PLAN, saved=(), **options):
    return Scanner(store, {"kaspi": source}, **options).scan(plan, saved)


@pytest.fixture
def ad(make_listing):
    def factory(price=400_000, **fields):
        return make_listing(price=price, source="kaspi", **fields)

    return factory


def test_the_cheapest_of_the_same_item_comes_first(store, ad):
    cheap = ad(320_000)
    others = [ad(price) for price in (380_000, 390_000, 400_000, 410_000, 420_000)]
    best = scan(store, FakeSource([*others, cheap])).suitable[0]
    assert best.listing == cheap
    assert best.usual.sellers == 5 and best.usual.price == pytest.approx(400_000, rel=0.03)


def test_offers_over_the_budget_tell_the_price_but_are_not_shown(store, ad):
    cheap = ad(400_000)
    over_budget = [ad(500_000 + n * 1_000) for n in range(5)]
    noise = [
        ad(3_000, title="Чехол для MacBook Air M2"),
        ad(501_500, title="Куплю MacBook Air M2"),
        ad(900_000, title="MacBook Pro M2"),
        ad(5_000, title="MacBook Air M2 2022"),
    ]
    report = scan(store, FakeSource([cheap, *over_budget, *noise]))
    assert [e.listing for e in report.suitable] == [cheap]
    assert report.suitable[0].usual.price == pytest.approx(502_000, rel=0.03)


def test_an_unclear_title_ranks_below_a_clear_one(store, ad):
    clear, unclear = ad(), ad(title="MacBook Air")
    report = scan(store, FakeSource([unclear, clear]))
    assert [e.listing for e in report.suitable] == [clear, unclear]


def test_an_advert_posted_twice_is_shown_once(store, ad):
    text = "Продаю свой ноутбук, пользовался аккуратно, всегда лежал дома в чехле"
    twice = [ad(description=text), ad(description=text)]
    report = scan(store, FakeSource(twice))
    assert len(report.evaluations) == 2 and len(report.suitable) == 1


def test_offers_of_the_last_weeks_help_to_tell_the_price(store, ad):
    scan(store, FakeSource([ad(400_000 + n * 2_000) for n in range(6)]))
    report = scan(store, FakeSource([ad(300_000)]))
    assert len(report.evaluations) == 1
    assert report.evaluations[0].usual.sellers == 6


# -- reading a site ---------------------------------------------------------------------------


def test_reads_pages_until_the_last_one(store, ad):
    source = FakeSource([ad() for _ in range(5)], page_size=2)
    plan = PLAN.model_copy(update={"city": "Астана"})
    assert len(scan(store, source, plan=plan, pages=5).evaluations) == 5
    assert source.searches == [("macbook air m2", page, "Астана") for page in (1, 2, 3)]
    scan(store, source, pages=1)
    assert len(source.searches) == 4


@pytest.mark.parametrize("stop", [Blocked("kaspi", "HTTP 403"), RateLimited("kaspi", 600)])
def test_a_site_that_says_stop_gets_no_further_requests(store, ad, stop):
    source = FakeSource([ad()], fail=stop)
    report = scan(store, source)
    assert len(source.searches) == 1
    assert report.blocked == {"kaspi"} and report.errors == [str(stop)]


def test_a_failed_page_keeps_what_was_read(store):
    report = scan(store, FakeSource(fail=SourceError("kaspi", "HTTP 500")))
    assert report.errors == ["Kaspi: HTTP 500"] and not report.blocked


def test_a_search_without_results_is_not_an_error(store):
    assert scan(store, FakeSource(fail=Gone("kaspi", "page not found"))).errors == []


class NamedSource(FakeSource):
    """Finds something only by the given phrase, as sites do with long requests."""

    def __init__(self, phrase, listings):
        super().__init__(listings)
        self.phrase = phrase

    def search(self, query, page, city):
        found = super().search(query, page, city)
        return found if query == self.phrase else Page([], has_next=False)


def test_a_phrase_without_results_is_shortened(store, ad):
    plan = parse_request("зимние шины 205/55 r16").plans[0].on(["kaspi"])
    fitting = ad(title="Зимние шины 205/55 R16")
    other_size = ad(title="Зимние шины 195/65 R15")
    source = NamedSource("зимние шины", [fitting, other_size])
    report = scan(store, source, plan=plan)
    assert [query for query, *_ in source.searches] == ["зимние шины 205/55 r16", "зимние шины"]
    assert "поискал «зимние шины»" in report.notes[0]
    assert [e.listing for e in report.suitable] == [fitting]


class EveryWordSource(FakeSource):
    """Finds an advert only when its title has every word of the search, as Kaspi does."""

    def search(self, query, page, city):
        self.searches.append((query, page, city))
        wanted = set(query.split())
        return Page(
            [item for item in self.listings if wanted <= set(item.title.lower().split())],
            has_next=False,
        )


def test_a_search_that_finds_little_also_asks_for_the_model_alone(store, ad):
    plan = parse_request("фотоаппарат sony a6400").plans[0].on(["kaspi"])
    named = ad(title="Фотоаппарат Sony a6400", price=330_000)
    bare = ad(title="Sony a6400 kit", price=340_000)
    lens = ad(title="Объектив для Sony a6400", price=90_000)
    source = EveryWordSource([named, bare, lens])
    report = scan(store, source, plan=plan)
    assert [query for query, *_ in source.searches] == ["фотоаппарат sony a6400", "sony a6400"]
    assert len(report.evaluations) == 3  # the advert found twice counts once
    assert {e.listing.uid for e in report.suitable} == {named.uid, bare.uid}
    assert report.notes == [
        "Kaspi: по словам «фотоаппарат sony a6400» нашлось мало, поискал и «sony a6400»: ещё 2"
    ]


def test_a_search_that_finds_enough_is_not_repeated(store, ad):
    plan = parse_request("фотоаппарат sony a6400").plans[0].on(["kaspi"])
    source = EveryWordSource([ad(title="Фотоаппарат Sony a6400") for _ in range(12)])
    scan(store, source, plan=plan)
    assert [query for query, *_ in source.searches] == ["фотоаппарат sony a6400"]


def test_a_failed_search_is_not_repeated_in_other_words(store):
    plan = parse_request("зимние шины 205/55 r16").plans[0].on(["kaspi"])
    source = FakeSource(fail=SourceError("kaspi", "HTTP 500"))
    assert scan(store, source, plan=plan).notes == [] and len(source.searches) == 1


def test_two_searches_become_one_report(store, ad):
    plans = [plan.on(["kaspi"]) for plan in parse_request("iphone 13 или 14").plans]
    thirteen, fourteen = ad(title="iPhone 13"), ad(title="iPhone 14")
    source = FakeSource([thirteen, fourteen])
    report = ScanReport.merged(scan(store, source, plan=plan) for plan in plans)
    assert {e.listing.uid for e in report.suitable} == {thirteen.uid, fourteen.uid}
    assert len(report.evaluations) == 2


def test_saved_listings_are_ranked_without_requests(store, ad):
    source = FakeSource()
    plan = PLAN.model_copy(update={"sources": []})
    report = scan(store, source, plan=plan, saved=[ad(detail_complete=False)])
    assert len(report.suitable) == 1
    assert source.searches == source.details == []


# -- full pages -------------------------------------------------------------------------------


def test_only_the_best_offers_are_opened(store, ad):
    ads = [ad(300_000 + n * 10_000, detail_complete=False) for n in range(6)]
    unfit = ad(300_000, title="Чехол для MacBook Air M2", detail_complete=False)
    source = FakeSource([*ads, unfit])
    report = scan(store, source, details=2)
    assert source.details == [ads[0].uid, ads[1].uid]
    assert report.suitable[0].facts["battery"].value == 91


def test_a_page_is_opened_again_only_when_the_card_changes(store, ad):
    card = ad(description="Продам", detail_complete=False)
    source = FakeSource([card])
    scan(store, source)
    report = scan(store, source)
    assert len(source.details) == 1 and "91%" in report.evaluations[0].listing.description
    source.listings = [replace(card, price=390_000)]
    scan(store, source)
    assert len(source.details) == 2


def test_removed_listings_are_dropped(store, ad):
    source = FakeSource([ad(detail_complete=False)])
    source.detail_error = Gone("kaspi", "page not found")
    assert scan(store, source).evaluations == [] and store.recent() == []


def test_opening_stops_when_the_site_blocks(store, ad):
    source = FakeSource([ad(detail_complete=False) for _ in range(3)])
    source.detail_error = Blocked("kaspi", "HTTP 403")
    report = scan(store, source)
    assert len(source.details) == 1 and len(report.evaluations) == 3
