"""What to tell a person about an offer, in Russian: the verdict, pros, cons and questions."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from .identity import UNITS, item
from .models import Evaluation, Fact, Facts, Listing, SearchPlan, Usual
from .narrowing import Narrower
from .questions import questions
from .sizes import fits
from .specs import BY_MODEL
from .traits import WORD
from .words import fold, stem, words

_SMALL_DIFFERENCE = 3  # percent; below it the price is simply the usual one
_GOOD_BATTERY = 85
_WEAK_BATTERY = 80
_MOST_REASONS = 4  # of an estimate, on a card

# topic: (what to say when yes, what to say when no); empty: nothing worth saying.
_GOOD = {
    "repaired": ("", "без ремонта"),
    "warranty": ("на гарантии", ""),
    "box": ("с коробкой", ""),
    "complete": ("полный комплект", ""),
    "receipt": ("есть чек или документы", ""),
    "scratches": ("", "без царапин"),
    "bargain": ("есть торг", ""),
    "delivery": ("есть доставка", ""),
}
_BAD = {
    "locked": ("заблокирован или привязан к чужому аккаунту", ""),
    "for_parts": ("продают на запчасти", ""),
    "screen_broken": ("повреждён экран", ""),
    "cracked": ("есть трещины или сколы", ""),
    "screen_replaced": ("меняли экран", ""),
    "battery_replaced": ("меняли батарею", ""),
    "repaired": ("был в ремонте", ""),
    "scratches": ("есть царапины", ""),
    "box": ("", "без коробки"),
    "warranty": ("", "без гарантии"),
    "bargain": ("", "без торга"),
}
_KINDS = {
    "accessory": "похоже, это не сама вещь",
    "part": "это запчасть",
    "wanted": "это объявление о покупке",
    "rental": "это аренда",
    "service": "это услуга",
    "copy": "это копия",
    "several": "продавец предлагает разные модели, цена может быть за другую",
}


@dataclass(slots=True)
class Card:
    title: str
    price: str
    place: str
    url: str
    image: str
    specs: str
    verdict: str
    usual: str
    percent: int | None  # below the usual price; negative when above
    position: tuple[float, float] | None  # edges of the usual range relative to the usual price
    why: list[str] = field(default_factory=list)  # what the usual price is made of
    good: list[str] = field(default_factory=list)
    bad: list[str] = field(default_factory=list)
    ask: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def card(evaluation: Evaluation) -> Card:
    listing, facts, usual = evaluation.listing, evaluation.facts, evaluation.usual
    discount = usual.discount(listing.price) if usual else None
    percent = None if discount is None else round(discount * 100)
    if usual and usual.original:
        percent, verdict = None, f"похоже на копию: оригиналы здесь около {rounded(usual.original)}"
    elif usual and usual.few:
        sellers = f"{usual.sellers} {plural(usual.sellers, 'продавец', 'продавца', 'продавцов')}"
        verdict = f"оригиналов здесь мало для сравнения: {sellers}, около {rounded(usual.price)}"
    elif usual and usual.vague:
        percent, verdict = None, "цены на такое очень разные, сравните модели"
    elif percent is None:
        verdict = "мало похожих предложений для сравнения"
    elif abs(percent) < _SMALL_DIFFERENCE:
        verdict = "обычная цена"
    else:
        verdict = f"на {abs(percent)}% {'дешевле' if percent > 0 else 'дороже'} обычного"
    result = Card(
        title=listing.title,
        price=money(listing.price),
        place=" · ".join(part for part in (listing.city, urlsplit(listing.url).hostname) if part),
        url=listing.url,
        image=listing.image,
        specs=" · ".join(_specs(facts)),
        verdict=verdict,
        usual=_usual(usual),
        percent=percent,
        position=(usual.low / usual.price, usual.high / usual.price) if usual else None,
        why=_why(listing, facts, usual) if percent is not None and usual and usual.base else [],
    )
    _remarks(result, facts)
    result.ask = questions(evaluation)
    if "suspiciously_cheap" in evaluation.score.flags:
        result.warnings.append(
            "цена подозрительно низкая: не платите заранее, проверьте при встрече"
        )
    if facts["kind"].value != "item":
        result.warnings.append(_KINDS[str(facts["kind"].value)])
    for check in evaluation.assessment.checks:
        if check.criterion.field == "item" and check.state == "unknown":
            doubt = _doubt(check.criterion.label, listing)
            result.warnings.append(f"из объявления неясно, {doubt}")
    return result


def _usual(usual: Usual | None) -> str:
    if usual is None or usual.few:
        return ""
    return f"{'копии' if usual.original else 'обычно'} {price_range(usual.low, usual.high)}"


# How a trait of the price model reads on a card, from the facts of the ad.
_STATED = {
    "new": "новое",
    "broken": "не работает",
    "screen_broken": "разбит экран",
    "cracked": "трещины или сколы",
    "faulty": "неисправность",
    "scratches": "царапины",
    "battery_replaced": "меняли батарею",
    "screen_replaced": "меняли экран",
    "repaired": "был в ремонте",
    "as_new": "как новое",
    "original": "оригинал",
    "box": "коробка",
    "warranty": "гарантия",
    "installment": "рассрочка",
    "untouched": "без ремонта",
}
_AMOUNTS = {  # trait: the fact it is read from, and how it reads
    "diagonal": ("diagonal", "{:g}″"),
    "screen": ("screen", "экран {:g}″"),
    "weight": ("kilograms", "{:g} кг"),
    "power": ("kilowatts", "{:g} кВт"),
    "generation": ("generation", "поколение {:g}"),
    "battery": ("battery", "батарея {:g}%"),
}


# Traits read from a number in the text, and the facts that keep the words of that number.
_NUMBER_FACTS = {
    "grade": ("chip",),
    "storage": ("storage_gb",),
    "ram": ("ram_gb",),
    "gpu": ("gpu",),
    "year": ("processor_year", "year"),
    **{name: (fact,) for name, (fact, _) in _AMOUNTS.items()},
}


def _why(listing: Listing, facts: Facts, usual: Usual) -> list[str]:
    """The price of such a thing with nothing notable about it and the largest reasons that lead
    from it to the usual price of this one, in percent of it. With the rest they add up."""
    shares = _merged(dict(usual.reasons), facts)
    readable = [(name, share) for name, share in shares.items() if _readable(name, listing.title)]
    largest = sorted(readable, key=lambda pair: -abs(pair[1]))[:_MOST_REASONS]
    shown = [(_reason(name, facts, listing.title), round(100 * share)) for name, share in largest]
    shown = [(text, percent) for text, percent in shown if percent]
    rest = round(100 * (usual.price / usual.base - 1)) - sum(p for _, p in shown)
    if rest:
        shown.append(("остальное", rest))
    return [f"без особенностей {rounded(usual.base)}", *(f"{t} {_signed(p)}" for t, p in shown)]


def _merged(shares: dict[str, float], facts: Facts) -> dict[str, float]:
    """A title word that a number was read from counts with it: «16» of «16/512» is memory."""
    for name in [name for name in shares if name in _NUMBER_FACTS]:
        quoted = {
            stem(word)
            for fact in _NUMBER_FACTS[name]
            if fact in facts
            for word in words(facts[fact].quote)
        }
        for word in [w for w in shares if w.startswith(WORD) and w.removeprefix(WORD) in quoted]:
            shares[name] += shares.pop(word)
    return shares


def _readable(name: str, title: str) -> bool:
    """A number, a letter or a unit of the title, «5», «к» or «mm», tells nothing: it stays in
    the rest."""
    if not name.startswith(WORD):
        return True
    written = _written(name, title)
    if written[0].isdigit() or written in UNITS:
        return False
    return len(written) >= (2 if written.isascii() else 4)


def _written(name: str, title: str) -> str:
    return next(word for word in words(title) if stem(word) == name.removeprefix(WORD))


def _reason(name: str, facts: Facts, title: str) -> str:
    if name.startswith(WORD):
        return f"«{_written(name, title)}» в названии"
    if name == "grade":
        return str(facts["chip"].value).title()
    if name == "storage":
        return _gigabytes(facts["storage_gb"])
    if name == "ram":
        return f"{_gigabytes(facts['ram_gb'])} оперативной"
    if name == "gpu":
        return _card_name(facts["gpu"])
    if name == "year":
        return f"{(facts.get('processor_year') or facts['year']).value:g} г."
    if name in _AMOUNTS:
        fact, text = _AMOUNTS[name]
        return text.format(float(facts[fact].value))
    return _STATED[name]


def _signed(percent: int) -> str:
    return f"{percent:+d}%".replace("-", "−")


def _doubt(asked: str, listing: Listing) -> str:
    """What the ad leaves open: "Коляска 3 в 1" for "детская коляска 3 в 1" states the size."""
    wanted, text = item(asked), fold(f"{listing.title} {listing.description}")
    if not all(fits(wanted.sizes, fold(listing.title), fold(listing.description))):
        return "тот ли это размер"
    _, joined, extras = fold(asked).partition(" с ")
    if joined and not {stem(word) for word in words(extras)} <= {stem(w) for w in words(text)}:
        return f"с {extras} ли это"  # "ps5 с дисководом": the drive is what is in question
    return "та ли это модель" if wanted.model else "та ли это вещь"


def _remarks(result: Card, facts: Facts) -> None:
    battery = facts.get("battery")
    replaced = _is(facts, "battery_replaced", True)
    if battery and not replaced:
        text = f"батарея {battery.value:g}%"
        if float(battery.value) >= _GOOD_BATTERY:
            result.good.append(text)
        elif float(battery.value) < _WEAK_BATTERY:
            result.bad.append(text)
    if facts["condition"].value == "new":
        result.good.append("новое")
    elif _is(facts, "as_new", True):
        result.good.append("в отличном состоянии")
    for phrases, target in ((_GOOD, result.good), (_BAD, result.bad)):
        for topic, (yes, no) in phrases.items():
            fact = facts.get(topic)
            if fact and (text := yes if fact.value else no):
                target.append(text)
    faulty = facts.get("faulty")
    if faulty and faulty.value:
        result.bad.append(f"неисправность: «{_short(faulty)}»")
    if _is(facts, "installment", True):
        result.bad.append("есть рассрочка: уточните цену без неё")


def _specs(facts: Facts) -> list[str]:
    result = []
    if chip := facts.get("chip"):
        result.append(str(chip.value).title())
    if gpu := facts.get("gpu"):
        result.append(f"{_card_name(gpu)}{_source(gpu)}")
    memory = [_gigabytes(facts[k]) for k in ("ram_gb", "storage_gb") if k in facts]
    if memory:
        result.append(" / ".join(memory))
    if year := facts.get("year"):
        result.append(f"{year.value:g} г.")
    elif (made := facts.get("processor_year")) and "chip" not in facts:
        source = _source(made)
        result.append(f"{made.value:g} г.{source}" if source else f"процессор {made.value:g} г.")
    if cycles := facts.get("cycles"):
        number = int(cycles.value)
        result.append(f"{number} {plural(number, 'цикл', 'цикла', 'циклов')}")
    return result


def _card_name(gpu: Fact) -> str:
    return re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", str(gpu.value)).upper()


def _source(fact: Fact) -> str:
    """Tell what a model code implies apart from what the seller wrote."""
    return " (по модели)" if fact.quote.startswith(BY_MODEL) else ""


def plural(number: int, one: str, few: str, many: str) -> str:
    """The form of a noun after a number: 1 цикл, 2 цикла, 5 циклов."""
    if number % 10 == 1 and number % 100 != 11:
        return one
    if number % 10 in (2, 3, 4) and number % 100 not in (12, 13, 14):
        return few
    return many


def _gigabytes(fact: Fact) -> str:
    size = int(fact.value)
    return f"{size // 1024} ТБ" if size >= 1024 else f"{size} ГБ"


def _is(facts: Facts, name: str, value: bool) -> bool:
    return name in facts and facts[name].value is value


def _short(fact: Fact, limit: int = 40) -> str:
    return fact.quote if len(fact.quote) <= limit else fact.quote[:limit].rsplit(" ", 1)[0] + "…"


def request_summary(plans: Sequence[SearchPlan]) -> str:
    """How the request was understood, on one line."""
    plan = plans[0]
    parts = [
        " или ".join(dict.fromkeys(names))
        for names in ([p.title for p in plans], [p.city for p in plans])
    ]
    if plan.min_price and plan.max_price:
        parts.append(f"{money(plan.min_price)} – {money(plan.max_price)}")
    elif plan.min_price or plan.max_price:
        parts.append(
            f"от {money(plan.min_price)}" if plan.min_price else f"до {money(plan.max_price)}"
        )
    parts += [f"не {word}" for word in plan.exclude]
    return " · ".join([part for part in parts if part] + [c.label for c in plan.criteria])


_REASONS = {
    "item": "другая вещь или модель",
    "kind": "не сама вещь",
    "price": "не в бюджете",
    "city": "другой город",
    "condition": "не в том состоянии",
}


def why_nothing(evaluations: Sequence[Evaluation]) -> str:
    """What stood in the way when no offer fits, the most frequent reason first."""
    if not evaluations:
        return "Таких объявлений нет. Попробуйте назвать вещь короче."
    first_failures = (
        next(c.criterion for c in e.assessment.checks if c.state == "fail") for e in evaluations
    )
    reasons = Counter(_REASONS.get(c.field, f"не «{c.label}»") for c in first_failures)
    return "Не подошло: " + ", ".join(f"{name} ({n})" for name, n in reasons.most_common(4)) + "."


def money(amount: int | None) -> str:
    return "цена не указана" if amount is None else f"{amount:,}".replace(",", " ") + " ₸"


def narrower(narrower: Narrower) -> str:
    """ "rf — около 500 тыс. ₸, 4 продавца"."""
    sellers = plural(narrower.sellers, "продавец", "продавца", "продавцов")
    return f"{narrower.word} — около {rounded(narrower.price)}, {narrower.sellers} {sellers}"


def rounded(amount: int) -> str:
    """To two or three digits: "70 тыс. ₸", "1,3 млн ₸"."""
    if amount >= 1_000_000:
        return f"{_decimal(amount / 1e6)} млн ₸"
    if amount >= 10_000:
        return f"{round(amount / 1000)} тыс. ₸"
    return f"{_decimal(amount / 1000)} тыс. ₸"


def price_range(low: int, high: int) -> str:
    """Rounded to two or three digits: "260–340 тыс. ₸", "1,2–1,5 млн ₸"."""
    if high >= 1_000_000:
        return f"{_decimal(low / 1e6)}–{_decimal(high / 1e6)} млн ₸"
    if low >= 10_000:
        return f"{round(low / 1000)}–{round(high / 1000)} тыс. ₸"
    return f"{_decimal(low / 1000)}–{_decimal(high / 1000)} тыс. ₸"


def _decimal(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",")
