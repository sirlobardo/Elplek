"""A "Ground current trafo" at the earthing of a terminating star.

star_ground_current.sld is iec_terminating_star.sld with CT36 replaced by a wire and the
ground current trafo gct3 and the sum current transformer ST5 of
generator_zero_sequence_zero.sld moved to the earthing of the star at Z1. The values are
those of Elplek 0.9945's report (View > Report, "Ap", "abc", "Ik''") after a line-to-earth
fault, dynamic and IEC 60909; for a sum current transformer it shows the sum of the three
phases.

coordination_ground_current.sld is lf_delta_wye_earthed_generator.sld with a ground current trafo
at the earthing of G1 and the current transformer CT9 on its wire. The values are those of the
relay coordination calculator of Elplek 0.9945, from its second calculation on.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_relay_between_buses import _short_at
from elplek.sld_relay_coordination import _at, sld_fault_on_line, solve_sld_relay_coordination

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
SLD = CASES / "sld" / "star_ground_current.sld"
COORDINATION = CASES / "sld" / "coordination_ground_current.sld"


def _shown(name: str) -> dict[str, complex]:
    """The phase a currents of Elplek's report, and the sums of the sum transformers."""
    lines = (CASES / "exports" / name).read_text(encoding="utf-8").splitlines()
    found = {}
    for line in lines:
        words = line.split()
        if len(words) == 3 and words[0][:2] in ("CT", "ST"):
            found[words[0]] = complex(float(words[1]), float(words[2]))
        elif len(words) == 2 and words[0] != "Real(Ia)":
            found["fault"] = complex(float(words[0]), float(words[1]))
    return found


def _within_the_display(port: complex, shown: complex) -> bool:
    """Four or five significant digits of each part, as the report shows them."""
    return all(abs(p - s) <= max(abs(s) * 5e-4, 0.051)
               for p, s in ((port.real, shown.real), (port.imag, shown.imag)))  # fmt: skip


def test_the_dynamic_fault_gives_the_stars_current() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fault = solve_sld_dynamic_fault(read_sld(SLD), "single_line_to_ground", times=[0.0])
    shown = _shown("star_ground_current_report.txt")
    assert sorted(shown) == ["CT37", "ST5", "fault"]
    assert _within_the_display(fault.fault_currents[0][0], shown["fault"])
    assert _within_the_display(fault.currents("CT37", 0)[0][0], shown["CT37"])
    # 3I0 of the star, which is only a small part of the fault's
    assert _within_the_display(sum(fault.currents("ST5", 0)[0]), shown["ST5"])


@pytest.mark.parametrize(
    "kind", ["three_phase", "line_to_line_ab", "single_line_to_ground", "double_line_to_ground_ab"]
)
def test_the_coordination_calculator_has_the_currents_of_the_fault(kind: str) -> None:
    """No machine is in the diagram. The calculator takes the voltage before the fault between
    those at the ends of the line, which leaves a small difference."""
    diagram = read_sld(SLD)
    place, line = next((i, c) for i, c in enumerate(diagram.components) if c.label == "M2")
    short = next(i for i, c in enumerate(diagram.components) if c.kind == "Short Circuit")
    diagram = _short_at(diagram, short, line.points[2])  # the middle of the first line
    found = sld_fault_on_line(diagram, "CT37", "ST5", 0.3, kind)
    fault = solve_sld_dynamic_fault(_at(diagram, place, 0.3), kind, times=[0.0])
    for label, currents in (("CT37", found.reference), ("ST5", found.measurement)):
        expected = fault.currents(label)[0]
        assert currents == pytest.approx(expected, rel=4e-3, abs=0.02)
    # the wire at the earthing has a current in the faults to earth only
    assert (max(map(abs, found.measurement)) > 10) == ("ground" in kind)


@pytest.mark.parametrize(
    ("kind", "current", "setting", "position", "shown"),
    [
        ("single_line_to_ground", "largest", 3000, 0.490, 976.567),
        ("single_line_to_ground", "largest", 4000, 0.331, 1324.08),
        ("single_line_to_ground", "positive", 3000, 0.068, 875.082),
        ("single_line_to_ground", "negative", 3000, 0.065, 889.755),
        ("double_line_to_ground_ab", "largest", 3000, 0.698, 888.314),
        ("double_line_to_ground_ab", "largest", 4000, 0.461, 1187.53),
        ("double_line_to_ground_ab", "positive", 3000, 0.370, 859.534),
        ("double_line_to_ground_ab", "negative", 3000, 0.112, 889.751),
        ("double_line_to_ground_ab", "zero", 3000, 0.357, 1330.12),
    ],
)
def test_the_coordination_calculator_agrees_with_elplek(
    kind: str, current: str, setting: float, position: float, shown: float
) -> None:
    diagram = read_sld(COORDINATION)
    found = solve_sld_relay_coordination(diagram, "CT3", "CT9", setting, kind, current=current)
    assert found.position == pytest.approx(position, abs=6e-4)
    assert found.measured_current == pytest.approx(shown, rel=1.5e-4)


@pytest.mark.parametrize("kind", ["three_phase", "line_to_line_ab"])
def test_the_wire_measures_nothing_in_a_fault_without_earth(kind: str) -> None:
    found = solve_sld_relay_coordination(
        read_sld(COORDINATION), "CT3", "CT9", 3000, kind, current="largest"
    )
    assert found.position is None
    assert found.measured_current == 0


def test_the_iec_60909_fault_leaves_the_star_out() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fault = solve_sld_iec_fault(read_sld(SLD), "single_line_to_ground")
    shown = _shown("star_ground_current_iec_report.txt")
    assert _within_the_display(fault["CT37"][0][0], shown["CT37"])
    assert shown["ST5"] == 0
    assert fault["ST5"][0] == (0, 0, 0)
