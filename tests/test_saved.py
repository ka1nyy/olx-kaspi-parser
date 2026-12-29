import os
import plistlib
import time

import pytest
from conftest import read_fixture

from olx_kaspi_parser.saved import newest_download, page_text, read_page
from olx_kaspi_parser.sources import HttpClient, build_sources

OLX = read_fixture("olx_search.html")


def archive(html: str) -> bytes:
    page = {"WebMainResource": {"WebResourceData": html.encode()}}
    return plistlib.dumps(page, fmt=plistlib.FMT_BINARY)


def test_page_text():
    assert page_text(OLX.encode()) == page_text(archive(OLX)) == OLX
    with pytest.raises(ValueError, match="Safari"):
        page_text(b"bplist00 broken")


def test_read_page_explains_a_wrong_file():
    sources = build_sources(HttpClient())
    assert len(read_page(OLX, sources).listings) == 2
    with pytest.raises(ValueError, match="не страница поиска"):
        read_page("<html>", sources)
    with pytest.raises(ValueError, match="нет объявлений"):
        read_page(OLX.split("<body>")[0], sources)


def test_newest_download(tmp_path):
    def save(name, content, age=2.0):
        (tmp_path / name).write_bytes(content)
        moment = time.time() - age
        os.utime(tmp_path / name, (moment, moment))

    since = time.time() - 60
    save("old.html", OLX.encode(), age=100)
    assert newest_download(since, tmp_path) is None
    save("other.html", b"<html>something else</html>")
    save("broken.webarchive", b"bplist00 broken")
    save("photo.jpg", OLX.encode())
    save("half.html", OLX.encode(), age=0)
    assert newest_download(since, tmp_path) is None
    save("page.webarchive", archive(OLX), age=5)
    assert newest_download(since, tmp_path) == OLX
