"""Elplek's k0 calculator.

The item "k0 calculator" of the menu "Advanced" starts a program of its own, ``k0calcpr.exe``
(``TK0Form``, ``k0calc.pas``), a calculator of complex numbers with a button for the earth
factor k0 = (B - A)/3A of a line, where A is its positive and B its zero sequence
impedance. With its button "Tr. line" down, a click on a line of the diagram sends the
line's R, X, R0 and X0 per km and its length to the calculator (``SendLineData``).

Each number is in the window as text, its real and imaginary parts and its magnitude and
angle in degrees, and the buttons calculate from the texts in single precision, as Elplek's
program does: from the real and imaginary parts (``calculate``), whose texts are written
by ``ManyChars``. The port keeps the window's numbers and its buttons for them, not the
memory, the previous result Y, undo or the log.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .sld import SldDiagram

_PI = 3.141592654  # pii of k0calc.pas
_PI_ANGLE = 3.14159265  # pi of Cangle, compdef.pas
_LARGE = 1.0e35  # XL of Cmult and Cdiv


def _single(value: float) -> float:
    return float(np.float32(value))


def _general(value: float, precision: int) -> str:
    """Delphi's ``%g`` of a positive number: fixed below ``precision`` digits before the
    point and from 1e-5 on, else E and an exponent without zeros or a plus sign."""
    if value != 0 and (value < 1e-5 or round(value, precision - 1 - math.floor(
        math.log10(value))) >= 10**precision):  # fmt: skip
        mantissa, exponent = f"{value:.{precision - 1}E}".split("E")
        mantissa = mantissa.rstrip("0").rstrip(".")
        return f"{mantissa}E{int(exponent)}"
    digits = max(precision - 1 - math.floor(math.log10(value)), 0) if value else 0
    text = f"{value:.{digits}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def many_chars(value: float) -> str:
    """``ManyChars`` without its spaces: 0.0 below 1e-8, seven significant digits below
    1e-4, eight decimals without the trailing zeros below 1, an integer with .0 below
    1e5, else eight significant digits; 1.0e20 from 1e20 on."""
    size = _single(abs(value))
    if size < 1e-8:
        return "0.0"
    if size < 0.0001:
        text = _general(size, 7)
    elif size < 1.0:
        text = f"{size:.8f}".rstrip("0")
    elif size < 1e5 and size == round(size):
        text = _general(size, 6) + ".0"
    elif size < 1e20:
        text = _general(size, 8)
    else:
        text = "1.0e20"
    return ("-" if value < 0 else "") + text


def _angle(real: float, imaginary: float) -> float:
    """``Cangle`` (compdef.pas), in single precision."""
    if real > 0:
        return _single(math.atan(imaginary / real))
    if real < 0:
        size = _single(math.atan(abs(imaginary / real)))
        if imaginary > 0:
            return _single(_PI_ANGLE - size)
        return _single(size - _PI_ANGLE) if imaginary < 0 else _single(_PI_ANGLE)
    return _single(math.copysign(0.5 * _PI_ANGLE, imaginary)) if imaginary else 0.0


def _clamp(value: float) -> float:
    return _single(value if abs(value) < _LARGE else math.copysign(_LARGE, value))


@dataclass(frozen=True)
class CalculatorNumber:
    """One number of the window as its texts: real and imaginary parts, magnitude and
    angle in degrees."""

    real: str
    imaginary: str
    magnitude: str
    angle: str

    @classmethod
    def rectangular(cls, real: float, imaginary: float) -> CalculatorNumber:
        """Typed as real and imaginary parts: the magnitude and angle follow
        (``RecToPolar``)."""
        return cls._polar_of(many_chars(_single(real)), many_chars(_single(imaginary)))

    @classmethod
    def polar(cls, magnitude: float, degrees: float) -> CalculatorNumber:
        """Typed as magnitude and angle in degrees: the parts follow (``PolarToRec``)."""
        size, radians = _single(magnitude), _single(_single(degrees) * _PI / 180)
        return cls(
            many_chars(_single(size * math.cos(radians))),
            many_chars(_single(size * math.sin(radians))),
            many_chars(size),
            many_chars(_single(degrees)),
        )

    @classmethod
    def _polar_of(cls, real: str, imaginary: str) -> CalculatorNumber:
        x, y = _single(float(real)), _single(float(imaginary))
        size = _single(math.sqrt(x * x + y * y))
        return cls(real, imaginary, many_chars(size), many_chars(_angle(x, y) * 180 / _PI))

    @property
    def value(self) -> complex:
        return complex(_single(float(self.real)), _single(float(self.imaginary)))

    def negated(self) -> CalculatorNumber:
        """The buttons +-A, +-B and +-R change the signs of the texts (``ChangeSign``)."""
        return self._polar_of(_change_sign(self.real), _change_sign(self.imaginary))

    def conjugate(self) -> CalculatorNumber:
        """The buttons A* and B*."""
        return self._polar_of(self.real, _change_sign(self.imaginary))

    def scaled(self, factor: float) -> CalculatorNumber:
        """The buttons "x A" and "x B": multiplied by a real number, such as the length."""
        factor = _single(factor)
        x, y = self.value.real, self.value.imag
        return self._polar_of(many_chars(_single(factor * x)), many_chars(_single(factor * y)))


def _change_sign(text: str) -> str:
    if text.startswith("-"):
        return "+" + text[1:]
    if text.startswith("+"):
        return "-" + text[1:]
    return "-" + text if text[:1].isdigit() else text


def _result(value: complex) -> CalculatorNumber:
    return CalculatorNumber.rectangular(value.real, value.imag)


def _multiply(a: complex, b: complex) -> complex:
    """``Cmult``: in double precision, stored in single."""
    return complex(_clamp(a.real * b.real - a.imag * b.imag),
                   _clamp(a.imag * b.real + a.real * b.imag))  # fmt: skip


def _divide(a: complex, b: complex) -> complex:
    """``Cdiv``: 0 for a divisor of 0."""
    if abs(b.real) <= 1 / _LARGE and abs(b.imag) <= 1 / _LARGE:
        return 0j
    size = b.real * b.real + b.imag * b.imag
    product = a * b.conjugate()
    return complex(_clamp(product.real / size), _clamp(product.imag / size))


def _add(a: complex, b: complex) -> complex:
    return complex(_single(a.real + b.real), _single(a.imag + b.imag))


def _subtract(a: complex, b: complex) -> complex:
    return complex(_single(a.real - b.real), _single(a.imag - b.imag))


OPERATIONS = ("+", "-", "x", ":", "x*", "k0", "+R", "x*+R", "sqrt")


def calculate(
    operation: str, a: CalculatorNumber, b: CalculatorNumber, result: CalculatorNumber | None = None
) -> CalculatorNumber:
    """The result of one of the buttons of `OPERATIONS` on A and B: A + B, A - B, A B, A/B,
    A B*, k0 = (B - A)/3A, the result plus A + B, the result plus A B*, and the square
    root of the result. The last three need the window's result."""
    x, y = a.value, b.value
    if operation in ("+R", "x*+R", "sqrt"):
        if result is None:
            raise ValueError(f"{operation} needs the result")
        r = result.value
    if operation == "+":
        value = _add(x, y)
    elif operation == "-":
        value = _subtract(x, y)
    elif operation == "x":
        value = _multiply(x, y)
    elif operation == ":":
        value = _divide(x, y)
    elif operation == "x*":
        value = _multiply(x, y.conjugate())
    elif operation == "k0":
        value = _divide(_subtract(y, x), complex(_single(3 * x.real), _single(3 * x.imag)))
    elif operation == "+R":
        value = _add(r, _add(x, y))
    elif operation == "x*+R":
        value = _add(r, _multiply(x, y.conjugate()))
    elif operation == "sqrt":
        size, angle = math.sqrt(min(abs(r), _LARGE)), _angle(r.real, r.imag)
        value = complex(_single(size * math.cos(0.5 * angle)),
                        _single(size * math.sin(0.5 * angle)))  # fmt: skip
    else:
        raise ValueError(f"unknown operation {operation!r}, not one of {OPERATIONS}")
    return _result(value)


def _sent(value: float) -> float:
    """``RemoveSpaces`` (routines.pas): Elplek sends ``%12.6g`` of a single."""
    return float(_general(abs(_single(value)), 6)) * (1 if value >= 0 else -1) if value else 0.0


@dataclass(frozen=True)
class LineK0:
    """What a click on a line puts in the calculator, and its k0: A and B are R + jX and
    R0 + jX0 per km, and the length is in the fields of "x A" and "x B"."""

    label: str
    a: CalculatorNumber
    b: CalculatorNumber
    length: float
    k0: CalculatorNumber


def line_k0(diagram: SldDiagram, label: str) -> LineK0:
    """A line of a diagram sent to the calculator, and the button k0 pressed. The values
    are those of one line, not divided by the parallel lines."""
    component = diagram.find(label)
    if component.kind != "Transmission line/km":
        raise ValueError(f"{component.kind} {label} is not a transmission line")
    a = CalculatorNumber.rectangular(_sent(component["R"]), _sent(component["X"]))
    b = CalculatorNumber.rectangular(_sent(component["R0"]), _sent(component["X0"]))
    return LineK0(label, a, b, _sent(component["len"]), calculate("k0", a, b))
