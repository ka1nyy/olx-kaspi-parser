"""Which offers come from one seller.

A shop posts the same thing ten times under different titles and in different cities. Counted
separately, its offers would decide what the thing "usually" costs.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from itertools import pairwise

from .identity import advert_keys
from .models import Listing
from .words import words

_OPENING = 190  # characters of a description that a search card certainly shows
_ENOUGH = 6  # word pairs; shorter descriptions repeat by chance
_ALIKE = 0.5  # share of common word pairs


def sellers(listings: Sequence[Listing]) -> list[int]:
    """A number for every listing, the same for those of one seller."""
    numbers: list[int] = []
    seen: dict[Hashable, int] = {}
    openings = [_opening(listing) for listing in listings]
    for i, listing in enumerate(listings):
        keys = advert_keys(listing)
        if listing.seller_key:
            keys.append((listing.source, listing.seller_key))
        number = next((seen[key] for key in keys if key in seen), None)
        if number is None:
            alike = (n for n, other in enumerate(openings[:i]) if _near_copy(openings[i], other))
            number = numbers[first] if (first := next(alike, None)) is not None else i
        for key in keys:
            seen.setdefault(key, number)
        numbers.append(number)
    return numbers


def _opening(listing: Listing) -> frozenset[tuple[str, str]]:
    text = words(listing.description[:_OPENING])
    return frozenset(pairwise(text))


def _near_copy(first: frozenset[tuple[str, str]], second: frozenset[tuple[str, str]]) -> bool:
    if min(len(first), len(second)) < _ENOUGH:
        return False
    return len(first & second) >= _ALIKE * len(first | second)
