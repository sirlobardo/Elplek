from __future__ import annotations

import importlib.util
import sys
from cmath import rect
from math import radians, sqrt
from pathlib import Path

import pytest

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
COMPARATOR = REFERENCE_CASES / "compare_load_flow_generator.py"
TWO_LOADS_COMPARATOR = REFERENCE_CASES / "compare_load_flow_two_loads.py"
FREE_BUS_COMPARATOR = REFERENCE_CASES / "compare_load_flow_free_bus.py"
PARALLEL_COMPARATOR = REFERENCE_CASES / "compare_load_flow_parallel_generators.py"
SCALING_COMPARATOR = REFERENCE_CASES / "compare_load_flow_scaling.py"
TAP_COMPARATOR = REFERENCE_CASES / "compare_load_flow_tap_changer.py"
OUTPUT_COMPARATOR = REFERENCE_CASES / "compare_output_voltages.py"
FEEDER_BUS_COMPARATOR = REFERENCE_CASES / "compare_load_flow_feeder_bus_generator.py"
PARALLEL_TAP_COMPARATOR = REFERENCE_CASES / "compare_load_flow_parallel_tap_changers.py"
UNCONNECTED_COMPARATOR = REFERENCE_CASES / "compare_load_flow_unconnected.py"
PREFAULT_COMPARATOR = REFERENCE_CASES / "compare_load_flow_prefault_fault.py"
TAP_PREFAULT_COMPARATOR = REFERENCE_CASES / "compare_load_flow_tap_prefault_fault.py"
ASM_PREFAULT_COMPARATOR = REFERENCE_CASES / "compare_load_flow_asm_prefault_fault.py"
UNBALANCED_COMPARATOR = REFERENCE_CASES / "compare_load_flow_unbalanced_fault.py"
YD_EARTHED_COMPARATOR = REFERENCE_CASES / "compare_load_flow_yd_earthed_fault.py"


def _load_comparator(path: Path = COMPARATOR):
    if str(path.parent) not in sys.path:
        sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_generator_feeder_and_load_match_elplek_result_boxes() -> None:
    comparator = _load_comparator()
    for name, (magnitude_error, angle_error) in comparator.compare().items():
        magnitude_limit, angle_limit = comparator.TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


def test_generator_holds_its_power_and_set_voltage() -> None:
    comparator = _load_comparator()
    values = comparator.solve()
    assert values["G1 power"].real == pytest.approx(comparator.GENERATOR_POWER)
    assert abs(values["G1 terminal voltage"]) == pytest.approx(
        comparator.GENERATOR_TERMINAL_LL
    )


def test_load_on_generator_bus_matches_elplek_result_boxes() -> None:
    comparator = _load_comparator(TWO_LOADS_COMPARATOR)
    for name, (magnitude_error, angle_error) in comparator.compare().items():
        magnitude_limit, angle_limit = comparator.TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


def test_generator_bus_load_takes_its_power_from_the_network_and_generator() -> None:
    comparator = _load_comparator(TWO_LOADS_COMPARATOR)
    values = comparator.solve()
    assert values["G1 power"].real == pytest.approx(3e6)
    assert abs(values["G1 terminal voltage"]) == pytest.approx(6000.0)
    phase_voltage = values["G1 terminal voltage"] / rect(sqrt(3), radians(30))
    load_power = 3 * phase_voltage * values["Ld2 current"].conjugate()
    assert load_power == pytest.approx(comparator.GENERATOR_BUS_LOAD)


def test_load_on_a_free_bus_matches_elplek_result_boxes() -> None:
    comparator = _load_comparator(FREE_BUS_COMPARATOR)
    for name, (magnitude_error, angle_error) in comparator.compare().items():
        magnitude_limit, angle_limit = comparator.TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


def test_elplek_load_is_constant_power_not_constant_impedance() -> None:
    comparator = _load_comparator(FREE_BUS_COMPARATOR)
    displayed_voltage = comparator.DISPLAYED["Ld2 voltage"][0]
    constant_power = abs(comparator.solve()["Ld2 voltage"])
    constant_impedance = abs(comparator.constant_impedance_load_voltage())
    assert abs(constant_power - displayed_voltage) <= 0.05
    assert abs(constant_impedance - displayed_voltage) > 0.5


def test_parallel_generators_match_elplek_result_boxes() -> None:
    comparator = _load_comparator(PARALLEL_COMPARATOR)
    for name, (magnitude_error, angle_error) in comparator.compare().items():
        magnitude_limit, angle_limit = comparator.TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


def test_parallel_generators_hold_power_and_split_reactive_power_like_elplek() -> None:
    comparator = _load_comparator(PARALLEL_COMPARATOR)
    values = comparator.solve()
    assert values["G1 power"].real == pytest.approx(3e6)
    assert values["G2 power"].real == pytest.approx(1.5e6)
    assert abs(values["G1 terminal voltage"]) == pytest.approx(comparator.TERMINAL_LL)
    # Elplek's boxes: G2, with half the power, absorbs more reactive power
    assert values["G2 power"].imag < values["G1 power"].imag < 0


@pytest.mark.parametrize("scenario", [None, "B"])
def test_load_multiplier_and_scenario_match_elplek_feeder_box(scenario: str | None) -> None:
    comparator = _load_comparator(SCALING_COMPARATOR)
    for name, (magnitude_error, angle_error) in comparator.compare(scenario).items():
        magnitude_limit, angle_limit = comparator.TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


def test_feeder_box_rules_out_ignoring_the_load_multiplier() -> None:
    comparator = _load_comparator(SCALING_COMPARATOR)
    displayed = comparator.DISPLAYED[None]["F1 current"][0]
    original = comparator.LOAD_MULTIPLIER
    try:
        comparator.LOAD_MULTIPLIER = 1.0
        without = abs(comparator.solve()["F1 current"])
    finally:
        comparator.LOAD_MULTIPLIER = original
    assert abs(without - displayed) > 30


def test_tap_changer_matches_elplek_boxes() -> None:
    comparator = _load_comparator(TAP_COMPARATOR)
    assert round(comparator.solve()["T1 tap ratio"], 3) == comparator.DISPLAYED["T1 tap ratio"]
    # 5.4 % error before the first step, 0.08 % before the second: two steps
    result = comparator.solve_taps()
    assert (result.iterations, result.converged) == (2, True)
    for name, (magnitude_error, angle_error) in comparator.compare().items():
        magnitude_limit, angle_limit = comparator.TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


def test_tap_changer_reference_needs_the_magnetizing_current_floor() -> None:
    comparator = _load_comparator(TAP_COMPARATOR)
    original = comparator.T1_MINIMUM_MAGNETIZING_CURRENT
    try:
        comparator.T1_MINIMUM_MAGNETIZING_CURRENT = 0.0
        power_error = comparator.compare()["F1 power"][0]
    finally:
        comparator.T1_MINIMUM_MAGNETIZING_CURRENT = original
    assert power_error > 500


@pytest.mark.parametrize("case", ["generator", "tap"])
def test_output_voltage_calculations_match_elplek_boxes(case: str) -> None:
    comparator = _load_comparator(OUTPUT_COMPARATOR)
    for name, (magnitude_error, angle_error) in comparator.compare(case).items():
        magnitude_limit, angle_limit = comparator.TOLERANCES[case][name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


def test_output_voltages_and_tap_changers_match_elplek_tap() -> None:
    comparator = _load_comparator(OUTPUT_COMPARATOR)
    ratio, _ = comparator.solve_tap()
    assert round(ratio, 3) == comparator.TAP_RATIO_DISPLAYED


def test_generator_on_feeder_bus_matches_elplek_boxes() -> None:
    comparator = _load_comparator(FEEDER_BUS_COMPARATOR)
    for name, (magnitude_error, angle_error) in comparator.compare().items():
        magnitude_limit, angle_limit = comparator.TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


@pytest.mark.parametrize("case", ["one generator", "two loads", "parallel"])
def test_unconnected_flags_match_elplek_boxes(case: str) -> None:
    comparator = _load_comparator(UNCONNECTED_COMPARATOR)
    for name, (magnitude_error, angle_error) in comparator.compare(case).items():
        magnitude_limit, angle_limit = comparator.tolerance(name)
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


def test_terminal_offset_comes_from_the_unconnected_flag() -> None:
    comparator = _load_comparator(UNCONNECTED_COMPARATOR)
    expected = {
        "one generator": ((True,), 6000.5),
        "two loads": ((False,), 6000.0),
        "parallel": ((True, False), 6000.3),
    }
    for case, (generators, terminal) in expected.items():
        flags, flow = comparator.solve_case(case)
        assert flags.generators == generators
        assert round(sqrt(3) * abs(flow.bus_voltages[3]), 1) == terminal
        _, unflagged = comparator.solve_case(case, flagged=False)
        assert round(sqrt(3) * abs(unflagged.bus_voltages[3]), 1) == 6000.0


@pytest.mark.parametrize("calculation", ["load_flow", "output_voltages"])
def test_parallel_tap_changers_match_elplek_boxes(calculation: str) -> None:
    comparator = _load_comparator(PARALLEL_TAP_COMPARATOR)
    result = comparator.solve_taps(calculation)
    assert result.parallel_to == (None, 0)
    displayed = comparator.TAP_RATIOS_DISPLAYED[calculation].values()
    assert [round(1 / (1 + tap), 3) for tap in result.taps] == list(displayed)
    for name, (magnitude_error, angle_error) in comparator.compare(calculation).items():
        magnitude_limit, angle_limit = comparator.TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


@pytest.mark.parametrize(
    "path", [PREFAULT_COMPARATOR, TAP_PREFAULT_COMPARATOR, ASM_PREFAULT_COMPARATOR]
)
def test_fault_from_a_load_flow_matches_elplek_boxes(path: Path) -> None:
    comparator = _load_comparator(path)
    for case, errors in comparator.compare().items():
        assert errors
        for name, (magnitude_error, angle_error) in errors.items():
            magnitude_limit, angle_limit = comparator.tolerance(case, name)
            assert magnitude_error <= magnitude_limit, (case, name)
            assert angle_error <= angle_limit, (case, name)


def test_unbalanced_faults_from_a_load_flow_match_elplek_boxes() -> None:
    results = _load_comparator(UNBALANCED_COMPARATOR).compare()
    assert len(results) == 6
    for case, errors in results.items():
        assert errors
        for name, (error, limit) in errors.items():
            assert error <= limit, (case, name)


def test_yd_and_earthed_generator_faults_match_elplek_boxes() -> None:
    results = _load_comparator(YD_EARTHED_COMPARATOR).compare()
    assert len(results) == 7
    for case, errors in results.items():
        assert errors
        for name, (error, limit) in errors.items():
            assert error <= limit, (case, name)


def test_tap_prefault_load_flow_matches_elplek_taps() -> None:
    comparator = _load_comparator(TAP_PREFAULT_COMPARATOR)
    taps = comparator.solve_taps().taps
    assert tuple(round(1 / (1 + tap), 3) for tap in taps) == comparator.TAP_RATIOS
