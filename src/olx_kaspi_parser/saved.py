"""Search pages saved from the user's own browser, for the site that refuses programs."""

from __future__ import annotations

import plistlib
import time
from collections.abc import Mapping
from pathlib import Path

from .models import SourceName
from .sources import Page, Source, recognize

_LARGEST = 20_000_000  # bytes
_SETTLED = 0.5  # seconds without changes: the browser has finished writing


def page_text(content: bytes) -> str:
    """The HTML of a saved page. Safari saves a web archive: a property list around the HTML."""
    if content.startswith(b"bplist"):
        try:
            content = plistlib.loads(content)["WebMainResource"]["WebResourceData"]
        except (plistlib.InvalidFileException, KeyError, TypeError, ValueError):
            raise ValueError("не получилось прочитать веб-архив Safari") from None
    return content.decode("utf-8", errors="replace")


def read_page(html: str, sources: Mapping[SourceName, Source]) -> Page:
    name = recognize(html)
    if name is None:
        raise ValueError("это не страница поиска OLX или Kaspi")
    page = sources[name].parse_search(html)
    if not page.listings:
        raise ValueError("на странице нет объявлений")
    return page


def newest_download(since: float, folder: Path | None = None) -> str | None:
    """An OLX or Kaspi page that appeared in the Downloads folder after `since`, if any."""
    folder = folder or Path.home() / "Downloads"
    files = [p for p in folder.iterdir() if p.suffix in (".html", ".htm", ".webarchive")]
    for path in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True):
        status = path.stat()
        if status.st_mtime < since:
            return None
        if status.st_size > _LARGEST or time.time() - status.st_mtime < _SETTLED:
            continue
        try:
            html = page_text(path.read_bytes())
        except ValueError:  # somebody else's web archive
            continue
        if recognize(html):
            return html
    return None
