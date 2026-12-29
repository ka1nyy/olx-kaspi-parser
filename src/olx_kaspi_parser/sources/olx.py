"""OLX.kz search pages.

OLX answers 403 to this client, so it reads pages that the user saved from a browser. A page
saved as "HTML only" still contains the data its own scripts start from, with full descriptions.
A page saved with everything has only the visible cards.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import quote

from selectolax.lexbor import LexborHTMLParser, LexborNode

from ..cities import address
from ..models import Listing
from .base import Page, Source, parse_price, required_text, slug, text_of

CONDITIONS = ("Б/у", "Новый")
_STATE = re.compile(r"window\.__PRERENDERED_STATE__\s*=\s*")


class Olx(Source):
    name = "olx"
    host = "www.olx.kz"
    card_selector = '[data-cy="l-card"]'

    def search_url(self, query: str, page: int = 1, city: str = "") -> str:
        where = {"": "list", "almaty": "alma-ata"}.get(address(city), address(city))
        url = f"https://{self.host}/{where}/q-{quote(slug(query))}/"
        return url if page == 1 else f"{url}?page={page}"

    def has_next(self, tree: LexborHTMLParser) -> bool:
        return tree.css_first('[data-testid="pagination-forward"]') is not None

    def parse_search(self, html: str) -> Page:
        ads = _embedded_ads(html)
        if not ads:
            return super().parse_search(html)
        listings, warnings = [], []
        for ad in ads:
            try:
                listings.append(self._parse_ad(ad))
            except (KeyError, TypeError, ValueError) as exc:
                warnings.append(f"OLX: пропущено объявление: {exc!r}")
        return Page(listings, self.has_next(LexborHTMLParser(html)), warnings)

    def _parse_ad(self, ad: dict[str, Any]) -> Listing:
        price = (ad.get("price") or {}).get("regularPrice") or {}
        amount = price.get("value") if price.get("currencyCode") == "KZT" else None
        condition = next((p["value"] for p in ad.get("params", []) if p.get("key") == "state"), "")
        photos = [url for url in ad.get("photos") or [] if str(url).startswith("https://")]
        return Listing(
            source=self.name,
            external_id=str(int(ad["id"])),
            title=" ".join(str(ad["title"]).split()),
            url=self.absolute_url(ad["url"]),
            price=int(amount) if amount else None,
            city=(ad.get("location") or {}).get("cityName") or "",
            description=re.sub(r"<[^>]+>", "\n", ad.get("description") or "").strip(),
            condition=condition,
            seller_key=str((ad.get("user") or {}).get("id") or ""),
            image=photos[0] if photos else "",
        )

    def parse_card(self, card: LexborNode) -> Listing:
        external_id = card.attributes.get("id") or ""
        link = card.css_first('a[href*="/d/"]')
        if not external_id.isdigit() or link is None:
            raise ValueError("нет номера или ссылки")
        labels = (node.attributes.get("title") for node in card.css("span[title]"))
        # "Астана, Есильский район - 22 декабря 2026 г."
        place = text_of(card.css_first('[data-testid="location-date"]')).partition(" - ")[0]
        return Listing(
            source=self.name,
            external_id=external_id,
            title=required_text(card, '[data-testid="ad-card-title"] h4'),
            url=self.absolute_url(link.attributes.get("href")),
            # A nested label says "Договорная"; the price is the element's own text.
            price=parse_price(text_of(card.css_first('[data-testid="ad-price"]'), deep=False)),
            city=place.partition(",")[0],
            condition=next((label for label in labels if label in CONDITIONS), "") or "",
            image=self.image(card),
        )


def _embedded_ads(html: str) -> list[dict[str, Any]]:
    """The ads from the page's own data: a JSON string that contains JSON."""
    marker = _STATE.search(html)
    if not marker:
        return []
    try:
        text, _ = json.JSONDecoder().raw_decode(html, marker.end())
        ads = json.loads(text)["listing"]["listing"]["ads"]
    except (KeyError, TypeError, ValueError):
        return []
    return [ad for ad in ads if isinstance(ad, dict)] if isinstance(ads, list) else []
