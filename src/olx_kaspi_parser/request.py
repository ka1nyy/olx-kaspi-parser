"""Reading a request in plain words.

"MacBook Air M2 16/512, батарея от 85%, в Астане до 450 тыс" becomes a search phrase, a budget, a
city, requirements and wishes. Whatever is not recognized stays in the search phrase.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from .cities import find_city
from .identity import CATEGORIES, NUMBERED, VERSIONS
from .models import Criterion, SearchPlan
from .money import budget
from .numerals import digits
from .sizes import without_sizes
from .specs import COLORS, specs
from .typos import Correction, correct
from .words import fold, is_adjective, is_code, joined, stem, words


@dataclass(frozen=True, slots=True)
class Request:
    plans: tuple[SearchPlan, ...]  # "iphone 13 или 14" is two searches
    corrections: tuple[Correction, ...] = ()

    def as_typed(self, text: str) -> str:
        """The text with quotes around the corrected words, which keeps them as they are."""
        text = fold(text)
        for typed, _ in self.corrections:
            text = re.sub(rf"(?<!\w){re.escape(typed)}(?!\w)", f'"{typed}"', text)
        return text


def _described(stem: str, masculine: str, plural: str) -> Callable[[re.Match[str]], str]:
    """ "Коляску для ребенка" becomes "детскую коляску": sellers write it this way."""
    endings = {"а": "ая", "я": "ая", "у": "ую", "ю": "ую", "о": "ое", "е": "ое"}
    endings |= {"ы": plural, "и": plural}
    return lambda found: f"{stem}{endings.get(found[1][-1], masculine)} {found[1]}"


# Kazakh and English in the words that the rules below know.
_TRANSLATED = tuple(
    (re.compile(pattern), meaning)
    for pattern, meaning in (
        (r"(\d+(?:[.,]\d+)?(?: \d{3})*)\s*(мын|млн|миллион|тыс|к\b)?\w*(?: ?тенге\w*)? (?:дейин|шейин|аспа\w+|асырма\w+)", r"до \1 \2"),
        (r"(?<=\d)\s?мын\w*", " тыс"),
        (r"\bмын\w*", "тыс"),
        (r"\b(?:маган|керек|сатып|аламын|алам|издеймин|издеп|журмин|болса|болсын|бар ма|уялы)\b", " "),
        (r"\bкорабы(?:мен| бар)?\b", "с коробкой"),
        (r"\bкепилдик\w*", "с гарантией"),
        # "Ойын компьютері", a game's computer. "Ойыншық" is a toy.
        (r"\bойын(?:дык)? ([а-я]{4,}?)(?:с?[ыи])\b", _described("игров", "ой", "ые")),
        (r"\bойын(?:дык|га арналган)?\b", "игровой"),
        (r"([а-я]+) для (?:ребенка|детей|малыша|сына|дочки|дочери)\b(?: (?:от )?\d+(?:-\d+)? (?:год|лет|мес)\w*)?", _described("детск", "ий", "ие")),
        (r"\bбалага (?:арналган )?([а-я]+)", _described("детск", "ий", "ие")),
        (r"([а-я]+) для игр\b", _described("игров", "ой", "ые")),
        (r"\b(?:with|in) (?:the )?box\b", "с коробкой"),
        (r"\bwith warranty\b", "с гарантией"),
        (r"\b(?:no|without) scratches\b", "без царапин"),
        (r"\bunlocked\b", "не заблокирован"),
        (r"\bbrand new\b|\bsealed\b|\bnew\b|\bжана\b", "новый"),
        (r"\bused\b", "б/у"),
    )
)  # fmt: skip

_PERCENT = r"([4-9]\d|100)\s*(?:%|процент\w*)?"
_BATTERY = r"(?:батаре\w*|акб|аккум\w*|емкост\w*|battery(?: health)?)"
_OR_MORE = r"(?:\s*(?:и (?:выше|больше|более)|\+))?"
# (field, how to say it, pattern, comparison); the number is the first group that matched.
_LIMITS: tuple[tuple[str, str, re.Pattern[str], Literal["gte", "lte"]], ...] = (
    ("battery", "батарея от {}%", re.compile(
        rf"(?:с\s+)?{_BATTERY}\s*(?:от|не меньше|не ниже|не менее|выше|больше|минимум|хотя бы|>=?)?\s*{_PERCENT}{_OR_MORE}(?!\w)"), "gte"),
    ("battery", "батарея от {}%", re.compile(rf"(?:от\s+)?(?<!\d){_PERCENT}\s*{_BATTERY}{_OR_MORE}"), "gte"),
    ("battery", "батарея от {}%", re.compile(rf"(?:от\s+)?(?<!\d)([4-9]\d|100)\s?%{_OR_MORE}"), "gte"),
    ("cycles", "до {} циклов", re.compile(r"(?:(?:до|меньше|не больше|не более)\s+)?(\d{2,4})\s*цикл\w*|\bцикл\w* (?:до|меньше|не больше) (\d{2,4})(?!\d)"), "lte"),
    ("year", "не старше {} года", re.compile(
        r"(?:не старше|от|с|после|новее|начиная с)\s+(20[012]\d)(?!\d)\s*(?:г(?:ода)?\b\.?)?|"
        r"\b(20[012]\d)\s*(?:г(?:ода?)?\b\.?|\+)?\s*(?:выпуска |постройки )?и новее|\b(20[012]\d)\s*(?:г(?:ода?)?\b\.?|\+)"), "gte"),
)  # fmt: skip

# Permission is not a wish: "можно без коробки", "можно б/у".
_PERMITTED = re.compile(
    r"\bможно (?:и )?(?:без \w+|(?:с |со )?(?:царапин|трещин|дефект|потертост)\w*|б ?/? ?у\b|бит\w+|"
    r"разбит\w+|на запчаст\w+|после ремонта)|\b\w+ не ?важ\w+|\bне ?важно\b|\bне обязательно\b"
)
_NOT_DAMAGED = r"(?:трещин|скол|бит\w* пиксел)\w*"
_NOT_WORN = r"(?:царапин|потерт|вмятин|следов)\w*"
_DEFECT = rf"{_NOT_WORN}|{_NOT_DAMAGED}"
_DEFECTS = re.compile(rf"\bбез (?:{_DEFECT})(?:,? (?:и )?(?:{_DEFECT}))+")
# (topic, value, words in the request, how to say it)
_WISHES = tuple(
    (topic, value, re.compile(rf"(?<!\w)(?:{pattern})(?!\w)"), label)
    for topic, value, pattern, label in (
        ("complete", True, r"(?:с |в )?полн\w+ комплект\w*", "полный комплект"),
        ("box", True, r"(?:с|есть|в|нужна) (?:родной |оригинальной )?короб\w+(?: и )?|(?<=\w )короб\w+", "с коробкой"),
        ("receipt", True, r"(?:с |есть |и )?чек(?:ом)?|(?:с|есть) документ\w+", "с чеком или документами"),
        ("warranty", True, r"(?:с |на |есть )?гаранти\w+", "с гарантией"),
        ("locked", False, r"(?:не|без) (?:за)?(?:лочен|блокир|привяз)\w*|отвязан\w*|чист\w+ (?:айклауд|icloud)\w*", "не заблокирован"),
        ("cracked", False, rf"не\s?(?:раз)?бит\w+|не треснут\w*|без {_NOT_DAMAGED}|цел\w+ (?:экран|стекл)\w*", "без трещин"),
        ("scratches", False, rf"без {_NOT_WORN}|не ?поцарапан\w*|(?:и )?{_NOT_WORN}", "без царапин"),
        ("repaired", False, r"без ремонт\w*|не\s?вскры\w+|не (?:был\w* )?(?:в )?ремонт\w*|вс[её] родн\w+|ни разу не вскры\w+", "без ремонта"),
        ("battery_replaced", False, r"(?:с )?родн\w+ (?:акб|батаре\w+|аккумулятор\w*)|(?:акб|батарея|аккумулятор) родн\w+", "батарея родная"),
        ("screen_replaced", False, r"(?:с )?родн\w+ (?:экран|дисплей|стекло)\w*|(?:экран|дисплей|стекло) родн\w+", "экран родной"),
        ("original", True, r"(?:100% |только )?оригинал\w*|не (?:копи\w+|реплик\w+|подделк\w+)", "оригинал"),
        ("bargain", True, r"(?:с |можно |есть )?торг\w*", "с торгом"),
        ("delivery", True, r"(?:с |есть |можно )?доставк\w*", "с доставкой"),
        ("exchange", True, r"(?:с|на|возможен|можно) обмен\w*", "с обменом"),
        ("installment", True, r"(?:можно )?(?:в |с )?(?:рассрочк\w*|кредит)(?: (?:каспи|kaspi)(?: (?:ред|red))?)?|(?:каспи|kaspi) (?:ред|red)", "в рассрочку"),
    )
)  # fmt: skip
_NOT_A_CONDITION = r"(?! (?:стол|станц|одежд|обув|ботин|перчат|костюм|куртк|мест|год))"
_CONDITIONS = tuple(
    (name, value, re.compile(pattern), label)
    for name, value, pattern, label in (
        ("condition", "broken", r"\bна запчаст\w+|\bна разбор\w*|\b(?:раз)?бит(?:ый|ая|ое|ые|ого|ую)\b|\bне ?(?:рабоч|исправн)\w+|\bсломан\w+|\bпод восстановление", "на запчасти"),
        ("as_new", True, r"\b(?:как|почти|практически) нов\w+|\b(?:в )?(?:идеальн|отличн)\w+(?: состояни\w+)?|\bв идеале?\b|\bидеал\b", "в отличном состоянии"),
        ("condition", "new", rf"\b(?:только |абсолютно )?(?:новы[йеюмх]\w*|новая|новую|новое|не ?б ?/ ?у\b|запечатан\w+|не ?распакован\w+|в упаковке)\b(?: запечатан\w+)?{_NOT_A_CONDITION}", "новое"),
        ("condition", "used", r"\bб ?/ ?у\b|\bбу\b|\bподержан\w+|\bс рук\b", "б/у"),
        ("faulty", False, rf"\b(?:в |полностью |точно )?рабоч(?:ий|ая|ее|ие|ую|его|ем|ей)\b(?: состояни\w+)?{_NOT_A_CONDITION}|\bисправн\w+|\bвс[её] работа\w+|\bбез (?:дефект|косяк|проблем)\w*", "рабочее"),
    )
)  # fmt: skip
_FILLER = re.compile(
    r"\b(?:куплю|купить|купил бы|ищу|ищем|хочу|хотел\w* бы|нужен|нужна|нужно|нужны|найди|найти|покажи\w*|подскажите|помогите|"
    r"прода(?:м|йте|ете|ешь)|недорог\w+|бюджетн\w+|дешев\w+|срочно|пожалуйста|в хорошем состоянии|хорош\w+(?: состояни\w+)?|нормальн\w+|"
    r"желательно|цена|ценой|стоимость\w*|тенге|тг|мне|нам|себе|очень|какой-нибудь|какой-то|любой|любая|обязательно|чтобы|чтоб|был[аио]?|"
    r"есть ли у вас|у вас|есть|а|только|просто|самовывоз\w*|больше нету?|можно|объявлени\w+|в подарок|не ?обмен\w*|без обмен\w*|не из \w+|"
    r"для (?:учебы|работы|дома|дачи|офиса|себя|мамы|папы|жены|мужа|начинающ\w+|студент\w*|школ\w+|подарка)|"
    r"привет\w*|здравствуй\w*|здрасьте|добр\w+ (?:день|вечер|утро)|салем|салам|hello|hi|спасибо|как дела|for sale|cheap)\b"
)  # fmt: skip
_MEMORY_WORDS = re.compile(r"\b(?:на|с)?\s?(?:памят\w+|гб|gb|тб|tb|ssd|ссд|озу|ram|оперативк\w+)\b")
_DENIED = re.compile(r"\b(?:не|кроме)\s+(\w{2,})")
_EDGE = re.compile(
    r"^(?:в|с|и|на|за|от|до|со|для|под|у|по)\s|\s(?:в|с|и|на|за|от|до|со|для|под|у|по|не|без)$"
)

_MOST_PLANS = 4


def parse_request(text: str) -> Request:
    rest, corrections = correct(fold(text))
    rest = joined(rest)
    for pattern, meaning in _TRANSLATED:
        rest = pattern.sub(meaning, rest)
    rest = _PERMITTED.sub(" ", digits(rest))
    rest = _DEFECTS.sub(_each_denied, rest)

    criteria: list[Criterion] = []
    for name, label, pattern, op in _LIMITS:
        if found := pattern.search(rest):
            value = int(next(group for group in found.groups() if group))
            _add(criteria, name, value, label.format(value), op)
            rest = _cut(rest, found)
    (min_price, max_price), rest = budget(rest)
    cities, rest = _cities(rest)
    for topic, wanted, pattern, label in (*_WISHES, *_CONDITIONS):
        if found := pattern.search(rest):
            _add(criteria, topic, wanted, label)
            rest = pattern.sub(" ", rest)
    memory, rest = _memory(rest)
    colors = [(color, found) for color, pattern in COLORS if (found := pattern.search(rest))]
    if len(colors) == 1:  # "голубой или розовый": either will do
        _add(criteria, "color", colors[0][0], f"цвет: {colors[0][0]}")
    for _, found in sorted(colors, key=lambda pair: -pair[1].start()):
        rest = _cut(rest, found)
    exclude = [found[1] for found in _DENIED.finditer(_FILLER.sub(" ", rest))]
    names = _names(_DENIED.sub(" ", _FILLER.sub(" ", rest)))
    if not names:
        raise ValueError("не понял, какую вещь искать")
    plans = [
        SearchPlan(
            title=name[:100],
            city=city,
            min_price=min_price,
            max_price=max_price,
            exclude=exclude[:8],
            criteria=[*memory, *criteria],
        )
        for name in names
        for city in cities or [""]
    ]
    return Request(tuple(plans[:_MOST_PLANS]), tuple(corrections))


def _add(
    criteria: list[Criterion],
    name: str,
    value: str | float | bool,
    label: str,
    op: Literal["eq", "gte", "lte"] = "eq",
) -> None:
    if all(criterion.field != name for criterion in criteria):
        criteria.append(Criterion(field=name, op=op, value=value, label=label))


def _each_denied(found: re.Match[str]) -> str:
    """ "Без царапин и сколов" is two wishes: "без царапин без сколов"."""
    return " ".join(f"без {defect}" for defect in re.findall(_DEFECT, found[0]))


def _cities(text: str) -> tuple[list[str], str]:
    cities = []
    while place := (found := find_city(text))[1]:
        cities.append(found[0])
        text = _cut(text, place)
        text = re.sub(r"\s(?:или|и)\s*$|^\s*(?:или|и)\s", " ", text)
    return list(dict.fromkeys(cities)), text


# -- memory -----------------------------------------------------------------------------------

# A drive, a memory module, a graphics card: here the size is a part of the name.
_HAS_MEMORY_IN_NAME = re.compile(
    r"^\W*(?:ssd|ссд|hdd|жестк\w+ диск|оперативн\w+|озу|флеш\w+|карт\w+ памяти|видеокарт\w*|накопител\w+|ddr\d)"
)
_SPACED_PAIR = re.compile(
    r"(?:(\w+) )?\b(4|6|8|12|16|18|24|32|36|48|64) ?(?:гб|gb)?[ +]+(128|256|512|1024|[12] ?(?:тб|tb))(?: ?(?:гб|gb))?(?!\w)"
)
_EITHER_SIZE = re.compile(
    r"\b(64|128|256|512)(?: ?(?:гб|gb))? (?:или|либо) (128|256|512|1024|1 ?тб)(?: ?(?:гб|gb))?(?!\w)"
)
# Bare memory after a phone or a laptop: "iphone 13 128", "macbook air m2 512".
_BARE_MEMORY = re.compile(r"(?<![\d/.])(64|128|256|512|1024)(?![\d/.])(?:\s*(?:гб|gb|г|g)\b)?")
_BARE_GB = re.compile(r"(?<![\d/.])(4|6|8|12|16|18|24|32|36|48)\s?(?:гб|gb|гиг\w*)(?!\w)")
_PHONE = re.compile(r"iphone|айфон|ipad|айпад|телефон|смартфон|планшет|xbox|\bps|пристав")
_SMALLEST_SIDE = {"13", "14", "15", "16"}


def _memory(text: str) -> tuple[list[Criterion], str]:
    if _HAS_MEMORY_IN_NAME.search(_FILLER.sub(" ", text)):
        return [], text
    text = _EITHER_SIZE.sub(r"\1", _SPACED_PAIR.sub(_pair, text))
    found = specs(text)
    ram, storage = found.get("ram_gb"), found.get("storage_gb")
    for quote in {fact.quote for fact in (ram, storage) if fact}:
        text = text.replace(quote, " ")
    ram_size, storage_size = (int(fact.value) if fact else None for fact in (ram, storage))
    if not storage_size and (bare := _BARE_MEMORY.search(text)):
        storage_size = int(bare[1])
        text = _cut(text, bare)
    if bare := _BARE_GB.search(text):
        if _PHONE.search(text) or ram_size:
            storage_size = storage_size or int(bare[1])
        else:
            ram_size = int(bare[1])
        text = _cut(text, bare)
    criteria: list[Criterion] = []
    if ram_size:
        _add(criteria, "ram_gb", ram_size, f"оперативная память от {ram_size} ГБ", "gte")
    if storage_size:
        size = f"{storage_size // 1024} ТБ" if storage_size >= 1024 else f"{storage_size} ГБ"
        _add(criteria, "storage_gb", storage_size, f"память от {size}", "gte")
    return criteria, _MEMORY_WORDS.sub(" ", text)


def _pair(found: re.Match[str]) -> str:
    """ "ноутбук 16 512" has memory, "iphone 16 256" and "macbook pro 16 512" have a name."""
    before = words(found[1])[-1:] if found[1] else []
    if before and (before[0] in NUMBERED or (before[0] == "pro" and found[2] in _SMALLEST_SIDE)):
        return found[0]
    return f"{found[1] or ''} {found[2]}/{found[3]}"


# -- the thing --------------------------------------------------------------------------------


def _names(text: str) -> list[str]:
    """The search phrases: one, or several joined by "или"."""
    text = re.sub(r"(?<=\d),\s(?=\d{1,2}\b)|\s(?:либо|or)\s", " или ", text)
    text = re.sub(r"(?<=\d) и (?=\w*\d)|(?<=pro) и (?=\d)", " или ", text)
    parts = [_clean(part) for part in text.split(" или ")]
    names: list[str] = []
    for part in filter(None, parts):
        names.append(_completed(names[-1], part) if names else part)
    if len(names) > 1 and all(map(is_adjective, names[0].split())):  # "красный или синий диван"
        names[0] = " ".join([names[0], *_after_adjectives(names[1])])
    return [name for name in dict.fromkeys(names) if re.search(r"[^\W\d_]{2}|\w\d", name)]


def _clean(phrase: str) -> str:
    phrase = re.sub(r"(?<=\d),(?=\d)", ".", phrase)  # "15,6 дюйма"
    phrase = " ".join(re.sub(r"[^\w\s/.+\"'-]", " ", phrase).split())
    while (shorter := _EDGE.sub(" ", phrase).strip(" -./+")) != phrase:
        phrase = shorter
    return phrase


def _completed(first: str, second: str) -> str:
    """What the second name leaves out: "iphone 13" and "14 pro" give "iphone 14 pro", "пылесос
    samsung" and "lg" give "пылесос lg"."""
    whole = first.split()
    sort = _sort(second.split()[0])
    same = [index for index, word in enumerate(whole) if _sort(word) == sort]
    return " ".join([*whole[: same[-1]], second]) if sort and same else second


def _sort(word: str) -> str:
    name = (words(word) or [word])[0]
    if name[0].isdigit():
        return "number"
    if is_code(name):
        return "code" if len(name.rstrip("0123456789")) == 1 else ""
    if name in VERSIONS:
        return "version"
    if is_adjective(name):
        return "adjective"
    return "brand" if name.isascii() and name.isalpha() else ""


def _after_adjectives(name: str) -> list[str]:
    rest = name.split()
    while rest and is_adjective(rest[0]):
        rest.pop(0)
    return rest


# Without the adjective these are other things: "стиральная машина", "газовая плита".
_NEEDS_ADJECTIVE = re.compile(r"(?:машин|плит|печ|доск|пил|дорожк|станци)\w*")


def wider(name: str) -> list[str]:
    """Shorter phrases for a site that found nothing: without what comes with the thing, without
    sizes, then without adjectives."""
    tokens = name.split()
    # "ps5 с дисководом": what comes with it is asked about, not searched for.
    extras = next((i for i, word in enumerate(tokens) if i and word in ("с", "со")), len(tokens))
    core = " ".join(tokens[:extras])
    short = _clean(without_sizes(core))
    kept = short.split()
    plain: list[str] = []
    skip = False
    for word, following in zip(kept, [*kept[1:], ""], strict=True):
        if skip:
            skip = False
        elif not is_adjective(word) or _NEEDS_ADJECTIVE.fullmatch(following):
            plain.append(word)
        elif plain and _is_noun(following):
            skip = True  # "велосипед алюминиевая рама": the frame describes the bicycle
    return [
        phrase
        for phrase in dict.fromkeys((core, short, " ".join(plain)))
        if phrase not in ("", name)
    ]


def _is_noun(word: str) -> bool:
    return word.isalpha() and not word.isascii() and not is_adjective(word)


def model_only(name: str) -> str:
    """The brand and the model code without the kind of thing they stand for: «фотоаппарат sony
    a6400» -> «sony a6400». A site that wants every word misses the adverts titled "Sony a6400".
    Empty when any other word would be left out."""
    tokens = name.split()
    kept = [token for token in tokens if not {stem(w) for w in words(token)} <= CATEGORIES]
    if len(kept) == len(tokens) or not all(token.isascii() for token in kept):
        return ""
    return " ".join(kept) if any(map(is_code, words(" ".join(kept)))) else ""


def _cut(text: str, found: re.Match[str]) -> str:
    return f"{text[: found.start()]} {text[found.end() :]}"
