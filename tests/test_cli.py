"""The command line, run on saved pages so that nothing touches the network."""

import httpx
import pytest
from conftest import FIXTURES

from olx_kaspi_parser import cli


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    def refuse(self, request):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)
    monkeypatch.setenv("PARSER_DB", str(tmp_path / "cli.db"))
    monkeypatch.setenv("PARSER_REQUEST_INTERVAL", "0")


def search(*args):
    return cli.main(["search", "fujifilm x-t30", *args])


def test_saved_pages_replace_requests_to_their_sites(capsys):
    pages = [
        arg for site in ("olx", "kaspi") for arg in ("--page", f"{FIXTURES}/{site}_search.html")
    ]
    assert search(*pages) == 0
    output = capsys.readouterr()
    assert "Просмотрено 4, подходит 4, показано 4." in output.err
    assert "offline" not in output.err
    rows = [line.split("\t") for line in output.out.splitlines()]
    assert ["270000", "", "Fujifilm X-T30", "Алматы"] in [row[1:5] for row in rows]
    assert all(row[5].startswith("https://") for row in rows)


def test_the_request_filters_and_the_limit_shortens(capsys):
    page = ("--page", f"{FIXTURES}/olx_search.html", "--source", "olx")
    assert search("в", "Таразе", *page) == 0
    assert "Просмотрено 2, подходит 1, показано 1." in capsys.readouterr().err
    assert search(*page, "--limit", "1") == 0
    assert "Просмотрено 2, подходит 2, показано 1." in capsys.readouterr().err


def test_an_unreachable_site_is_a_warning(capsys):
    assert search("--source", "kaspi") == 0
    assert "Kaspi: нет связи с сайтом (offline)" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("page", "error"),
    [("kaspi_listing.html", "не страница поиска"), ("missing.html", "No such file")],
)
def test_a_wrong_page_file_is_an_error(capsys, page, error):
    assert search("--page", f"{FIXTURES}/{page}") == 1
    assert error in " ".join(capsys.readouterr().err.split())


def test_without_arguments_the_search_page_opens(monkeypatch):
    served = []
    monkeypatch.setattr(cli.web, "serve", served.append)
    assert cli.main([]) == 0
    assert served[0].address == ("127.0.0.1", 8770)


def test_a_bad_setting_is_named(capsys, monkeypatch):
    monkeypatch.setenv("PARSER_PAGES", "many")
    assert search() == 1
    assert "PARSER_PAGES" in capsys.readouterr().err


def test_the_bot_needs_a_token(capsys, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert cli.main(["bot"]) == 1
    assert "TELEGRAM_BOT_TOKEN" in capsys.readouterr().err
