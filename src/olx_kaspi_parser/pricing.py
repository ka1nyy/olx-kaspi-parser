"""What such a thing usually costs, estimated from the asking prices of the same item.

A plain median mixes a 64 GB phone with a cracked screen and a sealed one with 512 GB. Here the
logarithm of the price is explained by the memory, battery, condition, the seller's remarks and
the words of the title, and the estimate for an offer is what those say about it. An offer never
supports its own estimate: neither it nor other offers of the same seller count.

These are asking prices, not sale prices.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from statistics import median

from .copies import FEWEST, copies_below
from .models import Facts, Listing, Usual
from .regression import Prediction, Regression, Setting
from .sellers import sellers
from .traits import LEVEL, WORD, Traits, naming, priors, traits

MIN_SELLERS = 5
_MIN_PRICE = 500  # tenge; below it is a placeholder
_INSIDE = 2 / 3  # share of prices that a range should cover
_DOUBT = 8.0  # how many offers the expected width of the range is worth
_SETTINGS = (Setting(0.12, 0.8), Setting(0.20, 1.0), Setting(0.35, 1.5), Setting(0.60, 2.5))
_NOTICEABLE = 0.005  # share of the base price below which a reason is not worth telling
_VOUCH = 3  # sellers who must use a title word before its share of the price is told


@dataclass(slots=True)
class Offer:
    listing: Listing
    facts: Facts

    @property
    def priced(self) -> bool:
        return self.listing.price is not None and self.listing.price >= _MIN_PRICE

    @property
    def log(self) -> float:
        return math.log(self.listing.price or 1)


def usual_prices(offers: Sequence[Offer], asked: Sequence[str] = ()) -> dict[str, Usual]:
    """The usual price of every offer, by uid. All offers must be of the item searched for, in
    the words `asked`.

    When a branded thing is sold both as originals and as copies, each offer is compared within
    its own price group, and the cheaper group is marked with what the originals ask. When the
    originals are too few for an estimate, they are marked with the same figure.
    """
    known = [offer for offer in offers if offer.priced]
    groups = sellers([offer.listing for offer in known])
    if len(set(groups)) < MIN_SELLERS:
        return {}
    cut = copies_below([o.listing.title for o in known], [o.log for o in known], groups)
    copies = {offer.listing.uid for offer in known if offer.log < cut}
    if not copies:
        return _estimates(offers, MIN_SELLERS, asked)
    originals = [offer for offer in offers if offer.listing.uid not in copies]
    priced = [offer.listing for offer in originals if offer.priced]
    dear = round(median(listing.price or 0 for listing in priced))
    copied = _estimates([offer for offer in known if offer.listing.uid in copies], FEWEST, asked)
    estimated = _estimates(originals, MIN_SELLERS, asked) or {
        offer.listing.uid: Usual(dear, dear, dear, len(set(sellers(priced))), few=True)
        for offer in originals
    }
    return estimated | {uid: replace(usual, original=dear) for uid, usual in copied.items()}


def _estimates(offers: Sequence[Offer], fewest: int, asked: Sequence[str]) -> dict[str, Usual]:
    known = [i for i, offer in enumerate(offers) if offer.priced]
    groups = sellers([offers[i].listing for i in known])
    others = len(set(groups))
    if others < fewest:
        return {}
    logs = [offers[i].log for i in known]
    rows = traits([(offer.listing, offer.facts) for offer in offers])
    model = Regression(
        [rows[i] for i in known], logs, groups, priors(rows, median(logs)), _SETTINGS
    )
    unseen = {i: model.without_own_group(n) for n, i in enumerate(known)}
    scale = _calibration(logs, list(unseen.values()))
    searched = frozenset(WORD + word for word in naming(" ".join(asked)))
    untold = _rare_words(rows, [rows[i] for i in known], groups)
    estimates = {
        offer.listing.uid: _usual(
            unseen.get(i) or model.predict(rows[i]), scale, others - (i in unseen), searched, untold
        )
        for i, offer in enumerate(offers)
    }
    vague = 2 * sum(usual.vague for usual in estimates.values()) > len(estimates)
    return {uid: replace(usual, search_vague=vague) for uid, usual in estimates.items()}


def _rare_words(
    rows: Sequence[Traits], priced: Sequence[Traits], groups: Sequence[int]
) -> frozenset[str]:
    """Title words of fewer than `_VOUCH` sellers. The model may use them, but a share of the price
    that rests on one or two adverts («чехлом +30%») would be read as a fact."""
    users: dict[str, set[int]] = defaultdict(set)
    for row, group in zip(priced, groups, strict=True):
        for name in row:
            users[name].add(group)
    return frozenset(
        name for row in rows for name in row if name.startswith(WORD) and len(users[name]) < _VOUCH
    )


def _usual(
    prediction: Prediction,
    scale: float,
    sellers: int,
    searched: frozenset[str],
    untold: frozenset[str],
) -> Usual:
    """`searched` are the title words of the search. The model keeps them, since leaving them
    out made its estimates worse, but «rtx4060 −9%» in an rtx 4060 search explains nothing:
    they count as a part of the thing with nothing notable."""
    spread = prediction.spread * scale
    base = sum(e for name, e in prediction.effects.items() if name == LEVEL or name in searched)
    effects = {
        name: e for name, e in prediction.effects.items() if name != LEVEL and name not in searched
    }
    return Usual(
        price=round(math.exp(prediction.level)),
        low=round(math.exp(prediction.level - spread)),
        high=round(math.exp(prediction.level + spread)),
        sellers=sellers,
        base=round(math.exp(base)),
        reasons=_reasons(effects, untold),
    )


def _reasons(effects: dict[str, float], untold: frozenset[str]) -> tuple[tuple[str, float], ...]:
    """What each trait adds to the base price, as shares of it that add up to the estimate.

    Effects multiply, so the change is shared out in proportion to their logarithms, scaled by
    the logarithmic mean of the two prices (LMDI): exact, and independent of their order. The
    shares too small to tell, or of the `untold` traits, are left for the card's «остальное».
    """
    change = sum(effects.values())
    scale = math.expm1(change) / change if change else 1.0
    shares = [(name, scale * effect) for name, effect in effects.items()]
    noticeable = [
        (name, share) for name, share in shares if abs(share) >= _NOTICEABLE and name not in untold
    ]
    return tuple(sorted(noticeable, key=lambda pair: -abs(pair[1])))


def _calibration(logs: Sequence[float], predictions: Sequence[Prediction]) -> float:
    """How much wider the ranges must be for two thirds of the actual prices to fall inside.

    Offers were predicted from the others, so the misses are real. Different models sold under
    one name ("кофемашина delonghi") miss far more than the regression itself expects.
    """
    misses = sorted(abs(log - p.level) / p.spread for log, p in zip(logs, predictions, strict=True))
    typical = misses[min(len(misses) - 1, round(_INSIDE * len(misses)))]
    weight = len(misses) / (len(misses) + _DOUBT)
    return float(max(typical, 0.5) ** weight)
