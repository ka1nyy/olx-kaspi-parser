"""Slips of the fingers in a request: the wrong keyboard layout and typos in names.

Corrections go only towards the words below, so an unusual name survives. A word in quotes is
taken as it is.
"""

from __future__ import annotations

import re

from .cities import find_city
from .words import is_slang, spelled, stem

Correction = tuple[str, str]  # what was typed, what it was read as

_NAMES = """
айфон макбук айпад аирподс эйрподс самсунг галакси редми сяоми хонор хуавей реалми плейстейшен
нинтендо свитч леново легион дайсон делонги макита канон кэнон никон ямаха гармин касио ноутбук
телефон смартфон планшет компьютер компьютерное монитор телевизор холодильник морозильник
стиральная посудомоечная микроволновка пылесос кондиционер обогреватель диван кровать кроватка
кресло коляска автокресло велосипед самокат электросамокат гитара скрипка пианино синтезатор
видеокарта видеорегистратор фотоаппарат объектив наушники колонка приставка джойстик принтер
процессор шуруповерт перфоратор болгарка генератор газонокосилка кофемашина мультиварка сноуборд
палатка тренажер гантели куртка пуховик кроссовки ботинки письменный угловой детский игровой
двуспальная двухспальная акустическая электрический раскладной складной беспроводные iphone
macbook airpods samsung galaxy xiaomi redmi huawei honor realme playstation nintendo switch
lenovo legion thinkpad ideapad dyson delonghi makita bosch canon nikon fujifilm yamaha garmin
gopro logitech астана алматы шымкент караганда актобе павлодар атырау костанай кызылорда
петропавловск кокшетау талдыкорган туркестан экибастуз темиртау тысяч миллион гарантией коробкой
комплект батарея аккумулятор ремонта рассрочку доставкой царапин трещин недорого дешевле
максимум бюджет состоянии новый рабочий запечатанный оригинал
""".split()
# Usual as well. A change of the layout is recognized by them, but nothing is corrected to them.
_OTHER_WORDS = frozenset(
    """до от за на не без с со в во и или для б/у бу тыс тыщ млн к т тг тенге гб тб озу акб торг
    чек шкаф стол стул фен утюг книга сумка шины диски часы игры плита куртка палас ковер про
    мини макс плюс ультра эйр айр лайт слим олед нот таб поко сони асус эйсер делл бош вотч эпл
    плейстейшн свич куго гопро найк адидас филипс каспи under up to
    max pro mini plus ultra air slim lite new used""".split()
)
# Real words one or two letters away from a name above, picked with a spelling dictionary.
_NOT_TYPOS = frozenset(
    """алмазн болванк болгарск болтанк ботик ботинок датск детал игрив игрок караван карагач колодк
    коленк колонн колпак колясок компакт комплекс компостер коробок коронк коротк корочк
    креветк крест кроссовер крылатк макет манит микроволнов наручник обогрев палетк палат
    палитр пельменн планет подставк половик посменн посудомоек поставк прибавк присадк
    присоск пристежк пристав притир профессор процесс работ раскладк раскройк расточк
    расстройк рассадн самовар самолет самопал самосвал самосад складк склад скрепк скрипт
    спиральн стерильн состоян стегальн телеграф телескоп тепловизор тестер тысячник canyon
    dahon honda hanna maxima nokia reebok realtek remington""".split()
)
_SHORTEST = 5  # letters of a word worth correcting
_LONG = 8  # letters of a stem that may have two mistakes

_QWERTY = "qwertyuiop[]asdfghjkl;'zxcvbnm,."
_YCUKEN = "йцукенгшщзхъфывапролджэячсмитьбю"
_TO_CYRILLIC = str.maketrans(_QWERTY + '`{}:"<>', _YCUKEN + "ехъжэбю")
_TO_LATIN = str.maketrans(_YCUKEN, _QWERTY)
_LATIN, _CYRILLIC = re.compile(r"[a-z]"), re.compile(r"[а-я]")
# Three consonants in a row or a punctuation key inside a word.
_UNPRONOUNCEABLE = re.compile(r"[^\W\d_aeiouyа-я]{3}|(?<=[a-z])[;,\[\]'`{}<>:](?=[a-z])")
_CODE = re.compile(r"[mм][1-5]|[аaсcs]\d\d|\d+[кkт]")
_QUOTED = re.compile(r'(?:^|(?<=\s))["«]([^"«»]+)["»](?=[\s,.]|$)')


def correct(text: str) -> tuple[str, list[Correction]]:
    """The folded text without slips, and what was changed."""
    corrections: list[Correction] = []
    result, start = "", 0
    for quoted in _QUOTED.finditer(text):
        result += _correct(text[start : quoted.start()], corrections) + quoted[1]
        start = quoted.end()
    return result + _correct(text[start:], corrections), corrections


def _correct(text: str, corrections: list[Correction]) -> str:
    switched = _switch_layout(text)
    if switched != text:
        corrections.append((text.strip(), switched.strip()))

    def fix(found: re.Match[str]) -> str:
        meant = _meant(found[0])
        if meant != found[0]:
            corrections.append((found[0], meant))
        return meant

    return re.sub(r"(?<!\w)[^\W\d_]{4,}(?!\w)", fix, switched)


# -- keyboard layout --------------------------------------------------------------------------


def _switch_layout(text: str) -> str:
    """Retype the words that make sense only on the other layout: "fqajy 13 lj 200r"."""
    pieces = [(piece, _switch(piece)) for piece in re.split(r"(\s+)", text)]
    surely = {p for p, other in pieces if len(p) >= 3 and not _known(p) and _known(other)}
    wrong = {bool(_LATIN.search(piece)) for piece in surely}
    return "".join(
        other
        if piece in surely or (bool(_LATIN.search(piece)) in wrong and _fits(piece, other))
        else piece
        for piece, other in pieces
    )


def _switch(word: str) -> str:
    latin, cyrillic = _LATIN.search(word), _CYRILLIC.search(word)
    if latin and cyrillic:
        return word
    return word.translate(_TO_CYRILLIC if latin else _TO_LATIN if cyrillic else {})


def _fits(typed: str, switched: str) -> bool:
    """Whether a word beside a surely mistyped one was mistyped as well."""
    if _CODE.fullmatch(switched):
        return True
    return not _known(typed) and (
        _known(switched) or _meant(switched) != switched or bool(_UNPRONOUNCEABLE.search(typed))
    )


# -- typos ------------------------------------------------------------------------------------


def _meant(word: str) -> str:
    if _usual(word):
        return word
    if name := spelled(word):  # "макбок"
        return name
    root = stem(word)
    if root.startswith(_ROOTS):  # "аккумуляторный"
        return word
    single = re.sub(r"(.)\1", r"\1", word)
    if single != word and _usual(single):  # "прро"
        return single
    if len(word) < _SHORTEST:
        return word
    near = [
        (distance, name)
        for name in _TARGETS
        if name[0] == root[0]
        and (distance := _distance(root, name)) <= (1 if min(len(root), len(name)) < _LONG else 2)
    ]
    return min(near, key=lambda pair: pair[0])[1] + word[len(root) :] if near else word


def _known(word: str) -> bool:
    word = word.strip(",.")
    return _usual(word) or bool(spelled(word))


def _usual(word: str) -> bool:
    return (
        word in _OTHER_WORDS
        or stem(word) in _USUAL
        or is_slang(word)
        or find_city(word)[1] is not None
    )


def _distance(first: str, second: str) -> int:
    """Damerau-Levenshtein: letters added, lost, replaced, or two neighbours swapped."""
    before: list[int] = []
    previous = list(range(len(second) + 1))
    for i, a in enumerate(first, 1):
        row = [i]
        for j, b in enumerate(second, 1):
            cost = min(previous[j] + 1, row[-1] + 1, previous[j - 1] + (a != b))
            if i > 1 and j > 1 and a == second[j - 2] and first[i - 2] == b:
                cost = min(cost, before[j - 2] + 1)
            row.append(cost)
        before, previous = previous, row
    return previous[-1]


_TARGETS = tuple(dict.fromkeys(map(stem, _NAMES)))
_ROOTS = tuple(name for name in _TARGETS if len(name) >= _SHORTEST)
_USUAL = _NOT_TYPOS.union(_TARGETS)
