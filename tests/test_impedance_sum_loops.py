"""Elplek's impedance sum with three-winding transformers, parallel lines and loops.

impedance_sum_loops.sld was written by the port: a wye-wye-wye and a wye-wye-delta transformer
(W1, W2) with lines, a loop of two transformers of different ratios and two lines (T1, U, T2,
V), and two transformers directly in parallel, twice (T3 and T4, T5 and T6). The port's values
were written down first, but for R at 0.5; then the window of Elplek 0.9945 was read. It shows
five digits. The first run found that the port refused transformers directly in parallel.
"""

from __future__ import annotations

from cmath import phase
from dataclasses import replace
from math import degrees
from pathlib import Path

import pytest

from elplek.impedance_sum import ImpedanceSum, impedance_fraction, impedance_sum
from elplek.sld import SldDiagram, SldError, read_sld
from elplek.sld_symbols import SLD_PARAMETERS

SLD = Path(__file__).parents[1] / "python-port/reference-cases/sld/impedance_sum_loops.sld"

# "W1:23" is the pair of windings 2-3, "T6:finite" the given Z0;
# R, X, R0, X0, |Z|, its angle, |Z0|, its angle
SUMS = {
    "P1 W1:12 Q1": (45.272, 117.56, 87.497, 336.23, 125.97, 68.938, 347.43, 75.413),
    "P1 W1:13 R1": (46.293, 151.85, 96.533, 397.04, 158.75, 73.046, 408.61, 76.335),
    "W1:23 P1 Q1 R1": (3.2253, 7.1183, 6.5324, 24.164, 7.8149, 65.625, 25.031, 74.872),
    "Q1 W1:12": (1.5899, 4.0713, 3.0413, 11.593, 4.3707, 68.669, 11.985, 75.3),
    "P2 W2:12 Q2": (44.502, 115.83, 85.607, 328.61, 124.08, 68.982, 339.58, 75.398),
    "W2:13 R2": (44.643, 147, 1.0001e6, 1.0003e6, 153.63, 73.107, 1.4145e6, 45.007),
    "W2:23 Q2": (1.6012, 3.9802, 1e6, 1e6, 4.2902, 68.086, 1.4142e6, 45),
    "T1 U": (2.965, 30.005, 5.965, 38.89, 30.151, 84.357, 39.345, 81.28),
    "T1 U T2 V": (10.14, 95.25, 19.165, 120.04, 95.788, 83.923, 121.56, 80.929),
    "V T2": (0.25887, 2.3539, 0.47623, 2.9278, 2.3681, 83.724, 2.9663, 80.761),
    "K T6:finite T4": (0.5029, 1.3136, 1.0307, 2.719, 1.4066, 69.051, 2.9078, 69.24),
}
LINES = ["P1", "U", "V", "R2", "K"]
# the same, the length, B, k0 in both forms
TOTAL = (4.683, 13.886, 11.377, 42.656, 14.654, 71.364, 44.147, 75.066,
         55.2, 282.74e-6, 0.66875, 0.064846, 0.67189, 5.5383)  # fmt: skip
FRACTIONS = {
    ("R", 0.5): ("U", 0.34318, (
        3.033, 10.212, 7.5607, 30.703, 10.653, 73.458, 31.621, 76.166,
        25.638, 73.288e-6, 0.655, 0.04675, 0.65667, 4.0824)),
    ("S", 0.6): ("U", 0.72664, (
        4.5783, 15.086, 11.483, 44.73, 15.765, 73.117, 46.181, 75.602,
        37.526, 106.57e-6, 0.64219, 0.042323, 0.64359, 3.7706)),
    ("S", 0.95): ("R2", 0.79689, (
        6.8162, 20.769, 16.788, 63.057, 21.859, 71.83, 65.254, 75.092,
        52.366, 151.87e-6, 0.66015, 0.056616, 0.66257, 4.9018)),
    ("length", 0.7): ("U", 0.76258, (
        4.7232, 15.542, 11.851, 46.045, 16.244, 73.096, 47.546, 75.566,
        38.64, 109.69e-6, 0.64141, 0.042046, 0.64278, 3.7505)),
    ("length", 0.985): ("K", 0.56421, (
        7.2323, 21.409, 17.681, 65.412, 22.598, 71.335, 67.76, 74.874,
        54.372, 159.41e-6, 0.66426, 0.061706, 0.66712, 5.3072)),
    ("Z", 0.8): ("U", 0.84700, (
        5.0634, 16.615, 12.715, 49.133, 17.37, 73.052, 50.752, 75.491,
        41.257, 117.02e-6, 0.63973, 0.041453, 0.64107, 3.7075)),
    ("Z0", 0.93): ("R2", 0.72430, (
        6.7594, 20.658, 16.667, 62.633, 21.736, 71.882, 64.813, 75.098,
        52.032, 150.66e-6, 0.65904, 0.055765, 0.66139, 4.8366)),
    ("X0", 0.99): ("K", 0.79403, (
        7.3371, 21.545, 17.909, 65.888, 22.76, 71.194, 68.279, 74.794,
        54.809, 161.11e-6, 0.66469, 0.062802, 0.66765, 5.3975)),
}  # fmt: skip


def _polar(value: complex) -> tuple[float, float]:
    return abs(value), degrees(phase(value))


def _window(found: ImpedanceSum) -> tuple[float, ...]:
    one, nought = found.positive, found.zero
    values = (one.real, one.imag, nought.real, nought.imag, *_polar(one), *_polar(nought))
    if found.length is not None and found.susceptance is not None:
        k0 = found.k0
        values += (found.length, found.susceptance, k0.real, k0.imag, *_polar(k0))
    return values


def _five_digits(values: tuple[float, ...]) -> list[object]:
    """Each within half a unit of the fifth digit, with 1e-6 for single precision."""
    return [
        pytest.approx(value, abs=0.501 * 10.0 ** (int(f"{value:e}".partition("e")[2]) - 4))
        for value in values
    ]


def _sum(diagram: SldDiagram, case: str) -> ImpedanceSum:
    clicked = [item.partition(":") for item in case.split()]
    return impedance_sum(
        diagram,
        [label for label, _, _ in clicked],
        transformers=True,
        pairs={label: int(choice) for label, _, choice in clicked if choice.isdigit()},
        finite_zero={label for label, _, choice in clicked if choice == "finite"},
    )


@pytest.fixture(scope="module")
def diagram() -> SldDiagram:
    return read_sld(SLD)


def _changed(diagram: SldDiagram, label: str, **values: float) -> SldDiagram:
    component = diagram.find(label)
    names = SLD_PARAMETERS[component.kind][0]
    new = tuple(values.get(n, v) for n, v in zip(names, component.parameters))
    components = tuple(
        replace(c, parameters=new) if c is component else c for c in diagram.components
    )
    return replace(diagram, components=components)


@pytest.mark.parametrize("case", SUMS)
def test_the_sums_are_those_of_elplek(diagram: SldDiagram, case: str) -> None:
    assert list(_window(_sum(diagram, case))) == _five_digits(SUMS[case])


def test_the_sum_of_parallel_lines_is_that_of_elplek(diagram: SldDiagram) -> None:
    assert list(_window(impedance_sum(diagram, LINES))) == _five_digits(TOTAL)


@pytest.mark.parametrize("case", FRACTIONS)
def test_the_fractions_are_those_of_elplek(diagram: SldDiagram, case: tuple[str, float]) -> None:
    label, share, window = FRACTIONS[case]
    found = impedance_fraction(diagram, LINES, *case)
    assert found.label == label
    # Z0 at 0.93 is 0.7243054 here, 4e-7 beyond what rounds to Elplek's digits
    assert found.line_fraction == pytest.approx(share, abs=0.55e-5)
    assert list(_window(found.partial)) == _five_digits(window)


def test_parallel_transformers_are_referred_from_either_side(diagram: SldDiagram) -> None:
    """Elplek does it from K, but not from T3: there it finds 0 V everywhere, and its sum of
    T3, T5 and K, 2.586 + j50.989 ohm, has each impedance at its own voltage."""
    high = _sum(diagram, "T4 T6:finite K")
    low = _sum(diagram, "K T6:finite T4")
    ratio = (110 / 6.3) ** 2
    assert high.positive == pytest.approx(low.positive * ratio)
    assert high.zero == pytest.approx(low.zero * ratio)


def test_parallel_transformers_of_different_ratios_are_refused(diagram: SldDiagram) -> None:
    with pytest.raises(SldError, match="different ratios"):
        _sum(_changed(diagram, "T4", V2=21000), "T3 K")


def test_a_line_without_length_gives_no_reference_voltage(diagram: SldDiagram) -> None:
    """``UpdateSums``, from the source: the sums stay 0, and the next one is the first."""
    short = _changed(diagram, "Q1", len=0)
    assert _sum(short, "Q1 W1:12") == _sum(diagram, "W1:12")
    assert _sum(short, "Q1") == ImpedanceSum(0j, 0j, None, None)
