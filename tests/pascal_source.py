"""Runs procedures of Elplek's own source, for comparisons with the port.

``procedure`` reads one from ``elpleksource.zip`` and translates it into Python word by word, so
that no reading of the source by a person is in between. It knows only what the compared
procedures need: assignments, ``if``, ``for``, ``while``, ``repeat``, ``break``, calls and the
arithmetic. Values that Elplek declares as ``single`` are rounded to 32 bits when they are
assigned; between them Python has 64 bits and Elplek 80.
"""

from __future__ import annotations

import math
import re
import zipfile
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np

SOURCE = Path(__file__).resolve().parents[1] / "elpleksource.zip"
_COMMENT = re.compile(r"('[^'\n]*')|\{.*?\}|\(\*.*?\*\)|//[^\n]*", re.DOTALL)
_TOKEN = re.compile(
    r"\s*('(?:[^']|'')*'|\d+(?:\.(?!\.)\d*)?(?:[eE][+-]?\d+)?|[A-Za-z_]\w*|:=|<>|<=|>=|\.\.|.)",
    re.DOTALL,
)
_WORDS = {
    "=": "==", "<>": "!=", "and": " and ", "or": " or ", "not": " not ", "div": "//",
    "mod": "%", "true": "True", "false": "False", "nil": "None", "^": ".v",
}  # fmt: skip
_CLOSING = ("end", "else", "until", "finally", "except", ";")
#: the arguments that these methods of Elplek's components change
_RESULTS = {"getpar": (1,), "getvar": (1,), "getval": (1,), "getnode": (1,)}


@lru_cache
def unit(name: str) -> str:
    """A unit of Elplek without its comments."""
    with zipfile.ZipFile(SOURCE) as archive:
        member = next(n for n in archive.namelist() if Path(n).name.lower() == name.lower())
        text = archive.read(member).decode("latin-1")
    return _COMMENT.sub(lambda found: found[1] or " ", text)


def single(value: float) -> float:
    return float(np.float32(value))


def _single_if_number(value):
    """For the fields of records, whose types are not looked up."""
    return single(value) if isinstance(value, (int, float)) and value is not True else value


class Pointer:
    """A pointer to an element of an array of numbers."""

    def __init__(self, values: Sequence[float], place: int = 0) -> None:
        self._values, self._place = values, place

    def __add__(self, steps: int) -> Pointer:
        return Pointer(self._values, self._place + steps)

    def __sub__(self, steps: int) -> Pointer:
        return Pointer(self._values, self._place - steps)

    @property
    def v(self) -> float:
        # Elplek may point beyond the end without reading there
        return self._values[self._place] if self._place < len(self._values) else math.nan


class Record:
    """A record, such as a complex number; a field without a value yet is not a number."""

    def __getattr__(self, name: str) -> float:
        return math.nan


class Table:
    """An array of numbers whose first index is 1."""

    def __init__(self, values: Sequence[float]) -> None:
        self._values = [single(value) for value in values]

    def __getitem__(self, place: int) -> float:
        assert place >= 1
        return self._values[place - 1]

    def pointer(self, place: int) -> Pointer:
        return Pointer(self._values, place - 1)


_FUNCTIONS = {
    "tan": math.tan, "sin": math.sin, "cos": math.cos, "ln": math.log, "exp": math.exp,
    "sqrt": math.sqrt, "abs": abs, "round": round, "pi": math.pi,
    "int": lambda value: float(math.trunc(value)), "trunc": math.trunc,
}  # fmt: skip


class _Translator:
    def __init__(self, text: str, kinds: Mapping[str, str], known: Mapping[str, Procedure]):
        self._tokens = [token for token in _TOKEN.findall(text) if token.strip()]
        self._place, self._kinds, self._known = 0, kinds, known
        self.lines: list[str] = []

    def _see(self) -> str:
        return self._tokens[self._place].lower() if self._place < len(self._tokens) else ""

    def _take(self, expected: str = "") -> str:
        token = self._tokens[self._place]
        assert expected in ("", token.lower()), (expected, self._tokens[self._place :][:9])
        self._place += 1
        return token

    def _put(self, depth: int, line: str) -> None:
        self.lines.append("    " * depth + line)

    def _expression(self, *ends: str) -> str:
        """Up to one of the words outside of brackets."""
        out: list[str] = []
        depth = 0
        while self._see() and (depth or self._see() not in ends):
            token = self._take()
            low = token.lower()
            depth += (low in "([") - (low in ")]")
            if low == "^" and self._see() == ".":
                continue
            if low == "@":  # the address of an element
                array = self._expression("[")
                self._take("[")
                out.append(f"{array}.pointer({self._expression(']')})")
                self._take("]")
                continue
            if low in _WORDS:
                out.append(_WORDS[low])
            elif low[0] == "'":
                out.append(repr(token[1:-1].replace("''", "'")))
            elif re.match(r"[a-z_]", low):
                out.append(low if out and out[-1] == "." else f"v.{low}")
            else:
                out.append(low)
        return "".join(out)

    def _arguments(self) -> list[str]:
        found = []
        self._take("(")
        while True:
            found.append(self._expression(",", ")"))
            if self._take() == ")":
                return found

    def _body(self, depth: int) -> None:
        before = len(self.lines)
        self._statement(depth)
        if len(self.lines) == before:
            self._put(depth, "pass")

    def _statement(self, depth: int) -> None:
        word = self._see()
        if word in _CLOSING:
            return
        if word in ("begin", "try"):
            self._take()
            self.statements(depth, "end", "finally")
            if self._take().lower() == "finally":
                self.statements(depth, "end")
                self._take("end")
        elif word == "if":
            self._take()
            self._put(depth, f"if {self._expression('then')}:")
            self._take("then")
            self._body(depth + 1)
            if self._see() == "else":
                self._take()
                self._put(depth, "else:")
                self._body(depth + 1)
        elif word == "for":
            self._take()
            name = self._expression(":=")
            self._take(":=")
            first = self._expression("to", "downto")
            step = 1 if self._take().lower() == "to" else -1
            last = self._expression("do")
            self._take("do")
            self._put(depth, f"for {name} in range({first}, {last} + {step}, {step}):")
            self._body(depth + 1)
        elif word == "while":
            self._take()
            self._put(depth, f"while {self._expression('do')}:")
            self._take("do")
            self._body(depth + 1)
        elif word == "repeat":
            self._take()
            self._put(depth, "while True:")
            self.statements(depth + 1, "until")
            self._take("until")
            self._put(depth + 1, f"if {self._expression(*_CLOSING)}: break")
        elif word == "break":
            self._take()
            self._put(depth, "break")
        else:
            self._assignment_or_call(depth)

    def _assignment_or_call(self, depth: int) -> None:
        start = self._place
        target = self._expression(":=", *_CLOSING)
        if self._see() == ":=":
            self._take()
            value = self._expression(*_CLOSING)
            self._put(depth, f"{target} = {self._rounded(target, value)}")
            return
        end, self._place = self._place, start
        called = self._expression("(", ";", *_CLOSING)
        name = called.rpartition(".")[2]
        arguments = self._arguments() if self._see() == "(" else []
        assert self._place == end, target
        if name in ("inc", "dec"):
            step = arguments[1] if len(arguments) > 1 else "1"
            sign = "+" if name == "inc" else "-"
            self._put(depth, f"{arguments[0]} = {arguments[0]} {sign} ({step})")
            return
        known = self._known.get(name)
        places = known.results if known else _RESULTS.get(name, ())
        call = f"{called}({', '.join(arguments)})"
        for place in places:
            if len(places) == 1:
                call = self._rounded(arguments[place], call)
        targets = ", ".join(arguments[place] for place in places)
        self._put(depth, f"{targets} = {call}" if targets else call)

    def _rounded(self, target: str, value: str) -> str:
        name = re.match(r"v\.(\w+)", target)
        kind = self._kinds.get(name[1], "") if name else ""
        field = re.search(r"\.\w+$", target[2:])
        return f"single({value})" if kind.split()[-1:] == ["single"] or field else value

    def statements(self, depth: int, *ends: str) -> None:
        while self._see() and self._see() not in ends:
            if self._see() == ";":
                self._take()
            else:
                self._statement(depth)


def _declared(text: str) -> dict[str, str]:
    """The names of a declaration with their types, in small letters."""
    kinds = {}
    for names, kind in re.findall(r"([\w\s,]+):\s*([^;=]+)", text):
        for name in names.split(","):
            kinds[name.split()[-1].lower()] = " ".join(kind.lower().split())
    return kinds


class Procedure:
    """A translated procedure, or a part of one. ``run`` gives all its variables."""

    def __init__(
        self,
        body: str,
        kinds: Mapping[str, str],
        parameters: Sequence[str] = (),
        results: Sequence[int] = (),
        known: Mapping[str, Procedure] | None = None,
        others: Mapping[str, Callable] | None = None,
        value: str = "",
    ) -> None:
        self.value = value
        self.parameters, self.results = tuple(parameters), tuple(results)
        self._kinds, self._known, self._others = dict(kinds), known or {}, others or {}
        translator = _Translator(body, kinds, self._known)
        translator.statements(1)
        self.python = "def run(v):\n    pass\n" + "\n".join(translator.lines)
        space: dict = {"single": _single_if_number}
        exec(compile(self.python, "Elplek", "exec"), space)
        self._run = space["run"]

    def run(self, *arguments, **values) -> SimpleNamespace:
        given = dict(zip(self.parameters, arguments)) | values
        variables = SimpleNamespace(**(_FUNCTIONS | self._known | self._others | given))
        for name, kind in self._kinds.items():
            if name in given:
                value = given[name]
                setattr(variables, name, single(value) if kind == "single" else value)
            elif kind.startswith("array"):
                setattr(variables, name, defaultdict(float))
            elif kind == "complex":
                setattr(variables, name, Record())
            else:  # a value that is used before it has one would show
                setattr(variables, name, math.nan if kind == "single" else None)
        self._run(variables)
        return variables

    def __call__(self, *arguments):
        """As Elplek calls it: the value of a function, or the arguments declared ``var``."""
        variables = self.run(*arguments)
        if self.value:
            return getattr(variables, self.value)
        found = tuple(getattr(variables, self.parameters[place], None) for place in self.results)
        return found[0] if len(found) == 1 else found


def procedure(
    name: str,
    file: str,
    known: Mapping[str, Procedure] | None = None,
    others: Mapping[str, Callable] | None = None,
) -> Procedure:
    """The last procedure of this name in a unit, after its declaration in the interface."""
    text = unit(file)
    starts = list(
        re.finditer(rf"^(procedure|function)\s+{re.escape(name)}\s*\(", text, re.M | re.I)
    )
    rest = text[starts[-1].end() :]
    header, rest = rest.split(")", 1)
    result, rest = rest.split(";", 1)
    declarations, body = re.split(r"^ ?begin\b", rest, maxsplit=1, flags=re.M | re.I)
    body = re.split(r"^ ?end;", body, maxsplit=1, flags=re.M | re.I)[0]
    kinds, parameters, results = {}, [], []
    for group in header.split(";"):
        for parameter, kind in _declared(group).items():
            if group.strip().lower().startswith("var"):
                results.append(len(parameters))
            parameters.append(parameter)
            kinds[parameter] = kind
    constants = {
        key.lower(): value
        for key, value in re.findall(r"^\s*(\w+)\s*=\s*([-\d.eE]+);", declarations, re.M)
    }
    head = "".join(f"{key} := {value};\n" for key, value in constants.items())
    kinds |= _declared(re.sub(r"\b(?:var|const)\b", " ", declarations, flags=re.I))
    value = name.lower() if starts[-1][1].lower() == "function" else ""
    if value:
        kinds[value] = result.strip(" :\r\n").lower()
    return Procedure(head + body, kinds, parameters, results, known, others, value)


@lru_cache
def constants(file: str) -> Mapping[str, float]:
    """The numbers to which a unit gives a name, in small letters."""
    found = re.findall(r"^\s*(\w+)\s*(?::\s*single\s*)?=\s*([-\d.eE]+)\s*;", unit(file), re.M)
    return {name.lower(): float(text) if "." in text else int(text) for name, text in found}


def part(file: str, first: str, last: str, kinds: Mapping[str, str], **more) -> Procedure:
    """The statements of a unit from the text ``first`` to the next ``last``, without it."""
    text = unit(file)
    start = text.index(first)
    return Procedure(text[start : text.index(last, start)], kinds, **more)
