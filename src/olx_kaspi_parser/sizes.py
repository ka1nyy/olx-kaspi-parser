"""Sizes that decide whether a thing fits: a 4/4 violin, 205/55 R16 tyres, shoes of size 42."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Iterable, Iterator
from itertools import chain

Sizes = dict[str, frozenset[str]]

_WORN = r"(\d{2}(?:[.,]\d)?|\d?x{0,3}[sl]|x{0,2}[mм])(?:\s?-\s?(\d{2}))?"
_STATED = tuple(
    (kind, re.compile(pattern))
    for kind, pattern in (
        ("tyre", r"(?<![\d/])([12]\d5|3[0-3]5)\s?[/ -]\s?([3-8][05])(?=[ /r-]|$)"),
        ("tyre", r"(?<![\d.,])(\d{2}(?:[.,]\d)?)\s?[xх*]\s?(\d[.,]\d{1,2})(?!\d)"),  # of a bicycle
        ("rim", r"(?<=[1-3]\d5[ /-][3-8][05][ /-])(1[2-9]|2[0-4])(?!\d)"),
        ("rim", r"(?<![a-zа-я\d])(?:r|р|радиус\w*)\s?-?(1[2-9]|2[0-4])(?![\d/])"),
        ("rim", r"(?<![\d/])(1[2-9]|2[0-4])\s?(?:-?й )?радиус\w*"),
        ("part", r"(?<![\d/])(1/(?:16|10|8|4|2)|3/4|4/4|7/8)(?![\d/])"),
        ("in one", r"(?<!\d)([2-5])[\s-]?(?:в|in)[\s-]?1(?!\d)"),
        ("area", r"(?<![\dx])(\d{2,3})\s?(?:x|х|\*|на)\s?(\d{2,3})(?!\d)"),
        ("worn", rf"(?:размер\w*|(?<!\w)р-?р)\W{{0,3}}{_WORN}(?![\w/])"),
        ("worn", rf"(?<![\w/,.-]){_WORN}(?:-?й)?\s?(?:размер\w*|р-?р(?!\w)|р\b)"),
        ("worn", r"(?<![\w/-])(\d?x{1,3}[sl])(?![\w/-])"),
        ("inch", r"(?<![\d.,])(\d{2,3}(?:[.,]\d+)?)\s?-?(?:\"|''|дюйм\w*|inch\w*|диагонал\w*)"),
        ("inch", r"(?:диагонал\w*|колес\w*)\W{0,3}(?:на )?(\d{2}(?:[.,]\d)?)(?!\d|[.,]\d|\s?см)"),
        ("inch", r"(?<![\d.,])([12]\d(?:[.,]5)?)\s?(?:-?е |-?х )?колес\w*"),
        ("mm", r"(?<![\d.,x])(\d{2})\s?(?:мм|mm)(?!\w)"),
        ("kg", r"(?<![\d.,-])(\d{1,3}(?:[.,]5)?)\s?(?:кг|kg|килограмм\w*)"),
        ("hz", r"(?<![\d.,-])(\d{2,3})\s?(?:гц|hz|герц\w*)"),
        ("litre", r"(?<![\d.,-])(\d{2,3})\s?(?:л|литр\w*)(?!\w)"),
    )
)
_TV_SIZES = r"19|2\d|3\d|4\d|5[058]|6[05]|7[057]|8[56]|98"
_TV = re.compile(r"телевизор|(?<!под )\b(?:tv|тв)\b")
_SCREEN = re.compile(rf"монитор|{_TV.pattern}")
# "UE55AU7100", "43LM5772", "OLED55C1"
_SCREEN_CODE = re.compile(
    rf"(?<![a-z\d])(?:ue|qe|oled|un|qn|kd|kdl|l|h)?-?({_TV_SIZES})[a-z]{{1,3}}\d{{1,5}}[a-z]*"
)
_COMPUTER = re.compile(r"компьютер|ноутбук|\bпк\b|\bpc\b")
_CENTIMETRES = re.compile(r"(?<![\dxх*.,])(\d{2,3})\s?(?:см|cm)\b")
_INCH = 2.54
_OTHER_NUMBER = (
    r"\s?(?:гб|gb|тб|/|\+|гц|hz|вт|кг|тыс|т\b|к\b|\d{3}|год|лет|мес|цикл|поколен|gen|про\b|pro\b|шт|"
    r"мм|см|%|скорост|ram|озу|оператив|ssd|core|яд[ер])"
)
# A bare number in a name: "телевизор 55", "apple watch se 44", "кроссовки 42".
_BARE = tuple(
    (
        re.compile(thing),
        kind,
        re.compile(
            rf"(?<![\w./x-])(?<!\d,)({numbers})(?:\s?-\s?({numbers}))?(?![\w.,/%x-])(?!{_OTHER_NUMBER})"
        ),
    )
    for thing, kind, numbers in (
        (_SCREEN.pattern, "inch", _TV_SIZES),
        (r"монитор", "hz", r"75|1\d\d|2\d\d"),
        (r"macbook|макбук|ноутбук|legion|thinkpad", "inch", r"1[1-8](?:[.,]\d)?"),
        (r"\bwatch\b|вотч", "mm", r"38|4[0124569]"),
        (r"кроссовк|ботин|туфл|сапог|сапож|кеды", "worn", r"3[4-9]|4[0-8]"),
        (r"велосипед|велик", "inch", r"1[2468]|2[024679]"),
        (r"диски|шины|резина|колеса", "rim", r"1[2-9]|2[0-4]"),
    )
)
# A thing has one of these, so another value anywhere in the ad is another size. The kilograms
# of a description may be the weight of the box.
_ONLY_ONE = frozenset({"tyre", "rim", "part", "worn", "in one"})


def sizes(name: str) -> Sizes:
    """Sizes in the folded name of a thing, where a bare number may be one."""
    return _collect([*_stated(name, name), *_bare(name)])


def without_sizes(name: str) -> str:
    for _, pattern in _STATED:
        name = pattern.sub(" ", name)
    for thing, _, pattern in _BARE:
        if thing.search(name):
            name = pattern.sub(" ", name)
    return name


def fits(wanted: Sizes, title: str, body: str) -> list[bool | None]:
    """For each wanted size: the same, another one, or not stated."""
    named, told = sizes(title), _collect(_stated(body, title))
    return [
        _fits(kind, values, named.get(kind, frozenset()), told.get(kind, frozenset()))
        for kind, values in wanted.items()
    ]


def diagonal(title: str, body: str) -> int | None:
    """The diagonal of a television in inches."""
    if not _TV.search(title) or _COMPUTER.search(title):
        return None
    stated = chain(_stated(title, title), _bare(title), _stated(body, title))
    return next((int(value) for kind, value in stated if kind == "inch"), None)


def _fits(
    kind: str, wanted: frozenset[str], named: frozenset[str], told: frozenset[str]
) -> bool | None:
    if kind == "hz":  # a faster screen will do
        named, told = (
            frozenset(wanted if any(int(v) >= int(min(wanted)) for v in values) else values)
            for values in (named, told)
        )
    if wanted & (named | told):
        return True
    return False if named or (told and kind in _ONLY_ONE) else None


def _collect(found: Iterable[tuple[str, str]]) -> Sizes:
    result = defaultdict(set)
    for kind, value in found:
        result[kind].add(value)
    return {kind: frozenset(values) for kind, values in result.items()}


def _stated(text: str, thing: str) -> Iterator[tuple[str, str]]:
    screen, tv = _SCREEN.search(thing), _TV.search(thing)
    for kind, pattern in _STATED:
        for found in pattern.finditer(text):
            values = _values(kind, found)
            if tv and "диагонал" in found[0] and not re.fullmatch(_TV_SIZES, values[0]):
                values = _in_inches(int(values[0]))
            yield from ((kind, value) for value in values)
    if screen:
        yield from (("inch", found[1]) for found in _SCREEN_CODE.finditer(text))
        for found in _CENTIMETRES.finditer(text):
            yield from (("inch", value) for value in _in_inches(int(found[1])))


def _in_inches(centimetres: int) -> list[str]:
    """ "139 см" is sold as 55 inches, "138 см" as well."""
    return [str(round(centimetres / _INCH + error)) for error in (0, 0.5, -0.5)]


def _bare(name: str) -> Iterator[tuple[str, str]]:
    for thing, kind, pattern in _BARE:
        if thing.search(name):
            for found in pattern.finditer(name):
                yield from ((kind, value) for value in _values(kind, found))


def _values(kind: str, found: re.Match[str]) -> list[str]:
    first, *rest = (group.replace(",", ".") for group in found.groups() if group)
    if kind in ("tyre", "area"):
        return [
            "x".join(sorted((first, *rest), key=int)) if kind == "area" else f"{first}/{rest[0]}"
        ]
    if kind == "inch":  # 13.3 and 13.6 are both "13"
        return [str(math.floor(float(first)))]
    if rest and first.isdigit() and int(first) < int(rest[0]) <= int(first) + 6:  # "42-44"
        return [str(size) for size in range(int(first), int(rest[0]) + 1)]
    return [first.replace("м", "m")]
