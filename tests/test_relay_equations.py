"""User defined equations of PGQ relays: Elplek's parser and the relay's time."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python-port" / "reference-cases"))
import compare_sld_relay_equations as reference  # noqa: E402
import compare_sld_relay_folder as folder  # noqa: E402

from elplek import read_sld, sld_relay_activations, solve_sld_dynamic_fault  # noqa: E402
from elplek.relay_curves import PgqCurve  # noqa: E402
from elplek.relay_equations import (  # noqa: E402
    ELPLEK_EQUATIONS,
    ERROR,
    EquationCurve,
    RelayEquation,
    RelayEquationError,
    RelayEquationStop,
    evaluate,
    parse_relay_equation,
    relay_equations,
)
from elplek.sld import SldError  # noqa: E402

VALUES = {"X": 5.0, "A": 2.0, "B_1": 3.0, "SIN": 1.0, "MODE": 2.0}


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("1+2*3", 7.0),
        ("2^3^2", pytest.approx(512.0)),
        ("2^-1", 0.5),
        ("2*-3", -6.0),
        ("-(-2)^3", pytest.approx(8.0)),  # the minus sign before the power
        ("7 mod 4", 3.0),
        ("-7 MOD 4", -3.0),
        ("7.6 mod 3", 2.0),
        ("1+7 mod 4 mod 2", 2.0),
        ("2^3 MOD 3", 2.0),
        ("a/b_1*X", 2.0 / 3.0 * 5.0),
        ("Mode*x", 10.0),
        ("sqr(3)+sqrt(16)+abs(-2)", 15.0),
        ("round(2.5)+round(3.5)+trunc(-2.7)", 4.0),
        ("exp(ln(3))", pytest.approx(3.0)),
        ("((((((((((((1))))))))))))", 1.0),
        (".5 +1", 1.5),
        ("2*.5 ", 1.0),
        ("5.E1+1e-1", 50.1),
    ],
)
def test_values(text: str, value: float) -> None:
    assert evaluate(text, VALUES) == value


@pytest.mark.parametrize(
    "text",
    [
        "-2^2",  # the base of a power is negative
        "--2",
        "+2",
        "2*7 mod 3",
        "(((((((((((((1)))))))))))))",  # 13 parentheses fill the stack
        "1 2",
        "2x",
        "2*(3",
        "",
        "sin",  # a function without parenthesis, also when a name has its name
        "ln(0)",
        "sqrt(-1)",
        "1/(x-x)",
        "y",
        "5.",
        ".5+1",  # the plus sign is left out after a number that begins with a point
        "2E",
        "1.2.3",
        ".",
        "exp(11357)",
        "round(2e9)",
        "1E4000*1E4000",
    ],
)
def test_errors(text: str) -> None:
    with pytest.raises(RelayEquationError):
        evaluate(text, VALUES)


def test_a_remainder_by_zero_stops() -> None:
    with pytest.raises(RelayEquationStop):
        evaluate("x mod 0.4", VALUES)


def test_parse_and_time() -> None:
    equation = parse_relay_equation(
        [
            "13", "Test", "14", "k*Td/(M-1)+C",
            "12", "M;2", "12", "Td;1", "12", "C;0", "12", "k;abc", "12", ";",
            "15", "Current/Set current;0", "15", "Time Multiplier (B);1",
            "15", "Time Adder (C);2", "16", "drawing",
        ]
    )  # fmt: skip
    assert equation.name == "Test"
    assert equation.values == (("M", 2.0), ("Td", 1.0), ("C", 0.0), ("k", 1.0))
    assert (equation.current, equation.multiplier, equation.adder) == (0, 1, 2)
    assert equation.time(3.0, 0.5, 0.1) == pytest.approx(0.35)
    assert RelayEquation("Test", "y", ()).time(3.0, 1.0, 0.0) == ERROR


def test_equations_of_a_file() -> None:
    flag = "\xbd"
    texts = ["", "13", "A", "14", "M", "", "13", "A", "14", "M", "", "13", "B", "14", "M+1", "0"]
    lines = ["x"] + [flag + (text or flag) for text in texts]
    assert [equation.name for equation in relay_equations(lines)] == ["A", "B"]
    # the last line is left out
    assert [equation.text for equation in relay_equations(lines[:-1])] == ["M"]


def test_inverse_epac_as_the_curve() -> None:
    equations = relay_equations(read_sld(reference.FILE).other_lines)
    (epac,) = [equation for equation in equations if equation.name == "Inverse EPAC copy"]
    curve, known = EquationCurve(100.0, 1.0, 0.3, 0.0, epac), PgqCurve(100.0, 1.0, 0.3, 0.0, 1, 1)
    for current in (100.1, 150.0, 700.0):
        assert curve.time(current) == pytest.approx(known.time(current))
    for time in (0.5, 2.0):
        assert curve.current(time) == pytest.approx(known.current(time), rel=1e-4)  # 25 halvings


def test_elplek() -> None:
    results = reference.compare()
    assert len(results) == 17
    assert all(port == elplek for port, elplek in results.values())


def test_the_stop_refuses_the_fault() -> None:
    fault = solve_sld_dynamic_fault(reference.diagram(), reference.LINES)
    with pytest.raises(SldError, match="R5: Elplek stops"):
        sld_relay_activations(fault)


def test_the_equation_of_elplek_s_folder() -> None:
    with ZipFile(ROOT / "elplek_0995.zip") as archive:
        (name,) = [name for name in archive.namelist() if name.endswith(".equ")]
        lines = archive.read(name).decode("latin-1").splitlines()
    assert (parse_relay_equation(lines),) == ELPLEK_EQUATIONS


def test_the_number_of_the_curve() -> None:
    assert all(port == elplek for port, elplek in folder.compare().values())
    # Elplek just started: the number 3 is "Three", 2.5 is "Two" and 4 is "Four", and the
    # equation of the file with the name and text of InverseEPAC.equ has its values
    diagram = replace(read_sld(folder.FILE), three_times_negative=False)
    fault = solve_sld_dynamic_fault(diagram, reference.EARTH)
    times = [entry.time_s for entry in sld_relay_activations(fault)]
    assert times == pytest.approx([1.2839, 3.0, 5.0, 2.1399, 2.0, 4.0], abs=1e-4)
    times = [entry.time_s for entry in sld_relay_activations(fault, folder_equations=())]
    assert times[0] == pytest.approx(4.0, abs=1e-12)
    assert times[3] == pytest.approx(7.6423, abs=1e-4)
