import importlib.util
from dataclasses import replace
from math import exp, log, sqrt
from pathlib import Path

import pytest

from elplek import (
    IecFeeder,
    IecGenerator,
    IecInductionMotor,
    IecLine,
    IecTransformer,
    iec_voltage_factor,
    solve_elplek_iec_fault,
)

COMPARATOR = (
    Path(__file__).resolve().parents[1]
    / "python-port"
    / "reference-cases"
    / "compare_iec60909_fault.py"
)

FEEDER = IecFeeder(1, 20000, 0.04 + 0.4j, 0.04 + 0.4j, 0.16 + 1.6j, 0.5 + 0j)
GENERATOR = IecGenerator(2, 6000, 5e6, 0.8, 0.002, 0.11, 0.12, 0.05, 0.4 + 0.2j)
TRANSFORMER = IecTransformer(1, 2, 20000, 6000, 0.2 + 2j, 0.3 + 1.6j, 25e6, 1.0)
MOTOR = IecInductionMotor(2, 6300, 2e6, 0.88, 0.95, 5.5)


def test_iec_faults_match_elplek_boxes() -> None:
    spec = importlib.util.spec_from_file_location(COMPARATOR.stem, COMPARATOR)
    assert spec is not None and spec.loader is not None
    comparator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(comparator)
    results = comparator.compare()
    readings = (comparator.READINGS, comparator.STATION_READINGS, comparator.LINE_READINGS)
    assert len(results) == sum(map(len, readings)) == 33
    for case, errors in results.items():
        assert errors
        for name, (error, limit) in errors.items():
            assert error <= limit, (case, name)


@pytest.mark.parametrize(
    ("voltage", "factor"), [(1001, 1.1), (1000, 1.05), (101, 1.05), (100, 1.0)]
)
def test_voltage_factor_limits(voltage: float, factor: float) -> None:
    assert iec_voltage_factor(voltage) == factor


def test_feeder_voltage_factor_cancels_except_on_its_neutral() -> None:
    def current(fault_type: str) -> float:
        result = solve_elplek_iec_fault(
            fault_bus_id=1, system_voltage=20000, fault_type=fault_type, feeders=[FEEDER]
        )
        return abs(result.fault.phase_currents[0])

    phase = 20000 / sqrt(3)
    assert current("three_phase") == pytest.approx(phase / abs(FEEDER.impedance))
    loop = 1.1 * (FEEDER.impedance + FEEDER.negative + FEEDER.zero) + 3 * FEEDER.neutral
    assert current("single_line_to_ground") == pytest.approx(3 * 1.1 * phase / abs(loop))


def test_generator_alone_follows_the_hand_calculation() -> None:
    result = solve_elplek_iec_fault(
        fault_bus_id=2, system_voltage=6000, generators=[GENERATOR]
    )
    kg = 1.1 / (1 + 0.11 * 5e6 / 6000**2 * 0.6)
    current = 1.1 * 6000 / sqrt(3) / (kg * abs(0.002 + 0.11j))
    assert GENERATOR.correction_factor == pytest.approx(kg)
    assert abs(result.fault.phase_currents[0]) == pytest.approx(current)
    # 20 Hz network: R = 0.07 X'' and X = 0.4 X''.
    factor = 1.02 + 0.98 * exp(-3 * 0.4 * 0.07 / 0.4)
    assert result.peak_factor == pytest.approx(factor)
    assert result.peak_current == pytest.approx(factor * sqrt(2) * current)


def test_option_off_removes_generator_and_transformer_corrections() -> None:
    result = solve_elplek_iec_fault(
        fault_bus_id=2,
        system_voltage=6000,
        generators=[GENERATOR],
        impedance_correction=False,
    )
    expected = 1.1 * 6000 / sqrt(3) / abs(0.002 + 0.11j)
    assert abs(result.fault.phase_currents[0]) == pytest.approx(expected)


def test_motor_alone_has_its_starting_current_and_no_zero_sequence() -> None:
    result = solve_elplek_iec_fault(
        fault_bus_id=2, system_voltage=6300, motors=[MOTOR], load_buses=[2]
    )
    initial = abs(result.motor_currents[0][0])
    assert initial == pytest.approx(1.1 * 5.5 * MOTOR.nominal_current)
    mu = 0.62 + 0.72 * exp(-0.32 * 1.1 * 5.5)
    q = 0.57 + 0.12 * log(2)
    reactance = MOTOR.impedance.imag / abs(MOTOR.impedance)
    # The reduction is (1 - mu q) jX I / U times I.
    angle = MOTOR.impedance / abs(MOTOR.impedance)
    expected = initial * abs(1 - (1 - mu * q) * 1j * reactance / angle)
    assert result.breaking_current == pytest.approx(expected, rel=1e-5)
    earth = solve_elplek_iec_fault(
        fault_bus_id=2,
        system_voltage=6300,
        fault_type="single_line_to_ground",
        motors=[MOTOR],
        generators=[GENERATOR],
    )
    assert abs(sum(earth.motor_currents[0])) == pytest.approx(0, abs=1e-6)


def test_magnetizing_current_lower_limit() -> None:
    nominal = 25e6 / (sqrt(3) * 20000)
    assert TRANSFORMER.magnetizing_current == pytest.approx(0.004 * nominal)
    assert replace(TRANSFORMER, no_load_current=5.0).magnetizing_current == 5.0
    unknown = replace(TRANSFORMER, nominal_power=1.0, no_load_current=0.1)
    assert unknown.magnetizing_current == 1.0


def _station(**changes):
    case = dict(
        fault_bus_id=1,
        system_voltage=20000,
        feeders=[FEEDER],
        generators=[GENERATOR],
        transformers=[TRANSFORMER],
    )
    return solve_elplek_iec_fault(**{**case, **changes})


def _corrected_by_hand(generator_factor: float, transformer_factor: float, **changes):
    """The same network with the factors applied to the data and the option off."""
    generator = replace(
        GENERATOR,
        resistance=generator_factor * GENERATOR.resistance,
        subtransient_reactance=generator_factor * GENERATOR.subtransient_reactance,
    )
    transformer = replace(
        TRANSFORMER,
        impedance=transformer_factor * TRANSFORMER.impedance,
        zero=transformer_factor * TRANSFORMER.zero,
    )
    return _station(
        generators=[generator],
        transformers=[transformer],
        impedance_correction=False,
        **changes,
    )


def _same_fault(first, second) -> bool:
    return abs(first.fault.phase_currents[0]) == pytest.approx(
        abs(second.fault.phase_currents[0])
    )


def test_power_station_factor_applies_to_generator_and_transformer() -> None:
    difference = abs(0.11 * 5e6 / 6000**2 - 2 * 25e6 / 20000**2)
    factor = 1.1 / (1 + difference * 0.6)
    assert TRANSFORMER.power_station_factor([GENERATOR]) == pytest.approx(factor)
    assert _same_fault(_station(), _corrected_by_hand(factor, factor))
    other = replace(TRANSFORMER, from_system_voltage=21000, to_voltage=6300)
    assert other.power_station_factor([GENERATOR]) == pytest.approx(
        factor * (21000 * 6300 / (6000 * 20000)) ** 2
    )


def test_parallel_generators_divide_their_reactance() -> None:
    difference = abs(0.11 * 5e6 / 6000**2 / 2 - 2 * 25e6 / 20000**2)
    assert TRANSFORMER.power_station_factor([GENERATOR, GENERATOR]) == pytest.approx(
        1.1 / (1 + difference * 0.6)
    )


def test_fault_on_the_station_bus_leaves_the_transformer_uncorrected() -> None:
    at_bus = dict(fault_bus_id=2, system_voltage=6000)
    expected = _corrected_by_hand(GENERATOR.correction_factor, 1.0, **at_bus)
    assert _same_fault(_station(**at_bus), expected)


def test_another_component_on_the_bus_ends_the_power_station() -> None:
    expected = _corrected_by_hand(
        GENERATOR.correction_factor, TRANSFORMER.correction_factor, load_buses=[2]
    )
    assert _same_fault(_station(load_buses=[2]), expected)


def test_station_bus_fault_with_auxiliary_transformer_is_refused() -> None:
    auxiliary = replace(TRANSFORMER, from_bus=2, to_bus=3, from_voltage=6000, to_voltage=400)
    network = dict(transformers=[TRANSFORMER, auxiliary], load_buses=[3])
    _station(**network)
    with pytest.raises(ValueError, match="auxiliary transformer"):
        _station(**network, fault_bus_id=2, system_voltage=6000)


def test_line_adds_its_impedance_and_ignores_its_susceptance() -> None:
    def fault(fault_type: str, susceptance: float):
        line = IecLine(1, 2, 0.5 + 1.75j, 1.25 + 6j, susceptance)
        return solve_elplek_iec_fault(
            fault_bus_id=2,
            system_voltage=20000,
            fault_type=fault_type,
            feeders=[FEEDER],
            lines=[line],
        )

    voltage = 1.1 * 20000 / sqrt(3)
    positive = 1.1 * FEEDER.impedance + 0.5 + 1.75j
    result = fault("three_phase", 0.0)
    assert abs(result.fault.phase_currents[0]) == pytest.approx(voltage / abs(positive))
    ratio = 0.4 * positive.real / (0.4 * positive.imag)
    assert result.peak_factor == pytest.approx(1.02 + 0.98 * exp(-3 * ratio))
    zero = 1.1 * FEEDER.zero + 3 * FEEDER.neutral + 1.25 + 6j
    plain, charged = (fault("single_line_to_ground", value) for value in (0.0, 5e-3))
    expected = 3 * voltage / abs(2 * positive + zero)
    for result in (plain, charged):
        assert abs(result.fault.phase_currents[0]) == pytest.approx(expected)
    sending, receiving = plain.line_currents[0]
    assert abs(sending[0]) == pytest.approx(abs(receiving[0])) == pytest.approx(expected)
    assert abs(sending[1]) == pytest.approx(0, abs=1e-6)
    # Only the currents shown at the line ends contain the charging current.
    source = -charged.fault.zero_current * (1.1 * FEEDER.zero + 3 * FEEDER.neutral)
    assert charged.line_currents[0][0][1] == pytest.approx(source * 2.5e-3j)


def test_line_on_the_generator_bus_ends_the_power_station() -> None:
    line = IecLine(2, 3, 0.1 + 0.3j, 0.3 + 1j)
    expected = _corrected_by_hand(
        GENERATOR.correction_factor, TRANSFORMER.correction_factor, lines=[line]
    )
    assert _same_fault(_station(lines=[line]), expected)


def test_invalid_inputs_are_refused() -> None:
    with pytest.raises(ValueError, match="fault_type"):
        solve_elplek_iec_fault(
            fault_bus_id=1, system_voltage=20000, fault_type="other", feeders=[FEEDER]
        )
    with pytest.raises(ValueError, match="Unknown fault bus"):
        solve_elplek_iec_fault(fault_bus_id=9, system_voltage=20000, feeders=[FEEDER])
    with pytest.raises(ValueError, match="At least one"):
        solve_elplek_iec_fault(fault_bus_id=1, system_voltage=20000, load_buses=[1])
    with pytest.raises(ValueError, match="two different buses"):
        IecLine(1, 1, 1j, 1j)
    with pytest.raises(ValueError, match="not zero"):
        IecLine(1, 2, 0j, 1j)
    with pytest.raises(ValueError, match="nominal_voltage"):
        replace(FEEDER, nominal_voltage=0)
