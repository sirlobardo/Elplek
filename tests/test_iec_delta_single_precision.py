"""Elplek's 5.528 A in a phase without a fault, repeated with its 32-bit arithmetic.

Line to line to earth fault on B1 at 400 V with the Y-Y-D transformer (`SOURCE_MAP.md`,
"Low voltage"). The equations are those of Elplek's extended admittance matrix and the steps
those of `CLUdecomp`, `CLUbacksub` (`cmatmul.pas`) and `IECLineLineEarth` (`IEC.pas`). Every
stored number is rounded to 32 bits, as in Elplek; without the rounding the port's currents
come out. The diagram was not saved, so the order of its components, which numbers the
equations, is not known: the test has one order with Elplek's values and one without the error.
"""

from __future__ import annotations

import sys
from math import sqrt
from pathlib import Path

import numpy as np
import pytest

from elplek.elplek_iec60909 import iec_voltage_factor

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"))

import compare_iec60909_fault as reference  # noqa: E402

SQRT3 = 1.7320508
TURN = complex(-0.5, 0.866025404)
NODES = {
    "feeder": ["B3", "cF", "nF"],
    "generator": ["B1", "cG", "nG"],
    "motor": ["B1", "cM", "nM"],
    "tertiary motor": ["B9", "cN", "nN"],
    "transformer": ["B3", "B1", "B9", "c1", "c2", "c3", "n1", "n2", "n3"],
    "short": ["B1", "cS"],
}
ELPLEK_ORDER = ("feeder", "motor", "generator", "transformer", "tertiary motor", "short")
OTHER_ORDER = ("feeder", "generator", "short", "motor", "transformer", "tertiary motor")


def exact(value):
    return value


def single(value):
    """A number as Elplek stores it."""
    if isinstance(value, np.ndarray):
        return value.astype(np.complex64).astype(complex)
    return complex(np.complex64(value)) if isinstance(value, complex) else float(np.float32(value))


def solve(matrix: np.ndarray, right: np.ndarray, store) -> np.ndarray:
    """`CLUdecomp` and `CLUbacksub`: rows scaled by their largest element, partial pivoting."""
    a, x, size = store(matrix.copy()), store(right.copy()), len(right)
    scale = 1 / np.abs(a).max(axis=1)
    for j in range(size):
        pivot = j + int(np.argmax(np.float32(scale[j:] * np.abs(a[j:, j]))))
        a[[j, pivot]], x[[j, pivot]] = a[[pivot, j]], x[[pivot, j]]
        scale[pivot] = scale[j]
        a[j + 1 :, j] = store(a[j + 1 :, j] * store(np.array([1 / a[j, j]]))[0])
        a[j + 1 :, j + 1 :] = store(
            a[j + 1 :, j + 1 :] - store(np.outer(a[j + 1 :, j], a[j, j + 1 :]))
        )
        x[j + 1 :] = store(x[j + 1 :] - store(a[j + 1 :, j] * x[j]))
    for i in reversed(range(size)):
        total = complex(x[i])
        for j in range(i + 1, size):
            total = store(total - store(complex(a[i, j] * x[j])))
        divisor = complex(a[i, i])
        x[i] = store(store(total * divisor.conjugate()) / abs(divisor) ** 2)
    return x


def transformer(unit, sequence: str, s) -> dict[tuple[str, str], complex]:
    """`TrafoYYDMat` and `W3eq1and2` (`elplex.pas`), and `TrfYYDzero` (`earthflt.pas`)."""
    v1, v2, v3 = unit.voltages
    k12, k13, k23 = (s(k) for k in unit.correction_factors)
    given12, given13, given23 = (s(x) for x in unit.reactances)
    ratio12, ratio13, ratio23 = (s(z) for z in unit.zero_ratios)
    r1, r2, r3 = (s(k * s(r)) for k, r in zip((k12, k13, k23), unit.resistances, strict=True))
    r3 = s(3 * r3)
    phase1, phase2 = s(v1 / SQRT3), s(v2 / SQRT3)
    x11 = s(phase1 / max(s(0.002 * sqrt(phase1)), s(0.04)))
    x22 = s(x11 * s(s(v2 / v1) ** 2))
    x33 = s(3 * s(x11 * s(s(v3 / v1) ** 2)))
    x1, x2 = s(k12 * given12), s(k23 * given23)
    x3 = s(3 * s(s(k13 * given13) * v3**2 / v1**2))
    zero = sequence == "zero"
    z12, z13, z23 = (ratio12, ratio13, ratio23) if zero else (1.0, 1.0, 1.0)
    mutual12 = s(phase2 / phase1 * (x11 - 0.5 * given12 * z12))
    mutual23_positive = s(v3 * SQRT3 / v2 * (x22 - 0.5 * x2))
    mutual23 = s(v3 * SQRT3 / v2 * (x22 - 0.5 * x2 * z23))
    mutual31 = s(v1 / (v3 * SQRT3) * (x33 - 0.5 * x3 * z13))
    if zero:
        at1, at2 = s(x3 * v1**2 / (3 * v3**2)), s(x2 * v1**2 / v2**2)
        leak1, leak2, leak3 = (
            s((x1 + at1 - at2) / 2), s((x1 - at1 + at2) / 2), s((at2 - x1 + at1) / 2)
        )  # fmt: skip
        x1 = s((leak1 + leak2) * ratio12)
        x2 = s((leak2 + leak3) * ratio23 * v2**2 / v1**2)
        x3 = s(3 * (leak1 + leak3) * ratio13 * v3**2 / v1**2)
        second, third = r2 * v1**2 / v2**2, r3 * v1**2 / (3 * v3**2)
        pair12 = s((r1 + second) * ratio12)
        pair23 = s((second * ratio12 + third) * ratio23)
        pair13 = s((r1 + third) * ratio13)
        r1 = s((pair12 + pair13 - pair23) / 2)
        r2 = s(0.5 * (pair12 + pair23 - pair13) * v2**2 / v1**2)
    ratio = v3 * SQRT3 / v2
    a13 = s(
        -v1 * x3 * x22 / (2 * v3 * SQRT3)
        + 0.5 * (v3 * SQRT3 / v1) * (x2 * x11 + x1 * x22 - 0.5 * x1 * x2)
    )
    a21 = s(-v2 * x1 * x33 / (2 * v1) + 0.5 * v1 / v2 * (x3 * x22 + x2 * x33 - 0.5 * x2 * x3))
    a11 = s(v2 / v1 * (mutual12 * x1 + v2 / v1 * x1**2 * 0.25))
    a22 = s(ratio * (mutual23_positive * x2 + ratio * x2**2 * 0.25))
    side = 1 if unit.clock == 11 else -1
    if sequence == "negative":
        side = -side
    cells = {
        ("B3", "c1"): 1, ("B1", "c2"): 1, ("B9", "c3"): 1, ("n1", "n1"): 1, ("n2", "n2"): 1,
        ("c1", "B3"): -1j * x22, ("c1", "n1"): 1j * x22,
        ("c1", "B1"): 1j * mutual12, ("c1", "n2"): -1j * mutual12,
        ("c1", "c1"): -a11 + 1j * r1 * x22, ("c1", "c2"): -1j * r2 * mutual12,
        ("c1", "n3"): -a13,
        ("c2", "B1"): -1j * x33, ("c2", "n2"): 1j * x33, ("c2", "c1"): -a21,
        ("c2", "c2"): -a22 + 1j * r2 * x33, ("c2", "n3"): -1j * r3 * mutual23,
        ("n3", "c1"): 1j * mutual31, ("n3", "c2"): 1j * mutual23, ("n3", "n3"): r3 + 1j * x33,
    }  # fmt: skip
    if zero:
        # The bus of the delta has 1 Mohm to earth, and its voltage stays in winding 2.
        cells |= {
            ("c2", "B9"): mutual23 * complex(-SQRT3 / 2, 1.5),
            ("c3", "B9"): 1, ("c3", "c3"): -1e6,
            ("n1", "c1"): -3 * unit.neutrals[0], ("n2", "c2"): -3 * unit.neutrals[1],
        }  # fmt: skip
    else:
        cells |= {
            ("c2", "B9"): mutual23 * complex(side * SQRT3 / 2, 1.5),
            ("n3", "B9"): complex(-1.5, side * SQRT3 / 2),
            ("c3", "c3"): 1, ("c3", "n3"): complex(-1.5, -side * SQRT3 / 2),
        }  # fmt: skip
    return cells


def source(name: str, bus: str, impedance: complex, neutral=0j, isolated=False) -> dict:
    current, star = "c" + name, "n" + name
    cells = {(current, current): impedance, (current, bus): 1, (current, star): -1}
    cells |= {(bus, current): -1, (star, star): 1, (star, current): 3 * neutral}
    return cells | ({(star, bus): -1} if isolated else {})


def equations(data: dict, sequence: str, s) -> dict[tuple[str, str], complex]:
    [feeder], [generator] = data["feeders"], data["generators"]
    [motor, tertiary], [unit] = data["synchronous_motors"], data["three_winding_transformers"]
    column = ("positive", "negative", "zero").index(sequence)
    impedance = (feeder.impedance, feeder.negative, feeder.zero)[column]
    cells = source("F", "B3", s(iec_voltage_factor(feeder.nominal_voltage)) * impedance)

    def machine(item, reactance: float) -> complex:
        # In the negative sequence Elplek corrects the resistance twice.
        factor = s(item.correction_factor)
        twice = factor if sequence == "negative" else 1.0
        return factor * complex(s(item.resistance) * twice, s(reactance))

    reactance = (
        generator.subtransient_reactance, generator.negative_reactance, generator.zero_reactance
    )[column]  # fmt: skip
    neutral = generator.neutral if sequence == "zero" else 0j
    cells |= source("G", "B1", machine(generator, reactance), neutral)
    for name, bus, item in (("M", "B1", motor), ("N", "B9", tertiary)):
        value = item.negative_reactance if column == 1 else item.subtransient_reactance
        cells |= source(name, bus, machine(item, value), isolated=sequence == "zero")
    return cells | transformer(unit, sequence, s) | {("cS", "B1"): 1, ("B1", "cS"): 1}


def fault(data: dict, order: tuple[str, ...], s) -> tuple[list[float], list[float]]:
    """The currents of the short and of F1, phases a, b and c."""
    nodes = list(dict.fromkeys(node for component in order for node in NODES[component]))
    matrices = []
    for sequence in ("positive", "negative", "zero"):
        matrix = np.zeros((len(nodes), len(nodes)), dtype=complex)
        for (row, column), value in equations(data, sequence, s).items():
            matrix[nodes.index(row), nodes.index(column)] = value
        matrices.append(matrix)

    def phases(va: complex, vb: complex, vc: complex, node: str) -> list[complex]:
        third, back = 0.333333333, TURN.conjugate()
        voltages = (
            s(third * s(s(s(TURN * vb) + s(back * vc)) + va)),
            s(third * s(s(s(back * vb) + s(TURN * vc)) + va)),
            s(third * s(va + s(vb + vc))),
        )
        parts = []
        for matrix, voltage in zip(matrices, voltages, strict=True):
            right = np.zeros(len(nodes), dtype=complex)
            right[nodes.index("cS")] = voltage
            parts.append(complex(solve(matrix, right, s)[nodes.index(node)]))
        i1, i2, i0 = parts
        return [
            s(i1 + i2 + i0), s(back * i1 + TURN * i2 + i0), s(TURN * i1 + back * i2 + i0)
        ]  # fmt: skip

    va = s(complex(-iec_voltage_factor(400) * 400 / sqrt(3)))
    vb = s(va * complex(-0.5, -0.5 * SQRT3))
    # The voltage of phase c that makes its current zero, from two trials.
    at_zero = phases(va, vb, 0j, "cS")[2]
    trial = s(-(va + vb))
    slope = s(s(phases(va, vb, trial, "cS")[2] - at_zero) / trial)
    vc = s(-s(at_zero / slope))
    return tuple([abs(value) for value in phases(va, vb, vc, node)] for node in ("cS", "cF"))


@pytest.fixture
def case(monkeypatch):
    """The network that the comparator gives to the port, and the port's result."""
    data, original = {}, reference.solve_elplek_iec_fault

    def keep(**arguments):
        data.update(arguments)
        return original(**arguments)

    monkeypatch.setattr(reference, "solve_elplek_iec_fault", keep)
    double_line = "double_line_to_ground_ab"
    result = reference.solve_low_voltage(
        "Y-Y-D +30", 400, 5e5, None, True, reference.B1, double_line
    )
    return data, result


def test_the_equations_without_rounding_give_the_currents_of_the_port(case) -> None:
    data, result = case
    short, feeder = fault(data, ELPLEK_ORDER, exact)
    assert short == pytest.approx([abs(i) for i in result.fault.phase_currents], abs=2e-2)
    assert feeder == pytest.approx([abs(i) for i in result.feeder_currents[0]], abs=1e-3)


def test_32_bits_give_the_currents_of_elplek(case) -> None:
    short, feeder = fault(case[0], ELPLEK_ORDER, single)
    assert short[:2] == pytest.approx([24805.9, 23659.3], abs=0.051)
    assert short[2] == pytest.approx(5.528, abs=0.003)
    assert feeder[:2] == pytest.approx([443.2, 433.8], abs=0.051)
    assert feeder[2] == pytest.approx(7.911, abs=0.0011)


def test_another_order_of_the_components_has_no_such_error(case) -> None:
    short, feeder = fault(case[0], OTHER_ORDER, single)
    assert short == pytest.approx([24804.3, 23660.9, 0], abs=0.051)
    assert feeder[2] == pytest.approx(8.023, abs=0.0011)
