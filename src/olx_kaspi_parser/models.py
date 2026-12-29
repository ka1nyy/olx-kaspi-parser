"""Core data types shared by sources, storage and evaluation."""

from __future__ import annotations

import math
from collections.abc import Collection
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

SourceName = Literal["olx", "kaspi"]
SITES: dict[SourceName, str] = {"olx": "OLX", "kaspi": "Kaspi"}
Kind = Literal["item", "accessory", "part", "wanted", "rental", "service", "copy", "several"]


@dataclass(slots=True)
class Listing:
    """A normalized marketplace offer. `uid` is unique across sources."""

    source: SourceName
    external_id: str
    title: str
    url: str
    price: int | None  # tenge
    city: str = ""
    description: str = ""
    condition: str = ""
    seller_key: str = ""  # tells sellers apart; empty when the page does not name one
    image: str = ""
    detail_complete: bool = True

    @property
    def uid(self) -> str:
        return f"{self.source}:{self.external_id}"


@dataclass(slots=True, frozen=True)
class Fact:
    """Something the ad states, with the words that say so."""

    value: str | float | bool
    quote: str = ""


Facts = dict[str, Fact]


class Criterion(BaseModel):
    """A single buyer requirement, e.g. `ram_gb >= 16`."""

    field: str = Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=40)
    op: Literal["eq", "gte", "lte"] = "eq"
    value: Annotated[str, Field(max_length=200)] | float | bool
    label: str = Field(min_length=1, max_length=120)

    @field_validator("value")
    @classmethod
    def _finite(cls, value: str | float | bool) -> str | float | bool:
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("criterion value must be finite")
        return value


class SearchPlan(BaseModel):
    """What to look for and how to judge it, read from the request by `request.py`."""

    title: str = Field(min_length=1, max_length=100)  # also the search phrase
    sources: list[SourceName] = Field(default=["olx", "kaspi"], min_length=1)
    city: str = Field(default="", max_length=60)
    min_price: int | None = Field(default=None, gt=0)
    max_price: int | None = Field(default=None, gt=0)
    exclude: list[str] = Field(default_factory=list, max_length=8)  # "не samsung"
    criteria: list[Criterion] = Field(default_factory=list, max_length=16)

    def on(self, sites: Collection[SourceName]) -> SearchPlan:
        """The same search on some of the sites, or on none when all pages are saved ones."""
        return self.model_copy(update={"sources": [s for s in self.sources if s in sites]})


@dataclass(slots=True, frozen=True)
class Check:
    criterion: Criterion
    state: Literal["pass", "fail", "unknown"]
    actual: str | float | bool | None = None


Verdict = Literal["match", "unknown", "reject"]


@dataclass(slots=True, frozen=True)
class Assessment:
    verdict: Verdict
    checks: tuple[Check, ...]


@dataclass(slots=True, frozen=True)
class Usual:
    """What offers like this one usually ask; about two thirds fall between low and high."""

    price: int
    low: int
    high: int
    sellers: int
    base: int = 0  # what such a thing with nothing notable about it asks
    # What leads from `base` to `price`, as shares of `base`, the largest first: ("storage", 0.12).
    reasons: tuple[tuple[str, float], ...] = ()
    original: int | None = None  # set for a probable copy: what the originals ask
    search_vague: bool | None = None  # decided for the whole search; None: by this range alone
    # Set for an original among copies when the originals are too few for an estimate: `price` is
    # then what they ask, the same figure that the copies cite, and nothing is called cheap.
    few: bool = False

    @property
    def spread(self) -> float:
        """Half of the range on the logarithmic scale: 0.2 is about 20% either way."""
        return max(0.01, math.log(self.high / self.low) / 2)

    @property
    def vague(self) -> bool:
        """Prices differ so much that a single usual price would mislead. A search is called
        vague or not as a whole, so that its cards do not contradict each other."""
        return self.spread > 0.55 if self.search_vague is None else self.search_vague

    def discount(self, price: int | None) -> float | None:
        return (self.price - price) / self.price if price and not self.few else None


@dataclass(slots=True, frozen=True)
class ScorePart:
    name: Literal["price", "condition", "fit", "description"]
    earned: float
    maximum: float


Flag = Literal["suspiciously_cheap", "no_price"]


@dataclass(slots=True, frozen=True)
class Score:
    value: float
    parts: tuple[ScorePart, ...]
    flags: tuple[Flag, ...] = ()


@dataclass(slots=True, frozen=True)
class Evaluation:
    listing: Listing
    facts: Facts
    assessment: Assessment
    usual: Usual | None
    score: Score
