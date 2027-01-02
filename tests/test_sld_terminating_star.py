from __future__ import annotations

import sys
import warnings
from dataclasses import replace
from math import sqrt
from pathlib import Path

import numpy as np
import pytest

from elplek.sld import SldComponent, SldDiagram, SldError, read_sld
from elplek.sld_dynamic_fault import TerminatingStarWarning, solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_initial_state import solve_sld_initial_state
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_open_line import solve_sld_open_line_fault

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_terminating_star as reference  # noqa: E402
from compare_sld_iec60909_fault import _drawn  # noqa: E402

FEEDER = {
    "Vpp": 20000, "R1": 0.04, "X1": 0.4, "R0": 0.16, "X0": 1.6, "R2": 0.06, "X2": 0.5,
    "Rg": 2, "Xg": 0,
}  # fmt: skip
X, Y = 160, 160
EARTH_FAULT = "single_line_to_ground"


def drawn(symbol: str, label: str, x: int, y: int, **parameters: float) -> SldComponent:
    return _drawn(symbol, label, (x, y), parameters)


def grounding(resistance: float, reactance: float, dx: int = 0) -> SldComponent:
    return drawn("GrImped_a", "", X + 32 + dx, Y + 8, R=resistance, X=reactance)


FAULT = drawn("Short_d", "", X, Y)
IMPEDANCE = drawn("imped_r", "Z1", X, Y, R=30, X=10)
STAR = drawn("wye_a", "", X + 32, Y)


def diagram(*components: SldComponent) -> SldDiagram:
    empty = read_sld(REFERENCE_CASES / "sld" / "lf_yd_earthed_fault.sld")
    return replace(empty, components=(drawn("feeder_d", "F1", X, Y, **FEEDER), *components))


def zero_impedance(*components: SldComponent) -> complex:
    """Of Z1 and what is behind it, from a fault at the feeder."""
    fault = solve_sld_dynamic_fault(
        diagram(FAULT, IMPEDANCE, *components), EARTH_FAULT, times=[0, 0.01]
    )
    return fault.sequence_voltages("Z1")[0][2] / fault.sequence_currents("Z1")[0][2]


def test_terminating_stars_reproduce_elplek() -> None:
    errors = reference.compare()
    assert len(errors) > 250
    assert not {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]}


def test_three_impedances_in_a_star() -> None:
    state = solve_sld_initial_state(diagram(IMPEDANCE, STAR))
    expected = 20000 / sqrt(3) / (30.04 + 10.4j)
    assert state.currents("Z1")[0] == pytest.approx(expected, rel=1e-6)
    assert abs(state.voltages("Z1", 1)[0]) < 1e-2


def test_the_star_is_a_short_circuit_without_earth() -> None:
    """The impedances have the same current as at earth, as long as no zero sequence flows."""
    earth = drawn("ground_a", "", X + 32, Y)
    star, earthed = (
        solve_sld_dynamic_fault(
            diagram(FAULT, IMPEDANCE, end), "line_to_line_ab", times=[0, 0.01]
        ).currents("Z1")[0]
        for end in (STAR, earth)
    )
    np.testing.assert_allclose(star, earthed, rtol=1e-6)


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ((5, 3), 30 + 10j + 3 * (5 + 3j)),
        ((5, -3), 30 + 10j + 3 * (5 - 3j)),
        ((-5, 3), 30 + 10j + 3 * (-5 + 3j)),
        # Elplek takes these for no impedance at all
        ((0, 0), 30 + 10j),
        ((0, -10), 30 + 10j),
    ],
)
def test_grounding_impedance(values: tuple[float, float], expected: complex) -> None:
    assert zero_impedance(STAR, grounding(*values)) == pytest.approx(expected, rel=1e-6)


def test_no_zero_sequence_without_a_grounding_impedance_at_the_neutral() -> None:
    unused = replace(grounding(5, 3), in_use=False)
    for others in ((), (unused,), (grounding(5, 3, dx=16),)):
        fault = solve_sld_dynamic_fault(
            diagram(FAULT, IMPEDANCE, STAR, *others), EARTH_FAULT, times=[0, 0.01]
        )
        assert abs(fault.sequence_currents("Z1")[0][2]) < 1e-9


def test_a_star_out_of_use_has_no_part() -> None:
    state = solve_sld_initial_state(diagram(IMPEDANCE, replace(STAR, in_use=False)))
    assert abs(state.currents("Z1")[0]) < 1e-9


def test_current_transformer_misses_the_current_of_a_star() -> None:
    for before in (False, True):
        drawing = reference.drawing(star_first=before)
        state = solve_sld_initial_state(drawing)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            current = state.currents("CT36")
        assert [w.category for w in caught] == [TerminatingStarWarning] * before
        if before:
            assert "CT36 shows a current without" in str(caught[0].message)
            assert current == (0, 0, 0)
            assert abs(state.currents("Z2")[0]) > 280
        else:
            assert current == pytest.approx(state.currents("Z1"))


def test_open_line_before_a_star() -> None:
    line = drawn("OpenLineh_a", "OL", X + 32, Y)
    fault = solve_sld_open_line_fault(
        diagram(IMPEDANCE, line, drawn("wye_a", "", X + 48, Y))
    )
    a, b, c = fault.currents("Z1")
    assert a == pytest.approx(-b, rel=1e-4)  # 2 uS at the ends of the open line
    assert abs(c) == pytest.approx(2e-6 * 20000 / sqrt(3), rel=1e-2)
    # both phases in series, with Z1 and Z2 of the feeder
    assert abs(a) == pytest.approx(20000 / abs(2 * (30 + 10j) + 0.1 + 0.9j), rel=1e-4)


def test_refused_diagrams() -> None:
    def state(*components: SldComponent):
        return solve_sld_initial_state(diagram(IMPEDANCE, *components))

    # the only way to the neutral with a wire, which is then at the bus as well
    wire = replace(drawn("wirev_a", "", X + 32, Y - 16), height=24)
    assert wire.points[1] == STAR.points[2]

    with pytest.raises(SldError, match="two terminating stars are on one bus"):
        state(STAR, drawn("wireh_a", "", X + 32, Y), drawn("wye_a", "", X + 64, Y))
    with pytest.raises(SldError, match="another component is at the neutral"):
        state(STAR, wire)
    with pytest.raises(SldError, match="Terminating Star has an earthed terminal"):
        state(STAR, drawn("ground_a", "", X + 32, Y))
    with pytest.raises(SldError, match="fault is at a terminating star"):
        solve_sld_dynamic_fault(
            diagram(IMPEDANCE, STAR, drawn("Short_d", "", X + 32, Y)), times=[0]
        )


def test_load_flow_with_a_star() -> None:
    load = drawn("Load_d", "L1", X, Y, VA=1e6, Vn=20000, pf=0.9, m=1)
    result = solve_sld_load_flow(diagram(IMPEDANCE, STAR, load))
    assert result["Z1"].currents[0] == pytest.approx(20000 / sqrt(3) / (30 + 10j), rel=1e-6)


@pytest.mark.parametrize("earthed", [True, False])
@pytest.mark.parametrize(
    "fault_type",
    ["three_phase", "line_to_line_ab", EARTH_FAULT, "double_line_to_ground_ab"],
)
def test_iec_faults_leave_the_stars_out(fault_type: str, earthed: bool) -> None:
    """``Starmat`` and ``Starzero`` give a star no current in IEC 60909 faults."""
    drawing = reference.drawing(reference.GROUNDING if earthed else None)
    without = replace(
        drawing,
        components=tuple(c for c in drawing.components if c.kind != "Terminating Star"),
    )
    with pytest.warns(TerminatingStarWarning, match="leaves out the terminating star"):
        result = solve_sld_iec_fault(drawing, fault_type)
    expected = solve_sld_iec_fault(without, fault_type)
    assert result.solution.fault.phase_currents == pytest.approx(
        expected.solution.fault.phase_currents
    )
    assert np.ravel(result["T34"]) == pytest.approx(np.ravel(expected["T34"]))
    for label in ("Z1", "Z2", "CT36"):
        assert np.abs(result[label]).max() == pytest.approx(0, abs=1e-9)


def test_a_fault_at_a_star_in_iec_60909() -> None:
    with pytest.warns(TerminatingStarWarning):
        result = solve_sld_iec_fault(diagram(FAULT, STAR), "three_phase")
    assert result.solution.fault.phase_currents == pytest.approx(
        solve_sld_iec_fault(diagram(FAULT), "three_phase").solution.fault.phase_currents
    )


def test_iec_faults_reproduce_elplek() -> None:
    import compare_sld_iec_terminating_star as iec

    errors = iec.compare()
    assert len(errors) == 60
    assert all(error <= limit for error, limit in errors.values())
