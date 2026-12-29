"""What to ask a seller: whatever the ad leaves out and buyers of such a thing forget to check."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Evaluation
from .words import fold, words

_MOST = 3

# How to ask about a requirement the ad says nothing about.
_REQUIRED = {
    "ram_gb": "сколько оперативной памяти",
    "storage_gb": "сколько памяти",
    "battery": "сколько процентов батарея",
    "cycles": "сколько циклов",
    "year": "какого года",
    "condition": "в каком состоянии",
    "box": "есть ли коробка",
    "receipt": "есть ли чек или документы",
    "warranty": "есть ли гарантия",
    "repaired": "был ли в ремонте",
    "scratches": "есть ли царапины",
    "bargain": "есть ли торг",
    "delivery": "есть ли доставка",
    "exchange": "возможен ли обмен",
    "installment": "есть ли рассрочка",
    "complete": "полный ли комплект",
    "original": "оригинал ли это",
    "color": "какого цвета",
    "cracked": "есть ли трещины",
    "faulty": "всё ли работает",
    "locked": "отвязан ли аккаунт",
    "as_new": "насколько хорошее состояние",
    "battery_replaced": "меняли ли батарею",
    "screen_replaced": "меняли ли экран",
}


@dataclass(frozen=True, slots=True)
class _Question:
    text: str
    topic: str = ""  # the fact that answers it
    words: str = ""  # or the words of an ad that already speaks of it


_ACCOUNT = _Question("отвязан ли аккаунт", "locked")
_REPAIRED = _Question("был ли в ремонте", "repaired")
_BATTERY = _Question("сколько процентов батарея", "battery")
_WORKS = _Question("всё ли работает", "faulty")
_RECEIPT = _Question("есть ли чек или документы", "receipt")
_WARRANTY = _Question("есть ли гарантия", "warranty")
_BARGAIN = _Question("есть ли торг", "bargain")
_ORIGINAL = _Question("оригинал ли это, можно ли проверить", "original")
_AGE = _Question("сколько лет в работе", "year", r"\d (?:год|лет|мес)")
_HOLDS = _Question("на сколько хватает батареи", words=r"держит|хватает|\d ?час")
_STAINS = _Question("есть ли пятна, запах, следы животных", words=r"пятн|запах|животн|кошк|собак")
_TAKEN_APART = _Question("разбирается ли для перевозки", words=r"разб[оие]р|разобра")
_SIZE = _Question("какой размер", words=r"размер|р-р|\d ?см\b|\d ?[xх*] ?\d")
_SHUTTER = _Question("какой пробег затвора", words="пробег|затвор|кадр")
_GLASS = _Question("есть ли пыль или грибок в стекле", words="пыл|грибо")
_CRACKS = _Question("есть ли трещины", "cracked")
_MECHANICAL = (_WORKS, _REPAIRED, _AGE)

# What a title names first decides what is asked: "сумка для ноутбука" is a bag.
_ABOUT: tuple[tuple[re.Pattern[str], tuple[_Question, ...]], ...] = tuple(
    (re.compile(rf"\b(?:{pattern})"), about)
    for pattern, about in (
        (r"airpods|наушник|earpods|buds\b", (_ORIGINAL, _HOLDS, _WORKS)),
        (r"apple watch", (_ORIGINAL, _ACCOUNT, _BATTERY)),
        (r"iphone|ipad|macbook|imac|mac mini", (_ACCOUNT, _REPAIRED, _BATTERY, _WORKS)),
        (
            r"телефон|смартфон|galaxy|redmi|poco|honor|pixel|samsung [a-z]\d{1,2}\b|xiaomi \d{2}",
            (_ACCOUNT, _REPAIRED, _WORKS),
        ),
        (
            r"ноутбук|thinkpad|ideapad|legion|laptop|asus|acer|victus|vivobook",
            (_WORKS, _HOLDS, _REPAIRED),
        ),
        (r"playstation|xbox|nintendo|приставк|ps ?[2-5]\b", (_WORKS, _ACCOUNT, _REPAIRED)),
        (r"steam deck", (_WORKS, _HOLDS, _REPAIRED)),
        (
            r"видеокарт|rtx|gtx|rx ?\d{3}",
            (
                _Question("стояла ли в майнинге", words="майн"),
                _Question("вскрывали ли, меняли ли термопасту", "repaired", "термопаст|вскры"),
            ),
        ),
        (
            r"телевизор|монитор",
            (_Question("есть ли полосы или пятна на экране", words="полос|пятн|пиксел"), _AGE),
        ),
        (r"\w*компьютер\b|системн|моноблок", _MECHANICAL),
        (r"фотоаппарат|фотокамер|зеркалк|sony a\d", (_SHUTTER, _GLASS)),
        (r"объектив", (_GLASS, _Question("работает ли автофокус", "faulty", "автофокус"))),
        (r"gopro|экшн", (_WORKS, _HOLDS)),
        (r"дрон|квадрокоптер", (_Question("были ли падения", words="паден|падал"), _WORKS, _HOLDS)),
        (
            r"холодильник|стиральн|посудомо|микроволнов|кондиционер|кофемашин|духов|плит|морозил|"
            r"\w*пылесос|сушильн|водонагреват|генератор|газонокосил|триммер|шурупов|перфоратор|"
            r"дрел|болгарк|бензопил|беговая дорожк|тренажер",
            (_Question("можно ли проверить в работе", "faulty", "провер"), _REPAIRED, _AGE),
        ),
        (
            r"электро ?самокат|электро ?велосипед|самокат|скутер|гироскутер",
            (_Question("какой пробег", words=r"пробег|\d ?км\b"), _HOLDS, _REPAIRED),
        ),
        (
            r"велосипед",
            (
                _Question("на какой рост рама", words=r"\bрост|\bрам\w+ \d"),
                _Question("исправны ли тормоза и переключатели", "faulty", "тормоз|переключ"),
            ),
        ),
        (
            r"автокресл|автолюльк",
            (
                _Question("было ли в аварии", words="авари|дтп"),
                _Question("на какой вес и возраст", words=r"\d ?(?:-|до|кг|лет|год|мес)"),
            ),
        ),
        (
            r"коляск",
            (_Question("исправны ли колёса, тормоз и ремни", "faulty", "колес"), _STAINS),
        ),
        (r"диван|кресл|матра[сц]|кроват|кушетк|пуф", (_STAINS, _TAKEN_APART, _SIZE)),
        (r"стол|шкаф|комод|стенк|кухн|тумб|стеллаж", (_SIZE, _TAKEN_APART)),
        (
            r"скрипк|гитар|домбр|виолончел|укулеле|саксофон|баян|аккордеон",
            (_CRACKS, _Question("держит ли строй", "faulty", r"\bстро[йи]")),
        ),
        (r"синтезатор|пианино", (_Question("все ли клавиши работают", "faulty", "клавиш"),)),
        (r"кроссовк|ботин|сапог|туфл|кеды", (_SIZE, _ORIGINAL)),
        (
            r"пальто|пуховик|куртк|шуб|плать|костюм|джинс|пиджак",
            (_SIZE, _Question("есть ли пятна или дырки", words="пятн|дыр|зацеп")),
        ),
        (r"часы", (_ORIGINAL, _WORKS)),
        (r"сумк|рюкзак", (_ORIGINAL, _SIZE)),
        (r"лыж|сноуборд|коньк|ролик", (_SIZE, _CRACKS)),
    )
)
_ANYTHING = (_RECEIPT, _BARGAIN)


def questions(evaluation: Evaluation) -> list[str]:
    """What the request needs and the ad does not say comes first."""
    listing, facts = evaluation.listing, evaluation.facts
    checks = evaluation.assessment.checks
    result = [] if listing.price else ["какая цена"]
    result += [
        _REQUIRED.get(check.criterion.field, check.criterion.label)
        for check in checks
        if check.state == "unknown" and check.criterion.field not in ("item", "city", "price")
    ]
    known = {*facts, *(check.criterion.field for check in checks)}
    text = fold(f"{listing.title} . {listing.description}")
    result += [
        question.text
        for question in (*_usual(listing.title, facts["condition"].value == "new"), *_ANYTHING)
        if question.topic not in known and not (question.words and re.search(question.words, text))
    ]
    return list(dict.fromkeys(result))[:_MOST]


def _usual(title: str, new: bool) -> tuple[_Question, ...]:
    title = " ".join(words(title))
    named = [(found.start(), about) for kind, about in _ABOUT if (found := kind.search(title))]
    about = min(named, key=lambda pair: pair[0])[1] if named else ()
    if not new:
        return about
    # A new thing has no repairs and stains yet; what can break should have a warranty.
    lasting = tuple(question for question in about if question in (_ORIGINAL, _SIZE))
    breaks = any(question.topic in ("faulty", "repaired") for question in about)
    return (*lasting, _WARRANTY) if breaks else lasting
