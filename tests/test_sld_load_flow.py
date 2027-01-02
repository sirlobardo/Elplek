from __future__ import annotations

import sys
from cmath import phase
from dataclasses import replace
from math import degrees, pi, radians, sqrt, tan
from pathlib import Path

import numpy as np
import pytest

from elplek.elplek_load_flow import LOAD_CONDUCTANCE
from elplek.sld import SldDiagram, SldError, parse_sld, read_sld
from elplek.sld_load_flow import sld_load_flow_network, solve_sld_load_flow
from elplek.sld_symbols import SLD_PARAMETERS, SLD_SYMBOLS
from elplek.ybus import build_ybus

ROOT = Path(__file__).resolve().parents[1]
REFERENCE_CASES = ROOT / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_load_flow as reference  # noqa: E402

YY = "20000 6000 2 0.2 1 2 0.2 0 1e6 0 1e6 0 0 1 0 0 0.85 1.15 1"
YD = "20000 6000 2 0.2 1 2 0.2 0 1e6 0 {shift} 1 0 0 0.85 1.15 1"
DD = "20000 6000 2 0.2 1 0 0 0 1 0 0 0.85 1.15 1"
FEEDER = "20000 0.04 0.4 0 0 0 0.16 1.6 0.04 0.4"
LOAD = "2e6 6000 0.8 1"


def component(
    symbol: str, left: int, top: int, parameters: str = "", label: str = "X", used: bool = True,
    sections: tuple[str, ...] = (),
) -> str:
    count = len(parameters.split())
    lines = [";", f"{symbol}_img_m", f"{left} {top} 0 0 1", str(count)]
    if parameters:
        lines.append(parameters)
    lines += [f"{label};;;;;;;;;;;;", "0 0", f"{SLD_SYMBOLS[f'{symbol}_img'].kind};1", f"1  1  0  {0 if used else 1}", *sections]
    return "\n".join([*lines, "2", ""])


def diagram(*components: str, version: str = "0.98", frequency: str = "50.0") -> SldDiagram:
    return parse_sld(f"?\nversion {version}\n" + "".join(components) + f"!\nt\n#\n {frequency}\n")


def feeder(top: int = 0, parameters: str = FEEDER, label: str = "F1") -> str:
    """A feeder whose terminal is at (16, top + 32)."""
    return component("feeder_d", 0, top + 12, parameters, label)


def load(top: int, parameters: str = LOAD, label: str = "Ld1", left: int = 0, **options) -> str:
    return component("Load_d", left, top, parameters, label, **options)


@pytest.mark.parametrize("case", reference.CASES)
def test_diagrams_reproduce_elplek(case: str) -> None:
    for name, (magnitude, angle) in reference.compare(case).items():
        limits = reference.tolerance(case, name)
        assert magnitude <= limits[0], name
        assert angle <= limits[1], name
    for label, (ratio, shown) in reference.tap_ratios(case).items():
        assert round(ratio, 3) == shown, label


def transformer(symbol: str, parameters: str, top: int = 32) -> str:
    curves = ("0", "0", "0") if symbol == "trafoyy_d" else ()
    return component(symbol, 0, top, parameters, "T1", sections=curves)


@pytest.mark.parametrize(
    ("symbol", "parameters", "shift"),
    [
        ("trafoyy_d", YY, 0),
        ("TrafoYD_d", YD.format(shift=0), -30),
        ("TrafoYD_d", YD.format(shift=1), 30),
        ("TrafoDY_d", YD.format(shift=0), -30),
        ("TrafoDY_d", YD.format(shift=1), 30),
        ("TrafoDD_d", DD, 0),
    ],
)
def test_transformer_ratio_shift_and_impedance(symbol: str, parameters: str, shift: float) -> None:
    result = solve_sld_load_flow(diagram(feeder(), transformer(symbol, parameters), load(64)))
    state = result["T1"]
    primary, secondary = (3**0.5 * v for v in state.voltages)
    turn = secondary / primary
    current = state.currents[1]
    # the short-circuit impedance, seen from the secondary
    drop = (0.2 + 2j) * 0.3**2 * current
    phase_voltage = state.voltages[0] / sqrt(3) * 0.3 * np.exp(1j * radians(shift))
    expected = (phase_voltage - drop * np.exp(1j * radians(30))) * sqrt(3)
    assert state.voltages[1] == pytest.approx(expected, rel=2e-4)
    assert degrees(phase(turn)) == pytest.approx(shift, abs=1)
    magnetizing = state.powers[0].imag - 3 * abs(current * 0.3) ** 2 * 2 - state.powers[1].imag
    assert magnetizing == pytest.approx(sqrt(3) * 20000 * 1, rel=0.02)


@pytest.mark.parametrize(
    ("symbol", "parameters", "losses"),
    [("trafoyy_d", YY, 0.6), ("TrafoYD_d", YD.format(shift=0), 0.6),
     ("TrafoDY_d", YD.format(shift=0), 0.0)],
)
def test_no_load_losses(symbol: str, parameters: str, losses: float) -> None:
    """Elplek's D-Y transformer has its resistance in the secondary."""
    drawing = diagram(feeder(), transformer(symbol, parameters), load(32, "1e6 20000 1 1"))
    assert solve_sld_load_flow(drawing)["T1"].powers[0].real == pytest.approx(losses, abs=1e-3)


def test_even_phase_shift_is_refused() -> None:
    with pytest.raises(SldError, match="phase shift"):
        solve_sld_load_flow(
            diagram(feeder(), transformer("TrafoYD_d", YD.format(shift=2)), load(64))
        )


def no_load_current(parameters: str) -> float:
    data = sld_load_flow_network(diagram(feeder(), transformer("trafoyy_d", parameters), load(64)))
    return abs(data.network().shunts[0].admittance) * 20000 / sqrt(3)


def test_smallest_magnetizing_current() -> None:
    words = YY.split()
    assert no_load_current(YY) == pytest.approx(1, rel=1e-3)
    words[4] = "0.1"  # without a nominal power, at least 1 A
    assert no_load_current(" ".join(words)) == pytest.approx(1, rel=1e-3)
    words[4] = "-0.1"  # no check
    assert no_load_current(" ".join(words)) == pytest.approx(0.1, rel=1e-3)
    words[4], words[13] = "0.1", "40e6"  # 0.4 % of the nominal current
    assert no_load_current(" ".join(words)) == pytest.approx(0.004 * 1154.7, rel=1e-3)


@pytest.mark.parametrize(
    ("tap", "expected"), [("5", 0.05), ("-5", -0.05), ("25", 0.0), ("-25", 0.0), ("19000", 1 / 19)]
)
def test_tap_parameter_is_a_percentage_or_a_voltage(tap: str, expected: float) -> None:
    words = YY.split()
    words[11] = tap
    data = sld_load_flow_network(
        diagram(feeder(), transformer("trafoyy_d", " ".join(words)), load(64))
    )
    assert data.taps == pytest.approx((expected,))
    ratio = 20000 / 6000 / (1 + expected)
    assert data.network().transformers[0].tap_ratio == pytest.approx(ratio)
    assert data.network([0.0]).transformers[0].tap_ratio == pytest.approx(20000 / 6000)


def test_parallel_transformers_in_one_component() -> None:
    words = YY.split()
    words[18] = "2"
    two = solve_sld_load_flow(
        diagram(feeder(), transformer("trafoyy_d", " ".join(words)), load(64))
    )
    words = YY.split()
    words[2:5] = ["1", "0.1", "2"]
    half = solve_sld_load_flow(
        diagram(feeder(), transformer("trafoyy_d", " ".join(words)), load(64))
    )
    assert two["T1"].currents == pytest.approx(half["T1"].currents)


def test_generator_units_in_parallel_share_the_power() -> None:
    def solve(units: str, power: str, impedance: str) -> tuple[complex, complex | None]:
        values = f"6000 0 {impedance} 0 1 1 1 1 1 1 1 1 1 1 {power} 5e6 0.8 0 {units}"
        result = solve_sld_load_flow(
            diagram(
                feeder(),
                transformer("trafoyy_d", YY),
                load(64),
                component("Gener_u", 0, 64, values, "G1"),
            )
        )
        return result["G1"].currents[0], result["G1"].internal_voltage

    assert solve("2", "1e6", "2") == pytest.approx(solve("1", "2e6", "1"))
    with pytest.raises(SldError, match="no positive power"):
        solve("1", "0", "1")


LINE = "0.1 4e-6 0.4 10 0.2 1.2 0.25 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 {units}"


def admittance(*components: str) -> np.ndarray:
    return build_ybus(sld_load_flow_network(diagram(*components)).network())


def test_line_with_parallel_units_and_susceptance() -> None:
    line = component("Trline_r", 16, 16, LINE.format(units=2), "TL1")
    matrix = admittance(feeder(), line)
    series, shunt = 1 / (0.5 + 2j), 1j * 4e-6 * 10 * 2 / 2
    assert matrix == pytest.approx(
        np.array([[series + shunt, -series], [-series, series + shunt]])
    )


def test_very_short_line_gets_the_smallest_impedance() -> None:
    line = component("Trline_r", 16, 16, "0.03 0 0.04 0 0 0", "TL1")
    data = sld_load_flow_network(diagram(feeder(), line))
    branch = data.network().branches[0]
    assert (branch.resistance, branch.reactance) == pytest.approx((6e-5, 8e-5))


def test_line_with_a_component_at_its_middle() -> None:
    line = component("Trline_r", 16, 16, LINE.format(units=1), "TL1")
    matrix = admittance(feeder(), line, load(32, left=16))
    series, shunt = 1 / (1 + 4j), 1j * 4e-6 * 10 / 2
    ends = [matrix[i, i] for i in range(3)]
    assert series / 0.25 + shunt * 0.25 in [pytest.approx(value) for value in ends]
    assert series / 0.75 + shunt * 0.75 in [pytest.approx(value) for value in ends]
    total = series / 0.25 + series / 0.75 + shunt
    assert total in [pytest.approx(value) for value in ends]


def coupled(count: int = 2, middle: float = 0.25, mutual: str = "1 0 0") -> str:
    """Lines of 10 km with 0.1 + j0.4 ohm and 4 uS per km, from (16, 16) to (48, 16)."""
    values = [count, *mutual.split(), *[0] * (90 - 1 - 1 - 3), middle]
    for _ in range(8):
        values += [10, 0.1, 0.4, 0.2, 1.2, 4e-6, 0]
    return component("mutual8_r", 16, 16, " ".join(map(str, values)), "MU1")


def test_coupled_lines_with_their_ends_on_one_bus() -> None:
    """In the positive sequence two parallel lines, whatever their mutual impedance."""
    data = sld_load_flow_network(diagram(feeder(), coupled(mutual="10 0.1 0.6")))
    mutual = next(i for i, c in enumerate(data.diagram.components) if c.label == "MU1")
    (block,) = data.component_network(mutual).blocks
    positive, zero = block.positive, block.zero
    series = 1 / (1 + 4j)
    assert len(block.buses) == 6
    # upstream end, downstream end and middle of each line
    assert positive[0, 2] == pytest.approx(-series / 0.25)
    assert positive[1, 2] == pytest.approx(-series / 0.75)
    assert positive[0, 0] == pytest.approx(series / 0.25 + 0.25 * 2e-5j)
    assert positive[0, 5] == pytest.approx(0)
    assert abs(zero[0, 5]) > 0.01


def test_coupled_line_with_an_earthed_end() -> None:
    ground = component("ground_a", 16, 48, label="")
    line = coupled()
    drawing = diagram(feeder(), line, ground)
    x, y = drawing.find("MU1").points[5]  # upstream end of line 2
    ground_x, ground_y = drawing.components[-1].points[0]
    ground = component("ground_a", 16 + x - ground_x, 48 + y - ground_y, label="")
    data = sld_load_flow_network(diagram(feeder(), line, ground, load(32, left=0)))
    state = solve_sld_load_flow(data.diagram)["MU1"]
    assert state.voltages[3] == 0
    assert 0 in data.component_network(1).blocks[0].buses


def test_errors_of_coupled_lines() -> None:
    for count in (1, 9):
        with pytest.raises(SldError, match="MU1: there must be two to eight lines"):
            sld_load_flow_network(diagram(feeder(), coupled(count))).network()
    with pytest.raises(SldError, match="MU1"):
        sld_load_flow_network(diagram(feeder(), coupled(middle=0))).network()


def test_capacitor_to_ground_takes_its_susceptance() -> None:
    parameters = "1e-5 3 2 1 1 0 0 0 0"
    for frequency in (50, 60):
        result = solve_sld_load_flow(
            diagram(
                feeder(),
                load(32, "2e6 20000 0.8 1"),
                component("Cap_r", 16, 16, parameters, "C1"),
                component("ground_a", 32, 32),
                frequency=str(frequency),
            )
        )
        expected = 2j * pi * frequency * 1e-5 * 1.5 * 20000 / sqrt(3)
        assert result["C1"].currents == pytest.approx((expected, expected))
        assert result["C1"].powers[1] == 0


def test_synchronous_motor_is_an_impedance() -> None:
    motor = component(
        "Moto_d", 0, 32, "20000 0 1 -30 1 1 1 1 0.9 1.8e6 1 1 1 1 1e6", "SM1"
    )
    result = solve_sld_load_flow(diagram(feeder(), motor, load(32, "1e6 20000 1 1")))
    assert result["SM1"].powers[0] == pytest.approx(2e6 * (1 + 1j * tan(radians(30))))


def test_load_scenarios_and_multiplier() -> None:
    sections = ("1e6 20000 1 2", "not a number", "3e6 20000 0.5 1")
    drawing = diagram(
        feeder(), load(32, "2e6 20000 0.8 1", sections=sections), version="0.99"
    )
    for scenario, power in (
        (None, 2e6 * (0.8 + 0.6j)), ("A", 2e6), ("B", 2e6 * (0.8 + 0.6j)),
        ("C", 3e6 * (0.5 + 1j * sqrt(0.75))),
    ):
        result = solve_sld_load_flow(drawing, scenario=scenario)
        assert result["Ld1"].powers[0] == pytest.approx(power)


def test_a_scenario_with_bad_data_does_harm_only_where_it_is_used() -> None:
    sections = ("1e6 20000 1 2", "1e6 0 1 1", "3e6 20000 0.5 1")
    drawing = diagram(feeder(), load(32, "2e6 20000 0.8 1", sections=sections), version="0.99")
    for scenario in (None, "A", "C"):
        solve_sld_load_flow(drawing, scenario=scenario)
    with pytest.raises(SldError, match="load Ld1: scenario B needs a voltage above 0"):
        solve_sld_load_flow(drawing, scenario="B")


@pytest.mark.parametrize(
    ("label", "name", "value", "message"),
    [
        ("Ld1", "Vn", 0.0, "load Ld1: the voltage Vn must be above 0"),
        ("Ld1", "pf", 1.2, "load Ld1: the power factor pf must be between -1 and 1"),
        ("G1", "Vn", 0.0, "generator G1: the voltage Vn must be above 0"),
        ("T1", "V2", 0.0, "transformer T1: the voltage V2 must be above 0"),
    ],
)
def test_refusals_name_the_component(label, name, value, message) -> None:
    drawing = read_sld(REFERENCE_CASES / "sld" / "lf_generator_load.sld")
    changed = drawing.find(label)
    values = list(changed.parameters)
    values[SLD_PARAMETERS[changed.kind][0].index(name)] = value
    new = replace(changed, parameters=tuple(values))
    components = tuple(new if c is changed else c for c in drawing.components)
    with pytest.raises(SldError) as refusal:
        solve_sld_load_flow(replace(drawing, components=components))
    assert str(refusal.value) == message


def test_components_out_of_use_and_faults_have_no_effect() -> None:
    base = (feeder(), load(32, "2e6 20000 0.8 1"))
    result = solve_sld_load_flow(
        diagram(
            *base,
            component("Load_r", 16, 16, "9e6 20000 0.8 1", "Ld2", used=False),
            component("isol_a", 0, 32, "1 1", "Z9", used=False),
            component("Short_d", 0, 32, label="K1"),
        )
    )
    assert result["F1"].currents == pytest.approx(
        solve_sld_load_flow(diagram(*base))["F1"].currents
    )
    for label in ("Ld2", "K1"):
        with pytest.raises(KeyError):
            result[label]


def test_unsupported_networks_are_refused() -> None:
    ground = component("ground_a", 0, 32)
    with pytest.raises(SldError, match="needs a feeder"):
        solve_sld_load_flow(diagram(load(32)))
    with pytest.raises(SldError, match="generator or a load"):
        solve_sld_load_flow(diagram(feeder()))
    with pytest.raises(SldError, match="another feeder"):
        solve_sld_load_flow(diagram(feeder(), feeder(label="F2"), load(32)))
    with pytest.raises(SldError, match="earthed terminal"):
        solve_sld_load_flow(diagram(feeder(), load(32), ground))
    with pytest.raises(SldError, match="generator or a load"):
        solve_sld_load_flow(reference_sample("open.sld"))
    with pytest.raises(ValueError, match="calculation"):
        solve_sld_load_flow(diagram(feeder(), load(32)), calculation="fault")


def reference_sample(name: str) -> SldDiagram:
    from zipfile import ZipFile

    with ZipFile(ROOT / "elplek_0995.zip") as archive:
        return parse_sld(archive.read(f"ELPLEK/{name}").decode("latin-1"))


def test_power_balance_of_a_meshed_sample() -> None:
    result = solve_sld_load_flow(reference_sample("elgerd.sld"))
    given = taken = 0j
    for item, state in zip(result.data.diagram.components, result.states, strict=True):
        if state is None:
            continue
        if item.kind == "Feeder":
            given += state.powers[0]
        elif item.kind == "Load":
            taken += state.powers[0]
            taken += LOAD_CONDUCTANCE * abs(state.voltages[0]) ** 2
        else:
            taken += state.powers[0] - state.powers[1]
    assert given == pytest.approx(taken, rel=1e-5)


def turned(value: complex, degrees_: float) -> complex:
    return value * np.exp(1j * radians(degrees_))


def below(symbol: str, parameters: str, *others: str) -> dict:
    """A feeder at (16, 32), a component below it and a load at its second terminal."""
    return solve_sld_load_flow(
        diagram(feeder(), component(symbol, 0, 32, parameters, "X1"), *others)
    )


def test_sequence_impedance_has_its_positive_impedance() -> None:
    result = below("Z012_a", "3 4 1 1 1 1", load(64))
    same = below("imped_d", "3 4", load(64))
    assert result["X1"].currents == pytest.approx(same["X1"].currents)
    first, second = result["X1"].voltages
    assert (first - second) / (sqrt(3) * np.exp(1j * pi / 6)) == pytest.approx(
        result["X1"].currents[0] * (3 + 4j)
    )
    # any value is taken as it is, a negative one or none
    assert below("Z012_a", "0 0 1 1 1 1", load(64))["X1"].voltages[1] == pytest.approx(
        result["X1"].voltages[0], rel=1e-8
    )
    assert below("Z012_a", "-3 4 1 1 1 1", load(64))["X1"].powers[0].real < 1.6e6


def test_isolating_impedance_is_not_seen_from_its_first_side() -> None:
    result = below("isol_a", "3 4", load(64))
    plain = below("imped_d", "3 4", load(64))
    assert result["F1"].currents == (0,)
    assert result["X1"].currents[0] == 0
    assert result["X1"].currents[1] == pytest.approx(plain["X1"].currents[1])
    assert result["Ld1"].voltages == pytest.approx(plain["Ld1"].voltages)


@pytest.mark.parametrize(("shift", "angle"), [(0, -30), (1, 30), (5, 150)])
def test_ideal_transformer_only_turns(shift: int, angle: float) -> None:
    result = below("YDideal_a", f"0 0 {shift} 0 0", load(48))
    first, second = result["X1"].voltages
    assert second == pytest.approx(turned(first, angle), rel=1e-7)
    into, out = result["X1"].currents
    assert out == pytest.approx(turned(into, angle), rel=1e-7)
    assert result["Ld1"].powers[0] == pytest.approx(1.6e6 + 1.2e6j, rel=1e-4)


THREE = (
    "20000 6000 3000 4 6 0.2 0.2 0.02 0.01 1e7 {type} {phase} 0 0 0"
    " 0 0 0 0 0 0 1 1 1 0 0 1e7 1e7 0 0 0 1 0 0 0 0 0 0"
)


@pytest.mark.parametrize(
    ("kind", "phase_flag", "angle"), [(1, 0, 0), (1, 1, 0), (2, 0, -30), (2, 1, 30)]
)
def test_three_winding_transformer(kind: int, phase_flag: int, angle: float) -> None:
    parameters = THREE.format(type=kind, phase=phase_flag)
    # the secondary at (0, 48) has the load; nothing is on the tertiary at (32, 48)
    result = below("Trafo3w_d", parameters, load(48, left=-16))
    state = result["X1"]
    assert state.currents[2] == pytest.approx(0, abs=1e-6)
    magnetizing = 20000 / sqrt(3) / max(0.04, 0.002 * sqrt(20000 / sqrt(3)))
    at_primary = (state.voltages[0] - state.voltages[1] * 20000 / 6000) / (
        sqrt(3) * np.exp(1j * pi / 6)
    )
    short_circuit = 0.2 + 0.02 * (20 / 6) ** 2 + 4j
    load_current = state.currents[1] * 6000 / 20000
    assert at_primary == pytest.approx(load_current * short_circuit, rel=2e-3)
    assert abs(state.currents[0] - load_current) == pytest.approx(
        20000 / sqrt(3) / magnetizing, rel=0.02
    )
    # the open tertiary lies between the other two, by the star equivalent of X
    star = (4 + 6 - 0.2 * (20 / 6) ** 2) / 2
    assert state.voltages[2] / turned(1, angle) * 20000 / 3000 == pytest.approx(
        state.voltages[0]
        - load_current * (0.2 + 1j * star) * sqrt(3) * np.exp(1j * pi / 6),
        rel=1e-4,
    )


AUTO = "20000 10000 1.5 0.1 0 0 6000 {delta} 0.8 0.05 0.6 0.04"


@pytest.mark.parametrize(("delta", "angle"), [(1, -30), (0, 0)])
def test_autotransformer(delta: int, angle: float) -> None:
    # primary (16, 32), secondary (16, 64), tertiary (32, 48)
    result = below(
        "Autotrafo_a", AUTO.format(delta=delta), load(64), load(48, LOAD, "Ld2", left=16)
    )
    first, second, third = result["X1"].voltages
    into, *out = result["X1"].currents
    assert 20000 * into == pytest.approx(
        10000 * out[0] + 6000 * turned(out[1], -angle), rel=1e-5
    )
    if delta:  # the tertiary follows the secondary
        assert third == pytest.approx(turned(second, angle) * 0.6, rel=1e-6)
    drop = (first - 2 * second) / (sqrt(3) * np.exp(1j * pi / 6))
    common = into + out[0] if delta else into - out[0]
    assert drop == pytest.approx(into * (0.1 + 1.5j) + common * (0.05 + 0.8j), rel=1e-4)


def test_transformer_errors() -> None:
    wire = component("wirev_a", 12, 32).replace("12 32 0 0", "12 32 8 32")
    with pytest.raises(SldError, match="Autotrafo X1.*below"):
        below("Autotrafo_a", AUTO.format(delta=1).replace("20000 10000", "10000 10000"), load(64))
    with pytest.raises(SldError, match="unknown type"):
        below("Trafo3w_d", THREE.format(type=3, phase=0), load(48, left=-16))
    with pytest.raises(SldError, match="two terminals on one bus"):
        below("isol_a", "1 1", wire, load(64))
    with pytest.raises(SldError, match="earthed terminal"):
        below("isol_a", "1 1", load(32), component("ground_a", 0, 64))


def test_autotransformer_sample() -> None:
    """The sample has no parameters of its tertiary, which has no bus either."""
    result = solve_sld_load_flow(reference_sample("autotrafo.sld"))
    state = result["AT2"]
    assert abs(state.currents[2]) < 1e-9
    assert state.powers[0].real > state.powers[1].real == pytest.approx(9000, rel=1e-5)
