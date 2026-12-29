"""What a seller actually says: what is offered, its configuration, its condition.

Everything is read by rules from the title, the description and the marketplace's own condition
field. Each fact keeps the words it came from. What the ad does not say stays unknown.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache

from .kinds import kind
from .models import Fact, Facts, Listing
from .sizes import diagonal
from .specs import COLORS, specs
from .topics import TOPICS
from .words import fold, without_keywords

_SURELY_NEW = (
    r"запечатан\w*|в (?:заводской )?пленке|не ?активирован\w*|не ?распакован\w*|sealed|brand new|не ?вскрыт\w* короб\w*|"
    r"(?:абсолютно|полностью|совершенно) нов(?:ый|ая|ое|ые)\b|состояние\W{0,3}нов(?:ый|ая|ое|ые)\b|колданылма\w+|(?<!давно )(?<!долго )(?<!почти )(?<!практически )не использова[нл]\w*"
)
_NEW = re.compile(
    r"(?<!как )(?<!почти )(?<!практически )(?<!покупал )(?<!купил )(?<!купили )(?<!покупали )(?<!покупала )(?<!купила )(?<!взял )(?<!подарили )(?<!стоит )(?<!\bна )\b(?:новы[йе]|новая|новое|жана)\b"
    rf"(?! (?:акб|аккум|батаре|год|экран|диспле|стекло|корпус|чехол|владел|зарядк|телефон куп|моде|кабель|сияк|сто[ия]))|{_SURELY_NEW}"
)
_NEW_THOUGH_USED = re.compile(_SURELY_NEW)  # what outweighs "Б/у" in the site's own field
_ALMOST_NEW = re.compile(r"\b(?:почти|практически|как) нов(?:ый|ая|ое|ые)\b")
_USED = re.compile(
    r"б ?/ ?у\b|\bбу\b|(?<!не )(?<!не ис)пользова(?:л\w*|нн\w*|н|на|но)\b|эксплуат\w+|один хозяин|1 хозяин|владел\w+|колданыл(?!ма)\w+"
)
# "Если кофемашина не включается, звоните": a repairman speaks of other people's things.
_IF_BROKEN = re.compile(r"\bесли (?:[\w-]+[, ]+){0,8}?не (?:включ|работ|заряж|запуск)[^.!?;]*")
_CONDITION_FIELD = {"новый": "new", "новое": "new", "новая": "new", "б/у": "used", "бу": "used"}
_FATAL = ("locked", "for_parts")


@lru_cache(maxsize=4096)
def _text_facts(title: str, body: str) -> Facts:
    text = _IF_BROKEN.sub(" ", f"{title} . {body}")
    facts = specs(text)
    if stated := specs(title).get("storage_gb"):  # the text may list what else a shop sells
        facts["storage_gb"] = stated
    for topic in TOPICS:
        if fact := topic.read(text):
            facts[topic.name] = fact
    if inches := diagonal(title, body):
        facts["diagonal"] = Fact(inches)
    if color := _color(title) or _color(body):
        facts["color"] = color
    return facts


def _color(text: str) -> Fact | None:
    """The only color a text names; several are the choice of a shop or the color of a case."""
    named = {name: found[0] for name, pattern in COLORS if (found := pattern.search(text))}
    return Fact(*named.popitem()) if len(named) == 1 else None


def read(listing: Listing, asked: Iterable[str] = ()) -> Facts:
    """Every fact found in a listing. `asked` are the words of the request: a search for a
    charger must not reject chargers."""
    title, body = fold(listing.title), without_keywords(fold(listing.description))
    facts = {**_text_facts(title, body)}
    facts["kind"] = kind(title, body, set(asked))
    facts["condition"] = _condition(fold(listing.condition), title, body, facts)
    return facts


def _condition(field: str, title: str, body: str, facts: Facts) -> Fact:
    for name in _FATAL:
        if (fact := facts.get(name)) and fact.value is True:
            return Fact("broken", fact.quote)
    stated = _CONDITION_FIELD.get(field, "")
    if used := _USED.search(f"{title} . {body}") or _ALMOST_NEW.search(title):
        return Fact("used", used[0])
    if new := _NEW.search(title) or (_NEW_THOUGH_USED if stated == "used" else _NEW).search(body):
        return Fact("new", new[0])
    return Fact(stated or "used", field)
