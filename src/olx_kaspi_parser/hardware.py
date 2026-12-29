"""How fast a graphics card is and how old a processor is: what sets the price of a computer.

Many sellers write only the maker's code of a laptop, "FX507ZV" or "16IRX8". It tells the year
and often the card, so it is read when the ad does not state them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Rough speed in games, RTX 3060 = 100. Only ratios matter; laptop versions are treated alike.
_GPU_SPEED = {
    "gtx750": 18, "gtx950": 25, "gtx960": 30, "gtx970": 48, "gtx980": 58, "gtx1050": 33,
    "gtx1050ti": 38, "gtx1060": 55, "gtx1070": 73, "gtx1080": 90, "gtx1080ti": 115,
    "gtx1650": 45, "gtx1650ti": 52, "gtx1650super": 58, "gtx1660": 65, "gtx1660super": 73,
    "gtx1660ti": 74, "rtx2050": 45, "rtx2060": 85, "rtx2060super": 95, "rtx2070": 98,
    "rtx2070super": 112, "rtx2080": 115, "rtx2080super": 122, "rtx2080ti": 145, "rtx3050": 70,
    "rtx3050ti": 78, "rtx3060": 100, "rtx3060ti": 130, "rtx3070": 150, "rtx3070ti": 160,
    "rtx3080": 190, "rtx3080ti": 215, "rtx3090": 220, "rtx4050": 90, "rtx4060": 118,
    "rtx4060ti": 135, "rtx4070": 170, "rtx4070super": 200, "rtx4070ti": 215, "rtx4080": 265,
    "rtx4090": 340, "rtx5050": 100, "rtx5060": 140, "rtx5060ti": 165, "rtx5070": 215,
    "rtx5070ti": 265, "rtx5080": 310, "rtx5090": 450, "rx470": 48, "rx480": 54, "rx570": 50,
    "rx580": 56, "rx590": 62, "rx5500": 60, "rx5600": 82, "rx5700": 98, "rx6500": 50,
    "rx6600": 96, "rx6650": 112, "rx6700": 138, "rx6750": 145, "rx6800": 180, "rx6900": 210,
    "rx7600": 116, "rx7700": 170, "rx7800": 195, "rx7900": 250, "rx9060": 145, "rx9070": 245,
    "rx540": 17, "rx550": 19, "rx560": 27, "rx6850": 125, "mx150": 16, "mx250": 17, "mx330": 17,
    "mx350": 21, "mx450": 29, "mx550": 32,
}  # fmt: skip
_GPU = re.compile(
    r"\b(rtx|gtx|rx|mx)\s?-?(\d{3,4})(?:\s?-?(ti|super)|\s?xtx?|m)?(?:\s?super)?(?![a-z\d])"
    # its own memory: "rtx 3060 12gb", but not "rtx 3060 16gb/512gb"
    r"(?:[ (,-]{0,2}(?:(?!озу|оператив|ram)\w+ )?(?:на )?\(?"
    r"(?:[23468]|1[012]|16(?!\s?(?:гб|gb|g|г)\s?[/+|]\s?(?:ssd )?(?:\d{3}|[12]\s?(?:tb|тб)))|20|24)"
    r"\s?(?:гб|gb|g|г)\b)?"
)
# "Видеокарта 5070", "GeForce 1650 Ti", "ртх 3060": the number says which series it is.
_GPU_NUMBER = re.compile(
    r"\b(?:видеокарт\w*|geforce|nvidia|gpu|ртх|гтх)\W{0,3}(?:(?:nvidia|geforce|на) ){0,2}"
    r"((?:10|16|20|30|40|50)[5-9]0)\s?(ti|super)?(?![a-z\d])"
)
_INTEL = re.compile(r"\bi[3579]\s?-?\s?(1[0-4]\d{2,3}|[2-9]\d{3})(?:[a-z]{0,2}\d?)\b")
_INTEL_GENERATION = re.compile(
    r"\bi[3579]\W{0,3}(1?\d)\s?(?:-?(?:го|th|е|ое))?\s?(?:gen|покол)|"
    r"(?<!\d)(1?\d)\s?(?:-?(?:го|th|е|ое))?\s?(?:gen|поколени\w*)\W{0,3}(?:intel |core )*i[3579]\b"
)
_CORE_ULTRA = re.compile(r"\bcore ultra\s?[3579]?\s?-?\s?([123])\d{2}")
_RYZEN = re.compile(r"\bryzen\s?[3579]\s?-?\s?(?:pro )?(\d)\d{3}")
_INTEL_FIRST = 2010  # the year of the first Core generation; one a year since
_CORE_ULTRA_FIRST = 2024
_RYZEN_YEARS = {"1": 2017, "2": 2018, "3": 2019, "4": 2020, "5": 2021, "6": 2022, "7": 2023}
_RYZEN_YEARS |= {"8": 2024, "9": 2025}
_APPLE_YEARS = {"1": 2020, "2": 2022, "3": 2023, "4": 2024, "5": 2025}


def graphics(text: str) -> tuple[str, float, str] | None:
    """Name, speed and quote of the graphics card in a folded text."""
    for found in _GPU.finditer(text):
        name = f"{found[1]}{found[2]}"
        speed = _GPU_SPEED.get(name + (found[3] or ""), _GPU_SPEED.get(name))
        if speed:
            return name + (found[3] or ""), speed, found[0]
    if numbered := _GPU_NUMBER.search(text):
        name = ("gtx" if numbered[1] < "2000" else "rtx") + numbered[1] + (numbered[2] or "")
        if speed := _GPU_SPEED.get(name):
            return name, speed, numbered[0]
    return None


def without_graphics(text: str) -> str:
    """Drop graphics cards with their memory: "GTX 1660 Ti 6GB" is not 6 GB of RAM."""
    return re.sub(r"\d{1,2}\s?(?:гб|gb),? gddr-?\d", " ", _GPU.sub(" ", text))


def processor_year(text: str, apple_chip: str | None) -> int | None:
    if apple_chip:
        return _APPLE_YEARS.get(apple_chip[1:2])
    if found := _INTEL.search(text):  # "i5-1335u" is the 13th generation, "i5-8250u" the 8th
        return _INTEL_FIRST + int(found[1][:2] if found[1][0] == "1" else found[1][0])
    if found := _CORE_ULTRA.search(text):
        return _CORE_ULTRA_FIRST - 1 + int(found[1])
    if found := _RYZEN.search(text):
        return _RYZEN_YEARS.get(found[1])
    if found := _INTEL_GENERATION.search(text):
        return _INTEL_FIRST + int(found[1] or found[2])
    return None


# -- laptop codes -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LaptopModel:
    code: str
    year: int | None = None
    card: str = ""

    @property
    def speed(self) -> float:
        return _GPU_SPEED.get(self.card, 0)


# "16IRX8": the screen, the processor and the card, then the generation of the line.
_LENOVO = re.compile(
    r"\b1[4-8](?:ach|arh|arx|irx|iah|ith|imh|irh|iax|aph|ahp|akp|ihu|ikb|ich|iap|iru|itl|iil|iml|"
    r"isk|abr|alc|irl|adr)[a-z]?(10|0?[4-9])(?!\d)"
)
_LENOVO_FIRST = 2015
# "AN515-55": the number after the dash.
_ACER = re.compile(r"\banv?\d{2,3}\s?-\s?(\d{2})\b")
_ACER_YEARS = {
    "42": 2019, "43": 2019, "44": 2020, "45": 2021, "46": 2022, "47": 2023, "51": 2017, "52": 2018,
    "53": 2018, "54": 2019, "55": 2020, "56": 2020, "57": 2021, "58": 2022, "71": 2023, "72": 2024,
}  # fmt: skip
# "FX507ZV4": the generation, then a letter for the processor and a letter for the card.
_ASUS = re.compile(r"\b(?:fx|fa)[5-7]0([5-8])([a-z])([a-z])[a-z]?\d?\b")
_ASUS_YEARS = {
    "g": 2018, "d": 2019, "i": 2020, "l": 2020, "h": 2021, "q": 2021, "r": 2022, "z": 2022,
    "n": 2023, "v": 2023, "x": 2023, "j": 2024,
}  # fmt: skip
_ASUS_CARDS = {
    "5": {"e": "gtx1050ti", "m": "gtx1060", "t": "gtx1650", "u": "gtx1660ti", "v": "rtx2060"},
    "6": {
        "h": "gtx1650", "i": "gtx1650ti", "u": "gtx1660ti", "v": "rtx2060", "f": "rtx2050",
        "c": "rtx3050", "e": "rtx3050ti", "m": "rtx3060", "r": "rtx3070",
    },
    "7": {
        "f": "rtx2050", "c": "rtx3050", "e": "rtx3050ti", "m": "rtx3060", "r": "rtx3070",
        "u": "rtx4050", "v": "rtx4060", "i": "rtx4070",
    },
    "8": {"m": "rtx5060", "p": "rtx5070"},
}  # fmt: skip
# "ThinkPad T480", "ThinkPad T14 Gen 2".
_THINKPAD = re.compile(r"\bthinkpad\b.{0,12}?\b[txle][4-9]([4-9])0s?\b")
_THINKPAD_GENERATION = re.compile(
    r"\bthinkpad\b.{0,12}?\b[txple]1[3-5]s?\W{0,3}gen\W{0,2}([1-6])\b"
)
_THINKPAD_FIRST = 2020


def laptop_model(text: str) -> LaptopModel | None:
    """What the maker's code in a folded text tells about a laptop."""
    if found := _LENOVO.search(text):
        return LaptopModel(found[0], _LENOVO_FIRST + int(found[1]))
    if found := _ACER.search(text):
        return LaptopModel(found[0], _ACER_YEARS.get(found[1]))
    if found := _ASUS.search(text):
        generation, processor, card = found.groups()
        return LaptopModel(
            found[0], _ASUS_YEARS.get(processor), _ASUS_CARDS[generation].get(card, "")
        )
    if found := _THINKPAD.search(text):
        return LaptopModel(found[0], 2010 + int(found[1]))
    if found := _THINKPAD_GENERATION.search(text):
        return LaptopModel(found[0], _THINKPAD_FIRST - 1 + int(found[1]))
    return None
