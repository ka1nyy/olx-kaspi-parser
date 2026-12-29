"""Words that narrow a vague search: «объектив canon» costs anything, «объектив canon rf» does not.

A word is worth suggesting when several sellers use it, several do not, and the prices of those
who use it are much closer together than all the prices of the search.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import median

from .models import Usual
from .pricing import Offer
from .sellers import sellers
from .specs import COLORS
from .traits import naming
from .words import stem, words

_FEWEST = 4  # sellers with the word, and sellers without it
_TIGHTER = 0.6  # the spread of the prices with the word, relative to the spread of all
_MOST = 5
_MAD = 1.4826  # median absolute deviation times this is the standard deviation of a normal
_GENERIC = frozenset(
    stem(word)
    for word in (
        "смарт smart оригинал оригинальный original доставка гарантия комплект почти"
    ).split()
)
_SHORTEST = 4  # letters of a Russian word; shorter ones are units and prepositions: «кг», «для»


@dataclass(frozen=True, slots=True)
class Narrower:
    word: str  # as sellers write it
    price: int  # what the offers with it usually ask
    sellers: int


def narrowers(
    offers: Sequence[Offer], usual: Mapping[str, Usual], asked: Sequence[str]
) -> list[Narrower]:
    """Up to five words, not among the `asked` ones, that leave prices close together, the best
    first; none when the prices of the search do not differ much."""
    known = [offer for offer in offers if offer.priced and offer.listing.uid in usual]
    if 2 * sum(usual[offer.listing.uid].vague for offer in known) <= len(known):
        return []
    groups = sellers([offer.listing for offer in known])
    by_word: dict[str, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    everything: dict[int, list[float]] = defaultdict(list)
    for group, offer in zip(groups, known, strict=True):
        everything[group].append(offer.log)
        for word in naming(offer.listing.title) - _GENERIC - {stem(word) for word in asked}:
            by_word[word][group].append(offer.log)
    whole = _spread(everything)
    found = []
    for word, logs in by_word.items():
        if min(len(logs), len(everything) - len(logs)) < _FEWEST or not _telling(word):
            continue
        spread = _spread(logs)
        if spread < _TIGHTER * whole and not _colour(written := _written(word, known)):
            price = round(math.exp(median(median(each) for each in logs.values())))
            found.append((spread, Narrower(written, price, len(logs))))
    return [narrower for _, narrower in sorted(found, key=lambda pair: pair[0])[:_MOST]]


def _spread(by_seller: Mapping[int, list[float]]) -> float:
    """Robust standard deviation of the prices, one per seller."""
    logs = [median(each) for each in by_seller.values()]
    middle = median(logs)
    return _MAD * median(abs(log - middle) for log in logs)


def _telling(word: str) -> bool:
    """Not a unit, a preposition or a lone digit; model letters such as «rf» stay."""
    if word[0].isdigit():
        return len(word) > 1
    return word.isascii() or len(word) >= _SHORTEST


def _colour(word: str) -> bool:
    return any(pattern.fullmatch(word) for _, pattern in COLORS)


def _written(stemmed: str, offers: Sequence[Offer]) -> str:
    """The most common spelling of a word in the titles: «раскладной», not «раскладн»."""
    spellings = Counter(
        word for offer in offers for word in words(offer.listing.title) if stem(word) == stemmed
    )
    return spellings.most_common(1)[0][0]
