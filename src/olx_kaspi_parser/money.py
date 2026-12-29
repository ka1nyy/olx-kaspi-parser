"""The budget in a request: "до 450 тыс", "от 100 до 150", "100-150к", "за 40 000 тг"."""

from __future__ import annotations

import re

from .identity import NUMBERED
from .words import words

_UNITS = {"т": 1e3, "к": 1e3, "k": 1e3, "м": 1e6}
_CURRENCY = r"(?:₸|(?:тг|тенге|тнг|kzt)(?!\w))"
_SUM = (
    r"(?P<n{0}>\d+(?:[.,]\d+)?)\s*(?P<u{0}>(?:тыс\w*|тыщ\w*|к|k|т|млн|миллион\w*)(?!\w))?\.?"
    rf"\s*(?P<c{{0}}>{_CURRENCY})?\.?(?!\w)"
)
_ALONE = r"(?<![\w/.,-])"  # not the end of "16/512" or "x-100"
_BELOW = (
    r"\b(?:до|не дороже|дешевле|не больше|не более|не выше|максимум|в пределах|в районе|около|за|"
    r"примерно|где-то|есть|отдам|бюджет(?: до)?|в бюджете|up to|under|below|"
    r"(?:макс|max)(?= \d{2,3}(?:к|k| ?т|\d{2,3}\b)))"  # but not "про макс 256"
    r"(?: чем)?\s+"
)
_ABOVE = r"\b(?:от|дороже|не дешевле|минимум|from)\s+"
_RANGES = (
    re.compile(rf"\b(?P<said>от|с|между)\s+{_SUM.format(1)}\s*(?:до|-|и)\s*{_SUM.format(2)}"),
    re.compile(rf"(?P<said>{_BELOW})?{_ALONE}{_SUM.format(1)}\s*-\s*{_SUM.format(2)}"),
)
_UPPER = re.compile(rf"(?P<said>{_BELOW}){_ALONE}{_SUM.format('')}")
_LOWER = re.compile(rf"(?P<said>{_ABOVE}){_ALONE}{_SUM.format('')}")
# "i5 13600k" is a processor.
_BARE = re.compile(rf"(?:\b(?:на|под)\s+)?(?P<said>){_ALONE}(?<!i[3579] ){_SUM.format('')}")
_ROUND_UP = re.compile(r"\s*(?:максимум|макс|включительно|и (?:меньше|ниже)|или меньше)\b")
# A number followed by one of these is not money.
_OTHER_UNIT = re.compile(
    r"\s*(?:гб|gb|тб|tb|гиг|г\b|год|лет|мес|цикл|%|процент|дюйм|\"|см\b|мм\b|м\b|м2|кг|км|л\b|литр|"
    r"вт\b|квт|гц|hz|мач|шт|размер|персон|дн|колес|x\b|/|ядер|ядра|мест)"
)
_SMALLEST = 1_000  # "до 5" is not a price
_SMALLEST_BARE = 10_000  # "4к" is a screen, "3060" is a graphics card
_GROUPED = re.compile(r"(?<![\w.,/-])\d{1,3}(?:[ .]\d{3})+(?![\w/])")
_ROUND_ENDINGS = ("000", "500", "900", "990")
_MEMORY_SIZES = ("64", "128", "256", "512")

Budget = tuple[int | None, int | None]  # the lowest and the highest price


def budget(text: str) -> tuple[Budget, str]:
    """The limits of the price named in folded text, and the text without them."""
    if re.search(r"\d\s*(?:\$|долл\w*|usd|€|евро|руб\w*|₽)|\$\s*\d", text):
        raise ValueError("цены на сайтах в тенге, напишите бюджет тоже в тенге")
    text = _join_groups(text)
    for pattern in _RANGES:
        for found in pattern.finditer(text):
            high = _amount(found, "2", text)
            low = _amount(found, "1", text, found["u2"] or "")
            if low and high and low < high:
                return (low, high), _cut(text, found)
    for pattern in (_UPPER, _LOWER, _BARE):
        for found in pattern.finditer(text):
            if amount := _amount(found, "", text):
                limits = (amount, None) if pattern is _LOWER else (None, amount)
                return limits, _cut(text, found)
    return (None, None), text


def _amount(found: re.Match[str], which: str, text: str, unit: str = "") -> int | None:
    number, currency = float(found[f"n{which}"].replace(",", ".")), found[f"c{which}"]
    unit = found[f"u{which}"] or (unit if number < 1_000 else "")
    said = bool(found["said"])
    if unit:
        number *= _UNITS[unit[0]]
        said = said or unit.startswith("ты")
    elif _OTHER_UNIT.match(text, found.end()):
        return None
    elif said and 10 <= number < 1_000:  # "до 200"
        number *= 1_000
    elif not currency and 2_000 <= number <= 2_035:  # "до 2022"
        return None
    smallest = _SMALLEST if said or currency else _SMALLEST_BARE
    return round(number) if number >= smallest else None


def _join_groups(text: str) -> str:
    """ "450 000" is one number, "iphone 13 128" is two."""

    def join(found: re.Match[str]) -> str:
        groups = re.split(r"[ .]", found[0])
        before = text[: found.start()]
        name = words(before)[-1:]
        apart = []
        if name and name[0] in {*NUMBERED, "ps"}:  # "iphone 13 150 000"
            apart.append(groups.pop(0))
        if len(groups) > 2 and groups[0] in _MEMORY_SIZES:
            apart.append(groups.pop(0))
        price = (
            groups[-1] in _ROUND_ENDINGS
            or re.search(rf"(?:{_BELOW}|{_ABOVE}|-\s*)$", before)
            or re.match(rf"\s*{_CURRENCY}", text[found.end() :])
        )
        return " ".join([*apart, "".join(groups)]) if price and len(groups) > 1 else found[0]

    return _GROUPED.sub(join, text)


def _cut(text: str, found: re.Match[str]) -> str:
    after = _ROUND_UP.match(text, found.end())
    return f"{text[: found.start()]} {text[after.end() if after else found.end() :]}"
