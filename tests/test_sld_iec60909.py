from __future__ import annotations

import sys
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from elplek.elplek_iec60909 import IecFeeder, IecGenerator, IecTransformer, solve_elplek_iec_fault
from elplek.sld import (
    AutotransformerCurrentWarning,
    SldComponent,
    SldDiagram,
    SldError,
    read_sld,
)
from elplek.sld_iec60909 import (
    NoVoltageLevelWarning,
    SourceVoltageWarning,
    sld_iec_network,
    solve_sld_iec_fault,
)

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_iec60909_fault as reference  # noqa: E402

# an autotransformer joins levels, so that its networks give this warning, tested below
pytestmark = pytest.mark.filterwarnings(
    "ignore::elplek.sld_iec60909.SourceVoltageWarning"
)

FEEDER = {"Vpp": 20000, "R1": 0.04, "X1": 0.4, "R0": 0.16, "X0": 1.6, "R2": 0.04, "X2": 0.4}
GENERATOR = {"Vn": 6000, "Rs": 0.002, 'X"': 0.11, "X0": 0.05, "X2": 0.11, "VAn": 5e6}


def drawn(symbol: str, label: str, x: int, y: int, **parameters: float) -> SldComponent:
    """A component with its first terminal at (x, y)."""
    return reference._drawn(symbol, label, (x, y), parameters)


def diagram(*components: SldComponent) -> SldDiagram:
    return replace(reference.SAVED, components=components)


def station(*added: SldComponent, **transformer: float) -> SldDiagram:
    """F1 - T1 - G1, with the short circuit on the feeder's bus."""
    values = {**reference.YD, **transformer}
    return diagram(
        drawn("feeder_d", "F1", 160, 160, **FEEDER),
        drawn("TrafoYD_d", "T1", 160, 160, **values),
        drawn("Gener_u", "G1", 160, 192, **GENERATOR),
        drawn("Short_d", "", 160, 160),
        *added,
    )


def current(drawing: SldDiagram, **options) -> float:
    return abs(solve_sld_iec_fault(drawing, **options).solution.fault.phase_currents[0])


@pytest.mark.parametrize("name", reference.CASES)
def test_diagram_reproduces_elplek(name: str) -> None:
    for box, (error, limit) in reference.CASES[name].errors().items():
        assert error <= limit, box


def test_a_fault_with_nothing_connected_is_refused() -> None:
    saved = read_sld(REFERENCE_CASES / "sld" / "asm_yd_two_machine_fault.sld")
    alone = replace(saved, components=tuple(
        replace(c, in_use=c.in_use and c.label != "CT1") for c in saved.components
    ))  # fmt: skip
    with pytest.raises(SldError, match="nothing in use is connected to the fault"):
        solve_sld_iec_fault(alone)


def test_fault_at_a_component() -> None:
    """The label gives the same fault as moving the short circuit."""
    moved = reference.drawing(short_circuit=reference.SHORT_CIRCUIT[reference.B1], unused=())
    expected = solve_sld_iec_fault(moved).solution
    assert solve_sld_iec_fault(reference.SAVED, fault_at="G1").solution == expected
    at_bus = solve_sld_iec_fault(reference.SAVED, fault_at="B3").solution
    assert at_bus == solve_sld_iec_fault(reference.SAVED).solution
    with pytest.raises(SldError, match="more than one bus"):
        sld_iec_network(reference.SAVED, fault_at="T1")


def test_component_currents() -> None:
    line = drawn("Trline_r", "TL1", *reference.B3_RIGHT, **reference.LINE_DATA, s1=0.3)
    short = (reference.B3_RIGHT[0] + 16, reference.B3_RIGHT[1])
    result = solve_sld_iec_fault(reference.drawing(short_circuit=short, added=(line,)))
    solution = result.solution
    assert result["F1"] == solution.feeder_currents
    assert result["G1"] == solution.generator_currents
    assert result["Asm1"] == solution.motor_currents
    into, out = result["TL1"]
    assert into == solution.line_currents[0][0]
    assert abs(into[0]) == pytest.approx(abs(solution.fault.phase_currents[0]))
    assert abs(out[0]) == pytest.approx(0, abs=1e-6)
    assert result["T1"] == solution.transformer_currents[0]
    # the fault is at the end of the line, which carries what F1 and T1 give
    for phase in range(3):
        sources = result["F1"][0][phase] + result["T1"][0][phase]
        assert abs(sources - into[phase]) < 0.05
    with pytest.raises(KeyError, match="no result"):
        result["Ld2"]


FAULT_TYPES = (
    "three_phase", "line_to_line_ab", "single_line_to_ground", "double_line_to_ground_ab",
)  # fmt: skip
UNITS = {
    **reference.CONNECTIONS,
    "Y-Y-Y": ("Trafo3w_d", {**reference.THREE_WINDING, "type": 1}),
    "Y-Y-D": ("Trafo3w_d", {**reference.THREE_WINDING, "type": 2}),
    "auto": ("Autotrafo_a", reference.AUTOTRANSFORMER),
    "1:1": ("YDideal_a", {}),
}


def drawn_unit(name: str, label: str, x: int, y: int) -> SldComponent:
    symbol, values = UNITS[name]
    known = reference.SLD_PARAMETERS[reference.SLD_SYMBOLS[f"{symbol}_img"].kind][0]
    return drawn(symbol, label, x, y, **{k: v for k, v in values.items() if k in known})


@pytest.mark.parametrize("fault_type", FAULT_TYPES)
@pytest.mark.parametrize("ideal", [False, True])
@pytest.mark.parametrize("name", UNITS)
def test_transformer_currents(name: str, ideal: bool, fault_type: str) -> None:
    """The only source and the fault carry what the sides of the transformer do."""
    unit = drawn_unit(name, "T1", 160, 160)
    feeder = drawn("feeder_d", "F1", 160, 160, **FEEDER)
    short = drawn("Short_d", "", *unit.points[1])
    # at the fault, with the transformer on the first side
    meter = drawn("CurrTrafo_l", "CT1", *unit.points[1])
    load = drawn("Load_d", "Ld1", *meter.points[1])
    moved = replace(short, left=short.left - 32)
    result = solve_sld_iec_fault(
        diagram(feeder, unit, meter, load, moved), fault_type, ideal_transformers=ideal
    )
    fault = result.solution.fault.phase_currents
    assert result["T1"][1] == pytest.approx(fault, abs=0.05)
    if name == "auto":  # as `AutoTrafoRes`
        with pytest.warns(AutotransformerCurrentWarning, match="CT1"):
            measured = [-value for value in result["CT1"][0]]
    else:
        measured = result["CT1"][0]
    assert measured == pytest.approx(fault, abs=0.05)
    (source,) = result["F1"]
    assert result["T1"][0] == pytest.approx([-value for value in source], abs=0.05)


@pytest.mark.parametrize("fault_type", FAULT_TYPES)
@pytest.mark.parametrize("turned", [False, True])
def test_current_transformer_at_the_middle_of_a_line(turned: bool, fault_type: str) -> None:
    """The short circuit hangs at the middle, behind a current transformer."""
    sign = -1 if turned else 1

    def check(drawing: SldDiagram) -> None:
        short = next(c for c in drawing.components if c.kind == "Short Circuit")
        x, y = short.points[0]
        meter = drawn("CurrTrafo_d", "CT1", x, y)
        if turned:
            meter = drawn("CurrTrafo_u", "CT1", x, y + 32)
        moved = replace(short, top=short.top + 32)
        components = [moved if c is short else c for c in drawing.components]
        result = solve_sld_iec_fault(replace(drawing, components=(*components, meter)), fault_type)
        fault = result.solution.fault.phase_currents
        assert abs(fault[0]) > 100
        assert result["CT1"][0] == pytest.approx([sign * value for value in fault], abs=0.05)

    line = drawn("Trline_r", "TL1", 160, 160, **{**reference.LINE_DATA, "S": 0, "s1": 0.3})
    check(
        diagram(
            drawn("feeder_d", "F1", 160, 160, **FEEDER),
            line,
            drawn("feeder_d", "F2", 192, 160, **{**FEEDER, "X1": 0.8}),
            drawn("Short_d", "", 176, 160),
        )
    )
    check(reference.coupled(2, True, reference.readings.MIDDLE_2, "r"))


@pytest.mark.parametrize("ideal", [False, True])
def test_currents_of_two_transformers(ideal: bool) -> None:
    """One behind the other, of kinds that the solution has in different places."""
    first = drawn_unit("1:1", "T1", 160, 160)
    second = drawn_unit("D-D", "T2", *first.points[1])
    result = solve_sld_iec_fault(
        diagram(
            drawn("feeder_d", "F1", 160, 160, **FEEDER),
            second,
            first,
            drawn("Short_d", "", *second.points[1]),
        ),
        ideal_transformers=ideal,
    )
    fault = result.solution.fault.phase_currents
    assert result["T2"][1] == pytest.approx(fault, abs=0.05)
    for sides in zip(result["T1"][1], result["T2"][0], strict=True):
        assert sum(sides) == pytest.approx(0, abs=0.05)
    assert result["T1"][0] == pytest.approx([-value for value in result["F1"][0]], abs=0.05)


@pytest.mark.parametrize("fault_type", FAULT_TYPES)
@pytest.mark.parametrize(
    ("symbol", "values"),
    [
        ("feeder_d", {**FEEDER, "X1": 0.9}),
        ("Gener_d", {**GENERATOR, "Vn": 20000}),
        ("Asmot_d", {"Vn": 20000, "Pn": 1e6}),
        ("Moto_d", {**reference.SYNCHRONOUS_MOTOR, "Vn": 20000}),
    ],
)
def test_current_transformer_of_a_source(symbol: str, values: dict, fault_type: str) -> None:
    """The current from the first terminal to the second, with nothing else on that side."""
    meter = drawn("CurrTrafo_r", "CT1", 160, 160)
    result = solve_sld_iec_fault(
        diagram(
            drawn(symbol, "X", *meter.points[0], **values),
            meter,
            drawn("feeder_d", "F1", *meter.points[1], **FEEDER),
            drawn("Short_d", "", *meter.points[1]),
        ),
        fault_type,
    )
    assert abs(result["X"][0][0]) > 10
    assert result["CT1"][0] == pytest.approx(result["X"][0])


def test_current_transformers_at_the_ends_of_lines() -> None:
    # the second one is turned, so that both have the line on their first side
    before = drawn("CurrTrafo_l", "CT1", 160, 160)
    line = drawn("Trline_r", "TL1", 160, 160, **reference.LINE_DATA)
    after = drawn("CurrTrafo_r", "CT2", 192, 160)
    result = solve_sld_iec_fault(
        diagram(
            drawn("feeder_d", "F1", 128, 160, **FEEDER),
            before,
            line,
            after,
            drawn("Short_d", "", 224, 160),
        ),
        "single_line_to_ground",
    )
    into, out = result["TL1"]
    assert abs(into[0] - out[0]) > 1  # the charging
    assert result["CT1"][0] == pytest.approx([-value for value in into])
    assert result["CT2"][0] == pytest.approx(out)


@pytest.mark.parametrize("line", [0, 1])
def test_current_transformers_at_the_ends_of_coupled_lines(line: int) -> None:
    drawing = reference.coupled(2, True, reference.readings.F9_BUS, "r")
    lines = drawing.find("MU1")
    first, second = lines.points[5 * line], lines.points[5 * line + 1]
    meters = (drawn("CurrTrafo_l", "CT1", *first), drawn("CurrTrafo_r", "CT2", *second))
    joined = drawn("CurrTrafo_l", "CT0", *lines.points[5 - 5 * line])
    # in place of the bars, wires between the far terminals of the current transformers
    others = [c for c in drawing.components if c.kind not in ("wire", "Feeder", "Short Circuit")]
    left, right = meters[0].points[1], meters[1].points[1]
    other = drawn("CurrTrafo_r", "CT3", *lines.points[6 - 5 * line])

    def bar(x: int, ends: tuple[int, int]) -> SldComponent:
        return reference._wire((x, min(ends)), (x, max(ends)))

    result = solve_sld_iec_fault(
        replace(
            drawing,
            components=(
                *others, *meters, joined, other,
                bar(left[0], (left[1], joined.points[1][1])),
                bar(right[0], (right[1], other.points[1][1])),
                drawn("feeder_d", "F8", *left, **FEEDER),
                drawn("feeder_d", "F9", *right, **{**FEEDER, "X1": 2}),
                drawn("Short_d", "", *right),
            ),
        ),
        "single_line_to_ground",
    )  # fmt: skip
    currents = result["MU1"]
    for name, number in (("CT1", line), ("CT0", 1 - line)):
        assert result[name][0] == pytest.approx([-value for value in currents[2 * number]])
    for name, number in (("CT2", line), ("CT3", 1 - line)):
        assert result[name][0] == pytest.approx(currents[2 * number + 1])
    assert abs(currents[0][0]) > 100


def test_current_transformers_in_series_and_in_parallel() -> None:
    def feeder_behind(*meters: SldComponent) -> SldDiagram:
        return diagram(
            drawn("feeder_d", "F1", 160, 160, **FEEDER), *meters, drawn("Short_d", "", 160, 224)
        )

    first, second = (drawn("CurrTrafo_d", f"CT{n}", 160, 128 + 32 * n) for n in (1, 2))
    result = solve_sld_iec_fault(feeder_behind(first, second))
    assert result["CT1"][0] == result["F1"][0]
    assert result["CT2"][0] == pytest.approx(result["F1"][0])
    bridge = reference._wire((160, 160), (160, 192))
    result = solve_sld_iec_fault(feeder_behind(first, second, bridge))
    with pytest.raises(SldError, match="CT1 is bridged"):
        result["CT1"]
    unused = replace(drawn("CurrTrafo_r", "CT3", 160, 160), in_use=False)
    with pytest.raises(KeyError, match="CT3 has no result"):
        solve_sld_iec_fault(feeder_behind(first, second, unused))["CT3"]


def test_currents_of_coupled_lines() -> None:
    result = solve_sld_iec_fault(reference.coupled(3, True, reference.readings.MIDDLE_2, "r"))
    currents = result["MU1"]
    assert len(currents) == 6  # both ends of each line
    (group,) = result.solution.coupled_line_currents
    assert currents == tuple(current for ends in group for current in ends)
    into, out = currents[2:4]
    fault = result.solution.fault.phase_currents[0]
    assert abs(into[0] - out[0]) == pytest.approx(abs(fault), rel=0.01)


def test_neutral_needs_an_earthing_impedance_at_its_point() -> None:
    data = sld_iec_network(station())
    assert data.generators[0].neutral is None
    x, y = data.diagram.find("G1").points[2]
    earthing = drawn("GrImped_a", "", x, y, R=-1, X=-0.3)
    assert sld_iec_network(station(earthing)).generators[0].neutral == -0.3j
    assert sld_iec_network(station(replace(earthing, in_use=False))).generators[0].neutral is None
    elsewhere = replace(earthing, left=earthing.left - 16)
    assert sld_iec_network(station(elsewhere)).generators[0].neutral is None


@pytest.mark.parametrize(
    ("symbol", "ends"),
    [
        ("VoltMeter_a", True),
        ("OpenLineh_a", True),
        ("CurrTrafo_d", False),
        ("Relay_a", False),
        ("bush_a", False),
    ],
)
def test_what_ends_a_power_station(symbol: str, ends: bool) -> None:
    joined = station(drawn(symbol, "X", 160, 192))
    generator = IecGenerator(2, 6000, 5e6, 0.8, 0.002, 0.11, 0.11, 0.05)
    transformer = IecTransformer(
        1, 2, 20000, 6000, 0.2 + 2j, 0.3 + 1.6j, 25e6, 1, neutral=0.5 + 0.5j
    )
    feeder = IecFeeder(1, 20000, 0.04 + 0.4j, 0.04 + 0.4j, 0.16 + 1.6j)
    alone = solve_elplek_iec_fault(
        fault_bus_id=1,
        system_voltage=20000,
        feeders=[feeder],
        generators=[generator],
        transformers=[transformer],
        other_buses=[2] if ends else [],
    )
    assert current(joined) == pytest.approx(abs(alone.fault.phase_currents[0]), rel=1e-12)
    assert (current(joined) == pytest.approx(current(station()), rel=1e-9)) is not ends


def test_open_breaker_ends_a_power_station() -> None:
    breaker = drawn("symbolv_a", "Q1", 160, 192)
    bus = sld_iec_network(station(), fault_at="G1").fault_bus_id
    assert sld_iec_network(station()).other_buses == ()
    assert sld_iec_network(station(breaker)).other_buses == ()
    opened = station(replace(breaker, status="open"))
    assert bus in sld_iec_network(opened).other_buses


def test_feeder_earthing_and_zero_sequence() -> None:
    def feeder(**values: float) -> IecFeeder:
        short = drawn("Short_d", "", 160, 160)
        source = drawn("feeder_d", "F1", 160, 160, **{**FEEDER, **values})
        return sld_iec_network(diagram(source, short)).feeders[0]

    assert feeder(Rg=2, Xg=3).neutral == 2 + 3j
    assert feeder(Rg=-2, Xg=-3).neutral == -3j
    assert feeder().zero == 0.16 + 1.6j
    assert feeder(R0=0, X0=-1).zero == 1e-4


def test_short_circuit_that_is_not_in_use() -> None:
    other = replace(drawn("Short_d", "", 160, 192), in_use=False)
    assert sld_iec_network(station(other)).fault_bus_id == sld_iec_network(station()).fault_bus_id


def test_autotransformer_without_a_tertiary_voltage() -> None:
    values = {**reference.AUTOTRANSFORMER, "V3": 0}
    unit = drawn("Autotrafo_a", "AT1", 480, 160, **values)
    assert sld_iec_network(station(unit)).autotransformers[0].voltages == (20000, 6000, 1)


def test_system_voltage_comes_from_the_transformer() -> None:
    assert sld_iec_network(station()).system_voltage == 20000
    assert sld_iec_network(station(Vs1=21000)).system_voltage == 21000
    assert sld_iec_network(station(Vs2=6300), fault_at="G1").system_voltage == 6300


def test_system_voltage_crosses_lines() -> None:
    line = drawn("Trline_r", "TL1", 160, 160, **reference.LINE_DATA)
    motor = drawn("Moto_r", "MS1", 192, 160, **{**reference.SYNCHRONOUS_MOTOR, "Vn": 20000})
    data = sld_iec_network(station(line, motor, Vs1=21000))
    assert data.synchronous_motors[0].system_voltage == 21000


def test_first_source_gives_the_level_without_a_transformer() -> None:
    feeder = drawn("feeder_d", "F1", 160, 160, **FEEDER)
    generator = drawn("Gener_u", "G1", 160, 160, **{**GENERATOR, "Vs": 19000})
    short = drawn("Short_d", "", 160, 160)
    with pytest.warns(SourceVoltageWarning, match=r"F1 \(20000 V\) and G1 .* uses 20000 V"):
        assert sld_iec_network(diagram(feeder, generator, short)).system_voltage == 20000
    with pytest.warns(SourceVoltageWarning, match=r"G1 \(19000 V\) and F1 .* uses 19000 V"):
        assert sld_iec_network(diagram(generator, feeder, short)).system_voltage == 19000
    motor = drawn("Asmot_d", "M1", 160, 160, Vn=6000, Pn=1e6)
    with pytest.warns(NoVoltageLevelWarning, match="system voltage"):
        assert sld_iec_network(diagram(motor, short)).system_voltage == 0


def test_sources_of_one_level_may_differ_by_one_percent() -> None:
    feeder = drawn("feeder_d", "F1", 160, 160, **FEEDER)
    short = drawn("Short_d", "", 160, 160)

    def network(voltage: float, *others: SldComponent):
        generator = drawn("Gener_u", "G2", 160, 160, **{**GENERATOR, "Vs": voltage})
        return sld_iec_network(diagram(feeder, generator, *others, short))

    with warnings.catch_warnings():
        warnings.simplefilter("error", SourceVoltageWarning)
        network(20190)
    with pytest.warns(SourceVoltageWarning):
        network(20210)
    # a transformer gives the level its voltage, whatever the sources have
    transformer = drawn("TrafoYD_d", "T1", 160, 160, **{**reference.YD, "V1": 21000})
    motor = drawn("Asmot_d", "M1", 160, 192, Vn=6000, Pn=1e6)
    with pytest.warns(SourceVoltageWarning, match="uses 21000 V"):
        assert network(10000, transformer, motor).system_voltage == 21000


def test_transformers_must_agree_on_the_level() -> None:
    def second(voltage: float) -> SldDiagram:
        return station(
            drawn("TrafoYD_d", "T2", 160, 160, **{**reference.YD, "V1": voltage}),
            # the generator's bus is not part of the faulted level
            drawn("Asmot_d", "M1", 160, 192, Vn=6000, Pn=1e6),
        )

    assert sld_iec_network(second(20090)).system_voltage == 20000
    with pytest.raises(SldError, match="T1 and T2 .* 20000 V and 20200 V"):
        sld_iec_network(second(20200))


def test_synchronous_motor_reactances_out_of_order() -> None:
    """`ReadSMotReact` and `ReadSMotqPar` replace them."""

    def quadrature(**values: float) -> float:
        motor = drawn("Moto_d", "MS1", 160, 160, **{**reference.SYNCHRONOUS_MOTOR, **values})
        return sld_iec_network(station(motor)).synchronous_motors[0].quadrature_subtransient_reactance

    assert quadrature() == 2.6
    assert quadrature(**{'Xq"': 6}) == 2.5
    assert quadrature(**{"Xq'": 30, 'Xq"': 0}) == 5
    # X' = 1.5 X" = 3 and Xd = 1.5 X' = 4.5, so that Xq' = 5 becomes 2.25
    assert quadrature(**{"X'": 1, "Xd": 1}) == 1.125


@pytest.mark.parametrize(
    ("values", "message"),
    [({"eff": 0.5}, "efficiency"), ({"eff": 0.99}, "efficiency"), ({"pf": 1}, "power factor"),
     ({"IsIn": 1.2}, "starting current")],
)  # fmt: skip
def test_motor_values_that_elplek_replaces(values: dict[str, float], message: str) -> None:
    motor = drawn("Asmot_d", "M1", 160, 160, **{"Vn": 20000, "Pn": 1e6, "sn": 0.02, **values})
    with pytest.raises(SldError, match=f"M1: .*{message}"):
        sld_iec_network(station(motor))


@pytest.mark.parametrize("kind", ["Drain_d", "Unsymm_d"])
def test_components_that_are_not_ported(kind: str) -> None:
    symbols = {
        "Drain_d": "Load (current drain)",
        "Unsymm_d": "Unsymmetrical load",
    }
    component = replace(drawn("Load_d", "X", 160, 160), kind=symbols[kind])
    with pytest.raises(NotImplementedError, match="X is not ported"):
        sld_iec_network(station(component))
    assert sld_iec_network(station(replace(component, in_use=False)))


@pytest.mark.parametrize("fault_type", ["three_phase", "single_line_to_ground"])
def test_a_negative_no_load_current_is_taken_without_the_lower_limit(fault_type: str) -> None:
    def fault(no_load: float) -> complex:
        drawing = station(Io1=no_load)
        return solve_sld_iec_fault(drawing, fault_type).solution.fault.phase_currents[0]

    # above the limit the sign changes nothing; below it only the negative one is kept
    assert fault(-50) == pytest.approx(fault(50), rel=1e-12)
    assert fault(0.01) == pytest.approx(fault(0.02), rel=1e-12)
    assert abs(fault(-0.01) - fault(0.01)) > 1e-6 * abs(fault(0.01))


def test_wrong_diagrams() -> None:
    with pytest.raises(SldError, match="2 short circuits"):
        sld_iec_network(station(drawn("Short_d", "", 160, 192)))
    with pytest.raises(SldError, match="T1: .*no-load current is zero"):
        sld_iec_network(station(Io1=0))
    with pytest.raises(SldError, match="phase shift"):
        sld_iec_network(station(**{"+30?": 2}))
    with pytest.raises(SldError, match="T1: reactance must be"):
        sld_iec_network(station(X=0))
    with pytest.raises(ValueError, match="fault is at a feeder without impedance"):
        solve_sld_iec_fault(
            station(drawn("feeder_d", "F2", 160, 160, Vpp=20000, R1=0, X1=0)), "three_phase"
        )
    with pytest.raises(SldError, match="Ld1 has an earthed terminal"):
        sld_iec_network(
            station(drawn("ground_a", "", 320, 320), drawn("Load_d", "Ld1", 320, 320))
        )


@pytest.mark.parametrize(
    "fault_type",
    ["three_phase", "line_to_line_ab", "double_line_to_ground_ab", "single_line_to_ground"],
)
def test_a_feeder_without_impedance_is_the_limit_of_small_ones(fault_type: str) -> None:
    """`Feedmat` gives the feeder c Z: without impedance, it is a voltage source."""
    import compare_sld_gai_2021_fig6 as gai

    from elplek.sld import read_sld

    original = read_sld(gai.DIAGRAM)

    def solved(reactance: float):
        diagram = replace(original, components=tuple(
            reference._changed(c, R1=0, X1=reactance, R2=0, X2=reactance)
            if c.kind == "Feeder" else c
            for c in original.components
        ))  # fmt: skip
        fault = solve_sld_iec_fault(diagram, fault_type)
        return np.array(
            [*fault.solution.fault.phase_currents, *fault.solution.feeder_currents[0]]
        )

    ideal, small, smaller = solved(0.0), solved(1e-4), solved(1e-5)
    assert ideal == pytest.approx(smaller - (small - smaller) / 9, abs=1e-5)


def test_elplek_0995_with_a_feeder_without_impedance() -> None:
    """What Elplek 0.995 showed for the Gai diagram, with its feeder as saved and at 0 ohm."""
    import compare_sld_gai_2021_fig6 as gai

    from elplek.sld import read_sld

    saved = read_sld(gai.DIAGRAM)
    fault = solve_sld_iec_fault(saved, "three_phase").solution
    assert abs(fault.fault.phase_currents[0]) == pytest.approx(4653.6, abs=0.05)
    assert fault.peak_current == pytest.approx(9616, abs=0.5)
    assert abs(fault.feeder_currents[0][1]) == pytest.approx(4653.0, abs=0.05)
    ideal = gai.without_impedance(saved)
    fault = solve_sld_iec_fault(ideal, "three_phase").solution
    assert abs(fault.feeder_currents[0][1]) == pytest.approx(4893.8, abs=0.05)
    fault = solve_sld_iec_fault(ideal, "single_line_to_ground").solution
    assert abs(fault.feeder_currents[0][1]) == pytest.approx(683.4, abs=0.05)
