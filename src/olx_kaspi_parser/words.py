"""One spelling for the many ways sellers write the same thing.

"Айфон 13про", "iPhone 13 Pro" and "iphone13 pro" become the same list of words. Requests and
listings go through the same functions, so they can be compared word by word.
"""

from __future__ import annotations

import re

_KAZAKH = str.maketrans("әғқңөұүһі", "агкноуухи")
_SIGNS = str.maketrans(
    {"ё": "е", "×": "x", "\u00a0": " ", "–": "-", "—": "-", "″": '"', "”": '"', "“": '"', "’": "'"}
)
# Cyrillic letters typed for the Latin ones in model codes: "М2", "А54", and "С23" for "S23".
_LOOKALIKE = str.maketrans("авекмнорстух", "abekmhopstyx")
# One word in two alphabets that look the same: "Айфoн" with a Latin "o", "mасbook".
_MIXED = re.compile(r"[a-z]*(?:[a-z][а-я]|[а-я][a-z])[a-zа-я]*")
_CYRILLIC_TWINS, _LATIN_TWINS = "авсенкмортху", "abcehkmoptxy"
_TO_CYRILLIC = str.maketrans(_LATIN_TWINS, _CYRILLIC_TWINS)
_TO_LATIN = str.maketrans(_CYRILLIC_TWINS, _LATIN_TWINS)

# Russian spellings of names. The key is a regular expression for the whole word.
_SPELLINGS = {
    r"(?:а[йи]|и)фон(?:ы|а|у|е|ов|ом|чик)?|iphones|iphon": "iphone",
    r"ма[кс]б[уо][кг]\w*|macbooks|macbok|mackbook|makbook": "macbook",
    r"а[йи]пад\w*": "ipad",
    r"а[йи]мак\w*": "imac",
    r"[эа][йи]рпо[дт]с\w*|а[йи]подс?\w?|airpod|аирпо[дт]с\w*": "airpods",
    r"[эа]пп?л": "apple",
    r"вотч|уотч|watches": "watch",
    r"[эа][йи]р": "air",
    r"про": "pro",
    r"макс|мах|маx": "max",
    r"мини": "mini",
    r"плюс": "plus",
    r"ультра": "ultra",
    r"лайт": "lite",
    r"слим": "slim",
    r"самсунг\w*|samsungs": "samsung",
    r"г[аеэ]л[аеэ]к[сc][иы]": "galaxy",
    r"нот|ноте": "note",
    r"олл?ед": "oled",
    r"таб": "tab",
    r"редми": "redmi",
    r"[кс]?с[ия]а?оми|ксяоми|шаоми|xiomi|xaomi": "xiaomi",
    r"поко": "poco",
    r"хуав[еэ]й\w*": "huawei",
    r"хонор": "honor",
    r"реалми": "realme",
    r"сони": "sony",
    r"пс|playstation|пле[йи]\s?ст[еэ][йи]?ш[еэ]?н\w?": "ps",
    r"нинтендо": "nintendo",
    r"свич|свитч": "switch",
    r"[ия]кс\s?бокс|хбокс": "xbox",
    r"леново": "lenovo",
    r"легион": "legion",
    r"асус": "asus",
    r"[эе][йи]сер": "acer",
    r"делл": "dell",
    r"да[йи]сон\w*": "dyson",
    r"делонг[иы]": "delonghi",
    r"бош|bosh": "bosch",
    r"макита": "makita",
    r"к[аэ]нн?он": "canon",
    r"никон": "nikon",
    r"фуджи(?:фильм)?|fuji": "fujifilm",
    r"г[оу]у?про": "gopro",
    r"ямаха": "yamaha",
    r"касио": "casio",
    r"гармин": "garmin",
    r"куг[оу]у?": "kugoo",
    r"элджи": "lg",
    r"филипс": "philips",
    r"найк\w?": "nike",
    r"адидас": "adidas",
}
_SLANG = {
    r"ноут(?:а|у|ы|ом|ов|ик\w*)?|laptop|notebook|нетбук\w*": "ноутбук",
    r"комп(?:а|ы|ик)?|системник\w*|пк|pc": "компьютер",
    r"телек\w?|телик\w?|(?:тв|tv)(?! ?(?:прист|тумб|бокс|box|стойк|зон|кронш))": "телевизор",
    r"холодос\w?": "холодильник",
    r"фотик\w*|фотокамер\w*": "фотоаппарат",
    r"велик(?:и|а|ов|ом)?": "велосипед",
    r"видюх\w*": "видеокарта",
    r"гиг(?:а|ов|ы)?": "гб",
    r"стиралк\w+|стиральн\w+ машинк\w+": "стиральная машина",
    r"посудомойк\w+": "посудомоечная машина",
    r"микроволнов\w+ печ\w+": "микроволновка",
}
_SPELLING = re.compile("|".join(f"(?P<w{i}>{p})" for i, p in enumerate(_SPELLINGS)))
_CANONICAL = list(_SPELLINGS.values())
_NAMES = frozenset(_CANONICAL)
_SLANG_WORD = re.compile(rf"\b(?:{'|'.join(f'({pattern})' for pattern in _SLANG)})\b")
_USUAL_WORDS = list(_SLANG.values())
_JOINED = (
    (re.compile(r"\bmac\s+book\w?|\bмак\s+бук\w?"), "macbook"),
    (re.compile(r"\bмак\s+(?=мини|студио)"), "mac "),
    (re.compile(r"\bair\s+pods?|\b[эа][йи]р\s+по[дт]с\w?"), "airpods"),
    (re.compile(r"\bplay\s+station|\bпл[еэ][йи]\s+ст[еэ][йи]ш[еэ]?н\w*"), "ps"),
    (re.compile(r"\bai\s?phone|\bi\s+phone"), "iphone"),
    (re.compile(r"\b(?:айфон\w*|iphone) ?(?:хр|икс ?р)\b"), "iphone xr"),
    (re.compile(r"\b(?:айфон\w*|iphone) ?(?:хс|икс ?с)\b"), "iphone xs"),
    (re.compile(r"\bвидеокарт\w* ([2-5]0[5-9]0)(?!\d)"), r"видеокарта rtx \1"),
    (re.compile(r"\bвидеокарт\w* (1[06][5-8]0)(?!\d)"), r"видеокарта gtx \1"),
)
_PLUS = re.compile(r"(?<=\d)\s?\+(?!\s?\d)|(?<=pro)\+")
# "Canon R50 плюс объектив" sells a lens with the camera, not a model called Plus.
_AND = re.compile(
    r"(?:\bплюс|\+)\s*(?=(?:объектив|адаптер|чехол|сумк|рюкзак|зарядк|кабел|штатив|микрофон|"
    r"карт[аыу] памяти|коробк|подар|аккумулятор|батаре|джойстик|геймпад|игр[аыу]\b|диск)\w*)"
)
_TOKEN = re.compile(r"\d+(?:[.,]\d+)?|[a-zа-я]+")
_CODE_LETTERS = 3
# These stand apart from their number as often as not: "ps 5", "rtx 3060", "galaxy s 23".
_SERIES = {"ps", "rtx", "gtx", "rx", "a", "s", "m", "g", "f", "x", "z"}
_ENDINGS = re.compile(
    r"(?:иями|ями|ами|ого|его|ому|ему|ыми|ими|ией|ая|яя|ое|ее|ые|ие|ый|ий|ой|ую|юю|ых|их|ов|ев|"
    r"ей|ам|ям|ах|ях|ом|ем|а|я|о|е|ы|и|у|ю|ь|й)$"
)
_STEM_LENGTH = 3
_KEYWORDS = 15  # short items in a row that nobody writes about one thing
_SHORT = 3  # words in such an item
_ADJECTIVE = re.compile(
    r"[а-я]{2,}(?:ый|ий|ой|ая|яя|ое|ее|ые|(?<![ае]н)(?<!т)ие|ую|юю|ого|его|ому|ему|ых|их|ым|им|ыми|ими)"
)


def fold(text: str) -> str:
    """Lower case, one alphabet within a word, plain Kazakh letters, dashes, quotes and spaces."""
    text = text.casefold().translate(_SIGNS).translate(_KAZAKH)
    return re.sub(r"\s+", " ", _MIXED.sub(_one_alphabet, text)).strip()


def _one_alphabet(found: re.Match[str]) -> str:
    word = found[0]
    cyrillic, latin = word.translate(_TO_CYRILLIC), word.translate(_TO_LATIN)
    mostly_latin = sum(letter < "а" for letter in word) * 2 > len(word)
    for candidate in (latin, cyrillic) if mostly_latin else (cyrillic, latin):
        if not _MIXED.search(candidate):
            return candidate
    return word


def joined(text: str) -> str:
    """Names of several words, and slang, in the usual form: "макбук", "ноут", "стиралка"."""
    text = _SLANG_WORD.sub(lambda found: _USUAL_WORDS[(found.lastindex or 1) - 1], text)
    for pattern, name in _JOINED:
        text = pattern.sub(name, text)
    return text


def words(text: str) -> list[str]:
    """Words, numbers and model codes: "iPhone13 Pro, М2 128гб" -> iphone 13 pro m2 128 гб."""
    text = _PLUS.sub(" plus ", _AND.sub(" и ", joined(fold(text))))
    result: list[str] = []
    end = -1
    for match in _TOKEN.finditer(text):
        token, touching = match[0], match.start() == end
        end = match.end()
        if token[0].isdigit():
            token = token.replace(",", ".")
            previous = result[-1] if result else ""
            if touching and previous.isalpha() and len(previous) <= _CODE_LETTERS:
                result[-1] = previous.translate(_LOOKALIKE) + token
                continue
            if _continues(result, token, text[end : end + 3]):
                result[-1] += token
                continue
            result.append(token)
        elif touching and result and is_code(result[-1]) and len(token) == 1:
            result[-1] += token.translate(_LOOKALIKE)  # "a54s", "12t"
        else:
            result.append(_canonical(token) or token)
    return result


def without_keywords(text: str) -> str:
    """Drop long lists that sellers add only to be found: "rtx 3060, rtx 3070, ssd, nvme, ..."."""
    kept: list[str] = []
    run: list[str] = []
    for part in [*text.split(","), ""]:
        if 0 < len(part.split()) <= _SHORT:
            run.append(part)
            continue
        kept += [*(run if len(run) < _KEYWORDS else []), part]
        run = []
    return ",".join(kept[:-1])


def stem(word: str) -> str:
    """Cut a Russian ending, so "скрипку" meets "скрипка". Latin words stay whole."""
    if not re.fullmatch(r"[а-я]+", word) or len(word) <= _STEM_LENGTH:
        return word
    return word[:_STEM_LENGTH] + _ENDINGS.sub("", word[_STEM_LENGTH:])


def spelled(word: str) -> str:
    """The usual name behind a spelling this module knows; empty for any other word."""
    return word if word in _NAMES else _canonical(word)


def is_slang(word: str) -> bool:
    return _SLANG_WORD.fullmatch(word) is not None


def is_adjective(word: str) -> bool:
    """By the ending: "угловой", "детская", but not the nouns "крепление" and "покрытие"."""
    return bool(_ADJECTIVE.fullmatch(word))


def is_code(word: str) -> bool:
    """A model code such as "s23" or "x3060", as opposed to a plain word or number."""
    return (word[0].isalpha() and word[-1:].isdigit()) or bool(
        re.fullmatch(r"[a-z]+\d+[a-z]", word)
    )


def _continues(result: list[str], number: str, following: str) -> bool:
    """Whether a number after a space belongs to a series: "s 23", but not "iphone x 64 гб"."""
    if not result or result[-1] not in _SERIES or not number.isdigit():
        return False
    if len(result[-1]) > 1:
        return True
    before = result[-2] if len(result) > 1 else ""
    return len(number) <= 2 and before not in ("iphone", "series") and "г" not in following


def _canonical(word: str) -> str:
    match = _SPELLING.fullmatch(word)
    return _CANONICAL[match.lastindex - 1] if match and match.lastindex else ""
