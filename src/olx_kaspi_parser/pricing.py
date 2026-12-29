"""What such a thing usually costs, estimated from the asking prices of the same item.

A plain median mixes a 64 GB phone with a cracked screen and a sealed one with 512 GB. Here the
logarithm of the price is explained by the memory, battery, condition, the seller's remarks and
the words of the title, and the estimate for an offer is what those say about it. An offer never
supports its own estimate: neither it nor other offers of the same seller count.

These are asking prices, not sale prices.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from statistics import median

from .copies import FEWEST, copies_below
from .models import Facts, Listing, Usual
from .regression import Prediction, Regression, Setting
from .sellers import sellers
from .traits import LEVEL, priors, traits

MIN_SELLERS = 5
_MIN_PRICE = 500  # tenge; below it is a placeholder
_INSIDE = 2 / 3  # share of prices that a range should cover
_DOUBT = 8.0  # how many offers the expected width of the range is worth
_SETTINGS = (Setting(0.12, 0.8), Setting(0.20, 1.0), Setting(0.35, 1.5), Setting(0.60, 2.5))
_NOTICEABLE = 0.005  # share of the base price below which a reason is not worth telling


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


def usual_prices(offers: Sequence[Offer]) -> dict[str, Usual]:
    """The usual price of every offer, by uid. All offers must be of the item searched for.

    When a branded thing is sold both as originals and as copies, each offer is compared within
    its own price group, and the cheaper group is marked with what the originals ask.
    """
    known = [offer for offer in offers if offer.priced]
    groups = sellers([offer.listing for offer in known])
    if len(set(groups)) < MIN_SELLERS:
        return {}
    cut = copies_below([o.listing.title for o in known], [o.log for o in known], groups)
    copies = {offer.listing.uid for offer in known if offer.log < cut}
    if not copies:
        return _estimates(offers, MIN_SELLERS)
    originals = [offer for offer in offers if offer.listing.uid not in copies]
    asked = round(median(offer.listing.price or 0 for offer in originals if offer.priced))
    copied = _estimates([offer for offer in known if offer.listing.uid in copies], FEWEST)
    return _estimates(originals, MIN_SELLERS) | {
        uid: replace(usual, original=asked) for uid, usual in copied.items()
    }


def _estimates(offers: Sequence[Offer], fewest: int) -> dict[str, Usual]:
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
    estimates = {
        offer.listing.uid: _usual(
            unseen.get(i) or model.predict(rows[i]), scale, others - (i in unseen)
        )
        for i, offer in enumerate(offers)
    }
    vague = 2 * sum(usual.vague for usual in estimates.values()) > len(estimates)
    return {uid: replace(usual, search_vague=vague) for uid, usual in estimates.items()}


def _usual(prediction: Prediction, scale: float, sellers: int) -> Usual:
    spread = prediction.spread * scale
    return Usual(
        price=round(math.exp(prediction.level)),
        low=round(math.exp(prediction.level - spread)),
        high=round(math.exp(prediction.level + spread)),
        sellers=sellers,
        base=round(math.exp(prediction.effects[LEVEL])),
        reasons=_reasons(prediction),
    )


def _reasons(prediction: Prediction) -> tuple[tuple[str, float], ...]:
    """What each trait adds to the base price, as shares of it that add up to the estimate.

    Effects multiply, so the change is shared out in proportion to their logarithms, scaled by
    the logarithmic mean of the two prices (LMDI): exact, and independent of their order.
    """
    effects = {name: e for name, e in prediction.effects.items() if name != LEVEL}
    change = sum(effects.values())
    scale = math.expm1(change) / change if change else 1.0
    shares = [(name, scale * effect) for name, effect in effects.items()]
    noticeable = [(name, share) for name, share in shares if abs(share) >= _NOTICEABLE]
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
