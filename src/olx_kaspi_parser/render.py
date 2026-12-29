"""The same card as a Telegram message and as lines in a terminal."""

from __future__ import annotations

from html import escape

from rich.text import Text

from .models import Evaluation
from .report import Card, card, money


def telegram(evaluation: Evaluation, previous_price: int | None = None) -> str:
    """Telegram HTML: price and verdict first, then why, then the link."""
    offer = card(evaluation)
    price = f"<b>{offer.price}</b>"
    if previous_price is not None:
        price += f" (было {money(previous_price)})"
    lines = [f"<b>{escape(offer.title)}</b>", f"{price} · {escape(offer.place)}"]
    if offer.specs:
        lines.append(escape(offer.specs))
    lines.append(f"📊 {_verdict(offer)}")
    if offer.why:
        lines.append(escape(_why(offer)))
    lines += [f"⚠️ {escape(text)}" for text in offer.warnings]
    for sign, remarks in (("➕", offer.good), ("➖", offer.bad), ("❓", offer.ask)):
        if remarks:
            lines.append(f"{sign} {escape('; '.join(remarks))}")
    lines.append(f'<a href="{escape(offer.url, quote=True)}">Открыть объявление</a>')
    return "\n".join(lines)


def terminal(evaluation: Evaluation) -> Text:
    offer = card(evaluation)
    color = "green" if (offer.percent or 0) >= 3 else "red" if (offer.percent or 0) <= -3 else ""
    text = Text(f"{evaluation.score.value:4.1f}  ", style="bold")
    text.append(f"{offer.title} — {offer.price}\n", style="bold")
    indent = " " * 6
    details = " · ".join(part for part in (offer.place, offer.specs) if part)
    text.append(f"{indent}{details}\n", style="not bold dim")
    text.append(f"{indent}{_verdict(offer)}\n", style=f"not bold {color}")
    if offer.why:
        text.append(f"{indent}{_why(offer)}\n", style="not bold dim")
    for sign, remarks in (
        ("!", offer.warnings),
        ("+", offer.good),
        ("-", offer.bad),
        ("?", offer.ask),
    ):
        if remarks:
            text.append(f"    {sign} {'; '.join(remarks)}\n", style="not bold")
    text.append(f"{indent}{offer.url}\n", style="not bold dim")
    return text


def _verdict(offer: Card) -> str:
    return ", ".join(part for part in (offer.verdict, offer.usual) if part)


def _why(offer: Card) -> str:
    return f"Оценка: {', '.join(offer.why)}"
