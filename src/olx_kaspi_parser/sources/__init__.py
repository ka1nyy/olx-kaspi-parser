from selectolax.lexbor import LexborHTMLParser

from ..models import SourceName
from .base import Blocked, Gone, HttpClient, Page, RateLimited, Source, SourceError
from .kaspi import Kaspi
from .olx import Olx

__all__ = [
    "Blocked",
    "Gone",
    "HttpClient",
    "Kaspi",
    "Olx",
    "Page",
    "RateLimited",
    "Source",
    "SourceError",
    "build_sources",
    "recognize",
]


def build_sources(http: HttpClient) -> dict[SourceName, Source]:
    return {source.name: source for source in (Olx(http), Kaspi(http))}


def recognize(html: str) -> SourceName | None:
    """Tell which marketplace a saved page came from by its canonical link."""
    link = LexborHTMLParser(html).css_first('link[rel="canonical"]')
    url = (link.attributes.get("href") or "") if link else ""
    for source in (Olx, Kaspi):
        if url.startswith(f"https://{source.host}/"):
            return source.name
    return None
