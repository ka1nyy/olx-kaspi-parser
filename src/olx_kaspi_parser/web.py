"""The search page on this computer: `olx-kaspi-parser` without arguments opens it."""

from __future__ import annotations

import json
import threading
import webbrowser
from base64 import b64decode
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from typing import Any
from urllib.parse import urlsplit

from .config import Settings
from .models import SITES, Listing
from .pipeline import Scanner, ScanReport
from .report import card, narrower, request_summary, why_nothing
from .request import parse_request
from .saved import newest_download, page_text, read_page
from .sources import HttpClient, build_sources
from .store import Store

_SHOWN = 30
_LARGEST_REQUEST = 60_000_000  # bytes: a few saved pages
_LONGEST_TEXT = 300  # characters of a request in words
_WRONG = "неверный запрос"


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings.address, Handler)
        self.settings = settings
        # One scan at a time, so that two tabs do not double the requests to a site. One client
        # for all of them: robots.txt is read once, and a site that refused stays refused.
        self.scanning = threading.Lock()
        self.http = HttpClient(min_interval=settings.request_interval)
        self.progress = ""
        self.last: tuple[str, list[Listing]] = ("", [])

    @property
    def url(self) -> str:
        host, port = self.server_address[:2]
        return f"http://{host!s}:{port}/"

    def search(self, text: str, pages: list[str]) -> dict[str, Any]:
        request = parse_request(text)
        with self.scanning:
            store = Store(self.settings.db_path)
            try:
                sources = build_sources(self.http)
                saved: list[Listing] = []
                for html in pages:
                    saved.extend(read_page(html, sources).listings)
                if pages and self.last[0] == text:
                    # A page was added to the search just made: the other site is read already.
                    saved.extend(self.last[1])
                read_already = {listing.source for listing in saved}
                scanner = Scanner(store, sources, self.settings.pages, progress=self._tell)
                report = ScanReport.merged(
                    scanner.scan(plan.on(set(plan.sources) - read_already), saved)
                    for plan in request.plans
                )
                self.last = (text, [e.listing for e in report.evaluations])
                links = [
                    (name, plan.title, sources[name].search_url(plan.title, city=plan.city))
                    for name in report.blocked
                    for plan in request.plans
                ]
            finally:
                self.progress = ""
                store.close()
        return {
            **_answer(report),
            "request": request_summary(request.plans),
            "corrections": request.corrections,
            "as_typed": request.as_typed(text),
            "narrower": [
                {"text": narrower(word), "search": f"{text} {word.word}"}
                for word in report.narrowers
            ],
            "refused": [
                {"site": SITES[site], "title": title, "url": u} for site, title, u in links
            ],
        }

    def _tell(self, text: str) -> None:
        self.progress = text

    def server_close(self) -> None:
        super().server_close()
        self.http.close()


def _answer(report: ScanReport) -> dict[str, Any]:
    suitable = report.suitable
    refused = tuple(f"{SITES[name]}:" for name in report.blocked)
    return {
        "read": len(report.evaluations),
        "suitable": len(suitable),
        "cards": [asdict(card(evaluation)) for evaluation in suitable[:_SHOWN]],
        "notes": [*report.notes, *([] if suitable else [why_nothing(report.evaluations)])],
        "errors": [error for error in report.errors if not error.startswith(refused)],
    }


def _text(data: dict[str, Any]) -> str:
    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("напишите, что ищете")
    if len(text) > _LONGEST_TEXT:
        raise ValueError("слишком длинный запрос, хватит одной фразы")
    return text


def _pages(data: dict[str, Any]) -> list[str]:
    """Saved search pages: dropped files in base64 and the text of one found in downloads."""
    try:
        pages = [page_text(b64decode(page)) for page in data.get("pages", [])]
    except (TypeError, ValueError):
        raise ValueError(_WRONG) from None
    return [*pages, str(data["saved"])] if data.get("saved") else pages


class Handler(BaseHTTPRequestHandler):
    server: Server

    def do_GET(self) -> None:
        if not self._local():
            return
        if self.path == "/":
            page = files(__package__).joinpath("index.html").read_bytes()
            self._send(HTTPStatus.OK, page, "text/html; charset=utf-8")
        elif self.path == "/progress":
            self._json({"progress": self.server.progress})
        else:
            self._json({"error": "нет такой страницы"}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        if not self._local():
            return
        try:
            data = self._data()
            if self.path == "/search":
                self._json(self.server.search(_text(data), _pages(data)))
            elif self.path == "/download":
                since = data.get("since")
                if not isinstance(since, int | float):
                    raise ValueError(_WRONG)
                self._json({"page": newest_download(since)})
            else:
                self._json({"error": "нет такой страницы"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except OSError as exc:
            self._json({"error": f"не получилось: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def _data(self) -> dict[str, Any]:
        size = self.headers.get("Content-Length") or ""
        if self.headers.get_content_type() != "application/json" or not size.isdecimal():
            raise ValueError(_WRONG)
        if int(size) > _LARGEST_REQUEST:
            raise ValueError("слишком большой файл")
        try:
            data = json.loads(self.rfile.read(int(size)))
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise ValueError(_WRONG)
        return data

    def _local(self) -> bool:
        """Refuse other sites that try to reach this server through the user's browser."""
        host = urlsplit(f"//{self.headers.get('Host', '')}").hostname
        origin = self.headers.get("Origin")
        own = {"127.0.0.1", "localhost", self.server.settings.address[0]}
        if host in own and (origin is None or urlsplit(origin).hostname in own):
            return True
        self._json({"error": "чужой адрес"}, HTTPStatus.FORBIDDEN)
        return False

    def _json(self, data: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(data, ensure_ascii=False).encode()
        self._send(status, body, "application/json; charset=utf-8")

    def _send(self, status: HTTPStatus, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        """Requests of the page itself are not worth a line in the terminal."""


def serve(settings: Settings) -> None:
    try:
        server = Server(settings)
    except OSError:
        # Started twice: show the page of the first copy.
        host, port = settings.address
        webbrowser.open(f"http://{host}:{port}/")
        return
    print(f"Страница поиска: {server.url}", flush=True)
    print("Закройте это окно или нажмите Ctrl+C, чтобы остановить.", flush=True)
    if settings.open_browser:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    finally:
        server.server_close()
