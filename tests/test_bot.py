"""Bot behaviour against a fake Telegram; the marketplace scan is replaced by a fixed report."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest
from telegram.error import TelegramError

from olx_kaspi_parser.bot import MAX_ALERTS_PER_SCAN, Bot
from olx_kaspi_parser.config import Settings
from olx_kaspi_parser.matching import assess
from olx_kaspi_parser.models import Evaluation, SearchPlan, Usual
from olx_kaspi_parser.narrowing import Narrower
from olx_kaspi_parser.pipeline import ScanReport
from olx_kaspi_parser.reading import read
from olx_kaspi_parser.scoring import score
from olx_kaspi_parser.sources import Blocked, Page

CHAT = 7
PLAN = SearchPlan(title="macbook", max_price=450_000)
USUAL = Usual(price=400_000, low=340_000, high=470_000, sellers=5)


class FakeMessage:
    def __init__(self, text: str = "", chat_id: int = CHAT) -> None:
        self.text = text
        self.chat_id = chat_id
        self.replies: list[str] = []

    async def reply_text(self, text: str) -> None:
        self.replies.append(text)

    reply_html = reply_text


class FakeTelegram:
    def __init__(self) -> None:
        self.sent: list[tuple[int, str]] = []
        self.fail = False

    async def send_message(self, chat_id: int, text: str, **_) -> None:
        if self.fail:
            raise TelegramError("network")
        self.sent.append((chat_id, text))


def evaluate(listing):
    facts = read(listing)
    assessment = assess(PLAN, listing, facts)
    return Evaluation(listing, facts, assessment, USUAL, score(listing, assessment, USUAL))


@pytest.fixture
def bot(tmp_path, monkeypatch):
    monkeypatch.setenv("PARSER_DB", str(tmp_path / "bot.db"))
    monkeypatch.setenv("TELEGRAM_ALLOWED_CHATS", str(CHAT))
    bot = Bot(Settings.from_env())
    bot.report = ScanReport()
    monkeypatch.setattr(bot, "_scan", lambda search: bot.report)
    yield bot
    bot.store.close()


@pytest.fixture
def telegram():
    return FakeTelegram()


def send(bot, telegram, handler, text="", *args, chat_id=CHAT):
    message = FakeMessage(text, chat_id)
    context = SimpleNamespace(bot=telegram, args=list(args))
    asyncio.run(handler(SimpleNamespace(message=message), context))
    return message.replies


def test_a_request_is_saved_scanned_and_answered(bot, telegram, make_listing):
    bot.report = ScanReport([evaluate(make_listing(price=300_000))])
    replies = send(bot, telegram, bot.on_request, "MacBook Air M2 в Астане до 450 тыс")
    assert "Ищу: macbook air m2 · Астана · до 450 000 ₸" in replies[0]
    assert "новых выгодных: 1" in replies[1]
    assert telegram.sent[0][0] == CHAT and "на 25% дешевле обычного" in telegram.sent[0][1]
    assert bot.store.searches(CHAT)[0].plan.max_price == 450_000


def test_a_blocked_site_is_mentioned_in_the_answer(bot, telegram):
    bot.report = ScanReport(errors=["olx: HTTP 403"], blocked={"olx"})
    assert "Не отвечает программам: OLX" in send(bot, telegram, bot.on_request, "macbook")[1]


@pytest.mark.parametrize("text", ["до 100 тыс", "привет"])
def test_a_message_without_an_item_gets_a_hint_and_is_not_saved(bot, telegram, text):
    replies = send(bot, telegram, bot.on_request, text)
    assert len(replies) == 1 and "Не понял, какую вещь искать" in replies[0]
    assert "MacBook Air M2 в Астане" in replies[0]
    assert bot.store.searches() == []


def test_two_things_in_one_message_are_two_searches(bot, telegram):
    replies = send(bot, telegram, bot.on_request, "айфон 13 или 14 до 200 тыс")
    assert "Поиски сохранены: №1, №2" in replies[0]
    assert [search.plan.title for search in bot.store.searches(CHAT)] == ["айфон 13", "айфон 14"]


def test_a_correction_is_shown(bot, telegram):
    assert "Исправлено: самсунк → самсунг" in send(bot, telegram, bot.on_request, "самсунк а54")[0]


def test_a_listing_is_sent_again_only_when_cheaper(bot, telegram, make_listing):
    listing = make_listing(price=300_000)
    bot.report = ScanReport([evaluate(listing)])
    send(bot, telegram, bot.on_request, "macbook")
    send(bot, telegram, bot.on_scan, "", "1")
    assert len(telegram.sent) == 1

    bot.report = ScanReport([evaluate(replace(listing, price=280_000))])
    send(bot, telegram, bot.on_scan, "", "1")
    assert "<b>280 000 ₸</b> (было 300 000 ₸)" in telegram.sent[1][1]


def test_an_undelivered_alert_is_retried(bot, telegram, make_listing):
    bot.report = ScanReport([evaluate(make_listing(price=300_000))])
    telegram.fail = True
    assert "новых выгодных: 0" in send(bot, telegram, bot.on_request, "macbook")[1]
    telegram.fail = False
    send(bot, telegram, bot.on_scan, "", "1")
    assert len(telegram.sent) == 1


def test_alerts_per_scan_are_limited_and_weak_offers_skipped(bot, telegram, make_listing):
    good = [evaluate(make_listing(price=300_000)) for _ in range(MAX_ALERTS_PER_SCAN + 1)]
    bot.report = ScanReport([evaluate(make_listing(price=449_000)), *good])
    send(bot, telegram, bot.on_request, "macbook")
    assert len(telegram.sent) == MAX_ALERTS_PER_SCAN
    send(bot, telegram, bot.on_scan, "", "1")
    assert len(telegram.sent) == MAX_ALERTS_PER_SCAN + 1


def test_vague_prices_and_probable_copies_are_not_sent(bot, telegram, make_listing):
    vague = replace(USUAL, low=150_000, high=900_000)
    copy = replace(USUAL, original=900_000)
    few = replace(USUAL, few=True)
    bot.report = ScanReport(
        [
            # Scored as a good offer, so only what is known about its price can hold it back.
            replace(evaluate(make_listing(price=300_000)), usual=usual)
            for usual in (vague, copy, few)
        ],
        narrowers=[Narrower("pro", 700_000, 4)],
    )
    replies = send(bot, telegram, bot.on_request, "macbook")
    assert telegram.sent == []
    assert "Напишите точнее, например «macbook pro»" in replies[1]
    assert "pro — около 700 тыс. ₸, 4 продавца" in replies[1]


def test_a_site_that_refused_is_left_alone_for_a_day(bot, monkeypatch):
    asked = []

    class Site:
        def __init__(self, name):
            self.name = name

        def search(self, *_):
            asked.append(self.name)
            if self.name == "olx":
                raise Blocked("olx", "HTTP 403")
            return Page([])

    monkeypatch.undo()
    monkeypatch.setattr(
        "olx_kaspi_parser.bot.build_sources", lambda _: {n: Site(n) for n in ("olx", "kaspi")}
    )
    search = SimpleNamespace(plan=PLAN)
    assert bot._scan(search).blocked == bot._scan(search).blocked == {"olx"}
    assert asked == ["olx", "kaspi", "kaspi"]


def test_scheduled_scans_skip_paused_searches_and_removed_chats(bot, telegram, monkeypatch):
    active, paused = bot.store.add_search(PLAN, CHAT), bot.store.add_search(PLAN, CHAT)
    bot.store.add_search(PLAN, 999)
    send(bot, telegram, bot.on_pause, "", str(paused))
    scanned = []
    monkeypatch.setattr(bot, "_scan", lambda search: scanned.append(search.id) or ScanReport())
    asyncio.run(bot.scan_all(SimpleNamespace(bot=telegram)))
    assert scanned == [active]


def test_a_crashed_scan_does_not_stop_the_others(bot, telegram, monkeypatch):
    first, second = bot.store.add_search(PLAN, CHAT), bot.store.add_search(PLAN, CHAT)
    scanned = []

    def scan(search):
        scanned.append(search.id)
        if search.id == first:
            raise RuntimeError("boom")
        return ScanReport()

    monkeypatch.setattr(bot, "_scan", scan)
    asyncio.run(bot.scan_all(SimpleNamespace(bot=telegram)))
    assert scanned == [first, second]


def test_commands(bot, telegram):
    assert "Поисков пока нет" in send(bot, telegram, bot.on_list)[0]
    search = bot.store.add_search(PLAN, CHAT)
    send(bot, telegram, bot.on_pause, "", str(search))
    assert send(bot, telegram, bot.on_list) == [f"№{search} macbook (на паузе)"]
    assert send(bot, telegram, bot.on_resume, "", str(search)) == ["Поиск снова работает."]
    assert "Укажите номер" in send(bot, telegram, bot.on_scan, "", "abc")[0]
    assert send(bot, telegram, bot.on_delete, "", "404") == ["Нет такого поиска."]
    assert send(bot, telegram, bot.on_delete, "", str(search)) == ["Поиск удалён."]


def test_strangers_only_learn_their_chat_id(bot, telegram):
    assert "555" in send(bot, telegram, bot.on_help, chat_id=555)[0]
    assert "/list" in send(bot, telegram, bot.on_help)[0]


def test_only_help_is_open_to_strangers(bot, monkeypatch):
    monkeypatch.setattr(bot, "settings", replace(bot.settings, telegram_token="1:test"))
    app = bot.application()
    message = {"message_id": 1, "date": 0, "chat": {"id": 555, "type": "private"}}
    from telegram import Update

    def handlers_for(text):
        entity = {"type": "bot_command", "offset": 0, "length": len(text)}
        entities = [entity] if text.startswith("/") else []
        data = {"update_id": 1, "message": {**message, "text": text, "entities": entities}}
        update = Update.de_json(data, SimpleNamespace(username="olx-kaspi-parser", defaults=None))
        return [
            h.callback.__name__
            for h in app.handlers[0]
            if h.check_update(update) not in (None, False)
        ]

    assert handlers_for("/start") == ["on_help"]
    for text in ("/list", "/scan", "/pause", "/resume", "/delete", "macbook"):
        assert handlers_for(text) == []
