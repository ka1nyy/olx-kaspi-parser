"""Kaspi Obyavleniya (obyavleniya.kaspi.kz).

Reads the public search and listing pages. The JSON endpoints behind them live under /app/,
which the site's robots.txt disallows. A search card has the first 200 characters of the
description; the listing page adds the rest, the condition and the seller.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from urllib.parse import quote

from selectolax.lexbor import LexborHTMLParser, LexborNode

from ..cities import address
from ..models import Listing
from .base import Source, SourceError, parse_price, required_text, slug, text_of


class Kaspi(Source):
    name = "kaspi"
    host = "obyavleniya.kaspi.kz"
    card_selector = '[data-test-id="listing-item"]'

    def search_url(self, query: str, page: int = 1, city: str = "") -> str:
        where = f"{address(city)}/" if address(city) else ""
        url = f"https://{self.host}/{where}k--{quote(slug(query))}/"
        return url if page == 1 else f"{url}?page={page}"

    def has_next(self, tree: LexborHTMLParser) -> bool:
        return tree.css_first('link[rel="next"]') is not None

    def parse_card(self, card: LexborNode) -> Listing:
        content = card.css_first("[data-product-id]")
        link = card.css_first('a[href*="/a/"]')
        external_id = content.attributes.get("data-product-id") if content else None
        if not external_id or not external_id.isdigit() or link is None:
            raise ValueError("нет номера или ссылки")
        # "Астана, вчера"
        city = text_of(card.css_first('[class$="__meta"]')).rpartition(",")[0]
        return Listing(
            source=self.name,
            external_id=external_id,
            title=required_text(card, '[data-test-id="listing-item-title"]'),
            # The site redirects links without the trailing slash.
            url=self.absolute_url(link.attributes.get("href")).rstrip("/") + "/",
            price=parse_price(text_of(card.css_first('[data-test-id="listing-item-price"]'))),
            city=city,
            description=text_of(
                card.css_first('[class*="__description "], [class$="__description"]')
            ),
            image=self.image(card),
            detail_complete=False,
        )

    def detail(self, listing: Listing) -> Listing:
        return parse_detail(listing, self.http.get(self.name, listing.url))


def parse_detail(listing: Listing, html: str) -> Listing:
    tree = LexborHTMLParser(html)
    description = tree.css_first('[data-test-id="advert-full-description-content"]')
    if description is None:
        raise SourceError("kaspi", f"незнакомая страница у объявления {listing.external_id}")
    params = {
        text_of(label).rstrip(":"): text_of(value)
        for label, value in zip(
            tree.css(".params__label"), tree.css(".params__value"), strict=False
        )
    }
    seller = text_of(tree.css_first(".owner-card__name"))
    return replace(
        listing,
        description=text_of(description),
        condition=params.get("Состояние", ""),
        seller_key=_seller_key(seller, listing.city) if seller else "",
        detail_complete=True,
    )


def _seller_key(name: str, city: str) -> str:
    """The page shows no seller id. A hash tells sellers apart without storing their names."""
    return hashlib.sha256(f"{name}|{city}".encode()).hexdigest()[:12]
