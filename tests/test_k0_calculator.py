from __future__ import annotations

import sys
from pathlib import Path

import pytest

from elplek.k0_calculator import OPERATIONS, CalculatorNumber, calculate, line_k0, many_chars

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_beispiel as beispiel  # noqa: E402


def _five(text: str) -> float:
    return float(f"{float(text):.5g}")


def test_line_k0_agrees_with_impedance_sum() -> None:
    """``k0calcpr.exe`` is not in the installation of Elplek 0.995 used here, so the
    calculator was not compared with it. The k0 of TL1 is the one Elplek 0.995's window
    "Impedance sum" showed for TL1: 0.93593+0.2086j, 0.9589 at 12.565 degrees."""
    line = line_k0(beispiel.diagram(), "TL1")
    assert (line.a.real, line.a.imaginary, line.b.real, line.b.imaginary) == (
        "0.103", "0.403", "0.14", "1.599",
    )  # fmt: skip
    assert line.length == 0.59
    k0 = line.k0
    assert [_five(t) for t in (k0.real, k0.imaginary, k0.magnitude, k0.angle)] == [
        0.93593, 0.2086, 0.9589, 12.565,
    ]  # fmt: skip


def test_many_chars() -> None:
    """The formats of ``ManyChars``; Delphi's ``%g`` is fixed from 1e-5 on."""
    values = (1e-9, 0.00005, 1.2345678e-5, 0.5, 3, 12.345678912, 1.234e9, -2.5, 1e21)
    assert [many_chars(v) for v in values] == [
        "0.0", "0.00005", "0.00001234568", "0.5", "3.0", "12.345679", "1.234E9", "-2.5",
        "1.0e20",
    ]  # fmt: skip


def test_operations() -> None:
    a, b = CalculatorNumber.rectangular(1, 1), CalculatorNumber.polar(2, 30)
    assert (b.real, b.imaginary, b.magnitude, b.angle) == ("1.7320508", "1.0", "2.0", "30.0")
    x, y = a.value, b.value
    expected = {
        "+": x + y, "-": x - y, "x": x * y, ":": x / y, "x*": x * y.conjugate(),
        "k0": (y - x) / (3 * x), "+R": x + x + y, "x*+R": x + x * y.conjugate(),
        "sqrt": x**0.5,
    }  # fmt: skip
    assert set(expected) == set(OPERATIONS)
    for operation, value in expected.items():
        assert calculate(operation, a, b, a).value == pytest.approx(value, rel=1e-6)


def test_texts_and_buttons() -> None:
    a = CalculatorNumber.rectangular(1, 1)
    assert (a.magnitude, a.angle) == ("1.4142135", "45.0")
    minus = a.negated()
    assert (minus.real, minus.imaginary, minus.angle) == ("-1.0", "-1.0", "-135.0")
    assert minus.negated().real == "+1.0"  # ChangeSign turns - into +
    assert a.conjugate().angle == "-45.0"
    assert a.scaled(2).value == 2 + 2j
    zero = CalculatorNumber.rectangular(0, 0)
    assert calculate(":", a, zero).value == 0  # Cdiv by 0


def test_wrong_values() -> None:
    a = CalculatorNumber.rectangular(1, 1)
    with pytest.raises(ValueError, match="needs the result"):
        calculate("sqrt", a, a)
    with pytest.raises(ValueError, match="unknown operation"):
        calculate("^", a, a)
