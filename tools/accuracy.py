"""How close the usual price comes to real asking prices, on adverts the program has saved.

    uv run python tools/accuracy.py "iphone 13" "диван угловой" "ps5"

Run a few searches first: the adverts come from the program's own database (PARSER_DB or the
default one). Every advert is estimated from the other sellers only, as on a card, and the
table compares that estimate with what the advert actually asks.
"""

from __future__ import annotations

import math
import sys
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from statistics import fmean, median

from olx_kaspi_parser.config import Settings
from olx_kaspi_parser.identity import item, same_item
from olx_kaspi_parser.models import Listing, Usual
from olx_kaspi_parser.pricing import Offer, usual_prices
from olx_kaspi_parser.reading import read
from olx_kaspi_parser.sellers import sellers
from olx_kaspi_parser.store import Store
from olx_kaspi_parser.traits import naming
from olx_kaspi_parser.words import words

_ENOUGH = 12  # sellers; with fewer, one search tells little about the method
_SAME = ("storage_gb", "ram_gb", "gpu", "condition")  # facts two adverts of one thing share


@dataclass(frozen=True, slots=True)
class _Search:
    phrase: str
    misses: list[float]  # |log of the estimate - log of the asking price|
    plain: list[float]  # the same for the median price of the other sellers
    inside: list[bool]  # the asking price is within the range
    vague: bool
    twins: list[float]  # |log difference| of two sellers of the same model


def main(phrases: Sequence[str]) -> None:
    store = Store(Settings.from_env().db_path)
    listings = store.recent()
    store.close()
    found = [search for phrase in phrases if (search := _measure(phrase, listings))]
    print("| Search | Adverts | Half within | 80% within | Inside the range | Median instead | |")
    print("|---|---|---|---|---|---|---|")
    for search in sorted(found, key=lambda s: median(s.misses)):
        print(_row(search.phrase, [search], "called vague" if search.vague else ""))
    for vague in (False, True):
        group = [search for search in found if search.vague is vague]
        if group:
            print(_row(f"All {len(group)} searches, {'vague' if vague else 'clear'}", group, ""))
    twins = [twin for search in found if not search.vague for twin in search.twins]
    if twins:
        typical = math.expm1(median(twins))
        print(f"\nTwo sellers of the same model ({len(twins)} pairs in clear searches) differ by")
        print(f"{typical:.0%} in half of the cases. Even a perfect estimate would then miss by")
        print(f"about {math.expm1(median(twins) / 2**0.5):.0%} in half of the cases.")


def _measure(phrase: str, listings: Sequence[Listing]) -> _Search | None:
    wanted, asked = item(phrase), words(phrase)
    offers = [
        Offer(listing, facts)
        for listing in listings
        if same_item(wanted, listing)
        if (facts := read(listing, asked))["kind"].value == "item"
    ]
    usual = usual_prices(offers, asked)
    known = [
        offer
        for offer in offers
        if offer.priced and offer.listing.uid in usual and not usual[offer.listing.uid].few
    ]
    groups = sellers([offer.listing for offer in known])
    if len(set(groups)) < _ENOUGH:
        return None
    estimates = [usual[offer.listing.uid] for offer in known]
    pairs = list(zip(known, estimates, strict=True))
    return _Search(
        phrase,
        [abs(math.log(u.price) - offer.log) for offer, u in pairs],
        [abs(_others(known, groups, i) - offer.log) for i, offer in enumerate(known)],
        [u.low <= (offer.listing.price or 0) <= u.high for offer, u in pairs],
        2 * sum(u.vague for u in estimates) > len(estimates),
        _twins(known, groups, estimates) if wanted.model else [],
    )


def _others(offers: Sequence[Offer], groups: Sequence[int], position: int) -> float:
    """The median log price of the other sellers, each counted once, as the model counts them."""
    by_seller: dict[int, list[float]] = defaultdict(list)
    for offer, group in zip(offers, groups, strict=True):
        if group != groups[position]:
            by_seller[group].append(offer.log)
    return median(median(logs) for logs in by_seller.values())


def _twins(offers: Sequence[Offer], groups: Sequence[int], usual: Sequence[Usual]) -> list[float]:
    """Price differences of adverts by different sellers with the same title words, memory,
    graphics card and condition."""

    def key(offer: Offer) -> tuple[object, ...]:
        facts = offer.facts
        stated = tuple(facts[name].value if name in facts else None for name in _SAME)
        return frozenset(naming(offer.listing.title)), *stated

    keys = [key(offer) for offer in offers]
    return [
        abs(offers[i].log - offers[j].log)
        for i, j in combinations(range(len(offers)), 2)
        if groups[i] != groups[j] and keys[i] == keys[j] and keys[i][0]
        if usual[i].original == usual[j].original
    ]


def _row(name: str, searches: Sequence[_Search], note: str) -> str:
    misses = sorted(miss for search in searches for miss in search.misses)
    plain = median(miss for search in searches for miss in search.plain)
    inside = fmean(flag for search in searches for flag in search.inside)
    eighty = misses[int(0.8 * len(misses))]
    return (
        f"| {name} | {len(misses)} | {math.expm1(median(misses)):.0%} | "
        f"{math.expm1(eighty):.0%} | {inside:.0%} | {math.expm1(plain):.0%} | {note} |"
    )


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
