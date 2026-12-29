"""Page parsing and HTTP behaviour. Fixtures copy each site's markup with invented listings."""

import json

import httpx
import pytest
from conftest import FIXTURES, read_fixture

from olx_kaspi_parser.sources import (
    Blocked,
    Gone,
    HttpClient,
    Kaspi,
    Olx,
    RateLimited,
    SourceError,
    recognize,
)
from olx_kaspi_parser.sources.base import parse_price
from olx_kaspi_parser.sources.kaspi import parse_detail


def client(handler, robots: httpx.Response | None = None) -> HttpClient:
    """A client whose requests are answered by `handler`, except the one for robots.txt."""

    def answer(request):
        if request.url.path == "/robots.txt":
            return robots or httpx.Response(404)
        return handler(request)

    return HttpClient(min_interval=0, transport=httpx.MockTransport(answer))


def test_olx_cards():
    page = Olx(client(None)).parse_search(read_fixture("olx_search.html"))
    first, second = page.listings
    assert (first.uid, first.title) == ("olx:900000001", "Fujifilm X-T30 & 18-55 kit")
    assert (first.price, first.city, first.condition) == (315_000, "Астана", "Б/у")
    assert first.url == "https://www.olx.kz/d/obyavlenie/fujifilm-x-t30-kit-IDaaaa1.html"
    assert (second.price, second.city, second.condition) == (None, "Тараз", "Новый")
    assert page.has_next


def test_cards_without_an_id_or_with_a_foreign_link_are_skipped():
    page = Olx(client(None)).parse_search(read_fixture("olx_search.html"))
    assert len(page.warnings) == 2
    assert "evil.example" in page.warnings[0]


def test_kaspi_cards():
    page = Kaspi(client(None)).parse_search(read_fixture("kaspi_search.html"))
    first, second = page.listings
    assert (first.uid, first.price, first.city) == ("kaspi:800000001", 270_000, "Алматы")
    assert first.url == "https://obyavleniya.kaspi.kz/a/fujifilm-x-t30-800000001/"
    assert first.description.startswith("Камера в отличном состоянии")
    assert not first.detail_complete
    assert (second.price, second.city) == (None, "Усть-Каменогорск")
    assert page.has_next and len(page.warnings) == 1


def test_kaspi_listing_page_adds_condition_and_an_anonymous_seller():
    card = Kaspi(client(None)).parse_search(read_fixture("kaspi_search.html")).listings[0]
    listing = parse_detail(card, read_fixture("kaspi_listing.html"))
    assert listing.description.endswith("кадров. В комплекте две батареи.")
    assert listing.condition == "Б/у"
    assert listing.detail_complete
    assert listing.seller_key and "Выдуманный" not in listing.seller_key


def test_kaspi_listing_page_with_unknown_markup_is_an_error():
    card = Kaspi(client(None)).parse_search(read_fixture("kaspi_search.html")).listings[0]
    with pytest.raises(SourceError, match="незнакомая страница"):
        parse_detail(card, "<html><body>captcha</body></html>")


def olx_page(*ads) -> str:
    """The data that OLX puts into its page for its own scripts."""
    state = json.dumps({"listing": {"listing": {"ads": list(ads)}}}, ensure_ascii=False)
    return f"<script>window.__PRERENDERED_STATE__= {json.dumps(state)};\nwindow.x = 1;</script>"


def olx_ad(**changes):
    ad = {
        "id": 900000010,
        "title": "MacBook  Air M2",
        "url": "https://www.olx.kz/d/obyavlenie/macbook-air-m2-IDaaaa9.html",
        "price": {"regularPrice": {"value": 380000, "currencyCode": "KZT"}},
        "location": {"cityName": "Астана"},
        "description": "Батарея 90%<br />Без ремонта",
        "params": [{"key": "state", "value": "Б/у"}],
        "photos": ["https://img.example/1.jpg"],
        "user": {"id": 5},
    }
    return {**ad, **changes}


def test_olx_page_data_has_the_full_description_and_the_seller():
    listing = Olx(client(None)).parse_search(olx_page(olx_ad())).listings[0]
    assert (listing.uid, listing.title) == ("olx:900000010", "MacBook Air M2")
    assert (listing.price, listing.city, listing.condition) == (380_000, "Астана", "Б/у")
    assert listing.description == "Батарея 90%\nБез ремонта"
    assert (listing.seller_key, listing.image) == ("5", "https://img.example/1.jpg")
    assert listing.detail_complete


def test_olx_page_data_with_gaps():
    dollars = olx_ad(price={"regularPrice": {"value": 500, "currencyCode": "USD"}})
    bare = olx_ad(price=None, location=None, description=None, params=[], photos=None, user=None)
    foreign = olx_ad(url="https://evil.example/d/x")
    page = Olx(client(None)).parse_search(olx_page(dollars, bare, foreign, {"id": 1}))
    assert [listing.price for listing in page.listings] == [None, None]
    assert len(page.warnings) == 2


@pytest.mark.parametrize("state", ["", '"{}"', '"not json"', "{broken"])
def test_olx_cards_are_the_fallback_for_unknown_page_data(state):
    html = f"<script>window.__PRERENDERED_STATE__= {state}</script>" + read_fixture(
        "olx_search.html"
    )
    assert len(Olx(client(None)).parse_search(html).listings) == 2


def test_search_urls():
    kaspi, olx = Kaspi(client(None)), Olx(client(None))
    assert kaspi.search_url("MacBook 16/512") == "https://obyavleniya.kaspi.kz/k--macbook-16-512/"
    assert kaspi.search_url("ps5", 2, "Алматы") == (
        "https://obyavleniya.kaspi.kz/almaty/k--ps5/?page=2"
    )
    assert olx.search_url("iphone 13", 2) == "https://www.olx.kz/list/q-iphone-13/?page=2"
    assert olx.search_url("ps5", city="Алматы") == "https://www.olx.kz/alma-ata/q-ps5/"
    assert olx.search_url("ps5", city="Астана") == "https://www.olx.kz/astana/q-ps5/"


def test_saved_pages_are_recognized_by_canonical_link():
    names = {path.name: recognize(path.read_text("utf-8")) for path in FIXTURES.glob("*.html")}
    assert names == {
        "olx_search.html": "olx",
        "kaspi_search.html": "kaspi",
        "kaspi_listing.html": None,
    }


@pytest.mark.parametrize(
    ("text", "price"),
    [
        ("270 000 ₸", 270_000),
        ("270\u00a0000 ₸", 270_000),
        ("315 000 тг.", 315_000),
        ("Договорная", None),
        ("Обмен", None),
        ("500 $", None),
        ("0 тг.", None),
        ("", None),
    ],
)
def test_parse_price(text, price):
    assert parse_price(text) == price


@pytest.mark.parametrize(
    ("status", "headers", "error"),
    [
        (403, {}, Blocked),
        (401, {}, Blocked),
        (404, {}, Gone),
        (429, {}, RateLimited),
        (503, {"Retry-After": "120"}, RateLimited),
        (500, {}, SourceError),
        (302, {"Location": "https://elsewhere.example/"}, SourceError),
    ],
)
def test_http_statuses(status, headers, error):
    http = client(lambda request: httpx.Response(status, headers=headers))
    with pytest.raises(error) as caught:
        http.get("olx", "https://www.olx.kz/")
    assert type(caught.value) is error


def test_retry_after_is_respected():
    http = client(lambda request: httpx.Response(429, headers={"Retry-After": "900"}))
    with pytest.raises(RateLimited) as caught:
        http.get("olx", "https://www.olx.kz/")
    assert caught.value.retry_after == 900


def test_network_failure_is_a_source_error():
    def fail(request):
        raise httpx.ConnectError("no route")

    with pytest.raises(SourceError, match="no route"):
        client(fail).get("olx", "https://www.olx.kz/")


def test_a_hanging_request_is_repeated_once():
    asked = []

    def hang(request):
        asked.append(request)
        if len(asked) == 1 or request.url.path == "/slow":
            raise httpx.ReadTimeout("timed out")
        return httpx.Response(200, text="ok")

    assert client(hang).get("olx", "https://www.olx.kz/") == "ok"
    with pytest.raises(SourceError, match="долго не отвечает"):
        client(hang).get("olx", "https://www.olx.kz/slow")
    assert len(asked) == 4


def test_client_identifies_itself():
    seen = []
    http = client(lambda request: seen.append(request) or httpx.Response(200, text="ok"))
    http.get("olx", "https://www.olx.kz/")
    assert seen[0].headers["User-Agent"].startswith("olx-kaspi-parser/")


def test_requests_to_one_host_are_spaced(monkeypatch):
    slept = []
    monkeypatch.setattr("olx_kaspi_parser.sources.base.time.sleep", slept.append)
    http = HttpClient(
        min_interval=5, transport=httpx.MockTransport(lambda request: httpx.Response(200))
    )
    http.get("olx", "https://www.olx.kz/a")  # robots.txt and the page
    assert len(slept) == 1 and 4 < slept[0] <= 5


# -- the rules of a site ----------------------------------------------------------------------


def test_robots_txt_is_read_once_before_the_first_page():
    asked = []

    def answer(request):
        asked.append(request.url.path)
        return httpx.Response(200, text="User-agent: *\nDisallow: /app/*\nDisallow: /*view=")

    http = HttpClient(0, transport=httpx.MockTransport(answer))
    http.get("kaspi", "https://obyavleniya.kaspi.kz/k--ps5/")
    http.get("kaspi", "https://obyavleniya.kaspi.kz/k--ps5/?page=2")
    assert asked == ["/robots.txt", "/k--ps5/", "/k--ps5/"]
    with pytest.raises(Blocked, match=r"robots\.txt"):
        http.get("kaspi", "https://obyavleniya.kaspi.kz/k--ps5/?view=list")
    assert len(asked) == 3


@pytest.mark.parametrize(("status", "error"), [(403, Blocked), (429, RateLimited)])
def test_a_site_that_refuses_its_robots_txt_is_not_read(status, error):
    asked = []
    http = client(asked.append, robots=httpx.Response(status))
    for _ in range(2):
        with pytest.raises(error):
            http.get("olx", "https://www.olx.kz/list/")
    assert asked == []


def test_a_site_that_refused_is_not_asked_again():
    asked = []
    http = client(lambda request: asked.append(request) or httpx.Response(403))
    for page in (1, 2):
        with pytest.raises(Blocked):
            http.get("olx", f"https://www.olx.kz/list/?page={page}")
    assert len(asked) == 1


def test_a_site_that_asked_to_wait_is_asked_again_after_the_pause(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("olx_kaspi_parser.sources.base.time.monotonic", lambda: clock[0])
    answers = [httpx.Response(429, headers={"Retry-After": "120"}), httpx.Response(200)]
    http = client(lambda request: answers.pop(0))
    for _ in range(2):
        with pytest.raises(RateLimited):
            http.get("kaspi", "https://obyavleniya.kaspi.kz/k--ps5/")
    clock[0] += 121
    http.get("kaspi", "https://obyavleniya.kaspi.kz/k--ps5/")
    assert answers == []


def test_the_pause_that_a_site_asks_for_is_kept(monkeypatch):
    slept = []
    monkeypatch.setattr("olx_kaspi_parser.sources.base.time.sleep", slept.append)
    robots = httpx.Response(200, text="User-agent: *\nCrawl-delay: 7")
    http = client(lambda request: httpx.Response(200), robots)
    http.get("olx", "https://www.olx.kz/a")
    assert 6 < slept[0] <= 7
