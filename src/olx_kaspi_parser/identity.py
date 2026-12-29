"""Is this listing the thing the request names?

Marketplaces answer "iphone 13" with 13 Pro, 12 and cases for all of them. The request is split
into plain words, versions ("pro", "max"), generation numbers, model codes and sizes, and each
kind is compared by its own rule. The answer is yes, no, or None when the ad does not say.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache

from .models import Listing
from .sizes import Sizes, fits, sizes, without_sizes
from .words import fold, is_code, stem, without_keywords, words

# Words that make another product when only one side has them.
VERSIONS = frozenset(
    {"pro", "max", "mini", "plus", "ultra", "air", "lite", "fe", "se", "ti", "super"}
    | {"fold", "flip", "neo", "oled", "portal", "duo"}
)
# Variants of the same product: worth asking about, not a reason to refuse.
_VARIANTS = frozenset({"slim", "digital"})
# Makers, families and generic nouns that sellers leave out when the rest already says it all.
IMPLIED = frozenset(
    {"apple", "samsung", "galaxy", "sony", "xiaomi", "redmi", "nintendo", "microsoft", "google"}
    | {"nvidia", "geforce", "radeon", "amd", "series", "wifi", "gen"}
    | {stem(w) for w in ("ноутбук", "телефон", "смартфон", "планшет", "приставка", "консоль")}
    | {stem(w) for w in ("видеокарта", "часы", "наушники", "игровой", "игровая", "беспроводные")}
)
# Kinds of things that a model code stands for: "Sony a6400" is a camera, "Dyson V11" a vacuum
# cleaner. Not accessories: "Samsung S23" is not a case for one.
CATEGORIES = frozenset(
    stem(w)
    for w in (
        *("фотоаппарат", "видеокамера", "пылесос", "робот", "телевизор", "монитор", "проектор"),
        *("принтер", "роутер", "колонка", "кофемашина", "микроволновка", "холодильник"),
        *("мультиварка", "блендер", "фен", "квадрокоптер", "самокат", "электросамокат"),
        *("шуруповерт", "перфоратор", "синтезатор"),
    )
)
# Words a seller adds before or after a bare model: "Продам Sony A6400 новый".
_SALE = frozenset(
    {"б", "у"} | {stem(w) for w in ("продам", "продаю", "продается", "срочно", "новый", "новая")}
)
UNITS = frozenset(
    {"гб", "gb", "гц", "hz", "дюйм", "дюймов", "см", "мм", "mm", "м", "метр", "метра", "метров"}
    | {"л", "кг", "шт", "вт", "w", "квт", "kw", "v", "ач", "ah", "мач", "mah"}
)
_PREPOSITIONS = frozenset({"с", "со", "в", "на", "и", "от", "до", "из", "без", "или"})
# Names whose number is a generation: "iphone 13", "redmi note 12", "airpods 2".
NUMBERED = frozenset(
    {"iphone", "ipad", "note", "redmi", "xiaomi", "mi", "poco", "pixel", "watch", "airpods"}
    | {"realme", "honor", "legion", "gopro", "hero", "switch", "buds", "band", "wh"}
)
# A whole computer that has the wanted card inside is not the card, nor is another component.
_CARDS = ("rtx", "gtx", "rx")
_COMPUTER = frozenset(
    {"пк", "pc", "компьютер", "системник", "ноутбук", "сборк", "озу", "ssd", "ram", "процессор"}
    | {"ryzen", "legion", "tuf", "rog", "victus", "nitro", "комплектующ", "монитор"}
    | {"материнск", "материнк", "плат", "ddr4", "ddr5"}
)
_INTEL = frozenset({"intel", "i3", "i5", "i7", "i9", "core"})
_RELATED_LENGTH = 4  # letters of a stem
_NEAR = 3  # words after a name in which its version still belongs to it
_HEAD = 40  # words of a description that may still introduce the item


@dataclass(frozen=True, slots=True)
class Item:
    """The parts of a name that have to agree."""

    plain: tuple[str, ...] = ()
    versions: frozenset[str] = frozenset()
    generations: tuple[tuple[str, str], ...] = ()
    codes: tuple[str, ...] = ()
    details: tuple[str, ...] = ()  # years, variants and other numbers
    sizes: Sizes = field(default_factory=dict)
    exact: bool = False  # "13" means the plain 13, "macbook m2" means any line

    @property
    def model(self) -> bool:
        """A certain model was asked for, not just "диван угловой"."""
        return bool(self.versions or self.generations or self.codes)


def item(name: str) -> Item:
    name = fold(name)
    tokens = words(without_sizes(name))
    plain: list[str] = []
    versions, generations, codes, details = set(), [], [], []
    exact = False
    if "для" in tokens:  # "для ребенка" says who it is for, not what it is
        tokens = tokens[: tokens.index("для")] or tokens
    # "ps5 с дисководом": what comes with the thing is worth asking about, not a reason to refuse.
    extras = next((i for i, word in enumerate(tokens) if i and word in ("с", "со")), len(tokens))
    for index, word in enumerate(tokens):
        before = tokens[index - 1] if index else ""
        if word in UNITS or word in _PREPOSITIONS:
            continue
        if word in VERSIONS:
            versions.add(word)
        elif word in _VARIANTS:
            details.append(word)
        elif is_code(word):
            codes.append(word)
            exact = exact or word[0] != "m"  # Apple's M2 comes in every line
        elif word[0].isdigit():
            if before in VERSIONS and index > 1:
                before = tokens[index - 2]
            if before in NUMBERED and _is_generation(word):
                generations.append((before, word))
                exact = True
            else:
                details.append(word)
        else:
            (plain if index < extras else details).append(stem(word))
    return Item(
        tuple(plain),
        frozenset(versions),
        tuple(generations),
        tuple(codes),
        tuple(details),
        sizes(name),
        exact,
    )


@lru_cache(maxsize=4096)
def _words(text: str) -> tuple[str, ...]:
    return tuple(stem(word) for word in words(text))


def same_item(wanted: Item, listing: Listing) -> bool | None:
    title = _words(listing.title)
    head = _words(without_keywords(listing.description)[:600])[:_HEAD]
    answers = [
        _plain(wanted, title, head),
        *(_generation(name, number, title, head) for name, number in wanted.generations),
        *(_code(code, title, head) for code in wanted.codes),
        *(True if word in title or word in head else None for word in wanted.details),
        *(
            fits(wanted.sizes, fold(listing.title), fold(listing.description))
            if wanted.sizes
            else ()
        ),
        _versions(wanted, title, head),
    ]
    if _is_card(wanted) and not (_COMPUTER | _INTEL).isdisjoint(title):
        return False
    if False in answers:
        return False
    return None if None in answers else True


def _is_card(wanted: Item) -> bool:
    return any(c.rstrip("0123456789") in _CARDS for c in wanted.codes) and (
        _COMPUTER.isdisjoint(wanted.plain)
    )


def _plain(wanted: Item, title: Sequence[str], head: Sequence[str]) -> bool | None:
    named = bool(wanted.codes or wanted.generations) or len(wanted.plain) > 1
    needed = [w for w in wanted.plain if not (named and w in IMPLIED)]
    missing = [word for word in needed if not _named(word, title)]
    if not missing or _model_alone(missing, wanted, title):
        return True
    if all(_named(word, head) for word in missing):
        # "Acer nitro 5 ... обмен на macbook": the title is about something else.
        return (
            True if len(missing) < len(needed) and not _other_name(missing, wanted, title) else None
        )
    # Half of a longer name in the title is a hint; nothing at all is another item.
    return None if len(missing) < len(needed) else False


def _model_alone(missing: Sequence[str], wanted: Item, title: Sequence[str]) -> bool:
    """A title of the brand and the model code alone, "Sony a6400 kit", leaves out the kind of
    thing. One that names a thing in Russian, «Объектив для Sony a6400», says what it is."""
    brands = [word for word in wanted.plain if word.isascii()]
    return (
        bool(wanted.codes)
        and all(word in CATEGORIES for word in missing)
        and all(word in title for word in (*wanted.codes, *brands))
        and all(word.isascii() or word in _SALE for word in title)
    )


def _other_name(missing: Sequence[str], wanted: Item, title: Sequence[str]) -> bool:
    """A brand left out of the title while it names another: "робот-пылесос Roborock S7" may
    mention "дайсон" in its text, but about something else."""
    known = {*wanted.plain, *_CARDS} | VERSIONS | IMPLIED | _INTEL | _COMPUTER | UNITS
    return any(word.isascii() for word in missing) and any(
        word.isascii() and word.isalpha() and len(word) > 2 and word not in known for word in title
    )


def _named(word: str, text: Sequence[str]) -> bool:
    return word in text or any(_related(word, other) for other in text)


def _related(first: str, second: str) -> bool:
    """ "Кровать" and "кроватка", "самокат" and "электросамокат" are one thing."""
    short, long = sorted((first, second), key=len)
    if len(short) < _RELATED_LENGTH or not short.isalpha():
        return False
    return long.endswith(short) or long in (f"{short}к", f"{short}ик", f"{short}ок")


def _generation(name: str, number: str, title: Sequence[str], head: Sequence[str]) -> bool | None:
    for text in (title, head):
        found = [_after(text, i) for i, word in enumerate(text) if word == name]
        found = [value for value in found if value]
        if found:
            return found[0] == number
        if text is title and number in text:
            return True
    return None


def _after(text: Sequence[str], index: int) -> str:
    """The generation number following a name, looking past version words."""
    for word in text[index + 1 : index + 1 + _NEAR]:
        if word[0].isdigit():
            return word if _is_generation(word) else ""
        if word not in VERSIONS and word not in IMPLIED:
            return ""
    return ""


def _is_generation(number: str) -> bool:
    return number.isdigit() and int(number) < 30  # "apple watch 44" is a size


def _code(code: str, title: Sequence[str], head: Sequence[str]) -> bool | None:
    letters = code.rstrip("0123456789")
    for text in (title, head):
        if code in text:
            return True
        if letters == "m" and not _INTEL.isdisjoint(text):
            return False
        # "s22" when "s23" is wanted: the same series, another model.
        if any(is_code(w) and w.rstrip("0123456789") == letters for w in text):
            return False
    if code in "".join(title):
        return True
    return None


def _versions(wanted: Item, title: Sequence[str], head: Sequence[str]) -> bool | None:
    anchors = {name for name, _ in wanted.generations} | set(wanted.codes) | set(wanted.plain)
    found = _versions_near(title, anchors)
    if missing := wanted.versions - found:
        described = _versions_near(head, anchors)
        if (found and not wanted.versions >= found) or not missing <= described:
            # "iPhone 13" with no word of "Pro" anywhere is the plain one.
            return False if wanted.exact or found else None
        found = found | described
    if wanted.exact or wanted.versions:
        return not (found - wanted.versions)
    return True


def _versions_near(text: Sequence[str], anchors: set[str]) -> frozenset[str]:
    found: set[str] = set()
    distance = _NEAR + 1
    for word in text:
        if word in anchors or (word[0].isdigit() and distance <= _NEAR):
            distance = 0
        elif word in VERSIONS and distance < _NEAR:
            found.add(word)
            distance = 0
        else:
            distance += 1
    return frozenset(found)


_TELLING_TITLE = 5  # words in a title that two people would hardly repeat
_OPENING = 6  # first words of a description
_TELLING_TEXT = 60  # characters of a description that two people would hardly repeat


def advert_keys(listing: Listing) -> list[Hashable]:
    """Two listings that share a key are one advert posted twice, here or on the other site.

    "iPhone 13" for 200 000 is not enough: different people write exactly that every day.
    """
    title, text = sorted(words(listing.title)), words(listing.description[:200])
    keys: list[Hashable] = [listing.uid]
    if text or len(title) >= _TELLING_TITLE:
        keys.append((listing.price, listing.city, *title, "|", *text[:_OPENING]))
    if len(whole := " ".join(text)) > _TELLING_TEXT:
        keys.append(whole[:150])
    return keys
