from __future__ import annotations

import sys
from dataclasses import replace
from math import sqrt
from pathlib import Path

import numpy as np
import pytest

from elplek.sld import SldComponent, SldDiagram, SldError, read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_initial_state import solve_sld_initial_state
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_open_line import solve_sld_open_line_fault

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_open_line as reference  # noqa: E402
from compare_sld_iec60909_fault import _changed, _drawn, _wire  # noqa: E402
from compare_sld_unsymmetrical_load import U1  # noqa: E402

A = complex(-0.5, sqrt(3) / 2)
FEEDER = {
    "Vpp": 20000, "R1": 0.04, "X1": 0.4, "R0": 0.16, "X0": 1.6, "R2": 0.06, "X2": 0.5,
    "Rg": 2, "Xg": 0,
}  # fmt: skip
X, Y = 160, 160


def drawn(symbol: str, label: str, x: int, y: int, **parameters: float) -> SldComponent:
    return _drawn(symbol, label, (x, y), parameters)


def diagram(*components: SldComponent, **feeder: float) -> SldDiagram:
    empty = read_sld(REFERENCE_CASES / "sld" / "lf_yd_earthed_fault.sld")
    source = drawn("feeder_d", "F1", X, Y, **FEEDER | feeder)
    return replace(empty, components=(source, *components))


LINE = drawn("OpenLineh_a", "OL", X, Y)
LOAD = drawn("Load_d", "L1", X + 16, Y, VA=4e6, Vn=20000, pf=0.8, m=1)
LOADED = diagram(LINE, LOAD)


def test_open_lines_reproduce_elplek() -> None:
    errors = reference.compare()
    assert len(errors) > 200
    assert not {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]}


@pytest.mark.parametrize("name", reference.CASES)
def test_conditions_at_the_open_line(name: str) -> None:
    case = reference.CASES[name]
    fault = solve_sld_open_line_fault(case.diagram, case.open_lines)
    assert fault.open_lines == case.open_lines
    closed = 3 - case.open_lines
    currents = fault.currents("OL")
    first, second = fault.voltages("OL"), fault.voltages("OL", 1)
    np.testing.assert_allclose(currents[closed:], 0, atol=1e-9)
    if "end at earth" in name:
        # 1 ohm from the second end or -1 ohm from the first one
        size = np.abs(currents[:closed])
        np.testing.assert_allclose(np.abs(np.add(first, second))[:closed], size, rtol=1e-9)
        return
    np.testing.assert_allclose(first[:closed], second[:closed], rtol=1e-9)
    assert min(abs(u - v) for u, v in zip(first[closed:], second[closed:], strict=True)) > 100
    np.testing.assert_allclose(fault.currents("OL", 1), currents)


def test_one_open_line_before_a_load() -> None:
    """The load has no earth, so one current flows in phases a and b."""
    fault = solve_sld_open_line_fault(LOADED)
    a, b, c = fault.currents("OL")
    assert a == pytest.approx(-b, rel=1e-3)
    assert c == pytest.approx(0, abs=1e-9)
    v = fault.voltages("L1")
    assert v[2] == pytest.approx((v[0] + v[1]) / 2, rel=1e-3)
    feeder = 2 * 0.04 + 0.02 + 1j * 0.9  # Z1 + Z2
    load = 20000**2 / 4e6 * (0.8 + 0.6j)
    source = 20000 / sqrt(3) * (1 - A**2)
    size = abs(source / (feeder + 2 * load))
    assert abs(a) == pytest.approx(size, rel=1e-3)


def test_two_open_lines_before_a_load() -> None:
    """Only the conductance to earth of the second end takes a current."""
    fault = solve_sld_open_line_fault(LOADED, 2)
    a, b, c = fault.voltages("L1")
    assert b == pytest.approx(a, rel=1e-3)
    assert c == pytest.approx(a, rel=1e-3)
    # the currents of the conductances of -2 uS at the second end
    assert fault.currents("OL")[0] == pytest.approx(-2e-6 * (a + b + c), rel=1e-6)


def test_first_end_has_the_opposite_conductance() -> None:
    fault = solve_sld_open_line_fault(diagram(LINE), 2)
    into_network = -2e-6 * np.array(fault.voltages("OL", 1))
    np.testing.assert_allclose(sum(fault.currents("OL")), into_network.sum(), rtol=1e-6)
    feeder = sum(fault.currents("F1")) - sum(fault.currents("OL"))
    assert feeder == pytest.approx(2e-6 * sum(fault.voltages("OL")), rel=1e-6)


def test_feeder_has_at_least_a_milliohm() -> None:
    zero = {"R1": 0, "X1": 0, "R2": 0, "X2": 0}
    small = {"R1": 0.0005, "X1": 0.0008, "R2": 0, "X2": 0.0009}
    limit = {"R1": 0.001, "X1": 0, "R2": 0.001, "X2": 0}
    expected = solve_sld_open_line_fault(diagram(LINE, LOAD, **limit)).currents("L1")
    for parameters in (zero, small):
        fault = solve_sld_open_line_fault(diagram(LINE, LOAD, **parameters))
        assert fault.currents("L1") == expected
    above = solve_sld_open_line_fault(diagram(LINE, LOAD, **limit | {"R1": 0, "X1": 0.0011}))
    assert above.currents("L1") != expected
    only_one = solve_sld_open_line_fault(diagram(LINE, LOAD, R2=0, X2=0))
    given = solve_sld_open_line_fault(diagram(LINE, LOAD, R2=0.001, X2=0))
    assert only_one.currents("L1") == given.currents("L1")


def test_exactly_one_open_line() -> None:
    with pytest.raises(SldError, match="has 0 open line faults"):
        solve_sld_open_line_fault(diagram(LOAD))
    with pytest.raises(SldError, match="has 0 open line faults"):
        solve_sld_open_line_fault(diagram(replace(LINE, in_use=False)))
    other = drawn("OpenLineh_a", "O2", X + 16, Y)
    with pytest.raises(SldError, match="has 2 open line faults"):
        solve_sld_open_line_fault(diagram(LINE, other))
    with pytest.raises(ValueError, match="1 or 2"):
        solve_sld_open_line_fault(LOADED, 3)


def test_refused_diagrams() -> None:
    both = drawn("wireh_a", "B1", X, Y)
    with pytest.raises(SldError, match="same bus"):
        solve_sld_open_line_fault(diagram(LINE, both))
    with pytest.raises(NotImplementedError, match="Unsymmetrical load U1"):
        solve_sld_open_line_fault(diagram(LINE, U1))
    with pytest.raises(SldError, match="needs a feeder or a generator"):
        solve_sld_open_line_fault(replace(LOADED, components=LOADED.components[1:]))


def test_other_calculations_close_the_open_line() -> None:
    """``OpenLineMat`` gives both ends one voltage outside the open line fault."""
    short = drawn("Short_d", "", X, Y)
    drawing = replace(LOADED, components=(*LOADED.components, short))
    wired = replace(drawing, components=tuple(
        _wire(*LINE.points[:2]) if c is LINE else c for c in drawing.components
    ))  # fmt: skip
    for calculate in (solve_sld_initial_state, solve_sld_load_flow,
                      lambda d: solve_sld_dynamic_fault(d, "three_phase", times=[0])):  # fmt: skip
        got, expected = (
            np.ravel(r["L1"].currents if hasattr(r, "states") else r.currents("L1"))
            for r in (calculate(drawing), calculate(wired))
        )
        np.testing.assert_allclose(got, expected, rtol=1e-6, atol=1e-3)
    flow = solve_sld_load_flow(drawing)
    # the open line also carries the current of `LOAD_CONDUCTANCE` at the load
    assert abs(flow["OL"].currents[0]) == pytest.approx(abs(flow["L1"].currents[0]), rel=1e-5)
    for fault_type in ("three_phase", "single_line_to_ground"):
        got, expected = (
            solve_sld_iec_fault(d, fault_type).solution.fault.phase_currents
            for d in (drawing, wired)
        )
        np.testing.assert_allclose(got, expected, rtol=1e-9)


def test_iec_faults_reproduce_elplek() -> None:
    import compare_sld_iec_open_line as iec

    errors = iec.compare()
    assert len(errors) == 81
    assert all(error <= limit for error, limit in errors.values())


def test_iec_faults_refuse_an_open_line_at_earth() -> None:
    with pytest.raises(NotImplementedError, match="with an end at earth is not ported"):
        solve_sld_iec_fault(reference.earthed(0, 10), "three_phase")


def test_from_a_load_flow() -> None:
    """``ConstrMatr`` with ``IsInitState``: the load is the impedance V/I of the load flow."""
    impedance = drawn("imped_r", "Z1", X + 16, Y, R=2, X=10)
    end = impedance.points[1]
    weak = diagram(LINE, impedance, drawn("Load_d", "L1", *end, VA=4e6, Vn=20000, pf=0.8, m=1))
    flow = solve_sld_load_flow(weak)
    fault = solve_sld_open_line_fault(weak, load_flow=flow)
    (load,) = flow.data.loads
    voltage = flow.load_flow.bus_voltages[load.bus_id]
    admittance = flow.load_flow.load_currents[0] / voltage
    positive = fault.sequence_currents("L1")[0] / fault.sequence_voltages("L1")[0]
    assert positive == pytest.approx(admittance, rel=1e-9)
    assert abs(voltage) < 0.95 * 20000 / sqrt(3)  # far from the nominal impedance
    nominal = solve_sld_open_line_fault(weak)
    assert abs(fault.currents("L1")[0] - nominal.currents("L1")[0]) > 1
    with pytest.raises(ValueError, match="scenario to the load flow"):
        solve_sld_open_line_fault(weak, scenario="A", load_flow=flow)
    with pytest.raises(ValueError, match="another diagram"):
        solve_sld_open_line_fault(LOADED, load_flow=flow)


def test_load_scenario() -> None:
    load = replace(LOAD, sections=("2e6 20000 0.9 1", "", ""))
    fault = solve_sld_open_line_fault(diagram(LINE, load), scenario="A")
    changed = _changed(LOAD, VA=2e6, pf=0.9)
    assert fault.currents("L1") == solve_sld_open_line_fault(diagram(LINE, changed)).currents("L1")
    assert fault.currents("L1") != solve_sld_open_line_fault(LOADED).currents("L1")


def test_generator_without_a_power_as_the_source() -> None:
    generator = drawn(
        "Gener_d", "G1", X, Y,
        **{"Vn": 20000, "Rs": 0.5, "X": 30, "X'": 6, 'X"': 4, "X2": 5, "X0": 2, "P": 0},
    )  # fmt: skip
    drawing = replace(LOADED, components=(generator, *LOADED.components[1:]))
    fault = solve_sld_open_line_fault(drawing)
    load = 20000**2 / 4e6 * (0.8 + 0.6j)
    impedance = 2 * 0.5 + 35j + 2 * load  # both sequences of the generator and the load
    assert abs(fault.currents("G1")[0]) == pytest.approx(20000 / abs(impedance), rel=1e-3)


SYMMETRICAL = {"R0": 0.04, "X0": 0.4, "R2": 0.04, "X2": 0.4, "Rg": 0}


@pytest.mark.parametrize("open_lines", [1, 2])
def test_second_end_earthed_by_one_ohm(open_lines: int) -> None:
    """With equal sequences the phases do not act on each other."""
    drawing = diagram(
        drawn("imped_d", "Z1", X, Y, R=5, X=0),
        drawn("OpenLine_a", "OL", X, Y + 32),
        drawn("ground_a", "", X, Y + 48),
        **SYMMETRICAL,
    )
    fault = solve_sld_open_line_fault(drawing, open_lines)
    source = 20000 / sqrt(3)
    currents = fault.currents("OL")
    for phase in range(3 - open_lines):
        expected = source * (A**2) ** phase / complex(5 + 0.04 + 1, 0.4)
        assert currents[phase] == pytest.approx(expected, rel=1e-4)
    np.testing.assert_allclose(currents[3 - open_lines :], 0, atol=1e-9)
    assert fault.currents("Z1")[0] == pytest.approx(currents[0], rel=1e-4)
    assert fault.voltages("OL")[0] == pytest.approx(currents[0] * 1, rel=1e-9)
    assert fault.voltages("OL", 1) == (0, 0, 0)


def test_first_end_earthed_by_minus_one_ohm() -> None:
    line, earth = drawn("OpenLine_a", "OL", X, Y - 16), drawn("ground_a", "", X, Y - 16)
    fault = solve_sld_open_line_fault(diagram(line, earth, **SYMMETRICAL))
    current = -20000 / sqrt(3) / complex(0.04 - 1, 0.4)
    assert fault.currents("OL")[0] == pytest.approx(current, rel=1e-4)
    assert fault.currents("F1")[0] == pytest.approx(-current, rel=1e-4)
    assert fault.voltages("OL") == (0, 0, 0)


def test_both_ends_earthed() -> None:
    ends = drawn("ground_a", "", X, Y + 32), drawn("ground_a", "", X, Y + 48)
    with pytest.raises(SldError, match="same bus"):
        solve_sld_open_line_fault(diagram(drawn("OpenLine_a", "OL", X, Y + 32), *ends))


def test_floating_part() -> None:
    island = drawn("imped_l", "Z1", 480, 480, R=1, X=0)
    with pytest.raises(SldError, match="no connection to a source"):
        solve_sld_open_line_fault(diagram(LINE, island))


def test_from_a_load_flow_reproduces_elplek() -> None:
    import compare_sld_open_line_load_flow as from_flow

    errors = from_flow.compare()
    assert len(errors) == 36
    assert all(error <= limit for error, limit in errors.values())
