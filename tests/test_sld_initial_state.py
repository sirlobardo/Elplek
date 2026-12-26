from __future__ import annotations

import sys
import warnings
from dataclasses import replace
from math import sqrt
from pathlib import Path

import numpy as np
import pytest

from elplek.sld import SldComponent, SldDiagram, SldError, read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_initial_state import UnsymmetricalLoadWarning, solve_sld_initial_state
from elplek.sld_load_flow import solve_sld_load_flow

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_dynamic_connection_fault as connection_reference  # noqa: E402
import compare_sld_unsymmetrical_load as reference  # noqa: E402
from compare_sld_distance_relays import YD  # noqa: E402
from compare_sld_iec60909_fault import _changed, _drawn  # noqa: E402

A = complex(-0.5, sqrt(3) / 2)
FEEDER = {
    "Vpp": 20000, "R1": 0.04, "X1": 0.4, "R0": 0.16, "X0": 1.6, "R2": 0.06, "X2": 0.5,
    "Rg": 2, "Xg": 0,
}  # fmt: skip
PHASES = (60 + 30j, 200 + 50j, 100 - 20j)
X, Y = 160, 160


def drawn(symbol: str, label: str, x: int, y: int, **parameters: float) -> SldComponent:
    return _drawn(symbol, label, (x, y), parameters)


def load(
    label: str = "U1", at: tuple[int, int] = (X, Y), phases=PHASES, earthing=5 + 3j, multiplier=1
) -> SldComponent:
    return reference.unsymmetrical("unsymm_r", label, at, phases, earthing, multiplier)


def diagram(*components: SldComponent) -> SldDiagram:
    empty = read_sld(REFERENCE_CASES / "sld" / "lf_yd_earthed_fault.sld")
    return replace(empty, components=(drawn("feeder_d", "F1", X, Y, **FEEDER), *components))


def solve(*components: SldComponent):
    return solve_sld_initial_state(diagram(*components))


def sequences(phases) -> np.ndarray:
    """Positive, negative and zero."""
    a, b, c = phases
    return np.array([a + A * b + A**2 * c, a + A**2 * b + A * c, a + b + c]) / 3


def test_unsymmetrical_loads_reproduce_elplek() -> None:
    errors = reference.compare()
    assert len(errors) > 300
    assert not [name for name, (error, allowed) in errors.items() if not error <= allowed]


def test_without_unsymmetrical_loads_it_is_the_state_before_a_fault() -> None:
    drawing = reference.drawing()
    state = solve_sld_initial_state(drawing)
    fault = solve_sld_dynamic_fault(drawing, "three_phase", times=[0.0])
    for label in ("F11", "Ld18", "Ld19", "Ms3"):
        row = fault._rows[state.data._terminals(state.data.diagram.components.index(
            state.data.diagram.find(label)))[0]]  # fmt: skip
        assert state.voltages(label)[0] == pytest.approx(fault._prefault[row])
        assert state.sequence_voltages(label)[1:] == (0, 0)
    unused = replace(load(at=(384, 320)), in_use=False)
    assert solve_sld_initial_state(reference.drawing(unused)).voltages(
        "F11"
    ) == state.voltages("F11")


def test_one_load_at_a_feeder() -> None:
    """Against the equations of the circuit, written by phase."""
    state = solve(load(multiplier=2))
    earthing = 5 + 3j
    phases = np.array(PHASES) / 2
    voltages = np.array(state.voltages("U1"))
    currents = np.array(state.currents("U1"))
    assert voltages == pytest.approx(phases * currents + earthing * currents.sum())
    # the feeder also carries 10 uS
    source = np.array(state.currents("F1"))
    assert source == pytest.approx(currents + 1e-5 * voltages)
    drops = np.array([20000 / sqrt(3), 0, 0]) - sequences(voltages)
    impedances = np.array([0.04 + 0.4j, 0.06 + 0.5j, 0.16 + 1.6j + 3 * 2])
    assert drops == pytest.approx(impedances * sequences(source))
    assert state.sequence_currents("U1") == pytest.approx(tuple(sequences(currents)))
    assert state.sequence_voltages("U1") == pytest.approx(tuple(sequences(voltages)))


@pytest.mark.parametrize("multiplier", [0, -3])
def test_multiplier_without_a_meaning(multiplier: float) -> None:
    assert solve(load(multiplier=multiplier)).currents("U1") == solve(load()).currents("U1")


def test_neutral_voltage() -> None:
    for earthing in (0j, 5 + 3j, 999 + 0j, 1000 + 0j, 1e6 + 1e6j):
        state = solve(load(earthing=earthing))
        currents, voltages = state.currents("U1"), state.voltages("U1")
        neutral = state.neutral_voltage("U1")
        assert neutral == pytest.approx(voltages[1] - PHASES[1] * currents[1], abs=1e-6)
        assert neutral == pytest.approx(earthing * sum(currents), rel=1e-6, abs=1e-6)
        # where each way of the calculation is used
        if abs(earthing) < 1000:
            assert neutral == earthing * sum(currents)
        else:
            assert neutral == voltages[0] - PHASES[0] * currents[0]
    with pytest.raises(KeyError, match="F1 is not an unsymmetrical load"):
        state.neutral_voltage("F1")


def test_equal_phases_are_a_symmetrical_load() -> None:
    state = solve(load(phases=(90 + 20j,) * 3))
    _, negative, zero = state.sequence_currents("U1")
    assert abs(negative) < 1e-9 and abs(zero) < 1e-9
    assert state.currents("U1")[0] == pytest.approx(state.voltages("U1")[0] / (90 + 20j))


def test_two_loads_on_a_bus_are_parallel() -> None:
    """Without an impedance to earth the phases have nothing in common."""
    other = (30 + 5j, 70 + 1j, 45 - 9j)
    both = solve(load(earthing=0j), load("U2", phases=other, earthing=0j))
    together = tuple(a * b / (a + b) for a, b in zip(PHASES, other, strict=True))
    one = solve(load(phases=together, earthing=0j))
    total = np.add(both.currents("U1"), both.currents("U2"))
    # 10 uS for each of the two loads
    assert total == pytest.approx(np.array(one.currents("U1")), rel=1e-5)


def behind_a_transformer(symbol: str, **changes: float) -> tuple[SldComponent, SldComponent]:
    transformer = drawn(symbol, "T1", X, Y, **{**YD, "V1": 20000, "V2": 6000, **changes})
    phases = tuple(0.09 * impedance for impedance in PHASES)
    return transformer, load("U2", transformer.points[1], phases, earthing=0.5 + 0j)


def misfit(state, earthing: complex) -> float:
    """How far the voltages of U1 are from its impedances and currents, in volts."""
    currents = np.array(state.currents("U1"))
    expected = np.array(PHASES) * currents + earthing * currents.sum()
    return np.abs(expected - np.array(state.voltages("U1"))).max()


def test_warning_when_the_currents_are_wrong() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert misfit(solve(load(), *behind_a_transformer("trafoyy_d")), 5 + 3j) < 1e-6
        solve(*behind_a_transformer("TrafoYD_d"))
    with pytest.warns(UnsymmetricalLoadWarning, match="turns the phases"):
        state = solve(load(), *behind_a_transformer("TrafoYD_d"))
    assert misfit(state, 5 + 3j) > 20


def test_negative_sequence_of_synchronous_motors() -> None:
    """The network has the admittance of the motor, the shown current is another one."""
    state = solve_sld_initial_state(reference.drawing(reference.U1))
    motor = state.data.diagram.find("Ms3")
    positive, negative, zero = (
        current / voltage if voltage else 0
        for current, voltage in zip(
            state.sequence_currents("Ms3"), state.sequence_voltages("Ms3"), strict=True
        )
    )
    reactance = (motor['X"'] + motor['Xq"']) / 2
    assert negative == pytest.approx(positive / (1 - 1j * reactance))
    assert abs(zero) < 1e-12
    # the motor is not on the first side of CT38
    measured = np.divide(state.sequence_currents("CT38")[:2], state.sequence_voltages("Ms3")[:2])
    assert measured == pytest.approx(np.array([positive, positive]))


def test_other_machines_and_no_zero_sequence() -> None:
    motor = drawn("Asmot_d", "M1", X, Y, Vn=20000, Pn=1e6, sn=0.01, pf=0.88, eff=0.95, IsIn=5.5,
                  P=8e5)  # fmt: skip
    symmetrical = drawn("Load_d", "L1", X, Y, VA=2e6, Vn=20000, pf=0.9, m=1)
    state = solve(load(), motor, symmetrical)
    for label in ("M1", "L1"):
        assert abs(state.sequence_currents(label)[2]) < 1e-9
        assert abs(state.sequence_currents(label)[1]) > 1e-3
    total = np.sum([state.currents(label) for label in ("U1", "M1", "L1")], axis=0)
    total += 1e-5 * np.array(state.voltages("U1"))
    assert total == pytest.approx(np.array(state.currents("F1")))
    ratios = np.divide(state.sequence_currents("L1"), state.sequence_voltages("L1"))
    assert ratios[0] == pytest.approx(ratios[1])


def test_other_calculations_refuse_unsymmetrical_loads() -> None:
    drawing = diagram(load(), drawn("Short_d", "", X, Y))
    for calculate in (solve_sld_load_flow, lambda d: solve_sld_dynamic_fault(d, "three_phase"),
                      lambda d: solve_sld_iec_fault(d, "three_phase")):  # fmt: skip
        with pytest.raises(NotImplementedError, match="U1 is not ported"):
            calculate(drawing)


def test_refused_diagrams() -> None:
    alone = diagram(load())
    with pytest.raises(SldError, match="needs a feeder or a generator"):
        solve_sld_initial_state(replace(alone, components=alone.components[1:]))
    feeder = _changed(alone.components[0], R1=0, X1=0)
    with pytest.raises(SldError, match="two feeders without impedance on one bus"):
        solve_sld_initial_state(
            replace(alone, components=(feeder, replace(feeder, label="F2"), load()))
        )
    with pytest.raises(SldError, match="no connection to a source"):
        solve(load(), drawn("imped_l", "Z1", 480, 480, R=1, X=0))


def test_current_transformer_with_a_motor_on_its_first_side() -> None:
    motor = {"Vn": 20000, "X'": 18, 'X"': 11, "Xd": 90, "Xq'": 24, 'Xq"': 13, "Load": 3e6}
    measured = {}
    for symbol in ("CurrTrafo_d", "CurrTrafo_u"):
        transformer = drawn(symbol, "CT1", X, Y if symbol == "CurrTrafo_d" else Y + 32)
        lower = max(y for _, y in transformer.points[:2])
        state = solve(load(), transformer, drawn("Moto_d", "Ms1", X, lower, **motor))
        measured[symbol] = np.array(state.sequence_currents("CT1"))
        shown = np.array(state.sequence_currents("Ms1"))
    assert -measured["CurrTrafo_u"] == pytest.approx(shown)
    # on the other side are the feeder and the load, but not its 10 uS
    expected = shown * [1, 1 - 12j, 1] + 1e-5 * np.array(state.sequence_voltages("U1"))
    assert measured["CurrTrafo_d"] == pytest.approx(expected, abs=1e-9)


def test_generator_as_the_source() -> None:
    generator = drawn(
        "Gener_d", "G1", X, Y,
        **{"Vn": 20000, "Rs": 0.5, "X": 30, "X'": 6, 'X"': 4, "X2": 5, "X0": 2, "P": 1e6},
    )  # fmt: skip
    feeder_only = diagram(load(earthing=0j))
    drawing = replace(feeder_only, components=(generator, *feeder_only.components[1:]))
    state = solve_sld_initial_state(drawing)
    voltages, currents = (
        np.array(values("G1")) for values in (state.sequence_voltages, state.sequence_currents)
    )
    source = currents[0] * (0.5 + 30j) + voltages[0]
    assert abs(source) == pytest.approx(20000 / sqrt(3))
    assert voltages[1] == pytest.approx(-currents[1] * (0.5 + 5j))
    assert abs(currents[2]) < 1e-3  # its neutral is not earthed


def test_scenario_and_generators_without_a_power() -> None:
    drawing = connection_reference.CASES["Y-D, line to earth on B3"].diagram()
    own, given = (
        abs(solve_sld_initial_state(drawing, scenario=scenario).currents("CTM")[0])
        for scenario in (None, "A")
    )
    # 8 MVA times 1.5 in the scenario, 5 MVA in the load's own data
    assert given / own == pytest.approx(2.4, rel=0.02)
    without = tuple(
        _changed(c, P=0) if c.kind == "Generator" else c for c in drawing.components
    )
    assert without != drawing.components
    state = solve_sld_initial_state(replace(drawing, components=without))
    assert abs(state.currents("CTM")[0]) == pytest.approx(own)


@pytest.mark.parametrize("case", ["no unsymmetrical load", "one load"])
def test_a_feeder_without_impedance_is_the_limit_of_small_ones(case: str) -> None:
    """`Feedmat` takes Z = 0: the feeder holds its voltage at its bus."""
    original = reference.drawing(*reference.CASES[case].added)
    labels = [c.label for c in original.components if c.in_use and c.label]

    def solved(impedance: float) -> np.ndarray:
        drawing = replace(original, components=tuple(
            _changed(c, R1=0, X1=impedance, R2=0, X2=impedance) if c.kind == "Feeder" else c
            for c in original.components
        ))  # fmt: skip
        state = solve_sld_initial_state(drawing)
        values = []
        for label in labels:
            for result in (state.currents, state.voltages):
                try:
                    values += [*result(label)]
                except KeyError:  # a wire has no current, a current transformer no voltage
                    continue
        return np.array(values)

    ideal, small, smaller = solved(0.0), solved(1e-4), solved(1e-5)
    assert len(ideal) > 20
    assert ideal == pytest.approx(smaller - (small - smaller) / 9, abs=1e-6)


def test_elplek_0995_with_a_feeder_without_impedance() -> None:
    """Elplek's boxes after "Yv=i", with feeder F1 as saved and at 0 ohm on screen."""
    saved = read_sld(REFERENCE_CASES / "sld" / "lf_asm_prefault_fault.sld")
    ideal = replace(saved, components=tuple(
        _changed(c, R1=0, X1=0, R0=0, X0=0, R2=0, X2=0) if c.kind == "Feeder" else c
        for c in saved.components
    ))  # fmt: skip
    # phase b, as Elplek shows it
    for drawing, label, size, angle in (
        (saved, "F1", 236.1, -149.8),
        (ideal, "F1", 244.4, -149.5),
        (ideal, "G1", 60.6, -160.2),
    ):
        current = solve_sld_initial_state(drawing).currents(label)[1]
        assert abs(current) == pytest.approx(size, abs=0.05), label
        assert np.degrees(np.angle(current)) == pytest.approx(angle, abs=0.05), label
