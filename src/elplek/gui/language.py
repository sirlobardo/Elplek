"""The language of the window. This does not use Qt.

The texts are in English where they are used, and `tr` gives them in the chosen language. What
`elplek.gui.portuguese` does not have stays in English. A text with values in it is composed
first: ``{}`` in the catalog stands for a value, ``{~}`` for a part that is translated too, and
``{k}`` for the kind of a component. The translation takes them in the same order, or by their
number from 0, such as ``{1}`` or ``{1~}``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache

from .portuguese import KINDS, TEXTS

LANGUAGES = {"system": "As the s&ystem", "en": "&English", "pt": "&Português"}
_PLACE = re.compile(r"\{(\d*)([~k]?)\}")
_language = "en"


def use(language: str) -> None:
    """Take the texts from here on in this language, "en" or "pt"."""
    global _language
    _language = language


def current() -> str:
    return _language


def chosen(name: object, system: Iterable[str]) -> str:
    """The language for a choice of `LANGUAGES`; ``system`` has the names of those of the system,
    such as "pt-BR", the first one first."""
    if name in ("en", "pt"):
        return str(name)
    return "pt" if next(iter(system), "").lower().startswith("pt") else "en"


@lru_cache(maxsize=None)
def _patterns() -> list[tuple[re.Pattern[str], list[str], str]]:
    """The texts with values: first those that begin with text, and those with the most of it."""
    kinds = "|".join(re.escape(kind) for kind in sorted(KINDS, key=len, reverse=True))
    found = []
    for text, translation in TEXTS.items():
        if not _PLACE.search(text):
            continue
        pattern, marks, at = "", [], 0
        for place in _PLACE.finditer(text):
            marks.append(place[2])
            pattern += re.escape(text[at : place.start()])
            pattern += f"((?i:{kinds}))" if place[2] == "k" else "(.*?)"
            at = place.end()
        pattern += re.escape(text[at:])
        order = text.startswith("{"), -len(_PLACE.sub("", text))
        found.append((order, re.compile(pattern, re.DOTALL), marks, translation))
    found.sort(key=lambda one: one[0])
    return [one[1:] for one in found]


def _part(mark: str, value: str) -> str:
    """The translation of a value with this mark. A kind is in small letters if it was so."""
    if mark == "k" and value not in KINDS:
        return next(name for kind, name in KINDS.items() if kind.lower() == value.lower()).lower()
    return (_portuguese(value) or value) if mark else value


@lru_cache(maxsize=4096)
def _portuguese(text: str) -> str | None:
    found = TEXTS.get(text) or KINDS.get(text)
    if found is not None:
        return found
    for pattern, marks, translation in _patterns():
        if match := pattern.fullmatch(text):
            values = [_part(mark, value) for mark, value in zip(marks, match.groups())]
            numbers = iter(range(len(values)))
            return _PLACE.sub(
                lambda place: values[int(place[1]) if place[1] else next(numbers)], translation
            )
    return None


def is_known(text: str) -> bool:
    """Whether there is a translation of this text."""
    return _portuguese(text) is not None


def tr(text: str) -> str:
    """The text in the language of the window."""
    if _language == "en" or not text:
        return text
    return _portuguese(text) or text
