"""What an ad offers: the thing itself, an accessory, a part, a repair service, a copy.

A search for "macbook" also finds chargers, repairs and people who buy macbooks.
"""

from __future__ import annotations

import re

from .identity import IMPLIED
from .models import Fact, Kind
from .words import is_adjective, joined, stem, words

_KINDS: tuple[tuple[Kind, re.Pattern[str]], ...] = (
    ("wanted", re.compile(
        r"^\W*(?:срочно )?(?:куплю|скуп\w+|выкуп\w*|покупа(?:ю|ем)|возьму|прим(?:у|ем) в дар|принима(?:ю|ем)(?! заказ)|ищу|wtb|buying|"
        r"\w+ сатып алам\w*|сатып алам\w*)\b|\bскупка\b")),
    ("rental", re.compile(
        r"^\W*(?:аренда|прокат|сдам|сдаю|сдается|в аренду|жалга)\b|\b(?:аренда|прокат)\b.{0,20}\b"
        r"(?:сутк|час|день|посуточно)|\bв (?:аренду|прокат)\b")),
    ("service", re.compile(
        r"^\W*(?:(?:срочный|качественный|профессиональный) )?(?:ремонт(?! не)|замена|прошивк|чистка|диагностик|"
        r"разблокировк|настройк|установк|реставраци|перетяжк|химчистк|обучени|уроки|repair|мастер (?:по|на)\b|услуги)|"
        r"\bремонт (?:ноутбук|макбук|телефон|компьютер|айфон|iphone|macbook)|\bустановка (?:windows|macos|программ)")),
    ("part", re.compile(r"\b(?:левый|правый|один) наушник|(?<!на )(?<!под )(?<!по )(?<!как )(?<!все )\bзапчаст\w+(?! (?:родн|оригинал))")),
    ("copy", re.compile(
        r"(?<!не )(?<!не это )\b(?:копия|копии|реплик\w+|lux copy|люкс копи\w+|люксов\w+ качеств\w+|дубликат|муляж|1 ?: ?1|1 ?[вbv] ?1|1/1 с оригинал\w*)\b(?! чек)|"
        r"\b(?:премиум|premium|люкс|lux) (?:копи|quality|верси|реплик)|\b(?:люкс\w*|lux) качеств\w*|\bкачество 100\W{0,3}1|\bкачеств\w* (?:в )?1/1|\bне ?оригинал\b|\baaa\b|(?<!так )\b(?:как|full) (?:у )?(?:оригинал\w*|original)|"
        r"\bвнутри (?:оригинальн\w+ )?(?:iphone|айфон|xs?\b|xr\b|1[1-7]\b)|\bкитайск\w+ (?:samsung|самсунг|iphone|айфон)|\bпод (?:iphone|айфон) 1\d")),
)  # fmt: skip
_KIND_TEXT = {
    "wanted": re.compile(r"^\W*(?:куплю|скупка|выкуп|покупаем|скупаем|скупаю|принимаем|(?:вы)?купим)\b(?! заказ)"),
    "rental": re.compile(r"\b(?:сдам|сдаю|сдается) в аренду\b|\bцена (?:указана )?за (?:сутки|час|день)\b"),
    "copy": dict(_KINDS)["copy"],
    "part": re.compile(r"\b(?:прода(?:м|ю)|продается) (?:\w+ )?(?:один|одно|правый|правое|левый|левое) (?:наушник|ухо)\b"),
}  # fmt: skip
# Brands that are often copied. "Премиум" is a class of sofas and laptops, but on a thing of these
# brands it admits a copy.
BRANDED = re.compile(
    r"airpods|[аэ]\w?[йи]р ?по?д[рс]?с|apple watch|эпл вотч|watch (?:\d+ )?ultra|dyson|дайсон|nike|найк|jordan|adidas|gucci|louis"
)
_LUXURY = re.compile(
    r"\bлюкс\w*|\blux\b|\b(?:топ\w*|лучш\w+|премиум) качеств\w*|\bкачеств\w* (?:топ|люкс|lux|премиум)|"
    r"\b(?:airpods|watch)\b.{0,40}\b(?:premium|премиум)\b|\bанимаци\w+|\bаналог\b"
)

_ACCESSORY = (
    r"чех[оа]л\w*|кейс\w*|бампер\w*|накладк\w+|сумк\w+|рюкзак\w*|кабел\w+|шнур\w*|провод\w*|заряд(?:к\w+|ное|ник\w*)|"
    r"блок\w* питания|(?<!системный )блок\w*|адаптер\w*|переходник\w*|хаб|подставк\w+|пленк\w+|стекл\w+|наклейк\w+|коробк\w+|"
    r"ремеш\w+|браслет\w*|держател\w+|крепление|пульт\w*|ножк\w+|тарелк\w+|капучинатор\w*|пропеллер\w*|уплотнител\w+|джойстик\w*|геймпад\w*|диск\w*|игр[аыу]|насадк\w+|покрыти\w+|док-?станци\w+|защит\w+ стекл\w+|"
    r"мешк\w+|case|cable|charger|adapter|hub|cover|dualsense|dualshock"
)
_PART = (
    r"диспле[йя]\w*|экран\w*|матриц\w+|корпус\w*|батаре[йя]\w*|аккумулятор\w*|акб|плат[аы]|материнск\w+|шлейф\w*|"
    r"оперативн\w+ памят\w+|озу|ssd|камер[аы]|клавиатур\w+|топкейс\w*|крышк\w+|запчаст\w+|разъем\w*|кулер\w*|динамик\w*|модул\w+|петл\w+|детал\w+|(?:правый|левый|один) наушник"
)
_SIDE_ITEM = re.compile(rf"\b(?:(?P<accessory>{_ACCESSORY})|(?P<part>{_PART}))(?!\w)")
_FOR = re.compile(r"\b(?:для|на|к|от|под|for)\b|\w-\w")
# A request names the brand only, a part names the device: "вентилятор ноутбука asus".
_DEVICES = ("ноутбук", "компьютер", "телефон", "смартфон", "планшет", "приставка")
_OWNER = frozenset({"на", "для", "от", "к", "под"})
_TOKEN = re.compile(r"[a-zа-я]+|[^\w\s]")
# Words before the thing that speak of the sale: "продажа телевизоров", "срочно обмен на айфон".
_SALE = re.compile(
    r"прода\w*|покуп\w*|куп\w+|ищу|хочу|нуж\w+|отда\w+|меня\w*|обмен\w*|срочно|цена|скидк\w*|распродажа|"
    r"комплект|набор|пара|дв[ае]|три|оптом|наличи\w+|магазин\w*|доставк\w*|аренда|хит|вариант|модель|фирм\w*|состояни\w+|"
    r"цвет\w*|оригинал|абсолютно|почти|очень|как|все|есть|пользова\w+|установк\w+|ремонт\w*|нов\w+|и|с|в"
)
# "Для микроволновки поддон", "Продам от пылесоса щётку".
_FITS = re.compile(r"\W*(?:прода\w+ )?(?:от|для) (\w+(?: \w+)?)")
_INCLUDED = re.compile(r"(?:\b(?:с|со|и|плюс|есть|комплект\w*|with|без|\d шт)|[+,(/&])\s*$")
_SEVERAL = re.compile(
    r"\bвсе модели|\bразные модели|\bлюб(?:ой|ая|ые) модел|\bпрайс|\bоптом\b|\bмодели в наличии|"
    r"\bширокий ассортимент|\bбольшой выбор|\bу нас есть все |\bк каждому (?:телефону|заказу|покупке)|\biphone \d\d ?[,-] ?\d\d\b"
)
_PRICE = re.compile(r"(?<!\d)\d{1,3}(?:[ .]?\d{3})+ ?(?:тг|₸|тенге|т\b)")
_PRICE_LIST = 5  # different prices in one ad


def kind(title: str, body: str, asked: set[str]) -> Fact:
    """The kind of offer from the folded title and description. `asked` are the words of the
    request: a search for a charger must not reject chargers."""
    for name, pattern in _KINDS:
        if found := pattern.search(title):
            return Fact(name, found[0].strip())
    if side := _side_item(title, asked):
        return side
    if _belongs_to(title, asked):
        return Fact("accessory", title)
    if (fits := _FITS.match(body)) and _stems(fits[1]) & _stems(" ".join(asked)) - IMPLIED:
        return Fact("accessory", fits[0].strip())
    for text_name, pattern in _KIND_TEXT.items():
        if found := pattern.search(body):
            return Fact(text_name, found[0].strip())
    if BRANDED.search(title) and (found := _LUXURY.search(f"{title} . {body}")):
        return Fact("copy", found[0])
    if found := _SEVERAL.search(f"{title} . {body}"):
        return Fact("several", found[0])
    if len({re.sub(r"\D", "", price[0]) for price in _PRICE.finditer(body)}) >= _PRICE_LIST:
        return Fact("several", "прайс")
    return Fact("item", "")


def _side_item(title: str, asked: set[str]) -> Fact | None:
    """An accessory or a part named as the thing for sale rather than as an extra."""
    wanted = {stem(word) for word in asked if len(word) > 2}
    found = _SIDE_ITEM.search(title)
    if found and any(found[0].startswith(word) for word in wanted):
        return None
    before, _, owner = title.partition(" для ")
    # "Термостат для холодильника", but not "ноутбук для учебы MacBook".
    if owner and wanted & _stems(owner) and not (wanted | IMPLIED) & _stems(before):
        return Fact("accessory", title)
    if not found:
        return None
    before, after = title[: found.start()], title[found.end() :]
    what = "accessory" if found["accessory"] else "part"
    if _FOR.match(before.lstrip(" .,!-_(")) or (what == "part" and before.startswith("нов")):
        return Fact(what, title)
    if not before.strip(" .,!-("):
        return Fact(what, title)
    if _INCLUDED.search(before):
        return None
    if _FOR.search(after[:40]):
        return Fact(what, title)
    # "Гитара Yamaha чехол и тюнер": what follows the thing itself comes with it.
    return None if what == "part" or not wanted.isdisjoint(_stems(before)) else Fact(what, title)


def _belongs_to(title: str, asked: set[str]) -> bool:
    """Whether the first noun is something else, and the wanted thing only says what it fits:
    "багажник на велосипед", "жернов кофемашины"."""
    wanted = {
        stem(word): word
        for word in (*asked, *_DEVICES)
        if len(word) > 2 and word.isalpha() and not is_adjective(word)
    }
    tokens = _TOKEN.findall(joined(title))
    names = [stem((words(token) or [token])[0]) for token in tokens]
    # The thing is named by a Russian noun; a brand may stand first: "Delonghi жернов кофемашин".
    named = [i for i, name in enumerate(names) if name in wanted]
    place = next((i for i in named if not tokens[i].isascii()), named[0] if named else 0)
    said = [i for i in range(place) if tokens[i].startswith("прода")]  # the thing comes after it
    nouns = [
        i
        for i in range(said[-1] + 1 if said else 0, place)
        if _is_noun(tokens[i]) and names[i] not in IMPLIED
    ]
    if not nouns:
        return False
    between = tokens[nouns[0] + 1 : place]
    if any(not token.isalpha() for token in between):  # "диван, кресло": both are for sale
        return False
    if not _OWNER.isdisjoint(between):
        return True
    return nouns[-1] == place - 1 and _is_genitive(tokens[place], wanted[names[place]])


def _is_noun(word: str) -> bool:
    return (
        len(word) > 2
        and "а" <= word[0] <= "я"
        and not is_adjective(word)
        and not _SALE.fullmatch(word)
    )


def _is_genitive(word: str, name: str) -> bool:
    """ "Кофемашины" and "кофемашин" from "кофемашина", "холодильников" from "холодильник"."""
    if word == name or name.isascii() or name[-1] in "ыиое":
        return False
    endings = ("ы", "и", "") if name[-1] in "ая" else ("а", "я", "ов", "ей")
    return word[len(stem(word)) :] in endings


def _stems(text: str) -> set[str]:
    return {stem(word) for word in words(text)}
