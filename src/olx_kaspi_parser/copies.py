"""Branded things that are sold both as originals and as copies.

Copies of AirPods or a Dyson that do not admit it ask a third of the price or less. Priced
together with the originals, every copy looks like a bargain and the usual price means nothing.
The logarithms of the prices are fitted with a mixture of two normal distributions, and a cheaper
group is accepted only when it is far below the other, each group has more than one seller and few
prices lie between them.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from .kinds import BRANDED
from .words import fold

_APART = math.log(2.5)  # the originals ask at least this many times more
_SEPARATION = 3.0  # distance of the two centres in their standard deviations
_VALLEY = 0.6  # density between the groups relative to the lower peak
FEWEST = 2  # sellers in each group; one page of results often has only two originals
_NARROWEST = 0.1  # standard deviation of a group, so that one price cannot make a group
_ROUNDS = 100


@dataclass(frozen=True, slots=True)
class _Group:
    share: float
    centre: float
    sd: float

    def density(self, x: float) -> float:
        return self.share * math.exp(-0.5 * ((x - self.centre) / self.sd) ** 2) / self.sd


def copies_below(titles: Sequence[str], logs: Sequence[float], groups: Sequence[int]) -> float:
    """The logarithm of the price below which offers are probably copies; minus infinity when
    the thing is not branded or its prices do not fall into two groups.

    `groups` numbers the sellers: one seller weighs as much as one price.
    """
    branded = sum(bool(BRANDED.search(fold(title))) for title in titles)
    if 2 * branded < len(titles) or max(logs) - min(logs) < _APART:
        return -math.inf
    size = Counter(groups)
    weights = [1 / size[group] for group in groups]
    lower, upper = _mixture(logs, weights)
    if not _apart(lower, upper):
        return -math.inf
    steps = [lower.centre + (upper.centre - lower.centre) * i / 100 for i in range(101)]
    density = [lower.density(x) + upper.density(x) for x in steps]
    deepest = min(range(len(steps)), key=density.__getitem__)
    if density[deepest] > _VALLEY * min(density[0], density[-1]):
        return -math.inf
    cut = steps[deepest]
    cheap = {group for group, x in zip(groups, logs, strict=True) if x < cut}
    dear = {group for group, x in zip(groups, logs, strict=True) if x >= cut}
    return cut if min(len(cheap), len(dear)) >= FEWEST else -math.inf


def _apart(lower: _Group, upper: _Group) -> bool:
    distance = upper.centre - lower.centre
    return distance >= _APART and distance >= _SEPARATION * math.hypot(lower.sd, upper.sd) / 2**0.5


def _mixture(logs: Sequence[float], weights: Sequence[float]) -> tuple[_Group, _Group]:
    """Two normal groups by expectation-maximization, starting from the best split in two."""
    low = _split(logs)
    for _ in range(_ROUNDS):
        lower = _fitted(logs, [w * p for w, p in zip(weights, low, strict=True)], weights)
        upper = _fitted(logs, [w * (1 - p) for w, p in zip(weights, low, strict=True)], weights)
        low = [lower.density(x) / (lower.density(x) + upper.density(x) or 1.0) for x in logs]
        if not 0 < sum(w * p for w, p in zip(weights, low, strict=True)) < sum(weights):
            break
    return (lower, upper) if lower.centre <= upper.centre else (upper, lower)


def _split(logs: Sequence[float]) -> list[float]:
    """1 for the prices below the cut that leaves both sides furthest apart (Otsu), 0 above."""
    ordered = sorted(logs)
    total = sum(ordered)

    def apart(k: int) -> float:
        below = sum(ordered[:k])
        return k * (len(ordered) - k) * ((total - below) / (len(ordered) - k) - below / k) ** 2

    cut = ordered[max(range(1, len(ordered)), key=apart)]
    return [float(x < cut) for x in logs]


def _fitted(logs: Sequence[float], share: Sequence[float], weights: Sequence[float]) -> _Group:
    weight = sum(share)
    centre = sum(s * x for s, x in zip(share, logs, strict=True)) / weight
    variance = sum(s * (x - centre) ** 2 for s, x in zip(share, logs, strict=True)) / weight
    return _Group(weight / sum(weights), centre, max(_NARROWEST, math.sqrt(variance)))
