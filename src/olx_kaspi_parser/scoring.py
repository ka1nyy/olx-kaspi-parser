"""A transparent 0-10 deal score: price (6) + fit (2) + description (2).

Every point is attributable to a named part, so a notification can explain itself. Where prices
differ too much to call anything cheap, the price earns at most 2 and the condition 2 more.
"""

from __future__ import annotations

import math

from .models import Assessment, Flag, Listing, Score, ScorePart, Usual
from .traits import STATE

SUSPICIOUS_DISCOUNT = 0.45
_SPREADS_TO_ANOTHER_THING = 3
_ANOTHER_THING = 1.6  # at least five times cheaper, as a logarithm
_INFORMATIVE_DESCRIPTION = 120  # characters
_SUSPICIOUS_CAP = 5.0
_UNKNOWN_PRICE_POINTS = 2.0
_CONDITION_STEP = 0.15  # share of the price that the state of a thing moves by a point


def score(listing: Listing, assessment: Assessment, usual: Usual | None) -> Score:
    if assessment.verdict == "reject":
        return Score(0.0, ())
    parts = (
        *_price_parts(listing, usual),
        ScorePart("fit", _fit_points(assessment), 2.0),
        ScorePart("description", _description_points(listing, assessment), 2.0),
    )
    total = sum(p.earned for p in parts)
    flags: list[Flag] = []
    if listing.price is None:
        flags.append("no_price")
    elif usual and not usual.vague and _discount(listing, usual) >= SUSPICIOUS_DISCOUNT:
        flags.append("suspiciously_cheap")
        total = min(total, _SUSPICIOUS_CAP)
    return Score(round(total, 1), parts, tuple(flags))


def another_thing(listing: Listing, usual: Usual | None) -> bool:
    """So cheap that it is a case, a copy, a down payment or a placeholder price."""
    if not usual or not listing.price:
        return False
    distance = math.log(usual.price / listing.price)
    return distance > max(_ANOTHER_THING, _SPREADS_TO_ANOTHER_THING * usual.spread)


def _discount(listing: Listing, usual: Usual) -> float:
    return usual.discount(listing.price) or 0.0


def _price_parts(listing: Listing, usual: Usual | None) -> tuple[ScorePart, ...]:
    if usual and usual.vague and listing.price:
        return (
            ScorePart("price", _place(listing, usual), 2.0),
            ScorePart("condition", _condition_points(usual), 2.0),
        )
    return (ScorePart("price", _price_points(listing, usual), 6.0),)


def _price_points(listing: Listing, usual: Usual | None) -> float:
    if not listing.price:
        return 0.0
    if usual is None or usual.few:
        return _UNKNOWN_PRICE_POINTS
    if usual.original:  # a probable copy is never a bargain
        return 0.0
    # The usual price earns half. The cheap edge of the usual range earns two points more, so
    # a small difference counts where prices agree and not where they are all over the place.
    return round(min(6.0, max(0.0, 3.0 + 2.0 * _distance(listing, usual))), 2)


def _place(listing: Listing, usual: Usual) -> float:
    """Where in its own wide range an offer stands. Smooth and slow to level off, so that the
    cheapest offers, often other things, do not all tie at the top."""
    return 0.0 if usual.original else round(1.0 + math.tanh(_distance(listing, usual) / 2), 2)


def _condition_points(usual: Usual) -> float:
    """What the state of the thing adds to or takes from its estimate: new, cracked, boxed."""
    state = sum(share for name, share in usual.reasons if name in STATE)
    return round(1.0 + math.tanh(state / _CONDITION_STEP), 2)


def _distance(listing: Listing, usual: Usual) -> float:
    """How far below the usual price, in halves of the usual range."""
    return math.log(usual.price / (listing.price or usual.price)) / usual.spread


def _fit_points(assessment: Assessment) -> float:
    value = {"pass": 1.0, "unknown": 0.5, "fail": 0.0}
    checks = [c for c in assessment.checks if c.criterion.field not in ("price", "city")]
    return round(2.0 * sum(value[c.state] for c in checks) / len(checks), 2)


def _description_points(listing: Listing, assessment: Assessment) -> float:
    described = len(listing.description) >= _INFORMATIVE_DESCRIPTION
    return float(described) + float(assessment.verdict == "match")
