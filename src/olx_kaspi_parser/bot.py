"""Telegram front end: describe what you want in plain text, get alerts for good offers.

Scans run in a worker thread with their own SQLite connection, so the bot stays responsive
while marketplaces are read.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from telegram import Message, Update
from telegram.constants import ParseMode
from telegram.error import InvalidToken, TelegramError
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from . import render
from .config import Settings
from .models import SITES, Evaluation, SourceName
from .pipeline import Scanner, ScanReport
from .report import narrower, request_summary
from .request import parse_request
from .sources import HttpClient, build_sources
from .store import SavedSearch, Store

log = logging.getLogger(__name__)
Context = ContextTypes.DEFAULT_TYPE

MAX_ALERTS_PER_SCAN = 5
_REFUSAL_PAUSE = 24 * 3600  # seconds without requests to a site that refused

HELP = """\
Напишите, что ищете, одним сообщением:
<i>MacBook Air M2 в Астане до 450 тыс</i>

/list — ваши поиски
/scan N — проверить поиск N сейчас
/pause N, /resume N, /delete N"""


class Bot:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.store = Store(settings.db_path)
        self.scan_lock = asyncio.Lock()
        self.refused: dict[SourceName, float] = {}  # when a site last refused the bot

    def application(self) -> Application[Any, Any, Any, Any, Any, Any]:
        # A message is answered at once even while an earlier one waits for its scan.
        app = (
            Application.builder()
            .token(self.settings.telegram_token)
            .concurrent_updates(True)
            .build()
        )
        allowed = filters.Chat(chat_id=self.settings.allowed_chats)
        app.add_handler(CommandHandler(["start", "help"], self.on_help))
        for name, handler in (
            ("list", self.on_list),
            ("scan", self.on_scan),
            ("pause", self.on_pause),
            ("resume", self.on_resume),
            ("delete", self.on_delete),
        ):
            app.add_handler(CommandHandler(name, handler, filters=allowed))
        app.add_handler(MessageHandler(allowed & filters.TEXT & ~filters.COMMAND, self.on_request))
        assert app.job_queue is not None  # python-telegram-bot[job-queue] is a dependency
        app.job_queue.run_repeating(
            self.scan_all, interval=self.settings.scan_minutes * 60, first=30
        )
        return app

    async def on_help(self, update: Update, context: Context) -> None:
        message = _message(update)
        if message.chat_id in self.settings.allowed_chats:
            await message.reply_html(HELP)
        else:
            await message.reply_text(
                f"Это личный бот. Номер вашего чата: {message.chat_id}. "
                "Владелец бота может добавить его в TELEGRAM_ALLOWED_CHATS."
            )

    async def on_request(self, update: Update, context: Context) -> None:
        message = _message(update)
        text = (message.text or "").strip()
        try:
            request = parse_request(text)
        except ValueError as exc:
            await message.reply_html(f"{_sentence(str(exc))}\n\n{HELP}")
            return
        searches = [
            SavedSearch(self.store.add_search(plan, message.chat_id), message.chat_id, plan, True)
            for plan in request.plans
        ]
        lines = [f"Исправлено: {typed} → {meant}" for typed, meant in request.corrections]
        lines.append(f"Ищу: {request_summary(request.plans)}")
        numbers = ", ".join(f"№{search.id}" for search in searches)
        saved = "Поиск сохранён" if len(searches) == 1 else "Поиски сохранены"
        await message.reply_text("\n".join(lines) + f"\n\n{saved}: {numbers}. Проверяю.")
        for search in searches:
            await message.reply_text(await self._scan_and_alert(context, search))

    async def on_list(self, update: Update, context: Context) -> None:
        message = _message(update)
        lines = [
            f"№{s.id} {s.plan.title}" + ("" if s.active else " (на паузе)")
            for s in self.store.searches(message.chat_id)
        ]
        await message.reply_text("\n".join(lines) or "Поисков пока нет. Напишите, что ищете.")

    async def on_scan(self, update: Update, context: Context) -> None:
        message = _message(update)
        number = _number(context)
        search = next((s for s in self.store.searches(message.chat_id) if s.id == number), None)
        if search is None:
            await message.reply_text("Укажите номер поиска из /list, например /scan 1")
            return
        await message.reply_text(await self._scan_and_alert(context, search))

    async def on_pause(self, update: Update, context: Context) -> None:
        message = _message(update)
        done = self.store.set_active(_number(context), message.chat_id, False)
        await message.reply_text("Поиск на паузе." if done else "Нет такого поиска.")

    async def on_resume(self, update: Update, context: Context) -> None:
        message = _message(update)
        done = self.store.set_active(_number(context), message.chat_id, True)
        await message.reply_text("Поиск снова работает." if done else "Нет такого поиска.")

    async def on_delete(self, update: Update, context: Context) -> None:
        message = _message(update)
        done = self.store.delete_search(_number(context), message.chat_id)
        await message.reply_text("Поиск удалён." if done else "Нет такого поиска.")

    async def scan_all(self, context: Context) -> None:
        for search in self.store.searches():
            if search.active and search.chat_id in self.settings.allowed_chats:
                await self._scan_and_alert(context, search)

    async def _scan_and_alert(self, context: Context, search: SavedSearch) -> str:
        """Scan, send new finds and return a one-line summary for whoever asked."""
        async with self.scan_lock:
            try:
                report = await asyncio.to_thread(self._scan, search)
            except Exception:
                log.exception("scan of search %s failed", search.id)
                return "Проверка не удалась, подробности в журнале бота."
        for error in report.errors:
            log.warning("search %s: %s", search.id, error)

        sent = 0
        for evaluation, previous_price in self._news(search, report)[:MAX_ALERTS_PER_SCAN]:
            try:
                await context.bot.send_message(
                    search.chat_id,
                    render.telegram(evaluation, previous_price),
                    parse_mode=ParseMode.HTML,
                )
            except TelegramError as exc:
                # Not recorded as sent, so the next scan tries again.
                log.warning("alert for search %s not delivered: %s", search.id, exc)
                break
            self.store.record_alert(search.id, evaluation.listing)
            sent += 1

        summary = (
            f"Проверено объявлений: {len(report.evaluations)}, "
            f"подходит: {len(report.suitable)}, новых выгодных: {sent}."
        )
        if report.blocked:
            names = ", ".join(SITES[name] for name in sorted(report.blocked))
            summary += f" Не отвечает программам: {names}, этот сайт смотрите на странице поиска."
        return "\n".join([*report.notes, summary, *_narrowing(search, report)])

    def _news(self, search: SavedSearch, report: ScanReport) -> list[tuple[Evaluation, int | None]]:
        """Good offers not sent yet, or sent at a higher price (returned alongside)."""
        news: list[tuple[Evaluation, int | None]] = []
        for evaluation in report.suitable:
            usual = evaluation.usual
            if evaluation.score.value < self.settings.alert_score or not usual:
                continue
            if usual.vague or usual.original or usual.few:  # nothing to call a bargain
                continue
            price = evaluation.listing.price
            sent, sent_price = self.store.alerted_price(search.id, evaluation.listing.uid)
            if not sent:
                news.append((evaluation, None))
            elif price is not None and sent_price is not None and price < sent_price:
                news.append((evaluation, sent_price))
        return news

    def _scan(self, search: SavedSearch) -> ScanReport:
        """Runs in a worker thread, so it opens its own connection and HTTP session."""
        store = Store(self.settings.db_path)
        http = HttpClient(min_interval=self.settings.request_interval)
        try:
            scanner = Scanner(store, build_sources(http), self.settings.pages)
            now = time.monotonic()
            silent = {name for name, since in self.refused.items() if now - since < _REFUSAL_PAUSE}
            report = scanner.scan(search.plan.on(set(search.plan.sources) - silent))
            self.refused.update(dict.fromkeys(report.blocked, now))
            report.blocked |= silent
            return report
        finally:
            http.close()
            store.close()


def _narrowing(search: SavedSearch, report: ScanReport) -> list[str]:
    """Vague prices send nothing, so the bot says how to search more precisely."""
    if not report.narrowers:
        return []
    example = f"{search.plan.title} {report.narrowers[0].word}"
    return [
        f"Цены на такое очень разные, выгодное не выбрать. Напишите точнее, например «{example}»:",
        *(narrower(word) for word in report.narrowers),
    ]


def _message(update: Update) -> Message:
    assert update.message is not None  # every handler is registered for messages only
    return update.message


def _sentence(text: str) -> str:
    return f"{text[0].upper()}{text[1:]}."


def _number(context: Context) -> int:
    """The search number after a command; -1, which no search has, when it is missing."""
    try:
        return int(context.args[0]) if context.args else -1
    except ValueError:
        return -1


def run(settings: Settings) -> None:
    if not settings.telegram_token:
        raise ValueError("не задан TELEGRAM_BOT_TOKEN, его выдаёт @BotFather")
    # Edited messages would arrive without `update.message`.
    try:
        Bot(settings).application().run_polling(allowed_updates=[Update.MESSAGE])
    except InvalidToken:
        raise ValueError("Telegram не принял TELEGRAM_BOT_TOKEN, проверьте его") from None
