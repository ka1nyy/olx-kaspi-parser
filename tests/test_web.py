"""The search page, asked over HTTP as a browser does. Marketplaces are offline."""

from __future__ import annotations

import json
import threading
from base64 import b64encode

import httpx
import pytest
from conftest import read_fixture

from olx_kaspi_parser import web
from olx_kaspi_parser.config import Settings
from olx_kaspi_parser.narrowing import Narrower
from olx_kaspi_parser.pipeline import ScanReport
from olx_kaspi_parser.sources import HttpClient

OLX, KASPI = read_fixture("olx_search.html"), read_fixture("kaspi_search.html")


@pytest.fixture
def site(tmp_path, monkeypatch):
    """The page's server and the list of requests it made to the marketplaces."""
    requested = []

    def answer(request):
        requested.append(str(request.url))
        if "olx" in request.url.host:
            return httpx.Response(403)
        return httpx.Response(200, text=KASPI.replace('rel="next"', ""))

    monkeypatch.setattr(
        web, "HttpClient", lambda **_: HttpClient(0, transport=httpx.MockTransport(answer))
    )
    monkeypatch.setenv("PARSER_DB", str(tmp_path / "web.db"))
    monkeypatch.setenv("PARSER_ADDRESS", "127.0.0.1:0")
    server = web.Server(Settings.from_env())
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    with httpx.Client(base_url=server.url, trust_env=False) as browser:
        browser.requested = requested
        yield browser
    server.shutdown()
    server.server_close()


def search(site, text="fujifilm x-t30", **data):
    return site.post("/search", json={"text": text, **data}).json()


def test_the_page_itself(site):
    page = site.get("/")
    assert page.status_code == 200 and "Что ищете?" in page.text
    assert site.get("/progress").json() == {"progress": ""}
    assert site.get("/etc/passwd").status_code == 404


def test_a_search_with_a_site_that_refuses(site):
    answer = search(site)
    assert answer["request"] == "fujifilm x-t30"
    assert [card["price"] for card in answer["cards"]] == ["270 000 ₸", "цена не указана"]
    assert answer["refused"] == [
        {
            "site": "OLX",
            "title": "fujifilm x-t30",
            "url": "https://www.olx.kz/list/q-fujifilm-x-t30/",
        }
    ]
    assert not any("403" in error for error in answer["errors"])


def test_a_site_that_refused_is_not_asked_again_by_the_next_search(site):
    search(site)
    answer = search(site, text="ps5")
    olx = [url for url in site.requested if "olx" in url]
    robots = [url for url in site.requested if url.endswith("/robots.txt")]
    assert len(olx) == 1 and len(robots) == 2
    assert [refused["site"] for refused in answer["refused"]] == ["OLX"]


def test_an_added_page_joins_the_search_just_made(site):
    search(site)
    before = len(site.requested)
    answer = search(site, pages=[b64encode(OLX.encode()).decode()])
    assert answer["read"] == 4 and answer["refused"] == []
    assert not any("/k--" in url for url in site.requested[before:])
    assert not any("olx" in url for url in site.requested[before:])


@pytest.mark.parametrize(
    ("data", "error"),
    [
        ({"text": "до 100 тыс"}, "какую вещь"),
        ({"text": "macbook", "pages": [b64encode(b"<html>").decode()]}, "не страница поиска"),
        ({}, "напишите, что ищете"),
        ({"text": None}, "напишите, что ищете"),
        ({"text": "айфон" + "1" * 4000}, "слишком длинный"),
        ({"text": "macbook", "pages": 5}, "неверный запрос"),
        ({"text": "macbook", "pages": ["плохо"]}, "неверный запрос"),
        ([], "неверный запрос"),
        ("macbook", "неверный запрос"),
    ],
)
def test_mistakes_are_explained(site, data, error):
    answer = site.post("/search", json=data)
    assert answer.status_code == 400 and error in answer.json()["error"]
    assert site.requested == []


def test_odd_bodies(site):
    kind = {"Content-Type": "application/json"}
    assert site.post("/search", content=b"{", headers=kind).status_code == 400
    assert site.post("/search", content=b"\xff\xfe", headers=kind).status_code == 400
    assert site.post("/download", json={"since": "вчера"}).status_code == 400


def test_a_correction_can_be_undone(site):
    answer = search(site, "Самсунк а54")
    assert answer["corrections"] == [["самсунк", "самсунг"]]
    assert answer["request"] == "самсунг а54"
    again = search(site, answer["as_typed"])
    assert again["corrections"] == [] and again["request"] == "самсунк а54"


def test_words_that_narrow_a_vague_search_are_ready_to_search(site, monkeypatch):
    report = ScanReport(narrowers=[Narrower("rf", 500_000, 4)])
    monkeypatch.setattr(web.Scanner, "scan", lambda self, plan, saved=(): report)
    answer = search(site, "объектив canon до 600 тыс")
    assert answer["narrower"] == [
        {"text": "rf — около 500 тыс. ₸, 4 продавца", "search": "объектив canon до 600 тыс rf"}
    ]


def test_an_empty_result_says_why(site):
    assert "не в бюджете (1)" in search(site, "fujifilm x-t30 до 100 тыс в Алматы")["notes"][0]


def test_other_sites_cannot_use_the_server(site):
    body = {"content": json.dumps({"text": "macbook"})}
    foreign = {"Origin": "https://evil.example", "Content-Type": "application/json"}
    assert site.post("/search", headers=foreign, **body).status_code == 403
    assert site.get("/", headers={"Host": "evil.example"}).status_code == 403
    # A form on another page can send only plain text without asking the browser first.
    assert site.post("/search", headers={"Content-Type": "text/plain"}, **body).status_code == 400
    assert site.requested == []


def test_a_page_from_downloads(site, monkeypatch):
    monkeypatch.setattr(web, "newest_download", lambda since: OLX if since == 5 else None)
    assert site.post("/download", json={"since": 1}).json() == {"page": None}
    assert site.post("/download", json={"since": 5}).json() == {"page": OLX}

    def refuse(since):
        raise PermissionError("Operation not permitted")

    monkeypatch.setattr(web, "newest_download", refuse)
    assert "не получилось" in site.post("/download", json={"since": 1}).json()["error"]
