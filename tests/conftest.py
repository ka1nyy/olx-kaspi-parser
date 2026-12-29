from __future__ import annotations

from collections.abc import Callable, Iterator
from itertools import count
from pathlib import Path
from typing import Any

import pytest

from olx_kaspi_parser.models import Listing
from olx_kaspi_parser.store import Store

FIXTURES = Path(__file__).parent / "fixtures"


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture
def make_listing() -> Callable[..., Listing]:
    numbers = count(1)

    def factory(**overrides: Any) -> Listing:
        n = next(numbers)
        fields: dict[str, Any] = {
            "source": "olx",
            "external_id": str(n),
            "title": f"MacBook Air M2 #{n}",
            "url": f"https://www.olx.kz/d/obyavlenie/{n}",
            "price": 300_000,
            "city": "Астана",
            "seller_key": f"seller-{n}",
        }
        return Listing(**{**fields, **overrides})

    return factory


@pytest.fixture
def store() -> Iterator[Store]:
    store = Store(":memory:")
    yield store
    store.close()
