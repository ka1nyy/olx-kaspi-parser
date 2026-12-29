"""Cities a request can name, with their addresses on both marketplaces."""

from __future__ import annotations

import re

# Stem of the Russian name, because it is inflected ("в Астане"): (name, address).
_CITIES = {
    "астан": ("Астана", "astana"),
    "нур-султан": ("Астана", "astana"),
    "алмат": ("Алматы", "almaty"),
    "алмаат": ("Алматы", "almaty"),
    "алма-ат": ("Алматы", "almaty"),
    "алма ат": ("Алматы", "almaty"),
    "шымкент": ("Шымкент", "shymkent"),
    "караганд": ("Караганда", "karaganda"),
    "актоб": ("Актобе", "aktobe"),
    "тараз": ("Тараз", "taraz"),
    "павлодар": ("Павлодар", "pavlodar"),
    "усть-каменогорск": ("Усть-Каменогорск", "ust-kamenogorsk"),
    "усть каменогорск": ("Усть-Каменогорск", "ust-kamenogorsk"),
    "семей": ("Семей", "semey"),
    "семее": ("Семей", "semey"),
    "семея": ("Семей", "semey"),
    "атырау": ("Атырау", "atyrau"),
    "костана": ("Костанай", "kostanay"),
    "кызылорд": ("Кызылорда", "kyzylorda"),
    "уральск": ("Уральск", "uralsk"),
    "петропавловск": ("Петропавловск", "petropavlovsk"),
    "актау": ("Актау", "aktau"),
    "кокшетау": ("Кокшетау", "kokshetau"),
    "талдыкорган": ("Талдыкорган", "taldykorgan"),
    "туркестан": ("Туркестан", "turkestan"),
    "экибастуз": ("Экибастуз", "ekibastuz"),
    "темиртау": ("Темиртау", "temirtau"),
    # Searched in the whole country; the ads of other places are dropped afterwards.
    "жезказган": ("Жезказган", ""),
    "жанаозен": ("Жанаозен", ""),
    "рудн": ("Рудный", ""),
    "балхаш": ("Балхаш", ""),
    "сатпаев": ("Сатпаев", ""),
    "конаев": ("Конаев", ""),
    "каскелен": ("Каскелен", ""),
    "талгар": ("Талгар", ""),
    "риддер": ("Риддер", ""),
    "степногорск": ("Степногорск", ""),
}
_CITIES |= {slug: (name, slug) for name, slug in _CITIES.values() if slug}
# Kazakh says "в Алматы" and "из Алматы" with endings of its own.
_KAZAKH_ENDING = r"(?:да|де|та|те|дан|ден|тан|тен|га|ге|ка|ке|нын|нин|дагы|деги|тагы|теги)"
_IN_TEXT = re.compile(
    rf"\b(?:(?:в|во|по|in)\s+)?(?:(?:г\.?|город\w*)\s*)?(?P<stem>{'|'.join(_CITIES)})\w{{0,2}}?{_KAZAKH_ENDING}?\b"
)


def find_city(text: str) -> tuple[str, re.Match[str] | None]:
    """The city named in folded text and where it stands."""
    found = _IN_TEXT.search(text)
    return (_CITIES[found["stem"]][0], found) if found else ("", None)


def address(city: str) -> str:
    """The part of a search address that limits it to the city; empty for no city."""
    return next((slug for name, slug in _CITIES.values() if name == city), "")
