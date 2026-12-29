"""The configuration an ad states: memory, battery, year, screen, processor, graphics card."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator

from .hardware import graphics, laptop_model, processor_year, without_graphics
from .models import Fact, Facts

BY_MODEL = "по модели"  # begins the quote of a fact that the seller did not state
_GB = r"\s?(?:гб|гиг\w*|gb|г\b|g\b|гбайт)"
_RAM_SIZES = {2, 3, 4, 6, 8, 12, 16, 18, 24, 32, 36, 48, 64, 96, 128}
_STORAGE_SIZES = {16, 32, 64, 128, 256, 512, 1024, 2048, 4096}
_ROUNDED = {120: 128, 240: 256, 245: 256, 250: 256, 480: 512, 494: 512, 500: 512, 1000: 1024}
_ROUNDED |= {238: 256, 255: 256, 476: 512, 477: 512, 931: 1024, 953: 1024}
_PAIR = re.compile(
    r"(?<![\w/.,])(?:gb|гб)?(\d{1,3})\s?(?:гб|gb|g|г)?\s?([/\\|+-])\s?(\d{2,4}|[1248])\s?(тб|tb|т\b|гб|gb|g\b|г\b)?(?![\d/])"
)
_TB = (re.compile(r"(?<![\d.,])([1248])\s?(?:тб|tb|терабайт\w*)"),)
# Patterns of one field go from the clearest wording to the vaguest.
_RAM = (
    re.compile(r"(?:озу|ozu|оператив\w*|ram|оперативн\w+ памят\w+)\W{0,4}(\d{1,3})(?!\d)"),
    re.compile(
        rf"(?<![\d/.])(\d{{1,3}}){_GB}?\s?(?:озу|оператив\w*|ram|ddr\d?|unified|объединен\w+)"
    ),
)
_STORAGE = (
    re.compile(
        r"(?:ssd|ссд|hdd|накопител\w*|хранилищ\w*|встроенн\w* памят\w*|жестк\w+ диск\w*|"
        r"(?<!оперативная )(?<!оперативной )(?<!оперативка )памят\w*|пзу|rom)\W{0,4}(?:на )?(\d{2,4})(?!\d)"
        rf"(?!{_GB}?\s?(?:ram|озу|оператив))"
    ),
    re.compile(
        rf"(?<![\d/.])(\d{{2,4}}){_GB}?\s?(?:ssd|ссд|hdd|накопител|пзу|rom)|(?<![\d/.])(\d{{2,4}}){_GB}\s?(?:встроенн|памят)"
    ),
)
_ANY_GB = (re.compile(rf"(?<![\d.,])(\d{{1,4}}){_GB}(?!\w)"),)
# Phones and tablets: "iPhone 11 128 79 акб".
_BARE_STORAGE = (re.compile(r"(?<![\d/.,-])(64|128|256|512)(?![\d/.,-])"),)
# A memory card in the box is not the memory of the thing.
_MEMORY_CARD = re.compile(
    r"(?:карт\w+ памяти|\b(?:sd|сд)\W?карт\w*|micro\s?sd)[^.;\d]{0,20}\d{2,4}\s?(?:гб|gb|гиг\w*)"
    r"|\b(?:sd|сд)\W{0,3}\d{2,4}\s?(?:гб|gb|гиг\w*)"
    r"|\d{2,4}\s?(?:гб|gb)[^.;\d]{0,8}(?:карт\w+ памяти|micro\s?sd|\b(?:sd|сд)\b(?!\W{0,3}(?:\d|нет)))"
)
_BATTERY = (
    re.compile(
        r"\b(?:акб|ак?кум\w*|батаре\w*|емкост\w*|battery(?: health)?|ак)\b\W{0,4}(?:(?!заря)[а-я]+\W{1,3}){0,4}?(\d{2,3})(?!\d)"
        r"(?!\s?(?:mah|мач|ма|цикл|вт|ч\b|час|мм|км|градус|°|\d))"
    ),
    re.compile(
        r"(?<!\d)(\d{2,3})\s?(?:%|процент\w*)?\W{0,3}(?:(?:на|у|емкост\w*|состояние|здоровь\w)\s)?(?:акб|аккум|батаре|емкост|battery)"
    ),
)
_BARE_PERCENT = (re.compile(r"(?<!\d)(?<!на )(?<!до )(?<!заряд )(\d{2,3})\s?%"),)
_MOBILE = re.compile(r"iphone|айфон|ipad|айпад|планшет|телефон|смартфон|galaxy tab|redmi")
_GENERATION = (
    re.compile(
        r"(?:pro|air|se|mini|gen|watch|airpods|series|про|эйр|мини)\W{0,2}(\d)(?![\d.,/])(?!\s?(?:гб|gb|тб|tb|шт|мес|год|дн|нед|pro|g\b|г\b|/))"
    ),
    re.compile(r"(?<!\d)(\d{1,2})(?:-?\w{1,2})? (?:поколени|gen|покол)"),
)
# "Intel 8-го поколения", "стилус 1 поколения": another thing's generation.
_OTHER_GENERATION = re.compile(
    r"(?:\bintel|\bcore|\bi[3579]|процессор\w*|ryzen|стилус\w*|pencil|pcie?|ssd|nvme)\W+(?:[\w-]+\W+){0,3}?\d{1,2}(?:-?\w{1,2})? (?:поколени\w*|gen|покол)"
    r"|(?<!\d)\d{1,2}(?:-?\w{1,2})? (?:поколени\w*|gen|покол) (?:intel|core|процессор|i[3579])"
)
# "Обновление безопасности 2026-08-01" is neither 8/1 of memory nor the year of the model.
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}\.\d{1,2}\.\d{2,4}\b")
# "Гарантия до 5 мая 2028", "расширяется до 64 ГБ".
_NOT_YET = re.compile(
    r"гаранти\w*(?: [\w.]+){0,4}? (?:[\d.]+\.)?20[12]\d|(?:расшир|увелич|поддержива)\w*(?: \w+){0,3}? до \d+ ?(?:гб|gb|тб|tb)"
)
_HAS_BATTERY_HEALTH = re.compile(r"iphone|айфон|macbook|макбук|ipad|айпад")
_CYCLES = (
    re.compile(r"(?<!\d)(\d{1,4})\s?(?:-?(?:й|ый|ти|ми|х)\s|-)?цикл"),
    re.compile(r"цикл\w*\W{0,3}(?:[а-я]+\W{1,2}){0,3}?(\d{1,4})(?!\d)"),
)
_YEAR = (re.compile(r"(?<!\d)(?<!\d\.)(20[012]\d)(?!\d)\s?(?:г\b|год|жыл)?"),)
_SCREEN = (
    re.compile(
        r"(?<![\d.,/])(\d{2,3}(?:[.,]\d{1,2})?)[\s-]?(?:\"|''|'|дюйм\w*|диагонал\w*|inch\w*|in\b)|"
        r"(?:диагонал\w*|экран)[ :-]{0,3}(\d{2,3}(?:[.,]\d)?)(?!\d|[.,]\d|\s?(?:гц|hz|гб|gb|см|%))"
    ),
    re.compile(
        r"\b(?:macbook|макбук|air|pro|эйр|про)\s(1[1-7](?:[.,]\d)?)(?![\d.])(?!\s?(?:гб|gb|/|\\|\+|цикл|%|про|pro|max))"
    ),
)
# "Загрузка 7 кг", "генератор 5,5 кВт": how much a machine can do.
_KILOGRAMS = (re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d)?)\s?-?(?:кг|kg|килограмм\w*)(?!\w)"),)
_KILOWATTS = (re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{1,2})?)\s?-?(?:квт|kw)(?!\w)"),)
_CHIP = re.compile(
    r"(?<![a-zа-я\d./])(?<!ssd )(?<!nvme )[mм]\s?([1-5])(?!\d)\s?-?(pro|max|ultra|про|макс|ультра)?(?![a-zа-я\d])"
    r"(?! (?:ssd|nvme|2280))"
)
# "Обмен на Asus 32/1TB": the configuration of another thing.
_WANTED_IN_EXCHANGE = re.compile(
    r"\b(?:(?:обмен\w*|меняю|поменяю)\b (?:\w+ ){0,3}?на|интересует) "
    r"(?:(?!процессор|оперативн|озу|ssd|видеокарт|состояни|батаре|акб|экран|характеристик|цена)[^.!;]){0,120}"
)
_HAS_CHIP = re.compile(r"mac|ма[кс]б[уо]к|ipad|а[йи]пад|а[йи]мак")  # "Kugoo M4" is a scooter
_CHIP_GRADES = {"про": "pro", "макс": "max", "ультра": "ultra"}
COLORS = tuple(
    (name, re.compile(rf"\b(?:{pattern})\b(?! ?(?:shark|siberia|decker|magic|edition|friday))"))
    for name, pattern in (
        ("чёрный", r"черн(?:ый|ая|ое|ые|ого|ую|ой)|black|графит\w*|graphite|кара"),
        ("белый", r"бел(?:ый|ая|ое|ые|ого|ую|ой)|white|starlight"),
        ("серый", r"сер(?:ый|ая|ое|ые|ого|ую|ой)|серебр\w+|gr[ae]y|silver"),
        ("синий", r"син(?:ий|яя|ее|ие|его|юю|ей)|blue"),
        ("голубой", r"голуб(?:ой|ая|ое|ые|ого|ую)"),
        ("красный", r"красн(?:ый|ая|ое|ые|ого|ую|ой)"),
        ("зелёный", r"зелен(?:ый|ая|ое|ые|ого|ую|ой)|green"),
        ("розовый", r"розов(?:ый|ая|ое|ые|ого|ую|ой)|pink"),
        ("фиолетовый", r"фиолетов(?:ый|ая|ое|ые|ого|ую|ой)|purple|violet"),
        ("жёлтый", r"желт(?:ый|ая|ое|ые|ого|ую|ой)|yellow"),
        ("золотой", r"золот(?:ой|ая|ое|ые|ого|ую|истый)|gold"),
        ("коричневый", r"коричнев(?:ый|ая|ое|ые|ого|ую|ой)|brown"),
        ("бежевый", r"бежев(?:ый|ая|ое|ые|ого|ую|ой)|beige"),
    )
)  # fmt: skip


def _decimals(patterns: Iterable[re.Pattern[str]], text: str) -> Iterator[tuple[float, str]]:
    for pattern in patterns:
        for match in pattern.finditer(text):
            value = next(group for group in match.groups() if group)
            yield float(value.replace(",", ".")), match[0]


def _numbers(patterns: Iterable[re.Pattern[str]], text: str) -> Iterator[tuple[int, str]]:
    return ((int(value), quote) for value, quote in _decimals(patterns, text))


def specs(text: str) -> Facts:
    """Memory, battery, year and so on from already folded text."""
    facts: Facts = {}
    for another in (_WANTED_IN_EXCHANGE, _MEMORY_CARD, _NOT_YET, _DATE):
        text = another.sub(" ", text)
    if card := graphics(text):
        name, speed, quote = card
        facts["gpu"], facts["gpu_speed"] = Fact(name, quote), Fact(speed, quote)
        text = without_graphics(text)

    def add(name: str, value: float, quote: str) -> None:
        facts.setdefault(name, Fact(value, quote.strip()))

    for pair in _PAIR.finditer(text):
        first, second, unit = int(pair[1]), int(pair[3]), pair[4] or ""
        if first >= 64 and 2 <= second <= 48 and unit[:1] not in ("т", "t"):  # "256/16"
            first, second = second, first
        if second < 16:
            second *= 1024 if unit[:1] in ("т", "t") or (first >= 8 and not unit) else 1
        second = _ROUNDED.get(second, second)
        if first >= 64 and second < 1024:  # "128/256": a choice of storage, not 128 GB of RAM
            continue
        smallest = 64 if pair[2] in "-+" else 32  # "from 16-32 GB" is not a configuration
        if first > 4:
            smallest = 64  # "16 / 32 GB" is a screen size and memory
        if first in _RAM_SIZES and second in _STORAGE_SIZES and second >= smallest:
            add("ram_gb", first, pair[0])
            add("storage_gb", second, pair[0])
            break
    for value, quote in _numbers(_RAM, text):
        if value in _RAM_SIZES:
            add("ram_gb", value, quote)
    for value, quote in _numbers(_STORAGE, text):
        if (value := _ROUNDED.get(value, value)) in _STORAGE_SIZES:
            add("storage_gb", value, quote)
    for value, quote in _numbers(_TB, text):
        add("storage_gb", value * 1024, quote)
    chip = _CHIP.search(text) if _HAS_CHIP.search(text) else None
    sizes = [(_ROUNDED.get(value, value), quote) for value, quote in _numbers(_ANY_GB, text)]
    for value, quote in sizes:
        if value in _STORAGE_SIZES and (value >= 64 or "ram_gb" in facts or _MOBILE.search(text)):
            add("storage_gb", value, quote)
    if _MOBILE.search(text):
        for value, quote in _numbers(_BARE_STORAGE, text):
            add("storage_gb", value, quote)
    storage = float(facts["storage_gb"].value) if "storage_gb" in facts else 0
    for value, quote in sizes:
        if value in _RAM_SIZES and value <= 48 and (value < storage or (chip and not storage)):
            add("ram_gb", value, quote)
    if storage and "ram_gb" in facts and storage <= float(facts["ram_gb"].value):
        del facts["storage_gb"]
    for value, quote in _numbers(_BATTERY, text):
        if 40 <= value <= 100:
            add("battery", value, quote)
    if _HAS_BATTERY_HEALTH.search(text):
        for value, quote in _numbers(_BARE_PERCENT, text):  # "iPhone 11 black 128 gb 73%"
            if 50 <= value <= 100:
                add("battery", value, quote)
    for value, quote in _numbers(_CYCLES, text):
        add("cycles", value, quote)
    for value, quote in _numbers(_YEAR, text):
        add("year", value, quote)
    for value, quote in _numbers(_SCREEN, text):
        if 7 <= value <= 120:
            add("screen", value, quote)
    for value, quote in _numbers(_GENERATION, _OTHER_GENERATION.sub(" ", text)):
        if 1 <= value <= 12:
            add("generation", value, quote)
    for name, pattern in (("kilograms", _KILOGRAMS), ("kilowatts", _KILOWATTS)):
        for amount, quote in _decimals(pattern, text):
            if amount > 0:
                add(name, amount, quote)
    if chip:
        grade = _CHIP_GRADES.get(chip[2] or "", chip[2] or "")
        facts["chip"] = Fact(f"m{chip[1]} {grade}".strip(), chip[0].strip())
    if made := processor_year(text, str(facts["chip"].value) if "chip" in facts else None):
        facts["processor_year"] = Fact(made)
    if model := laptop_model(text):
        quote = f"{BY_MODEL} {model.code}"
        if model.year:
            facts.setdefault("processor_year", Fact(model.year, quote))
        if model.speed and "gpu" not in facts:
            facts["gpu"], facts["gpu_speed"] = Fact(model.card, quote), Fact(model.speed, quote)
    return facts
