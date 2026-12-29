"""What in an ad moves its price, as numbers for the regression.

Every trait starts with a prior effect in logarithms of the price, 0.10 is about 10%, learned on
thousands of other ads. Numbers are counted from the middle of the search: a phone with twice the
usual memory is one step up, whatever is usual among such phones.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from statistics import median

from .models import Facts, Listing
from .regression import Prior
from .words import stem, words

Traits = dict[str, float]

WORD = "word:"
LEVEL = "level"  # the price of a thing with nothing special about it
_LEVEL_SD = 3.0
_WORD_PRIOR = Prior(0.0, 0.20)
_COMMON = 0.5  # what any word of a title weighs before its rarity is added
_FEWEST = 2  # how many offers must have a word, and how many must lack it
_FURTHEST = 2.5  # steps from the median; beyond it a number is more likely misread


@dataclass(frozen=True, slots=True)
class _Number:
    """A trait measured in steps from the median of the search."""

    prior: Prior  # of one step
    read: Callable[[Facts], float | None]


def _plain(name: str) -> Callable[[Facts], float | None]:
    return lambda facts: float(facts[name].value) if name in facts else None


def _doublings(name: str) -> Callable[[Facts], float | None]:
    return lambda facts: math.log2(float(facts[name].value)) if name in facts else None


def _made(facts: Facts) -> float | None:
    """The year of the model. Sellers often give the year they bought it, the processor knows."""
    fact = facts.get("processor_year") or facts.get("year")
    return float(fact.value) if fact else None


_NUMBERS = {
    "storage": _Number(Prior(0.10, 0.06), _doublings("storage_gb")),
    "ram": _Number(Prior(0.14, 0.08), _doublings("ram_gb")),
    "gpu": _Number(Prior(0.35, 0.20), _doublings("gpu_speed")),
    "diagonal": _Number(Prior(1.60, 0.60), _doublings("diagonal")),  # of a television
    "screen": _Number(Prior(0.02, 0.05), _plain("screen")),  # per inch, of anything else
    "weight": _Number(Prior(0.30, 0.30), _doublings("kilograms")),
    "power": _Number(Prior(0.30, 0.30), _doublings("kilowatts")),
    "year": _Number(Prior(0.08, 0.06), _made),
    "generation": _Number(Prior(0.12, 0.10), _plain("generation")),
}
_FLAGS = {
    "screen_broken": Prior(-0.45, 0.25),
    "cracked": Prior(-0.15, 0.10),
    "faulty": Prior(-0.15, 0.10),
    "scratches": Prior(-0.03, 0.05),
    "battery_replaced": Prior(-0.05, 0.05),
    "screen_replaced": Prior(-0.10, 0.07),
    "repaired": Prior(-0.05, 0.05),
    "as_new": Prior(0.03, 0.04),
    "original": Prior(0.10, 0.15),
    "box": Prior(0.04, 0.04),
    "warranty": Prior(0.08, 0.06),
    "installment": Prior(0.05, 0.06),
}
_CONDITIONS = {"new": Prior(0.15, 0.12), "broken": Prior(-0.70, 0.35)}
# Traits of this very thing rather than of its model: wear, repairs, completeness, authenticity.
STATE = frozenset({*_FLAGS, *_CONDITIONS, "battery", "untouched"} - {"installment"})
_PRIORS = {
    **{name: number.prior for name, number in _NUMBERS.items()},
    **_FLAGS,
    **_CONDITIONS,
    "untouched": Prior(0.03, 0.04),  # never repaired, as the seller says
    "battery": Prior(0.04, 0.03),  # per 10 points
    "grade": Prior(0.25, 0.12),  # Apple chips: plain, Pro, Max, Ultra
}
_GRADES = {"pro": 1.0, "max": 2.0, "ultra": 3.0}
_BATTERY = 85  # percent; a usual one


def priors(rows: Sequence[Traits], middle: float) -> dict[str, Prior]:
    """The prior of every trait in the rows; `middle` is the median logarithm of the price."""
    names = dict.fromkeys(name for row in rows for name in row)
    known = {LEVEL: Prior(middle, _LEVEL_SD), **_PRIORS}
    return {name: known.get(name, _WORD_PRIOR) for name in names}


def traits(offers: Sequence[tuple[Listing, Facts]]) -> list[Traits]:
    """The traits of every offer of one search."""
    rows = [_stated(facts) for _, facts in offers]
    for name, number in _NUMBERS.items():
        values = [number.read(facts) for _, facts in offers]
        middle = median([value for value in values if value is not None] or [0.0])
        for row, value in zip(rows, values, strict=True):
            if value is not None:
                row[name] = max(-_FURTHEST, min(_FURTHEST, value - middle))
    for row, named in zip(rows, _words(offers), strict=True):
        row |= named
    return rows


def _stated(facts: Facts) -> Traits:
    row = {LEVEL: 1.0}
    row |= {name: 1.0 for name in _FLAGS if _is_true(facts, name)}
    if (condition := str(facts["condition"].value)) in _CONDITIONS:
        row[condition] = 1.0
    if "repaired" in facts and facts["repaired"].value is False:
        row["untouched"] = 1.0
    if "chip" in facts:
        row["grade"] = _GRADES.get(str(facts["chip"].value)[3:], 0.0)
    if "battery" in facts and not _is_true(facts, "battery_replaced"):
        row["battery"] = (float(facts["battery"].value) - _BATTERY) / 10
    return row


def _is_true(facts: Facts, name: str) -> bool:
    return name in facts and facts[name].value is True


def _words(offers: Sequence[tuple[Listing, Facts]]) -> list[Traits]:
    """Words of the titles, the rarer the weightier: "yamaha" says more than "гитара".

    Rarity is shared out between the words of a title, so a long title does not outweigh a short
    one (TF-IDF with cosine normalization).
    """
    titles = [naming(listing.title) for listing, _ in offers]
    counts = Counter(word for title in titles for word in title)
    result = []
    for title in titles:
        rarity = {
            word: math.log((len(titles) + 1) / (counts[word] + 0.5))
            for word in sorted(title)
            if _FEWEST <= counts[word] <= len(titles) - _FEWEST
        }
        length = math.hypot(*rarity.values())
        result.append({f"{WORD}{word}": _COMMON + r / length for word, r in rarity.items()})
    return result


_NOT_NAMING = frozenset(
    stem(word)
    for word in (
        "продам продаю продается продажа срочно новый новая новое б у бу гб gb тб tb ssd ram озу "
        "в с и на от до за для по состоянии состояние отличном хорошем идеальном идеал память акб "
        "торг цена"
    ).split()
)
_MEMORY = ("32", "64")


def naming(title: str) -> set[str]:
    """Stems of the words that name the thing. Memory, prices and years have their own traits."""
    return {
        word
        for word in map(stem, words(title))
        if word not in _NOT_NAMING
        and word not in _MEMORY
        and not (word[0].isdigit() and float(word) >= 100)
    }
