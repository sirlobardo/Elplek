from __future__ import annotations

import sys
from dataclasses import replace
from math import sqrt
from pathlib import Path

import numpy as np
import pytest

from elplek import mixed_machine_fault, sld_dynamic_fault
from elplek.sld import SldComponent, SldDiagram, SldError, read_sld
from elplek.sld_dynamic_fault import _relative_phases, solve_sld_dynamic_fault
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_warnings import sld_warnings

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_belyaeva_example6 as belyaeva  # noqa: E402
import compare_sld_dynamic_connection_fault as connection_reference  # noqa: E402
import compare_sld_dynamic_fault as reference  # noqa: E402
import compare_sld_dynamic_line_fault as line_reference  # noqa: E402
import compare_sld_gai_2021_fig6 as gai  # noqa: E402
import compare_sld_mutual_fault as mutual_reference  # noqa: E402
import compare_sld_replaced_machine_data as replaced_reference  # noqa: E402
import compare_sld_synchronous_motor_fault as motor_reference  # noqa: E402
import compare_sld_three_winding_fault as winding_reference  # noqa: E402
from compare_sld_iec60909_fault import YD, _changed, _drawn, _wire  # noqa: E402

LINE_TO_EARTH = "single_line_to_ground"
FEEDER = {
    "Vpp": 20000, "R1": 0.04, "X1": 0.4, "R0": 0.16, "X0": 1.6, "R2": 0.06, "X2": 0.5,
}  # fmt: skip
GENERATOR = {
    "Vn": 6000, "Rs": 0.002, "X": 1.0, "X'": 0.2, 'X"': 0.11, "T'": 0.8, 'T"': 0.04,
    "Xq'": 0.3, 'Xq"': 0.12, "Tq'": 0.2, 'Tq"': 0.03, "X0": 0.05, "X2": 0.13, "P": 1e6,
}  # fmt: skip
MOTOR = {"Vn": 6000, "Pn": 1e6, "sn": 0.01, "pf": 0.88, "eff": 0.95, "IsIn": 5.5, "P": 8e5}
EMF = 20000 / sqrt(3)
X, Y = 160, 160


def drawn(symbol: str, label: str, x: int, y: int, **parameters: float) -> SldComponent:
    """A component with its first terminal at (x, y)."""
    return _drawn(symbol, label, (x, y), parameters)


def diagram(*components: SldComponent) -> SldDiagram:
    return replace(reference.read_diagram("lf_yd_earthed_fault"), components=components)


def feeder(**changes: float) -> SldComponent:
    return drawn("feeder_d", "F1", X, Y, **{**FEEDER, **changes})


def short(y: int = Y) -> SldComponent:
    return drawn("Short_d", "", X, y)


def station(*added: SldComponent, generator: dict | None = None, **transformer) -> SldDiagram:
    """F1 - T1 (Y-D) - G1, with the short circuit on the feeder's bus."""
    return diagram(
        feeder(),
        drawn("TrafoYD_d", "T1", X, Y, **{**YD, **transformer}),
        drawn("Gener_u", "G1", X, Y + 32, **{**GENERATOR, **(generator or {})}),
        short(),
        *added,
    )


def first(drawing: SldDiagram, fault_type: str = "three_phase", **options):
    return solve_sld_dynamic_fault(drawing, fault_type, times=[0.0], **options)


def close(value: complex, expected: complex, tolerance: float = 1e-6) -> bool:
    return abs(value - expected) <= tolerance * max(abs(expected), 1.0)


@pytest.mark.parametrize("kind", ["exports", "boxes"])
def test_diagrams_reproduce_elplek(kind: str) -> None:
    compare = {"exports": reference.compare_exports, "boxes": reference.compare_boxes}[kind]
    for name, (current, angle, limit, angle_limit) in compare().items():
        assert current <= limit, name
        assert angle <= angle_limit, name


def test_diagrams_reproduce_elplek_unbalanced_boxes() -> None:
    for name, (error, limit) in reference.compare_unbalanced_boxes().items():
        assert error <= limit, name


def test_line_and_delta_wye_reproduce_elplek() -> None:
    for name, (error, limit) in line_reference.compare().items():
        assert error <= limit, name


def test_other_transformers_and_scenario_reproduce_elplek() -> None:
    for name, (error, limit) in connection_reference.compare().items():
        assert error <= limit, name


def test_three_winding_and_other_transformers_reproduce_elplek() -> None:
    for name, (error, limit) in winding_reference.compare().items():
        assert error <= limit, name


def test_coupled_lines_reproduce_elplek() -> None:
    for name, (error, limit) in mutual_reference.compare().items():
        assert error <= limit, name


def test_synchronous_motors_reproduce_elplek() -> None:
    for name, (error, limit) in motor_reference.compare().items():
        assert error <= limit, name


@pytest.mark.parametrize("from_load_flow", [False, True])
def test_synchronous_motor_before_the_fault(from_load_flow: bool) -> None:
    """A fault behind 1 Mohm changes nothing: the motor takes its nominal admittance's current."""
    diagram = motor_reference.drawing()
    x, y = motor_reference.DOWNSTREAM[0]
    far = drawn("imped_l", "Z1", x, y, R=1e6, X=0)
    fault = drawn("Short_d", "", *far.points[1])
    diagram = replace(diagram, components=(*diagram.components, far, fault))
    flow = solve_sld_load_flow(diagram) if from_load_flow else None
    result = first(diagram, load_flow=flow)
    (voltage,), (current,) = (
        np.array(values)[:, 0] for values in (result.voltages("Ms3"), result.currents("Ms3"))
    )
    power = 3e6 / 0.95 * (1 - 1j * np.tan(np.radians(-20)))
    assert close(current, voltage * power.conjugate() / 20000**2, 2e-3)
    if flow is not None:
        assert close(current, flow["Ms3"].currents[0], 2e-3)


@pytest.mark.parametrize(
    ("changes", "replaced"),
    [
        ({"X'": 10}, {"X'": 16.5}),
        ({"Xq'": 95}, {"Xq'": 45}),
        ({'Xq"': 30}, {'Xq"': 12}),
        ({'T"': 0.7}, {'T"': 0.3}),
        ({"T'": 0.005, 'T"': 0.002}, {"T'": 0.01}),
        ({"Tq'": 0}, {"Tq'": 0.6}),
        ({'Tq"': 0.5}, {'Tq"': 0.25}),
    ],
)
def test_synchronous_motor_data_that_elplek_replaces(changes: dict, replaced: dict) -> None:
    def fault(values: dict):
        diagram = motor_reference.drawing(motor_reference.END)
        parts = [_changed(c, **values) if c.label == "Ms3" else c for c in diagram.components]
        return first(replace(diagram, components=tuple(parts))).fault_currents
    np.testing.assert_allclose(fault(changes), fault({**changes, **replaced}), rtol=1e-9)


@pytest.mark.parametrize(
    ("changes", "message"),
    [({"Xd": 15}, "replaces Xd <= X'"), ({"Rs": 0}, "replaces Rs <= 0")],
)
def test_synchronous_motor_data_that_the_port_refuses(changes: dict, message: str) -> None:
    diagram = motor_reference.drawing(motor_reference.END)
    parts = [_changed(c, **changes) if c.label == "Ms3" else c for c in diagram.components]
    with pytest.raises(SldError, match=message):
        first(replace(diagram, components=tuple(parts)))


def test_currents_of_coupled_lines() -> None:
    """Line 2 feeds the fault in its middle from both ends."""
    diagram = mutual_reference.drawing(mutual_reference.MIDDLE[1])
    result = solve_sld_dynamic_fault(diagram, LINE_TO_EARTH, times=[0.0])
    upstream, downstream, middle = (
        np.array(result.currents("M2", terminal)[0]) for terminal in (3, 4, 5)
    )
    np.testing.assert_allclose(middle, result.fault_currents[0], atol=1e-6)
    assert abs(upstream[0] - downstream[0]) == pytest.approx(abs(middle[0]), rel=0.01)
    with pytest.raises(KeyError, match="no terminal 9"):
        result.currents("M2", 9)


def test_scenario_of_the_nominal_state() -> None:
    case = connection_reference.CASES["Y-D, line to earth on B3"]
    drawing = case.diagram()
    own = solve_sld_dynamic_fault(drawing, LINE_TO_EARTH, times=[0.0]).currents("CTM")
    given = solve_sld_dynamic_fault(drawing, LINE_TO_EARTH, scenario="A", times=[0.0])
    # 8 MVA times 1.5 in the scenario, 5 MVA in the load's own data
    ratio = np.abs(given.currents("CTM")[0]) / np.abs(own[0])
    np.testing.assert_allclose(ratio, 2.4, rtol=0.02)
    flow = solve_sld_load_flow(drawing, scenario="A")
    with pytest.raises(ValueError, match="scenario to the load flow"):
        solve_sld_dynamic_fault(drawing, LINE_TO_EARTH, load_flow=flow, scenario="A")


def test_feeder_alone() -> None:
    """Without machines the four faults are those of the sequence impedances."""
    line = {"R": 0.1, "X": 0.35, "len": 5, "R0": 0.25, "X0": 1.2, "parall": 2}
    drawing = diagram(
        feeder(Rg=0.2, Xg=0.1), drawn("Trline_d", "TL1", X, Y, **line), short(Y + 32)
    )
    positive = 0.04 + 0.4j + (0.1 + 0.35j) * 2.5
    negative = 0.06 + 0.5j + (0.1 + 0.35j) * 2.5
    zero = 0.16 + 1.6j + 3 * (0.2 + 0.1j) + (0.25 + 1.2j) * 2.5
    expected = {
        "three_phase": EMF / positive,
        LINE_TO_EARTH: 3 * EMF / (positive + negative + zero),
        "line_to_line_ab": None,
        "double_line_to_ground_ab": None,
    }
    for fault_type, current in expected.items():
        result = first(drawing, fault_type)
        phases = result.fault_currents[0]
        for value, there in zip(phases, result.currents("TL1", 1)[0], strict=True):
            assert close(value, there)
        if current is not None:
            assert close(phases[0], current)
        else:
            assert close(phases[2], 0)
        if fault_type == "line_to_line_ab":
            assert close(abs(phases[0]), sqrt(3) * EMF / abs(positive + negative))
            assert close(phases[0], -phases[1])
        if fault_type == "double_line_to_ground_ab":
            earth = -3 * EMF * negative / (positive * negative + negative * zero + zero * positive)
            assert close(abs(sum(phases)), abs(earth))


def test_faulted_phases_have_no_voltage() -> None:
    result = first(station(), "double_line_to_ground_ab")
    a, b, c = result.voltages("F1")[0]
    assert abs(a) < 1e-3 and abs(b) < 1e-3 and abs(c) > 1000
    assert abs(first(station(), "three_phase").voltages("F1")[0][0]) < 1e-3


@pytest.mark.parametrize(
    "fault_type", ["three_phase", LINE_TO_EARTH, "line_to_line_ab", "double_line_to_ground_ab"]
)
def test_currents_add_up_at_every_bus(fault_type: str) -> None:
    added = (
        drawn("Load_r", "Ld1", X, Y + 32, VA=2e6, Vn=6000, pf=0.8, m=1),
        drawn("Asmot_l", "M1", X, Y + 32, **MOTOR),
    )
    result = solve_sld_dynamic_fault(station(*added), fault_type)
    assert len(result.times) == 28
    given = np.array(result.currents("G1")) + np.array(result.currents("T1", 1))
    taken = np.array(result.currents("Ld1")) + np.array(result.currents("M1"))
    assert np.abs(given - taken).max() < 1e-6 * np.abs(given).max()
    high = np.array(result.currents("F1")) - np.array(result.currents("T1"))
    assert np.abs(high - np.array(result.fault_currents)).max() < 1e-6 * np.abs(high).max()


def test_steady_network_keeps_its_load_flow(monkeypatch: pytest.MonkeyPatch) -> None:
    """The components have the load flow's currents, also when they are calculated."""
    monkeypatch.setattr("elplek.sld_dynamic_fault._is_felt", lambda *_: True)
    far = replace(
        station(drawn("imped_r", "Z1", X, Y, R=1e9, X=0), drawn("Short_d", "far", X + 32, Y)),
    )
    components = tuple(
        replace(c, in_use=False) if c.kind == "Short Circuit" and not c.label else c
        for c in far.components
    )
    far = replace(far, components=components)
    flow = solve_sld_load_flow(far)
    result = solve_sld_dynamic_fault(far, load_flow=flow)
    generator = flow.load_flow.generator_currents[0]
    feeder_bus = flow.data.feeders[0][0]
    supplied = (
        flow.load_flow.slack_powers[feeder_bus] / flow.load_flow.bus_voltages[feeder_bus]
    ).conjugate()
    for sample in (0, -1):
        assert close(result.currents("G1")[sample][0], generator, 1e-3)
        assert close(result.currents("F1")[sample][0], supplied, 1e-3)


def test_parallel_units_are_one_larger_generator() -> None:
    """The neutral impedance is also that of each unit."""
    impedances = ("Rs", "X", "X'", 'X"', "Xq'", 'Xq"', "X0", "X2")
    double = {name: GENERATOR[name] / 2 for name in impedances}
    # at G1's third point
    point = station().find("G1").points[2]
    one = drawn("GrImped_a", "Zn", *point, R=0.4, X=0.2)
    half = drawn("GrImped_a", "Zn", *point, R=0.2, X=0.1)
    units = solve_sld_dynamic_fault(
        station(one, generator={"paral": 2}), LINE_TO_EARTH, fault_at="G1"
    )
    single = solve_sld_dynamic_fault(
        station(half, generator=double), LINE_TO_EARTH, fault_at="G1"
    )
    np.testing.assert_allclose(units.currents("G1"), single.currents("G1"), rtol=1e-9)


def test_neutral_needs_an_earthing_impedance_at_its_point() -> None:
    point = station().find("G1").points[2]
    earthing = drawn("GrImped_a", "Zn", *point, R=0.4, X=0.2)
    elsewhere = drawn("GrImped_a", "Zn", point[0] + 64, point[1], R=0.4, X=0.2)
    earthed = first(station(earthing), LINE_TO_EARTH, fault_at="G1")
    open_neutral = first(station(elsewhere), LINE_TO_EARTH, fault_at="G1")
    assert abs(earthed.fault_currents[0][0]) > 5000
    assert abs(open_neutral.fault_currents[0][0]) < 1
    zero = earthed.sequence_currents("G1")[0][2]
    voltage = earthed.sequence_voltages("G1")[0][2]
    assert close(-voltage / zero, 0.002 + 0.05j + 3 * (0.4 + 0.2j))


def test_negative_sequence_of_generators() -> None:
    def impedance(**changes: float) -> complex:
        result = first(station(generator=changes), "line_to_line_ab")
        return -result.sequence_voltages("G1")[0][1] / result.sequence_currents("G1")[0][1]

    assert close(impedance(), 0.002 + 0.13j)
    assert close(impedance(X2=-1), 0.002 + 0.11j)  # X"


def test_loads_and_motors_carry_no_zero_sequence() -> None:
    result = first(
        station(
            drawn("Load_r", "Ld1", X, Y, VA=2e6, Vn=20000, pf=0.8, m=1),
            drawn("Asmot_l", "M1", X, Y + 32, **MOTOR),
        ),
        LINE_TO_EARTH,
    )
    assert abs(result.sequence_voltages("Ld1")[0][2]) > 1000
    assert result.sequence_currents("Ld1")[0][2] == 0
    assert result.sequence_currents("M1")[0][2] == 0


def test_zero_sequence_ends_at_a_delta() -> None:
    result = first(station(), LINE_TO_EARTH)
    assert abs(result.sequence_currents("T1")[0][2]) > 10
    assert abs(result.sequence_currents("T1", 1)[0][2]) < 1e-2
    admittance = result.sequence_currents("T1")[0][2] / result.sequence_voltages("T1")[0][2]
    neutral = complex(YD["Rg1"], YD["Xg1"])
    expected = complex(YD["R0"], YD["X0"]) + 3 * neutral
    assert close(1 / admittance, expected, 1e-3)


def test_zero_sequence_follows_the_tap() -> None:
    plain = first(station(), LINE_TO_EARTH)
    tapped = first(station(tap=10), LINE_TO_EARTH)
    neutral = 3 * complex(YD["Rg1"], YD["Xg1"])

    def leakage(result) -> complex:
        voltage = result.sequence_voltages("T1")[0][2]
        current = result.sequence_currents("T1")[0][2]
        return voltage / current - neutral

    assert close(leakage(plain) / leakage(tapped), 1.1, 1e-3)


def test_relative_phases_follow_the_transformers() -> None:
    from elplek.sld_dynamic_fault import _passive_part
    from elplek.sld_load_flow import sld_load_flow_network

    for lead, degrees in ((0, 30), (1, -30), (11, 30), (5, -150)):
        drawing = station(**{"+30?": lead})
        data = sld_load_flow_network(drawing, generator_powers=False)
        rows = {bus: row for row, bus in enumerate(data.buses)}
        place = data.transformer_indices[0]
        parts = {place: _passive_part(data, place, 0.0, rows, False)}
        high, low = data._terminals(place)
        phases = _relative_phases(data, parts, rows, low)
        assert phases[rows[low]] == 1
        assert close(phases[rows[high]], np.exp(1j * np.radians(degrees)))
        # without them the matrix is the one of a transformer without a shift
        matrix = parts[place].positive
        turn = phases[list(parts[place].rows)]
        straight = turn.conj()[:, None] * matrix * turn
        assert np.abs(straight.imag[0, 2]) > 0
        assert np.abs(straight - straight.T).max() < 1e-9 * np.abs(straight).max()


def test_clock_turns_only_the_other_side() -> None:
    """The simulation does not see a transformer's shift."""
    generator = {"fi": -30}
    lag = solve_sld_dynamic_fault(station(generator=generator, **{"+30?": 0}))
    lead = solve_sld_dynamic_fault(station(generator={"fi": 30}, **{"+30?": 1}))
    np.testing.assert_allclose(lag.currents("F1"), lead.currents("F1"), rtol=1e-9, atol=1e-6)
    turn = np.exp(1j * np.pi / 3)
    for one, other in zip(lag.currents("G1"), lead.currents("G1"), strict=True):
        assert close(one[0] * turn, other[0])
    for one, other in zip(
        lag.internal_voltages["G1"], lead.internal_voltages["G1"], strict=True
    ):
        assert close(one * turn, other)


def test_current_transformers() -> None:
    def measured(symbol: str, *added: SldComponent) -> complex:
        return first(
            diagram(
                feeder(),
                drawn(symbol, "CT1", X, Y if symbol.endswith("_d") else Y + 32),
                drawn("imped_d", "Z1", X, Y + 32, R=1, X=2),
                short(Y + 64),
                *added,
            )
        ).currents("CT1")[0][0]

    expected = EMF / (1.04 + 2.4j)
    assert close(measured("CurrTrafo_d"), expected)
    assert close(measured("CurrTrafo_u"), -expected)
    # the same bus reached another way
    around = (
        _wire((X, Y), (X + 64, Y)),
        _wire((X + 64, Y), (X + 64, Y + 32)),
        _wire((X, Y + 32), (X + 64, Y + 32)),
    )
    with pytest.raises(SldError, match="CT1 is bridged"):
        measured("CurrTrafo_d", *around)


def test_current_transformers_in_series() -> None:
    result = first(
        diagram(
            feeder(),
            drawn("CurrTrafo_d", "CT1", X, Y),
            drawn("CurrTrafo_d", "CT2", X, Y + 32),
            short(Y + 64),
        )
    )
    assert close(result.currents("CT1")[0][0], EMF / (0.04 + 0.4j))
    assert close(result.currents("CT2")[0][0], EMF / (0.04 + 0.4j))


def test_current_transformer_not_in_use() -> None:
    drawing = reference.read_diagram("earth_fault_base")
    components = tuple(
        replace(c, in_use=False) if c.label == "CT7" else c for c in drawing.components
    )
    with pytest.raises((KeyError, SldError)):
        solve_sld_dynamic_fault(replace(drawing, components=components)).currents("CT7")


def test_branch_to_earth() -> None:
    """The earthed end of a component returns the current of the other one."""
    result = first(
        diagram(
            feeder(),
            drawn("imped_d", "Z1", X, Y, R=10, X=20),
            drawn("ground_a", "", X, Y + 32),
            drawn("imped_r", "Z2", X, Y, R=1, X=1),
            drawn("Short_d", "", X + 32, Y),
        )
    )
    inward = result.currents("Z1")[0][0]
    assert close(inward, result.voltages("Z1")[0][0] / (10 + 20j))
    assert close(result.currents("Z1", 1)[0][0], inward)
    assert result.voltages("Z1", 1)[0] == (0, 0, 0)


def test_fault_at_a_component() -> None:
    drawing = station()
    moved = replace(drawing, components=(*drawing.components[:3], short(Y + 32)))
    expected = first(moved, LINE_TO_EARTH)
    assert first(drawing, LINE_TO_EARTH, fault_at="G1").currents("G1") == expected.currents("G1")
    for label, kind in (("T1", "station"), ("Z1", "impedance")):
        target = station(drawn("imped_r", "Z1", X, Y, R=1, X=1)) if kind == "impedance" else drawing
        with pytest.raises(SldError, match="more than one bus"):
            first(target, fault_at=label)


@pytest.mark.parametrize(
    ("changes", "replaced"),
    [
        ({'X"': 0.3}, {"X'": 0.45}),
        ({"Xq'": 1}, {"Xq'": 0.5}),
        ({'Xq"': 0.3}, {'Xq"': 0.15}),
        ({"T'": 0}, {"T'": 0.02, 'T"': 0.01}),
        ({'T"': 1}, {'T"': 0.4}),
        ({'T"': 0}, {'T"': 0.01}),
        ({"Tq'": 0}, {"Tq'": 0.8}),
        ({'Tq"': 0.3}, {'Tq"': 0.1}),
    ],
)
def test_machine_data_that_elplek_replaces(changes: dict, replaced: dict) -> None:
    expected = first(station(generator={**changes, **replaced})).fault_currents
    np.testing.assert_allclose(first(station(generator=changes)).fault_currents, expected)


def test_replaced_machine_data_reproduce_elplek() -> None:
    for case, warnings in replaced_reference.WARNINGS.items():
        assert sld_warnings(replaced_reference.diagram(case)) == warnings
    for name, (error, limit) in replaced_reference.compare().items():
        assert error <= limit, name


@pytest.mark.parametrize(
    ("changes", "message"),
    [({"X'": 2}, "replaces X <= X'"), ({'X"': 0}, "takes X\" <= 0 as 0")],
)
def test_machine_data_that_the_port_refuses(changes: dict, message: str) -> None:
    with pytest.raises(SldError, match=f"generator G1: Elplek {message}"):
        first(station(generator=changes))


def test_refused_diagrams() -> None:
    with pytest.raises(ValueError, match="fault_type"):
        first(station(), "two_phase")
    with pytest.raises(ValueError, match="another diagram"):
        first(station(), load_flow=solve_sld_load_flow(station(R=5)))
    with pytest.raises(SldError, match="feeder or a generator"):
        first(diagram(drawn("imped_r", "Z1", X, Y, R=1, X=1), short()))
    with pytest.raises(SldError, match="not"):
        first(diagram(*station().components[:3]))
    with pytest.raises(KeyError):
        first(station()).currents("G1", 1 + 1)


def test_saved_diagram_is_not_changed() -> None:
    drawing = read_sld(REFERENCE_CASES / "sld" / "earth_fault_base.sld")
    kept = replace(drawing)
    solve_sld_dynamic_fault(drawing, LINE_TO_EARTH).currents("CT7")
    assert drawing == kept
    assert _changed(drawing.find("T1")) == drawing.find("T1")


def test_branch_whose_first_end_is_earthed() -> None:
    result = first(
        diagram(
            feeder(),
            drawn("imped_u", "Z1", X, Y + 32, R=10, X=20),
            drawn("ground_a", "", X, Y + 32),
            drawn("imped_r", "Z2", X, Y, R=1, X=1),
            drawn("Short_d", "", X + 32, Y),
        )
    )
    outward = result.currents("Z1")[0][0]
    assert close(outward, -result.voltages("Z1", 1)[0][0] / (10 + 20j))
    assert close(result.currents("Z1", 1)[0][0], outward)


def test_fault_inside_a_line() -> None:
    """A component at the middle of a line is at s1 of its length."""
    line = {"R": 0.1, "X": 0.35, "len": 5, "R0": 0.25, "X0": 1.2, "s1": 0.3}
    result = first(
        diagram(feeder(), drawn("Trline_d", "TL1", X, Y, **line), short(Y + 16)), LINE_TO_EARTH
    )
    total = 0.1 + 0.9j + 0.16 + 1.6j + 1.5 * (2 * (0.1 + 0.35j) + 0.25 + 1.2j)
    assert close(result.fault_currents[0][0], 3 * EMF / total)
    assert abs(result.currents("TL1", 1)[0][0]) < 1e-3


def test_parallel_transformers_are_one_larger_transformer() -> None:
    values = ("X", "R", "X0", "R0", "Rg1", "Xg1")
    half = {name: YD[name] / 2 for name in values}
    units = first(station(parall=2), LINE_TO_EARTH)
    single = first(station(**half, Io1=2 * YD["Io1"]), LINE_TO_EARTH)
    np.testing.assert_allclose(units.currents("T1"), single.currents("T1"), rtol=1e-9)


@pytest.mark.parametrize("fault_type", ["three_phase", LINE_TO_EARTH])
def test_a_negative_no_load_current_is_its_magnitude(fault_type: str) -> None:
    given = first(station(Io1=50), fault_type).fault_currents
    negative = first(station(Io1=-50), fault_type).fault_currents
    np.testing.assert_allclose(negative, given, rtol=1e-12)


def test_components_with_both_ends_on_one_bus() -> None:
    def around(x: int) -> tuple[SldComponent, ...]:
        return (
            _wire((x, Y), (x + 64, Y)),
            _wire((x + 64, Y), (x + 64, Y + 32)),
            _wire((x, Y + 32), (x + 64, Y + 32)),
        )

    with pytest.raises(SldError, match="both sides on one bus"):
        first(diagram(feeder(), drawn("TrafoYD_d", "T1", X, Y, **YD), short(), *around(X)))
    result = first(
        diagram(
            feeder(),
            drawn("imped_d", "Z1", X, Y, R=1, X=1),
            *around(X),
            drawn("CurrTrafo_d", "CT1", X, Y + 32),
            short(Y + 64),
        )
    )
    with pytest.raises(SldError, match="Z1 has two ends"):
        result.currents("CT1")


FAULT_TYPES = ["three_phase", LINE_TO_EARTH, "line_to_line_ab", "double_line_to_ground_ab"]


def test_sequence_impedance() -> None:
    values = {"R1": 1, "X1": 4, "R2": 0.5, "X2": 3, "R0": 2, "X0": 9}
    result = first(
        diagram(feeder(), drawn("Z012_a", "Z1", X, Y, **values), short(Y + 32)), LINE_TO_EARTH
    )
    total = (1.04 + 4.4j) + (0.56 + 3.5j) + (2.16 + 10.6j)
    assert close(result.fault_currents[0][0], 3 * EMF / total)
    assert close(result.currents("Z1", 1)[0][0], 3 * EMF / total)


def behind_isolation() -> SldDiagram:
    return station(
        drawn("isol_a", "Z1", X, Y + 32, R=0.5, X=2),
        drawn("Load_d", "Ld1", X, Y + 64, VA=1, Vn=6000, pf=0.8, m=1),
    )


@pytest.mark.parametrize("fault_type", FAULT_TYPES)
def test_fault_behind_an_isolating_impedance_is_not_felt(fault_type: str) -> None:
    drawing = behind_isolation()
    result = solve_sld_dynamic_fault(drawing, fault_type, fault_at="Ld1", times=[0.0, 0.1, 1.0])
    before = abs(result.voltages("T1", 1)[0][0])
    assert result.fault_currents[0] == result.fault_currents[2]
    assert result.currents("G1")[0] == result.currents("G1")[2]
    current = abs(result.fault_currents[0][0])
    # two faulted phases of a source with the impedance Z1 in every sequence
    factor = sqrt(3) / 2 if fault_type == "line_to_line_ab" else 1
    assert current == pytest.approx(factor * before / abs(0.5 + 2j), rel=1e-3)
    # on the bus of the feeder, which is earthed, the same generator does feel it
    felt = solve_sld_dynamic_fault(drawing, fault_type, fault_at="F1", times=[0.0, 0.1])
    assert felt.currents("G1")[0] != felt.currents("G1")[1]


def test_a_published_calculation() -> None:
    """Example 6 of Belyaeva's book as published with Elplek in 2009, and in Elplek 0.995."""
    errors = belyaeva.compare()
    assert len(errors) == 9
    assert all(error <= limit for error, limit in errors.values())


def test_a_published_line_to_earth_fault() -> None:
    """Fig. 6 of Gai, Bodunov and Zhiltsov (2021), and the same network in Elplek 0.995."""
    errors = gai.compare()
    assert len(errors) == 6
    assert all(error <= limit for error, limit in errors.values())


def _gai_feeder(reactance: float) -> SldDiagram:
    """Fig. 6 of Gai et al. with the feeder's X1 and X2, and 0.0001 ohm in the zero sequence."""
    diagram = read_sld(gai.DIAGRAM)
    return replace(diagram, components=tuple(
        _changed(c, R1=0, X1=reactance, R2=0, X2=reactance, R0=1e-4, X0=0)
        if c.kind == "Feeder" else c
        for c in diagram.components
    ))  # fmt: skip


@pytest.mark.parametrize(
    "kind", ["three_phase", "single_line_to_ground", "line_to_line_ab", "double_line_to_ground_ab"]
)
def test_a_feeder_without_impedance_is_the_limit_of_small_ones(kind: str) -> None:
    """``V + Z I = E`` as in ``Feedmat``: no 1/Z, so Z = 0 is the limit, without noise."""
    def values(reactance: float) -> np.ndarray:
        fault = solve_sld_dynamic_fault(_gai_feeder(reactance), kind, times=[0])
        return np.array([fault.fault_currents[0], fault.sequence_currents("F2")[0]])

    small, smaller, ideal = values(1e-4), values(1e-5), values(0)
    limit = smaller - (small - smaller) / 9  # the change is linear in the reactance
    assert np.abs(small - ideal).max() > 1e-3
    assert ideal == pytest.approx(limit, abs=1e-5)


@pytest.mark.parametrize("kind", ["three_phase", "single_line_to_ground"])
def test_a_feeder_without_impedance_after_a_load_flow(kind: str) -> None:
    """With a generator, motors and loads, from a load flow, at two instants."""
    base = winding_reference.drawing("", winding_reference.N4)

    def values(reactance: float) -> np.ndarray:
        diagram = replace(base, components=tuple(
            _changed(c, R1=0, X1=reactance, R2=0, X2=reactance, R0=1e-4, X0=0)
            if c.kind == "Feeder" else c
            for c in base.components
        ))  # fmt: skip
        flow = solve_sld_load_flow(diagram, tap_changers=False)
        fault = solve_sld_dynamic_fault(diagram, kind, load_flow=flow, times=[0, 0.1])
        return np.array([fault.fault_currents, fault.currents("F10")])

    small, smaller, ideal = values(1e-4), values(1e-5), values(0)
    assert np.abs(small - ideal).max() > 1e-3
    assert ideal == pytest.approx(smaller - (small - smaller) / 9, abs=1e-5)


def test_refused_feeders_without_impedance() -> None:
    diagram = _gai_feeder(0)
    at_the_feeder = replace(diagram, components=(
        *(replace(c, in_use=False) if c.kind == "Short Circuit" else c
          for c in diagram.components),
        _drawn("Short_d", "", (128, 64), {}),
    ))  # fmt: skip
    with pytest.raises(SldError, match="fault is at a feeder without impedance"):
        solve_sld_dynamic_fault(at_the_feeder, "single_line_to_ground")
    (feeder,) = [c for c in diagram.components if c.kind == "Feeder"]
    second = replace(diagram, components=(*diagram.components, replace(feeder, label="F3")))
    with pytest.raises(SldError, match="two feeders without impedance on one bus"):
        solve_sld_dynamic_fault(second, "three_phase")


def test_a_time_does_not_depend_on_the_others() -> None:
    """In one long step the fault current at 0.1 s was 13 % off."""
    drawing = read_sld(REFERENCE_CASES / "sld" / "earth_fault_base.sld")
    whole = solve_sld_dynamic_fault(drawing)
    before = max(n for n, time in enumerate(whole.times) if time < 0.1)
    alone = solve_sld_dynamic_fault(drawing, times=[0.0, 0.1])
    among = solve_sld_dynamic_fault(drawing, times=[*whole.times[: before + 1], 0.1])
    assert alone.times == (0.0, 0.1)
    assert alone.fault_currents[-1] == among.fault_currents[-1]
    size = abs(alone.fault_currents[-1][0])
    around = [abs(whole.fault_currents[n][0]) for n in (before, before + 1)]
    assert min(around) < size < max(around)
    at_elplek = solve_sld_dynamic_fault(drawing, times=[0.0, whole.times[before]])
    np.testing.assert_allclose(
        at_elplek.fault_currents[-1], whole.fault_currents[before], rtol=1e-9
    )


def _with_one_last_place_more(monkeypatch, example):
    """The motor's currents before and after one last place of 32 bits in `dV/dI`."""
    original = mixed_machine_fault.mixed_machine_fault_at

    def changed(fault, times):
        network = fault.network
        [[impedance]] = network.impedance
        place = float(np.spacing(np.float32(impedance.imag)))
        network = replace(network, impedance=np.array([[impedance + 1j * place]]))
        return original(replace(fault, network=network), times)

    exact = solve_sld_dynamic_fault(example, "three_phase")
    with monkeypatch.context() as patch:
        patch.setattr(sld_dynamic_fault, "mixed_machine_fault_at", changed)
        return exact, solve_sld_dynamic_fault(example, "three_phase")


def test_asm1_differs_by_the_last_place_of_a_reactance(monkeypatch) -> None:
    """The replaced data have no leakage reactance: 21.35 ohm less 21.35 ohm beside 0.46 ohm."""

    def beyond(result) -> float:
        worst = 0.0
        for time, transformers in replaced_reference.READINGS["asynchronous"].items():
            currents = replaced_reference._at(result.times, result.currents("CTM"), time)
            parts = [part for value in currents for part in (value.real, value.imag)]
            for value, shown in zip(parts, transformers["CTM"], strict=True):
                rest = abs(value - shown) - replaced_reference._half_digit(shown)
                worst = max(worst, rest / abs(currents[0]))
        return worst

    example = replaced_reference.diagram("asynchronous")
    exact, changed = _with_one_last_place_more(monkeypatch, example)
    assert beyond(exact) > 2e-5
    assert beyond(changed) < 1e-5

    def effect(before, after) -> float:
        place = next(i for i, time in enumerate(before.times) if time > 0.09)
        return abs(after.currents("CTM")[place][0] / before.currents("CTM")[place][0] - 1)

    # with the data of the file the same change does much less
    example = read_sld(replaced_reference.BASES["asynchronous"])
    usual = _with_one_last_place_more(monkeypatch, example)
    assert effect(exact, changed) > 3e-5
    assert effect(*usual) < 3e-6
