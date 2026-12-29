"""The command line: a search page without arguments, one search, or the Telegram bot."""

from __future__ import annotations

import argparse
import logging
import sys
from io import TextIOWrapper
from pathlib import Path

from rich.console import Console
from rich.markup import escape

from . import web
from .config import Settings
from .pipeline import Scanner, ScanReport
from .render import terminal
from .report import narrower, request_summary, why_nothing
from .request import Request, parse_request
from .saved import page_text, read_page
from .sources import HttpClient, build_sources
from .store import Store

_ABOUT = """\
Находит б/у вещи на OLX.kz и Kaspi Объявлениях, которые стоят дешевле обычного.
Без команды открывает страницу поиска в браузере."""

console = Console()
messages = Console(stderr=True, highlight=False)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, TextIOWrapper):  # Windows pipes may lack "₸" and emoji
            stream.reconfigure(errors="replace")
    args = _parser().parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    try:
        settings = Settings.from_env()
        match args.command:
            case "search":
                _search(args, settings)
            case "bot":
                _bot(settings)
            case _:
                web.serve(settings)
    except (OSError, ValueError) as exc:
        messages.print(f"[red]Ошибка:[/red] {escape(str(exc))}")
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="olx-kaspi-parser",
        description=_ABOUT,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command")

    search = commands.add_parser("search", help="один поиск, лучшие предложения в терминал")
    search.add_argument("request", nargs="+", help='например: "macbook air m2 в Астане до 450 тыс"')
    search.add_argument(
        "--source",
        choices=["olx", "kaspi"],
        action="append",
        dest="sources",
        help="искать только на этом сайте; можно указать дважды",
    )
    search.add_argument("--pages", type=int, help="сколько страниц читать на каждом сайте")
    search.add_argument(
        "--page",
        type=Path,
        action="append",
        default=[],
        dest="saved_pages",
        metavar="ФАЙЛ",
        help="страница поиска, сохранённая из браузера; этот сайт программа тогда не открывает",
    )
    search.add_argument("--limit", type=int, default=10, help="сколько предложений показать")

    commands.add_parser("bot", help="запустить Telegram-бота")
    return parser


def _bot(settings: Settings) -> None:
    try:
        from .bot import run
    except ImportError as exc:
        raise ValueError("для бота нужен ещё один пакет: uv sync --extra bot") from exc
    run(settings)


def _search(args: argparse.Namespace, settings: Settings) -> None:
    request = parse_request(" ".join(args.request))
    http = HttpClient(min_interval=settings.request_interval)
    store = Store(settings.db_path)
    try:
        sources = build_sources(http)
        saved = [
            listing
            for path in args.saved_pages
            for listing in read_page(page_text(path.read_bytes()), sources).listings
        ]
        read = {listing.source for listing in saved}
        with messages.status("читаю объявления") as status:
            scanner = Scanner(store, sources, args.pages or settings.pages, progress=status.update)
            report = ScanReport.merged(
                scanner.scan(plan.on(set(args.sources or plan.sources) - read), saved)
                for plan in request.plans
            )
    finally:
        http.close()
        store.close()
    _print(request, report, args.limit)


def _print(request: Request, report: ScanReport, limit: int) -> None:
    """Cards for people, tab-separated lines for pipes."""
    shown = report.suitable[:limit]
    for typed, meant in request.corrections:
        messages.print(f"Исправлено: {escape(typed)} → {escape(meant)}")
    if request.corrections:
        messages.print('Чтобы искать как написано, возьмите слова в "кавычки".', style="dim")
    for note in report.notes:
        messages.print(escape(note))
    if console.is_terminal:
        console.print(f"Ищу: {escape(request_summary(request.plans))}\n", highlight=False)
        for evaluation in shown:
            console.print(terminal(evaluation), highlight=False, soft_wrap=True)
    else:
        for e in shown:
            item, usual = e.listing, e.usual.price if e.usual and not e.usual.few else ""
            print(e.score.value, item.price or "", usual, item.title, item.city, item.url, sep="\t")
    messages.print(
        f"Просмотрено {len(report.evaluations)}, подходит {len(report.suitable)}, "
        f"показано {len(shown)}."
    )
    if not shown:
        messages.print(escape(why_nothing(report.evaluations)))
    if report.narrowers:
        messages.print("Цены на такое очень разные. Уточните поиск одним из слов:")
        for word in report.narrowers:
            messages.print(f"  {escape(narrower(word))}")
    for error in report.errors:
        messages.print(f"[yellow]{escape(error)}[/yellow]")
    if report.blocked:
        messages.print(
            "Откройте поиск в своём браузере, сохраните страницу и передайте её: --page ФАЙЛ",
            style="dim",
        )


if __name__ == "__main__":
    sys.exit(main())
