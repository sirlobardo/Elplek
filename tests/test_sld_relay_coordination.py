from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import pytest

from elplek.sld import SldDiagram, SldError
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_symbols import SLD_PARAMETERS
from elplek.sld_relay_coordination import (
    _at,
    _fault_line,
    _seen,
    _two_decimals_at_most,
    _without_saliency,
    sld_fault_on_line,
    sld_relay_coordination_fault_impedance,
    solve_sld_relay_coordination,
)

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_beispiel as beispiel  # noqa: E402


@pytest.fixture(scope="module")
def on_tl1() -> SldDiagram:
    """``beispiel.sld`` with its short circuit moved to the middle of TL1, (384, 192)."""
    diagram = beispiel.diagram()
    components = list(diagram.components)
    place = next(i for i, c in enumerate(components) if c.kind == "Short Circuit")
    short = components[place]
    x, y = short.points[0]
    components[place] = dataclasses.replace(
        short, left=short.left + 384 - x, top=short.top + 192 - y
    )
    return dataclasses.replace(diagram, components=tuple(components))


def test_the_short_circuit_must_be_at_the_middle_of_a_line(on_tl1: SldDiagram) -> None:
    with pytest.raises(SldError):
        _fault_line(beispiel.diagram())
    place = _fault_line(on_tl1)[1]
    assert on_tl1.components[place].label == "TL1"


@pytest.mark.parametrize(
    "fault_type", ["three_phase", "line_to_line_ab", "single_line_to_ground",
                   "double_line_to_ground_ab"],
)  # fmt: skip
def test_fault_at_the_drawn_place_is_the_dynamic_fault(
    on_tl1: SldDiagram, fault_type: str
) -> None:
    """With s1 = 0.5 the superposition is the dynamic fault at t = 0."""
    fault = sld_fault_on_line(on_tl1, "CT7", "CT8", 0.5, fault_type)
    moved = _at(on_tl1, _fault_line(on_tl1)[1], 0.5)
    dynamic = solve_sld_dynamic_fault(moved, fault_type, times=[0.0])
    for label, currents in (("CT7", fault.reference), ("CT8", fault.measurement)):
        expected = dynamic.currents(label)[0]
        assert [abs(c) for c in currents] == pytest.approx(
            [abs(c) for c in expected], abs=0.5
        )


# Elplek 0.995's window "Coordination of relays" with the diagram above: CT8 the relay
# whose parameters are calculated, CT7 the coordinated one with the setting, "calculate 2".
# Relative fault position (three decimals shown) and the current at CT8.
ELPLEK = [
    ("three_phase", "phase_a", 2500.0, 0.450, 695.211),
    ("line_to_line_ab", "phase_a", 2500.0, 0.558, 780.146),
    ("line_to_line_ab", "positive", 1200.0, 0.446, 354.594),
    ("line_to_line_ab", "negative", 1200.0, 0.401, 293.052),
    ("line_to_line_ab", "largest", 1200.0, 0.160, 127.108),
    ("single_line_to_ground", "zero", 150.0, 0.655, 72.8992),
    ("single_line_to_ground", "phase_a", 120.0, 0.770, 95.0063),
    ("double_line_to_ground_ab", "phase_a", 1200.0, 0.174, 150.724),
    ("double_line_to_ground_ab", "zero", 80.0, 0.679, 38.8064),
]


@pytest.mark.parametrize(("fault_type", "current", "setting", "position", "measured"), ELPLEK)
def test_position_and_measured_current_agree_with_elplek(
    on_tl1: SldDiagram,
    fault_type: str,
    current: str,
    setting: float,
    position: float,
    measured: float,
) -> None:
    """The positions agree to the three decimals shown, but the three-phase one, 0.4492
    against 0.450; the measured currents within 7e-4. Elplek calculated the three-phase case
    with TL1's s1 at 0, as in the file; see the next test."""
    result = solve_sld_relay_coordination(
        on_tl1, "CT7", "CT8", setting, fault_type, current=current
    )
    assert result.converged and result.message == ""
    assert result.reference_current == pytest.approx(setting, abs=1.0)
    assert result.position == pytest.approx(position, abs=1e-3)
    assert result.measured_current == pytest.approx(measured, rel=1e-3)
    assert result.reversed


def test_three_phase_from_s1_near_the_result_agrees_with_elplek(on_tl1: SldDiagram) -> None:
    """Elplek 0.995, the same case with TL1's s1 at 0.45 before "calculate 2": 0.449 and
    694.739 A at CT8, and s1 left at 0.449146. From s1 = 0 it gives 0.450 and 695.211 A
    (`ELPLEK`): its result depends on where the middle point was, the port's does not."""
    result = solve_sld_relay_coordination(on_tl1, "CT7", "CT8", 2500.0)
    assert result.position == pytest.approx(0.449146, abs=1e-5)
    assert result.measured_current == pytest.approx(694.739, rel=5e-5)


def test_too_large_setting_is_reported_as_elplek_does(on_tl1: SldDiagram) -> None:
    result = solve_sld_relay_coordination(
        on_tl1, "CT7", "CT8", 2500.0, "line_to_line_ab", current="positive"
    )
    assert result.position is None and not result.converged
    assert result.message == "current setting too large"


def test_unknown_current_is_refused(on_tl1: SldDiagram) -> None:
    with pytest.raises(ValueError):
        solve_sld_relay_coordination(on_tl1, "CT7", "CT8", 100.0, current="phase_b")


@pytest.mark.parametrize("fault_type", ["three_phase", "line_to_line_ab"])
def test_multi_z_brings_the_reference_current_to_the_setting(
    on_tl1: SldDiagram, fault_type: str
) -> None:
    """Below every current on the line, the zone has no end; "multi Z" finds the fault
    impedance, a multiple of TL1's, that gives the setting at the line's end."""
    assert (
        solve_sld_relay_coordination(on_tl1, "CT7", "CT8", 100.0, fault_type).message
        == "End of zone not found (Ikz > Isz)"
    )
    result = sld_relay_coordination_fault_impedance(on_tl1, "CT7", "CT8", 100.0, fault_type)
    line = on_tl1.find("TL1")
    assert result.position == pytest.approx(0.001)
    assert result.multiplier is not None and result.fault_impedance is not None
    assert result.fault_impedance == pytest.approx(
        result.multiplier * complex(line["R"], line["X"]) * line["len"], rel=1e-6
    )
    assert result.reference_current == pytest.approx(100.0, abs=0.01)
    fault = sld_fault_on_line(
        on_tl1, "CT7", "CT8", result.position, fault_type,
        fault_impedance=result.fault_impedance,
    )  # fmt: skip
    seen = _seen(fault.measurement, fault_type, "positive")
    assert seen == pytest.approx(result.measured_current, rel=1e-5)
    real, imaginary = result.text.removeprefix("Z = ").split(" + j ")
    assert float(real) == pytest.approx(result.fault_impedance.real, abs=0.01)
    assert float(imaginary) == pytest.approx(result.fault_impedance.imag, abs=0.01)


def test_multi_z_needs_a_zone_without_end(on_tl1: SldDiagram) -> None:
    with pytest.raises(SldError, match="multi Z"):
        sld_relay_coordination_fault_impedance(on_tl1, "CT7", "CT8", 2500.0, "line_to_line_ab")


def test_two_decimals_at_most() -> None:
    assert _two_decimals_at_most(1.557) == "1.55"
    assert _two_decimals_at_most(6.0) == "6"
    assert _two_decimals_at_most(0.1) == "0.10"


def test_multi_z_three_phase_agrees_with_elplek(on_tl1: SldDiagram) -> None:
    """Elplek 0.995 shows "Z = 1.55 + j 6.08" and 26.3736 A at CT8. The line to earth
    faults differ from Elplek (SOURCE_MAP.md)."""
    result = sld_relay_coordination_fault_impedance(on_tl1, "CT7", "CT8", 100.0)
    assert result.fault_impedance == pytest.approx(1.555 + 6.085j, abs=0.01)
    assert result.measured_current == pytest.approx(26.3736, rel=5e-4)


def test_multi_z_line_to_line_agrees_with_elplek_from_s1_0(on_tl1: SldDiagram) -> None:
    """Elplek 0.995 with TL1's s1 at 0 before "calculate 2" (and "End of zone not found"):
    "Z = 1.09 + j 4.28" and 26.076 A at CT8. With s1 left at 0.999 by an earlier search it
    shows "Z = 1.10 + j 4.33" and 25.2893 A: its result depends on where the middle point
    was, the port's does not."""
    result = sld_relay_coordination_fault_impedance(
        on_tl1, "CT7", "CT8", 100.0, "line_to_line_ab", current="positive"
    )
    assert result.text == "Z = 1.09 + j 4.28"
    assert result.measured_current == pytest.approx(26.076, rel=1e-3)


def test_zero_sequence_near_the_end_of_the_line(on_tl1: SldDiagram) -> None:
    """Elplek's "Z012" shows Z0 = 3.2972 + j109.42 ohm with the short at 0.033 of TL1 and
    2.6726 + j106.89 ohm at 0.001: its single precision there (SOURCE_MAP.md). The port's
    Z0 moves by less than 0.1 ohm and is within 0.2 % of Elplek's at 0.033."""
    from elplek.sld_sequence_impedances import solve_sld_sequence_impedances

    line = next(i for i, c in enumerate(on_tl1.components) if c.label == "TL1")
    near = solve_sld_sequence_impedances(_at(on_tl1, line, 0.001)).zero
    farther = solve_sld_sequence_impedances(_at(on_tl1, line, 0.033))
    assert abs(farther.zero - near) < 0.1
    assert farther.zero == pytest.approx(3.2972 + 109.42j, rel=2e-3)
    assert farther.positive == pytest.approx(0.1269 + 1.9773j, abs=1e-4)


def _elpleks_zero_sequence(diagram: SldDiagram, position: float, rng) -> complex:
    """Z0 at the short circuit on TL1 at ``position``, the zero sequence matrix made as
    `Trlinzero` makes it: the positive sequence entry of each section of TL1, rounded to
    single precision, plus (Y0 - Y1)/s, also rounded; then solved in single precision. The
    positive sequence entries are given a relative error up to 6e-8 drawn from ``rng``, for
    the rounding of the other admittances that Elplek adds to them before."""
    import numpy as np

    from elplek.elplek_load_flow import elplek_nominal_load_admittance
    from elplek.sld import connect_sld
    from elplek.sld_load_flow import sld_load_flow_network
    from elplek.sld_sequence_impedances import _SubtransientNetworks

    short, line, _ = _fault_line(diagram)
    moved = _at(diagram, line, position)
    data = sld_load_flow_network(moved, generator_powers=False)
    loads = [elplek_nominal_load_admittance(load) for load in data.loads]
    networks = _SubtransientNetworks.build(data, data.taps, loads)
    nodes = connect_sld(moved)
    up, down = (networks.row(bus) for bus in nodes[line][:2])
    middle = networks.row(nodes[short][0])
    tl1 = moved.components[line]
    names = SLD_PARAMETERS[tl1.kind][0]
    length, r, x, r0, x0 = (tl1.parameters[names.index(n)] for n in ("len", "R", "X", "R0", "X0"))
    change = 1 / (length * complex(r0, x0)) - 1 / (length * complex(r, x))
    s = float(np.float32(position))
    matrix = networks.zero.astype(complex)
    for (i, j), section in (((up, middle), change / s), ((middle, down), change / (1 - s))):
        for k, m, sign in ((i, i, 1), (j, j, 1), (i, j, -1), (j, i, -1)):
            positive = (matrix[k, m] - sign * section) * (1 + rng.uniform(-6e-8, 6e-8))
            added = np.complex64(positive) + np.complex64(sign * section)
            matrix[k, m] = complex(added)
    injected = np.zeros(len(matrix), np.complex64)
    injected[middle] = 1
    return complex(np.linalg.solve(matrix.astype(np.complex64), injected)[middle])


def test_zero_sequence_near_the_end_of_the_line_in_elpleks_single_precision(
    on_tl1: SldDiagram,
) -> None:
    """Made as Elplek makes it, Z0 at 0.001 of TL1 is not determined to some ohms: the
    first section's positive sequence entry, about 4000 S, keeps its rounding error after
    (Y0 - Y1)/s takes it to about 1000 S, beside an earthing of about 0.009 S. Elplek's
    "Z012" there, |Z0| = 106.92 ohm, is within the spread; at 0.033 the spread is small.
    The rounding of each entry is not known, so this does not give Elplek's value."""
    import numpy as np

    rng = np.random.default_rng(1)
    near = [abs(_elpleks_zero_sequence(on_tl1, 0.001, rng)) for _ in range(12)]
    farther = [abs(_elpleks_zero_sequence(on_tl1, 0.033, rng)) for _ in range(12)]
    assert max(near) - min(near) > 5
    assert min(near) < abs(2.6726 + 106.89j) < max(near)
    assert max(farther) - min(farther) < 0.5


MUTUAL = REFERENCE_CASES / "sld" / "relay_coordination_mutual.sld"


@pytest.fixture(scope="module")
def on_m2() -> SldDiagram:
    """The coupled lines M2 of ``compare_sld_mutual_fault.py``, the short at the middle of
    line 2, CT36 and CT37 at the ends of line 1."""
    from elplek.sld import read_sld

    return read_sld(MUTUAL)


def test_the_fault_may_be_on_a_line_of_a_mutual_impedance(on_m2: SldDiagram) -> None:
    import compare_sld_mutual_fault as mutual

    def kept(components):  # a wire keeps no label in the file
        return [(c.kind, c.label, c.parameters, c.points) for c in components if c.kind != "wire"]

    assert kept(on_m2.components) == kept(mutual.drawing(mutual.MIDDLE[1]).components)
    short, place, index = _fault_line(on_m2)
    assert (on_m2.components[place].label, index) == ("M2", 1)
    moved = _at(on_m2, place, 0.25).components[place]
    assert float(moved["p90"]) == 0.25  # the middle points of all lines


@pytest.mark.parametrize("fault_type", ["three_phase", "single_line_to_ground"])
def test_fault_on_a_coupled_line_is_the_dynamic_fault(
    on_m2: SldDiagram, fault_type: str
) -> None:
    """At the drawn s = 0.3; the asynchronous motor Asm7 makes the two differ by 0.1 %. The
    superposition has the generator G9 without its Xq" of 9.5 ohm beside X" = 8 ohm."""
    fault = sld_fault_on_line(on_m2, "CT36", "CT37", 0.3, fault_type)
    dynamic = solve_sld_dynamic_fault(_without_saliency(on_m2), fault_type, times=[0.0])
    for label, currents in (("CT36", fault.reference), ("CT37", fault.measurement)):
        expected = dynamic.currents(label)[0]
        assert [abs(c) for c in currents] == pytest.approx(
            [abs(c) for c in expected], rel=2e-3
        )


def test_multi_z_takes_the_impedance_of_the_faulted_line(on_m2: SldDiagram) -> None:
    """Line 2 of M2 is 6 km of 0.15 + j0.4 ohm/km."""
    search = sld_relay_coordination_fault_impedance(on_m2, "CT36", "CT37", 700.0)
    assert search.fault_impedance == pytest.approx(
        search.multiplier * complex(0.9, 2.4), rel=1e-6
    )
    assert search.reference_current == pytest.approx(700.0, abs=1.0)


# Elplek 0.995 with relay_coordination_mutual.sld open: CT37 the relay whose parameters are
# calculated, CT36 the coordinated one with the setting, "calculate 2".
ELPLEK_MUTUAL = [
    ("line_to_line_ab", "positive", 600.0, 0.666, 582.459),
    ("single_line_to_ground", "zero", 600.0, 0.217, 514.576),
    ("double_line_to_ground_ab", "zero", 300.0, 0.109, 231.236),
    ("double_line_to_ground_ab", "zero", 700.0, 0.445, 639.43),
]


@pytest.mark.parametrize(
    ("fault_type", "current", "setting", "position", "measured"), ELPLEK_MUTUAL
)
def test_coupled_lines_agree_with_elplek(
    on_m2: SldDiagram,
    fault_type: str,
    current: str,
    setting: float,
    position: float,
    measured: float,
) -> None:
    result = solve_sld_relay_coordination(
        on_m2, "CT36", "CT37", setting, fault_type, current=current
    )
    assert result.converged and result.reversed
    assert result.position == pytest.approx(position, abs=1e-3)
    assert result.measured_current == pytest.approx(measured, rel=1e-5)


def test_three_phase_on_coupled_lines_differs_from_elplek(on_m2: SldDiagram) -> None:
    """Elplek: 0.571 and 994.658 A at 1000 A, 0.448 and 712.184 A at 720 A, "End of zone
    not found" and "multi Z" Z = 0.01 + j 0.03, 708.314 A at 700 A. Elplek mixes two
    positions of the line's middle point, see the next test and SOURCE_MAP.md."""
    result = solve_sld_relay_coordination(on_m2, "CT36", "CT37", 1000.0)
    assert result.position == pytest.approx(0.571, abs=4e-3)
    assert result.measured_current == pytest.approx(994.658, rel=5e-4)
    assert solve_sld_relay_coordination(on_m2, "CT36", "CT37", 720.0).message == (
        "End of zone not found (Ikz > Isz)"
    )
    search = sld_relay_coordination_fault_impedance(on_m2, "CT36", "CT37", 700.0)
    assert search.text == "Z = 0.02 + j 0.06"


def _elpleks_prefault_state(monkeypatch, diagram: SldDiagram, kept: float) -> None:
    """Elplek's three-phase fault adds to the fault the state before it, solved with the
    middle point at ``kept``, and then takes the current into line 1 through its
    capacitance with the middle point where the fault is (``SolveNet``, ``MutualRes``):
    0.5 len B s V at the upstream end, 0.5 len B (1 - s) V at the downstream one."""
    import elplek.sld_relay_coordination as coordination
    from elplek.sld_initial_state import solve_sld_initial_state

    mutual = diagram.find("M2")
    names = SLD_PARAMETERS[mutual.kind][0]
    length, susceptance = (mutual.parameters[names.index(p)] for p in ("p91", "p96"))
    state = solve_sld_initial_state(diagram)
    upstream, downstream = (state.voltages("M2", end)[0] for end in (0, 1))
    solve = coordination._Faults.solve

    def solved(self, diagram, short, voltage, position):
        fault = solve(self, diagram, short, voltage, position)
        charging = 0.5j * length * susceptance * (position - kept)
        return dataclasses.replace(
            fault,
            reference=_balanced_added(fault.reference, -charging * upstream),
            measurement=_balanced_added(fault.measurement, charging * downstream),
        )

    monkeypatch.setattr(coordination._Faults, "solve", solved)


def _balanced_added(currents, current: complex):
    a = complex(-0.5, 3**0.5 / 2)
    return tuple(c + current * a**k for c, k in zip(currents, (0, 2, 1), strict=True))


@pytest.mark.parametrize(
    ("kept", "setting", "position", "measured"),
    [
        (0.3, 1000.0, 0.571, 994.658),  # as drawn
        (0.999, 720.0, 0.448, 712.184),  # where a search without a solution ends
        (0.4, 730.0, 0.459, 722.396),  # fits from 0.34 to 0.43
    ],
)  # fmt: skip
def test_three_phase_on_coupled_lines_as_elplek_with_its_state_before_the_fault(
    monkeypatch, on_m2: SldDiagram, kept: float, setting: float, position: float,
    measured: float,
) -> None:
    """With the middle point where the previous calculation left it (``CalcButClick`` does
    not put it back), Elplek's results follow. The order in which Elplek's cases were
    calculated was not recorded, so ``kept`` is inferred."""
    _elpleks_prefault_state(monkeypatch, on_m2, kept)
    result = solve_sld_relay_coordination(on_m2, "CT36", "CT37", setting)
    assert result.position == pytest.approx(position, abs=1e-3)
    assert result.measured_current == pytest.approx(measured, rel=5e-5)


def test_multi_z_on_coupled_lines_as_elplek_with_its_state_before_the_fault(
    monkeypatch, on_m2: SldDiagram
) -> None:
    """"multi Z" keeps the state before the fault of the search before it; with the middle
    point at 0.45 to 0.57 there Elplek's result follows."""
    _elpleks_prefault_state(monkeypatch, on_m2, 0.5)
    assert solve_sld_relay_coordination(on_m2, "CT36", "CT37", 700.0).message == (
        "End of zone not found (Ikz > Isz)"
    )
    search = sld_relay_coordination_fault_impedance(on_m2, "CT36", "CT37", 700.0)
    assert search.text == "Z = 0.01 + j 0.03"
    assert search.measured_current == pytest.approx(708.314, rel=2e-4)
