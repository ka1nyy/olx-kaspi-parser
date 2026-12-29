"""Russian number words as digits: "сто пятьдесят тысяч" becomes "150 тысяч"."""

from __future__ import annotations

import re

# The beginning of a word, because it is inflected: "двухсот", "двести".
_VALUES = {
    "од(?:ин|на|ного|ной)": 1, "дв(?:а|е|ух)": 2, "тр(?:и|ех)": 3, "четыр(?:е|ех)": 4, "пят[ьи]": 5,
    "шест[ьи]": 6, "сем[ьи]": 7, "вос(?:емь|ьми)": 8, "девят[ьи]": 9, "десят[ьи]": 10,
    "двадцат[ьи]": 20, "тридцат[ьи]": 30, "сорока?": 40, "пят(?:ь|и)десяти?": 50,
    "шест(?:ь|и)десяти?": 60, "сем(?:ь|и)десяти?": 70, "вос(?:емь|ьми)десяти?": 80,
    "девяност[оа]": 90, "ст[оа]": 100, "двести|двухсот": 200, "триста|трехсот": 300,
    "четыреста|четырехсот": 400, "пят(?:ь|и)сот": 500, "шест(?:ь|и)сот": 600, "сем(?:ь|и)сот": 700,
    "вос(?:емь|ьми)сот": 800, "девят(?:ь|и)сот": 900,
}  # fmt: skip
_WORDS = {re.compile(pattern): value for pattern, value in _VALUES.items()}
_THOUSANDS = re.compile(r"(?:тыс|тыщ|млн|миллион|лям|лимон)")
_FRACTIONS = (
    (re.compile(r"\bпол(?:овин\w+)?[- ]?(?:миллиона|млн|ляма|лимона)\b"), "500000"),
    (re.compile(r"\bпол(?:тора|утора) (?:миллион\w*|млн|лям\w*|лимон\w*)\b"), "1500000"),
    (re.compile(r"(?<!\d )(?<!\d)\b(?:миллиона?|ляма?|лимона?)\b"), "1000000"),
    (re.compile(r"(?<=\d)\s?(?:лям|лимон)\w*"), " млн"),
)


def digits(text: str) -> str:
    """Only amounts are rewritten: a number from twenty up, or any number before "тысяч"."""
    for pattern, amount in _FRACTIONS:
        text = pattern.sub(amount, text)
    result: list[str] = []
    pending: list[str] = []
    for word in [*text.split(), ""]:
        if _value(word):
            pending.append(word)
            continue
        if pending:
            total = sum(map(_value, pending))
            result += [str(total)] if total >= 20 or _THOUSANDS.match(word) else pending
            pending = []
        result.append(word)
    return " ".join(result).strip()


def _value(word: str) -> int:
    return next((value for pattern, value in _WORDS.items() if pattern.fullmatch(word)), 0)
