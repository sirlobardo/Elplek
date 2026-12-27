from __future__ import annotations

import sys
from cmath import phase
from math import degrees
from pathlib import Path

import pytest

from elplek.impedance_sum import ImpedanceSum, impedance_fraction, impedance_sum

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_beispiel as beispiel  # noqa: E402
import compare_sld_iec60909_ex3 as ex3  # noqa: E402


def _shown(value: float) -> float:
    """Five significant digits, as Elplek's ``EngFormat5``."""
    return float(f"{value:.5g}")


def _polar(value: complex) -> tuple[float, float]:
    return _shown(abs(value)), _shown(degrees(phase(value)))


def _window(result: ImpedanceSum) -> tuple[float, ...]:
    """R, X, R0, X0, |Z|, its angle, |Z0| and its angle, as the window shows them."""
    return (
        _shown(result.positive.real), _shown(result.positive.imag),
        _shown(result.zero.real), _shown(result.zero.imag),
        *_polar(result.positive), *_polar(result.zero),
    )  # fmt: skip


# Elplek 0.995, beispiel.sld, the components clicked in this order with "Σ+" down.
LINES = {
    ("TL1",): (
        (0.06077, 0.23777, 0.0826, 0.94341, 0.24541, 75.663, 0.94702, 84.996),
        (1.6679e-6, 0.59, 0.93593, 0.2086, 0.9589, 12.565),
    ),
    ("TL1", "TL7", "TL3"): (
        (0.22206, 0.85806, 0.31321, 3.1664, 0.88633, 75.491, 3.1819, 84.351),
        (5.9932e-6, 2.12, 0.84904, 0.18432, 0.86882, 12.248),
    ),
}
TRANSFORMERS = {
    ("T1",): (1.21, 21.75, 1.21, 21.75, 21.784, 86.816, 21.784, 86.816),
    ("T1", "TL1"): (1.9062, 24.474, 2.1562, 32.557, 24.548, 85.546, 32.629, 86.211),
    ("T1", "TL1", "TL10"): (3.1249, 31.528, 3.7259, 59.5, 31.682, 84.34, 59.616, 86.417),
    ("T1", "T2"): (1.21, 118.55, 11.456e6, 11.456e6, 118.56, 89.415, 16.201e6, 45.0),
}
# The tab "Analyze" after TL1, TL7 and TL3: the line, its part, and the window's values.
FRACTIONS = {
    ("R", 0.5): (
        "TL3", 0.07072,
        (0.11103, 0.42364, 0.15152, 1.6573, 0.43795, 75.314, 1.6642, 84.776),
        (2.9458e-6, 1.042, 0.9161, 0.20824, 0.93947, 12.806),
    ),
    ("Z", 0.5): (
        "TL3", 0.08153,
        (0.11232, 0.42869, 0.1534, 1.6748, 0.44316, 75.318, 1.6819, 84.767),
        (2.9813e-6, 1.0546, 0.91454, 0.20768, 0.93782, 12.794),
    ),
    ("X0", 0.3): (
        "TL7", 0.01089,
        (0.061225, 0.23943, 0.083216, 0.94993, 0.24714, 75.656, 0.95357, 84.994),
        (1.6793e-6, 0.59403, 0.93578, 0.20867, 0.95876, 12.571),
    ),
}  # fmt: skip


def _lines_window(result: ImpedanceSum) -> tuple[float, ...]:
    assert result.susceptance is not None and result.length is not None
    return (
        _shown(result.susceptance), _shown(result.length), _shown(result.k0.real),
        _shown(result.k0.imag), *_polar(result.k0),
    )  # fmt: skip


@pytest.mark.parametrize("labels", LINES)
def test_lines_reproduce_elplek(labels: tuple[str, ...]) -> None:
    result = impedance_sum(beispiel.diagram(), labels)
    assert (_window(result), _lines_window(result)) == LINES[labels]


@pytest.mark.parametrize("labels", TRANSFORMERS)
def test_lines_and_transformers_reproduce_elplek(labels: tuple[str, ...]) -> None:
    """T2's zero sequence is infinite here, Elplek's other choice for a Y-D transformer.

    T2 and TL10 are at B6, which line capacitance would lift by 0.025 % in this network;
    Elplek leaves the capacitance out, and its sums show the nominal ratio 220/65.
    """
    result = impedance_sum(beispiel.diagram(), labels, transformers=True)
    assert _window(result) == TRANSFORMERS[labels]
    assert result.susceptance is None and result.length is None


def test_the_given_zero_sequence_of_a_y_d_transformer() -> None:
    result = impedance_sum(beispiel.diagram(), ["T1", "T2"], transformers=True, finite_zero={"T2"})
    assert _window(result) == (1.21, 118.55, 1.21, 118.55, 118.56, 89.415, 118.56, 89.415)


@pytest.mark.parametrize("case", FRACTIONS)
def test_fractions_reproduce_elplek(case: tuple[str, float]) -> None:
    label, share, window, lines = FRACTIONS[case]
    found = impedance_fraction(beispiel.diagram(), ["TL1", "TL7", "TL3"], *case)
    assert (found.label, round(found.line_fraction, 5)) == (label, share)
    assert (_window(found.partial), _lines_window(found.partial)) == (window, lines)


def test_three_winding_pairs() -> None:
    """The formulas of ``PutComp`` for ex3's transformer; test_impedance_sum_loops has Elplek's."""
    diagram = ex3.diagram()
    unit = next(c for c in diagram.components if c.kind == "Three-winding transformer")
    for pair, reactance in ((12, "X1"), (13, "X3"), (23, "X2")):
        first, second = (int(digit) for digit in str(pair))
        found = impedance_sum(diagram, [unit.label], transformers=True, pairs={unit.label: pair})
        ratio = unit[f"V{first}"] ** 2 / unit[f"V{second}"] ** 2
        resistance = unit[f"R{first}"] + unit[f"R{second}"] * ratio
        assert found.positive == pytest.approx(complex(resistance, unit[reactance]))
        if pair == 12 or unit["type"] != 2:
            assert found.zero == pytest.approx(unit[f"Z0_{pair}"] * found.positive)
        else:
            assert found.zero == complex(1e6, 1e6)


def test_copy_and_k0() -> None:
    result = impedance_sum(beispiel.diagram(), ["TL1", "TL7"])
    copied = result.line_parameters()
    assert copied["len"] == pytest.approx(0.96)
    assert copied["R"] * copied["len"] == pytest.approx(result.positive.real)
    assert ImpedanceSum(1j, 2j, 0.0, 0.0).k0 == 0
    with pytest.raises(ValueError, match="lines only"):
        ImpedanceSum(1j, 2j, None, None).line_parameters()


def test_wrong_values() -> None:
    diagram = beispiel.diagram()
    with pytest.raises(ValueError, match="only once"):
        impedance_sum(diagram, ["TL1", "TL1"])
    with pytest.raises(ValueError, match="without transformers"):
        impedance_sum(diagram, ["T1"])
    with pytest.raises(ValueError, match="cannot be added"):
        impedance_sum(diagram, ["B1"], transformers=True)
    with pytest.raises(ValueError, match="three-winding"):
        impedance_sum(diagram, ["T1"], transformers=True, pairs={"T1": 13})
    with pytest.raises(ValueError, match="Y-D"):
        impedance_sum(diagram, ["T1"], transformers=True, finite_zero={"T1"})
    with pytest.raises(ValueError, match="quantity"):
        impedance_fraction(diagram, ["TL1"], "Q", 0.5)
    with pytest.raises(ValueError, match="yellow"):
        impedance_fraction(diagram, ["TL1"], "R", 1.5)
