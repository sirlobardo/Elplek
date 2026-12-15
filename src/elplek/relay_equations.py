"""User defined equations of Elplek's "PGQ Overcurrent relays" (``pqequation.pas``).

An equation gives the time of a relay from its current. Elplek keeps it as a line of text,
which its parser calculates with the names and values that belong to the equation. Three of
the names may stand for the relative current I/Is, the time multiplier and the time adder of
the relay.

The parser (``TMathParser``) is not in Elplek's source. `evaluate` follows the code in
``elplek.exe`` 0.995, which is an LR parser with these rules:

* ``^`` is done first and from the right, then ``MOD``, then ``*`` and ``/``, then ``+`` and
  ``-``. A minus sign belongs to the number, name or parenthesis right after it and is done
  before ``^``, so that ``-2^2`` is (-2)^2. A plus sign may not begin a term.
* ``MOD`` may not follow a factor after ``*`` or ``/``: ``2*7 MOD 3`` is an error. It rounds
  both numbers. A division by a number that is rounded to zero is not an error of the
  equation: it stops Elplek's whole calculation (`RelayEquationStop`).
* A number may not end with a point (``5.``), and ``E`` must have a digit after it, with up
  to four. After a number that begins with a point, such as ``.5``, the next character is
  left out, so that ``.5+1`` is an error and ``.5 +1`` is 1.5.
* The base of a power must be positive. That and the other errors, such as a division by
  zero, an unknown name or the logarithm of zero, give no value.
* Names and functions are the same in capital and small letters. The functions are ABS,
  ATAN, COS, EXP, LN, ROUND, SIN, SQRT, SQR (the square) and TRUNC, with angles in radians.
* The stack holds 14 symbols, which limits how deep parentheses and operators may be nested.

Elplek calculates with 80 bits, so that a number may be as large as 1e4932; here what is
above the range of a double is infinite.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from math import atan, cos, exp, fmod, inf, isfinite, log, sin, sqrt
from pathlib import Path

from .relay_curves import FACTOR_LIMIT

EQUATION_FLAG = "\xbd"  # of the lines in an ``.sld`` file, ``EquInfo_g``
ERROR = -1.5  # the time of an equation without a value
_STACK = 14
_LARGEST_EXPONENT = 11356.0
_VALUES = 20  # names that an equation may have
_TOKEN = re.compile(r" *(?:(?P<word>[A-Za-z][A-Za-z0-9_]*)|(?P<sign>[-+*/^()])|(?P<end>$))")
_DIGITS = "0123456789"
_NUMBER = re.compile(r"\d+(?:\.\d*)?(?:E[+-]?\d+)?")  # as Delphi's Val reads one
_EXPONENT_DIGITS = 4


class RelayEquationError(ValueError):
    """The equation has no value."""


class RelayEquationStop(ZeroDivisionError):
    """Elplek stops the whole calculation with the message "Division by zero"."""


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise RelayEquationError(message)


def _exp(value: float) -> float:
    _check(abs(value) <= _LARGEST_EXPONENT, "an exponent is too large")
    try:
        return exp(value)
    except OverflowError:
        return inf


def _ln(value: float) -> float:
    _check(value > 0, "a logarithm of a number that is not positive")
    return log(value)


def _sqrt(value: float) -> float:
    _check(value >= 0, "a square root of a negative number")
    return sqrt(value)


def _integer(convert: Callable[[float], int]) -> Callable[[float], float]:
    def function(value: float) -> float:
        _check(abs(value) <= 1e9, "a number is too large for an integer")
        return float(convert(value))

    return function


def _angle(function: Callable[[float], float]) -> Callable[[float], float]:
    def limited(value: float) -> float:
        _check(abs(value) <= 9e18, "an angle is too large")
        return function(value)

    return limited


_FUNCTIONS: dict[str, Callable[[float], float]] = {
    "ABS": abs,
    "ATAN": atan,
    "COS": _angle(cos),
    "EXP": _exp,
    "LN": _ln,
    "ROUND": _integer(round),
    "SIN": _angle(sin),
    "SQRT": _sqrt,
    "SQR": lambda value: value * value,
    "TRUNC": _integer(int),
}


class _Reader:
    """Calculates while it reads. ``depth`` is the number of symbols on the stack."""

    def __init__(self, text: str, values: Mapping[str, float]) -> None:
        self._text, self._values, self._position = text, values, 0
        self._next()

    def _next(self) -> None:
        while self._text.startswith(" ", self._position):
            self._position += 1
        if self._text[self._position : self._position + 1] in tuple(_DIGITS + "."):
            self._number()
            return
        match = _TOKEN.match(self._text, self._position)
        if match is None:
            raise RelayEquationError(f"cannot read {self._text[self._position:]!r}")
        self._position = match.end()
        self._kind = match.lastgroup
        self._token = match[match.lastgroup].upper()

    def _number(self) -> None:
        """Reads a number as Elplek does, with its faults.

        Digits and points are read, only one point if the number begins with it, and then
        ``E``, a sign and up to four digits. A number that begins with a point gets a zero in
        front of it, and the reading goes on after as many characters as the number then has,
        which leaves out the character after it. A point at the end is an error of Val.
        """
        text, start = self._text, self._position
        end = start + 1
        while end < len(text) and (text[end] in _DIGITS or text[end] == "." != text[start]):
            end += 1
        number = text[start:end]
        if text[end : end + 1].upper() == "E":
            end += 1 + (text[end + 1 : end + 2] in ("+", "-"))
            digits = end
            while end < len(text) and text[end] in _DIGITS and end - digits < _EXPONENT_DIGITS:
                end += 1
            number = text[start:end].upper()
        if number.startswith("."):
            number = "0" + number
        _check(_NUMBER.fullmatch(number) is not None and "." not in number[-1:],
               f"{number!r} is not a number")
        self._position = start + len(number)
        self._kind, self._token = "number", number

    def _take(self, depth: int) -> None:
        _check(depth < _STACK, "too many levels")
        self._next()

    def _expect(self, sign: str, depth: int) -> None:
        _check(self._token == sign, f"{sign!r} is missing")
        self._take(depth)

    def result(self) -> float:
        value = self._sum(0)
        _check(self._kind == "end", f"an operator is missing before {self._token!r}")
        return value

    def _sum(self, depth: int) -> float:
        value = self._product(depth)
        while self._token in ("+", "-"):
            sign = self._token
            self._take(depth + 1)
            term = self._product(depth + 2)
            value = value + term if sign == "+" else value - term
        return value

    def _product(self, depth: int) -> float:
        value = self._power(depth)
        while self._token == "MOD":
            self._take(depth + 1)
            divisor = self._power(depth + 2)
            _check(max(abs(value), abs(divisor)) < 2**31, "a number is too large for an integer")
            if round(divisor) == 0:
                raise RelayEquationStop("a remainder of a division by zero")
            value = fmod(round(value), round(divisor))
        while self._token in ("*", "/"):
            sign = self._token
            self._take(depth + 1)
            factor = self._power(depth + 2)
            _check(sign == "*" or factor != 0, "a division by zero")
            value = value * factor if sign == "*" else value / factor
        return value

    def _power(self, depth: int) -> float:
        if self._token == "-":
            self._take(depth)
            base = -self._primary(depth + 1)
        else:
            base = self._primary(depth)
        if self._token != "^":
            return base
        self._take(depth + 1)
        exponent = self._power(depth + 2)
        _check(base > 0, "a power of a number that is not positive")
        return _exp(log(base) * exponent)

    def _primary(self, depth: int) -> float:
        kind, token = self._kind, self._token
        if kind == "number":
            self._take(depth)
            return float(token)
        if token == "(":
            self._take(depth)
            value = self._sum(depth + 1)
            self._expect(")", depth + 2)
            return value
        if token in _FUNCTIONS:
            self._take(depth)
            self._expect("(", depth + 1)
            value = self._sum(depth + 2)
            self._expect(")", depth + 3)
            return _FUNCTIONS[token](value)
        _check(kind == "word" and token in self._values, f"{token!r} is not known")
        self._take(depth)
        return self._values[token]


def evaluate(text: str, values: Mapping[str, float]) -> float:
    """The value of an equation, with the names of ``values`` in capital letters."""
    value = _Reader(text, values).result()
    _check(isfinite(value), "the value is too large")
    return value


@dataclass(frozen=True)
class RelayEquation:
    """An equation as in an ``.equ`` file, with its names and their values.

    ``current``, ``multiplier`` and ``adder`` are the places of what the relay gives, from 0,
    or ``None`` if the equation has no such name.
    """

    name: str
    text: str
    values: tuple[tuple[str, float], ...]
    current: int | None = None
    multiplier: int | None = None
    adder: int | None = None

    def time(self, ratio: float, multiplier: float, adder: float) -> float:
        """The time at I/Is, `ERROR` if the equation has no value."""
        values = [value for _, value in self.values]
        for place, value in (
            (self.current, ratio), (self.multiplier, multiplier), (self.adder, adder)
        ):  # fmt: skip
            if place is not None and place < len(values):
                values[place] = value
        names: dict[str, float] = {}
        for (name, _), value in zip(self.values, values, strict=True):
            names.setdefault(name.upper(), value)  # the first one counts
        try:
            return evaluate(self.text, names)
        except RelayEquationError:
            return ERROR


_PLACES = {
    "Current/Set current": "current",
    "Time Multiplier (B)": "multiplier",
    "Time Adder (C)": "adder",
}


def parse_relay_equation(lines: Iterable[str]) -> RelayEquation:
    """Read the lines of an ``.equ`` file: the number of a kind of data, then the data.

    The other kinds describe the drawing of the equation.
    """
    lines = list(lines)
    name = text = ""
    values: list[tuple[str, float]] = []
    places: dict[str, int | None] = {}
    for kind, data in zip(lines[::2], lines[1::2], strict=False):
        parts = [part for part in data.split(";") if part]
        if kind == "13":
            name = data
        elif kind == "14":
            text = data
        elif kind == "12" and len(parts) >= 2:
            try:
                value = float(parts[1].replace(",", "."))
            except ValueError:
                value = 1.0
            values.append((parts[0], value))
        elif kind == "15" and len(parts) >= 2 and parts[0] in _PLACES:
            if re.fullmatch(r"-?\d+", parts[1]):
                place = int(parts[1])
                places[_PLACES[parts[0]]] = place if place >= 0 else None
    return RelayEquation(name, text, tuple(values[:_VALUES]), **places)


def read_relay_equation(path: str | Path) -> RelayEquation:
    """The equation of an ``.equ`` file."""
    return parse_relay_equation(Path(path).read_text(encoding="latin-1").splitlines())


# What Elplek 0.995 reads from the ``.equ`` files of its folder when it starts: the one file
# that comes with it, ``InverseEPAC.equ``
ELPLEK_EQUATIONS = (
    RelayEquation(
        "Inverse EPAQ equation",
        "((A*Td+K1)/(M^P-Q))+B*Td+K2",
        (("M", 1.01), ("A", 0.14), ("B", 0.0), ("P", 0.02), ("Q", 1.0), ("K1", 0.0),
         ("K2", 0.0), ("Td", 1.0)),  # fmt: skip
        current=0,
        multiplier=7,
        adder=6,
    ),
)


def relay_equations(
    lines: Iterable[str], folder: Sequence[RelayEquation] = ()
) -> tuple[RelayEquation, ...]:
    """Elplek's list of equations: ``folder``, then those of an ``.sld`` file.

    ``folder`` has the equations that Elplek read when it started, and the equations of the
    file are in its lines that begin with `EQUATION_FLAG` (``AddEquations``,
    ``skemadef.pas``). As in Elplek an equation counts only once, by its name and text.
    Elplek does not clear the list when it opens another file; here it was just started.
    """
    blocks: list[list[str]] = []
    # Elplek leaves out the last line, which is about the drawing in the files that it writes
    for line in [line[1:] for line in lines if line.startswith(EQUATION_FLAG)][:-1]:
        if line == EQUATION_FLAG:
            blocks.append([])
        elif line and blocks:
            blocks[-1].append(line)
    result = {(equation.name, equation.text): equation for equation in folder}
    for equation in map(parse_relay_equation, blocks):
        if equation.name and equation.text:
            result.setdefault((equation.name, equation.text), equation)
    return tuple(result.values())


@dataclass(frozen=True)
class EquationCurve:
    """The inverse time of one module of a "PGQ Overcurrent relay" with an equation.

    It has the methods of `elplek.relay_curves.PgqCurve`.
    """

    start: float  # Is
    factor: float
    multiplier: float
    adder: float
    equation: RelayEquation

    @property
    def pickup(self) -> float:
        return max(self.factor, 1.0) * self.start

    @property
    def least(self) -> float:
        return (self.factor if self.factor <= FACTOR_LIMIT else 1.0) * self.start

    def _time(self, ratio: float) -> float:
        return self.equation.time(ratio, self.multiplier, self.adder)

    def time(self, current: float) -> float:
        time = self._time(current / self.start if current > self.start else 1.002)
        return min(time, self.factor) if self.factor > FACTOR_LIMIT else time

    def current(self, time: float) -> float:
        """The current by bisection in 25 steps (``CalculateCurrent``)."""
        if self.multiplier <= 0 or time <= 0:
            return 1.0
        largest = 2.5e5  # A
        # the last relative currents at which the equation gives less and more than the time
        below = above = None
        for ratio in (1.001, largest / self.start):
            if self._time(ratio) <= time:
                below = ratio
            else:
                above = ratio
        if below is None or above is None:
            return self.start if above is None else largest
        for _ in range(25):
            ratio = 0.5 * (below + above)
            if self._time(ratio) < time:
                below = ratio
            else:
                above = ratio
        return 0.5 * self.start * (below + above)
