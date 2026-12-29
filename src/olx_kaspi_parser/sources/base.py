"""HTTP plumbing and the interface every marketplace adapter implements."""

from __future__ import annotations

import math
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

import httpx
from protego import Protego
from selectolax.lexbor import LexborHTMLParser, LexborNode

from .. import __version__
from ..models import SITES, Listing, SourceName

MAX_RESPONSE_BYTES = 10_000_000
USER_AGENT = f"olx-kaspi-parser/{__version__} (+https://github.com/ka1nyy/olx-kaspi-parser)"


class SourceError(RuntimeError):
    def __init__(self, source: SourceName, message: str) -> None:
        super().__init__(f"{SITES[source]}: {message}")
        self.source = source


class RateLimited(SourceError):
    def __init__(self, source: SourceName, retry_after: float) -> None:
        super().__init__(source, f"просит подождать {math.ceil(retry_after / 60)} мин")
        self.retry_after = retry_after


class Blocked(SourceError):
    """The site refuses automated clients. The parser does not disguise itself."""


class Gone(SourceError):
    """The listing was removed by the seller or the marketplace."""


@dataclass(slots=True)
class Page:
    listings: list[Listing]
    has_next: bool = False
    warnings: list[str] = field(default_factory=list)


class HttpClient:
    """Fetches pages under an honest User-Agent and by the rules of each site.

    The site's robots.txt is read before its first page, requests to one host are spaced, and a
    site that refused is not asked again, or not before the pause it asked for is over.
    """

    def __init__(
        self,
        min_interval: float = 1.0,
        timeout: float = 12.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept-Language": "ru-RU,ru;q=0.9"},
            timeout=timeout,
            transport=transport,
        )
        self._min_interval = min_interval
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, Protego] = {}
        self._refusals: dict[SourceName, tuple[SourceError, float]] = {}  # and until when

    def get(self, source: SourceName, url: str) -> str:
        refusal, until = self._refusals.get(source, (None, 0.0))
        if refusal and time.monotonic() < until:
            raise refusal
        try:
            if not self._rules(source, url).can_fetch(url, USER_AGENT):
                raise Blocked(source, "robots.txt не разрешает читать эту страницу")
            return self._read(source, url)
        except (Blocked, RateLimited) as exc:
            pause = exc.retry_after if isinstance(exc, RateLimited) else math.inf
            self._refusals[source] = (exc, time.monotonic() + pause)
            raise

    def _rules(self, source: SourceName, url: str) -> Protego:
        host = urlsplit(url).netloc
        if host not in self._robots:
            try:
                text = self._read(source, f"https://{host}/robots.txt")
            except Gone:
                text = ""
            self._robots[host] = Protego.parse(text)
        return self._robots[host]

    def _read(self, source: SourceName, url: str) -> str:
        try:
            response = self._request(url)
        except httpx.TimeoutException as exc:
            raise SourceError(source, "сайт долго не отвечает") from exc
        except httpx.HTTPError as exc:
            raise SourceError(source, f"нет связи с сайтом ({exc})") from exc
        status = response.status_code
        if status == 429 or (status == 503 and "Retry-After" in response.headers):
            raise RateLimited(source, _retry_after(response.headers.get("Retry-After")))
        if status in (401, 403):
            raise Blocked(source, f"сайт не отвечает программам (HTTP {status})")
        if status in (404, 410):
            raise Gone(source, "страница не найдена")
        if status != 200:
            raise SourceError(source, f"сайт ответил ошибкой HTTP {status}")
        if len(response.content) > MAX_RESPONSE_BYTES:
            raise SourceError(source, "слишком большой ответ")
        return response.text

    def _request(self, url: str) -> httpx.Response:
        """Ask once more when the first request hangs: that is usually one stuck connection."""
        host = urlsplit(url).netloc
        self._throttle(host)
        try:
            return self._client.get(url)
        except httpx.TimeoutException:
            self._throttle(host)
            return self._client.get(url)

    def _throttle(self, host: str) -> None:
        asked = self._robots[host].crawl_delay(USER_AGENT) if host in self._robots else None
        interval = max(self._min_interval, asked or 0.0)
        wait = self._last_request.get(host, 0.0) + interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_request[host] = time.monotonic()

    def close(self) -> None:
        self._client.close()


class Source(ABC):
    """One marketplace. Subclasses say where a search page is and how to read its cards."""

    name: SourceName
    host: str
    card_selector: str

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    def search(self, query: str, page: int = 1, city: str = "") -> Page:
        return self.parse_search(self.http.get(self.name, self.search_url(query, page, city)))

    def parse_search(self, html: str) -> Page:
        """Read a search page, fetched or saved from a browser."""
        tree = LexborHTMLParser(html)
        listings, warnings = [], []
        for card in tree.css(self.card_selector):
            try:
                listings.append(self.parse_card(card))
            except ValueError as exc:
                warnings.append(f"{SITES[self.name]}: пропущена карточка: {exc}")
        return Page(listings, self.has_next(tree), warnings)

    def detail(self, listing: Listing) -> Listing:
        """Return the listing with its full description; by default the card is all there is."""
        return listing

    @abstractmethod
    def search_url(self, query: str, page: int = 1, city: str = "") -> str:
        """Address of a result page, counting from 1, for one city or the whole country."""

    @abstractmethod
    def parse_card(self, card: LexborNode) -> Listing: ...

    @abstractmethod
    def has_next(self, tree: LexborHTMLParser) -> bool: ...

    def image(self, card: LexborNode) -> str:
        """The first real picture of a card, not an inline placeholder."""
        sources = (node.attributes.get("src") or "" for node in card.css("img"))
        return next((src for src in sources if src.startswith("https://")), "")

    def absolute_url(self, href: str | None) -> str:
        """Resolve a link from the page; reject anything that leaves the marketplace."""
        url = urljoin(f"https://{self.host}/", href or "")
        if urlsplit(url).scheme != "https" or urlsplit(url).netloc != self.host:
            raise ValueError(f"чужая ссылка {href!r}")
        return url


def slug(query: str) -> str:
    return "-".join(re.findall(r"\w+", query.casefold()))


def text_of(node: LexborNode | None, *, deep: bool = True) -> str:
    return " ".join(node.text(deep=deep, separator=" ").split()) if node else ""


def required_text(root: LexborNode, selector: str) -> str:
    text = text_of(root.css_first(selector))
    if not text:
        raise ValueError(f"нет {selector}")
    return text


def parse_price(text: str) -> int | None:
    """Read "270 000 ₸" or "315 000 тг."; None for "Договорная", "Обмен" or other currencies."""
    match = re.fullmatch(r"(\d[\d\s]*)(?:[.,]\d+)?\s*(?:₸|тг\.?)", text.strip())
    return int(re.sub(r"\s", "", match[1])) or None if match else None


def _retry_after(header: str | None, default: float = 600.0) -> float:
    if not header:
        return default
    if header.isdigit():
        return max(60.0, float(header))
    try:
        delay = (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds()
    except (TypeError, ValueError):
        return default
    return max(60.0, delay)
