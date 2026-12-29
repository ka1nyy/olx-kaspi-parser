"""Whether an ad admits a defect or denies it: "царапин, сколов ничего нет".

Sellers deny defects in lists, before the words and after them. From the named defect the reader
walks over the rest of the list to the left and to the right until it meets a denial or anything
that does not belong to a list. The idea of a scope of denial comes from NegEx (Chapman, 2001).
"""

from __future__ import annotations

import re

_WORD = re.compile(r"[\w%]+(?:-\w+)*|[^\w\s]")
_DEFECT = re.compile(
    r"(?:трещин|скол(?!ь)|царапин|потерт|вмятин|дефект|засвет|выгоран|полос|пят(?:ен|на)|поврежд|"
    r"след(?:ов|ы)|разбит|бит(?:ых|ый|ые|ая)|пиксел|сызат|жарык|сынык)\w*"
)
_BETWEEN = re.compile(
    r"[,/()+-]|и|или|ни|а|также|с|в|на|от|единой|одной|одного|лишних|каких-либо|всяких|мен|пен|бен|т|д|тд|др|"
    r"видимых|\w+(?:ого|его|ых|их|ой|ей|ые|ие|ый|ий|ая|яя|ое|ым|им|ыми|ими|ом)"
)
_BEFORE = re.compile(r"без|не|нет|ни|никаких|нету|никакой|отсутству\w+")
_AFTER = re.compile(r"нет|нету|жок|емес|отсутств\w+")
_FILLER = re.compile(
    r"ничего|вообще|совсем|никаких|пока|тоже|абсолютно|практически|никогда|не|было"
)
_STEPS = 9  # words from the defect to its denial


def denied(text: str, start: int, end: int) -> bool:
    """Whether the defect named at text[start:end] of a folded text is denied."""
    before = [word[0] for word in _WORD.finditer(text[max(0, start - 120) : start])]
    after = [word[0] for word in _WORD.finditer(text[end : end + 120])]
    return _denied_before(before[-_STEPS:]) or _denied_after(text[start:end], after[:_STEPS])


def _denied_before(words: list[str]) -> bool:
    for index in range(len(words) - 1, -1, -1):
        word = words[index]
        if _BEFORE.fullmatch(word):
            # "Царапин нет, трещина": that denial belongs to the word before it.
            return not (word in ("нет", "нету") and index and _DEFECT.fullmatch(words[index - 1]))
        if not (_DEFECT.fullmatch(word) or _BETWEEN.fullmatch(word)):
            return False
    return False


def _denied_after(defect: str, words: list[str]) -> bool:
    for index, word in enumerate(words):
        if _AFTER.fullmatch(word):
            # "Царапины, трещин нет" denies the cracks only; "царапин, трещин нет" denies both.
            return index == 0 or not (defect.endswith(("ы", "а", "и")) and "," in words[:index])
        if not any(kind.fullmatch(word) for kind in (_DEFECT, _BETWEEN, _FILLER)):
            return False
    return False
