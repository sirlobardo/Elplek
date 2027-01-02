import importlib.util
from dataclasses import replace
from math import exp, log, sqrt
from pathlib import Path

import pytest

from elplek import (
    IecAutotransformer,
    IecCoupledLines,
    IecFeeder,
    IecGenerator,
    IecIdealTransformer,
    IecInductionMotor,
    IecLine,
    IecSynchronousMotor,
    IecThreeWindingTransformer,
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
    readings = (
        comparator.READINGS,
        comparator.STATION_READINGS,
        comparator.LINE_READINGS,
        comparator.CONNECTION_READINGS,
        comparator.SYNCHRONOUS_READINGS,
        comparator.THREE_WINDING_READINGS,
        comparator.LOW_VOLTAGE_READINGS,
        comparator.PARALLEL_READINGS,
        comparator.AUTOTRANSFORMER_READINGS,
        comparator.COUPLED_READINGS,
        comparator.IDEAL_READINGS,
    )
    assert len(results) == sum(map(len, readings)) == 181
    for case, errors in results.items():
        assert errors
        for name, (error, limit) in errors.items():
            assert error <= limit, (case, name)


@pytest.mark.parametrize(
    ("voltage", "factor"), [(1001, 1.1), (1000, 1.05), (101, 1.05), (100, 1.0)]
)
def test_voltage_factor_limits(voltage: float, factor: float) -> None:
    assert iec_voltage_factor(voltage) == factor


@pytest.mark.parametrize(
    ("voltage", "power", "ratio"),
    [(999, 5e5, 0.15), (1000, 5e5, 0.07), (1000, 1e8, 0.05), (999, 1e8, 0.15)],
)
def test_synchronous_machine_peak_resistance_classes(
    voltage: float, power: float, ratio: float
) -> None:
    generator = replace(GENERATOR, nominal_voltage=voltage, nominal_power=power)
    assert generator.peak_resistance == pytest.approx(ratio * generator.subtransient_reactance)
    motor = IecSynchronousMotor(1, voltage, power, 0.03, 2.0, 2.6, voltage)
    assert motor.peak_resistance == pytest.approx(ratio * 2.0)


@pytest.mark.parametrize(
    ("voltage", "power", "pole_pairs", "ratio"),
    [(1000, 2e6, 1, 0.42), (1001, 2e6, 1, 0.1), (1001, 2e6, 3, 0.15), (1001, 5e4, 1, 0.15)],
)
def test_induction_motor_resistance_classes(
    voltage: float, power: float, pole_pairs: float, ratio: float
) -> None:
    motor = IecInductionMotor(1, voltage, power, 0.88, 0.95, 5.5, pole_pairs)
    assert motor.impedance.real / motor.impedance.imag == pytest.approx(ratio)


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


@pytest.mark.parametrize("fault_type", ["three_phase", "single_line_to_ground"])
def test_parallel_units_equal_separate_ones_without_correction(fault_type: str) -> None:
    transformer = replace(TRANSFORMER, neutral=0.5 + 0.5j, no_load_current=10)
    network = dict(
        fault_bus_id=2,
        system_voltage=6000,
        fault_type=fault_type,
        load_buses=[2],
        impedance_correction=False,
    )
    single = _station(generators=[GENERATOR] * 2, transformers=[transformer] * 3, **network)
    grouped = _station(
        generators=[replace(GENERATOR, parallel=2)],
        transformers=[replace(transformer, parallel=3)],
        **network,
    )

    def values(result) -> list[float]:
        generator = abs(sum(currents[0] for currents in result.generator_currents))
        fault = abs(result.fault.phase_currents[0])
        return [fault, result.peak_current, result.breaking_current, generator]

    # Separate transformers earth the delta bus through 1 Mohm each, a group
    # through one such resistance.
    assert values(grouped) == pytest.approx(values(single), rel=1e-5)


def test_parallel_units_keep_the_generator_factor_but_not_that_of_the_transformer() -> None:
    generator = replace(GENERATOR, parallel=2).group()
    assert generator.correction_factor == pytest.approx(GENERATOR.correction_factor)
    transformer = replace(TRANSFORMER, parallel=3)
    expected = 0.95 * 1.1 / (1 + 0.6 * (2 * 25e6 / 20000**2) / 3)
    assert transformer.correction_factor == pytest.approx(expected)
    assert transformer.group().correction_factor == pytest.approx(expected)


def test_parallel_transformers_give_a_station_two_factors() -> None:
    reactance = 2 * 25e6 / 20000**2
    generator_factor, transformer_factor = (
        1.1 / (1 + abs(0.11 * 5e6 / 6000**2 - value) * 0.6) for value in (reactance, reactance / 3)
    )
    result = _station(transformers=[replace(TRANSFORMER, parallel=3)])
    expected = _station(
        generators=[
            replace(
                GENERATOR,
                resistance=generator_factor * GENERATOR.resistance,
                subtransient_reactance=generator_factor * GENERATOR.subtransient_reactance,
            )
        ],
        transformers=[
            replace(
                TRANSFORMER,
                impedance=transformer_factor * TRANSFORMER.impedance / 3,
                no_load_current=3.0,
            )
        ],
        impedance_correction=False,
    )
    assert _same_fault(result, expected)


@pytest.mark.parametrize("parallel", [0, 0.5, float("nan")])
def test_number_of_parallel_units_is_checked(parallel: float) -> None:
    for item in (GENERATOR, TRANSFORMER):
        with pytest.raises(ValueError, match="parallel"):
            replace(item, parallel=parallel)


def test_fault_on_the_station_bus_leaves_the_transformer_uncorrected() -> None:
    at_bus = dict(fault_bus_id=2, system_voltage=6000)
    expected = _corrected_by_hand(GENERATOR.correction_factor, 1.0, **at_bus)
    assert _same_fault(_station(**at_bus), expected)


def test_another_component_on_the_bus_ends_the_power_station() -> None:
    expected = _corrected_by_hand(
        GENERATOR.correction_factor, TRANSFORMER.correction_factor, load_buses=[2]
    )
    assert _same_fault(_station(load_buses=[2]), expected)


def test_station_bus_fault_with_auxiliary_transformer() -> None:
    auxiliary = replace(TRANSFORMER, from_bus=2, to_bus=3, from_voltage=6000, to_voltage=400)
    network = dict(transformers=[TRANSFORMER, auxiliary], load_buses=[3])
    _station(**network)
    at_bus = dict(network, fault_bus_id=2, system_voltage=6000)
    with pytest.raises(ValueError, match="fault_at_auxiliary"):
        _station(**at_bus)
    assert _station(**at_bus, impedance_correction=False)
    for at_auxiliary, factor in (
        (False, 1.0),
        (True, 1.1 / (1 - 2 * 25e6 / 20000**2 * 0.6)),
    ):
        expected = _corrected_by_hand(
            GENERATOR.correction_factor,
            factor,
            fault_bus_id=2,
            system_voltage=6000,
        )
        result = _station(**at_bus, fault_at_auxiliary=at_auxiliary)
        # the unit without load has only its magnetizing current
        assert abs(result.fault.phase_currents[0]) == pytest.approx(
            abs(expected.fault.phase_currents[0]), rel=1e-3
        )
        # the same without an auxiliary transformer
        alone = _station(fault_bus_id=2, system_voltage=6000, fault_at_auxiliary=at_auxiliary)
        assert _same_fault(alone, expected)


def test_fault_at_auxiliary_has_no_effect_elsewhere() -> None:
    assert _same_fault(_station(fault_at_auxiliary=True), _station())
    # nor is it needed for a station that is not the one with the fault
    auxiliary = replace(TRANSFORMER, from_bus=2, to_bus=3, from_voltage=6000, to_voltage=400)
    _station(
        transformers=[TRANSFORMER, auxiliary],
        generators=[GENERATOR, replace(GENERATOR, bus_id=1, nominal_voltage=20000)],
    )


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


def test_synchronous_motor_feeds_the_fault_like_a_corrected_generator() -> None:
    motor = IecSynchronousMotor(1, 6300, 3e6, 0.03, 2.0, 2.6, 6000)
    factor = 1.1 * (6000 / 6300) / (1 + 2.0 * 3e6 / 6300**2 * 0.6)
    assert motor.correction_factor == pytest.approx(factor)
    voltage = 1.1 * 6000 / sqrt(3)

    def fault(fault_type: str, **options):
        return solve_elplek_iec_fault(
            fault_bus_id=1,
            system_voltage=6000,
            fault_type=fault_type,
            synchronous_motors=[motor],
            **options,
        )

    result = fault("three_phase")
    current = voltage / (factor * abs(0.03 + 2j))
    assert abs(result.fault.phase_currents[0]) == pytest.approx(current)
    assert abs(result.synchronous_motor_currents[0][0]) == pytest.approx(current)
    assert result.motor_currents == ()
    # mu of IEC 60909 at 0.1 s; the whole current comes from the motor.
    ratio = current / (3e6 / (sqrt(3) * 6300))
    mu = 0.62 + 0.72 * exp(-0.32 * ratio)
    assert result.breaking_current == pytest.approx(current * mu, rel=1e-3)
    assert result.peak_factor == pytest.approx(1.02 + 0.98 * exp(-3 * 0.07))

    plain = fault("line_to_line_ab", impedance_correction=False)
    expected = sqrt(3) * voltage / abs(0.06 + 4.3j)
    assert abs(plain.fault.phase_currents[0]) == pytest.approx(expected)
    with pytest.raises(ValueError, match="quadrature"):
        replace(motor, quadrature_subtransient_reactance=0)


def test_synchronous_motor_on_the_generator_bus_ends_the_power_station() -> None:
    motor = IecSynchronousMotor(2, 6300, 3e6, 0.03, 2.0, 2.6, 6000)
    with_motor = _station(synchronous_motors=[motor])
    # A load on the same bus already ends it, so adding one changes nothing.
    assert _same_fault(with_motor, _station(synchronous_motors=[motor], load_buses=[2]))


THREE_WINDING = IecThreeWindingTransformer(
    (1, 2, 3), (20000, 6000, 10000), (2.0, 3.0, 0.2), (0.1, 0.012, 0.03), 25e6
)


@pytest.mark.parametrize("connection", ["Y-Y-Y", "Y-Y-D"])
def test_three_winding_pairs_have_the_given_impedances(connection: str) -> None:
    item = replace(THREE_WINDING, connection=connection, clock=11 if connection[-1] == "D" else 1)
    matrix = item.admittance("positive", (1.0, 1.0, 1.0), False, True)

    def pair(fed: int, shorted: int) -> complex:
        # Feed one winding, short another and leave the third open.
        third = 3 - fed - shorted
        coupling = matrix[fed, third] * matrix[third, fed] / matrix[third, third]
        return 1 / (matrix[fed, fed] - coupling)

    ohms = item.resistances
    assert pair(0, 1) == pytest.approx(ohms[0] + ohms[1] * (20 / 6) ** 2 + 2j, rel=1e-4)
    assert pair(0, 2) == pytest.approx(ohms[0] + ohms[2] * 2**2 + 3j, rel=1e-4)
    assert pair(1, 2) == pytest.approx(ohms[1] + ohms[2] * 0.6**2 + 0.2j, rel=1e-4)


def test_three_winding_correction_relates_every_reactance_to_side_one() -> None:
    expected = [0.95 * 1.1 / (1 + 0.6 * x * 25e6 / 20000**2) for x in (2.0, 3.0, 0.2)]
    assert THREE_WINDING.correction_factors == pytest.approx(expected)


def test_delta_tertiary_turns_the_sequences_in_opposite_directions() -> None:
    lagging = replace(THREE_WINDING, connection="Y-Y-D")
    factors = (1.0, 1.0, 1.0)
    positive = lagging.admittance("positive", factors, False, True)
    negative = lagging.admittance("negative", factors, False, True)
    plain = lagging.admittance("positive", factors, False, False)
    turn = complex(sqrt(3) / 2, 0.5)
    assert positive[0, 2] == pytest.approx(plain[0, 2] * turn)
    assert positive[2, 0] == pytest.approx(plain[2, 0] * turn.conjugate())
    assert negative[0, 2] == pytest.approx(plain[0, 2] * turn.conjugate())
    leading = replace(lagging, clock=11).admittance("positive", factors, False, True)
    assert leading == pytest.approx(negative)


def test_earth_fault_on_the_delta_side_keeps_the_currents_elplek_shows() -> None:
    result = solve_elplek_iec_fault(
        fault_bus_id=3,
        system_voltage=10000,
        fault_type="single_line_to_ground",
        feeders=[FEEDER],
        generators=[GENERATOR],
        three_winding_transformers=[replace(THREE_WINDING, connection="Y-Y-D")],
    )
    assert abs(result.fault.phase_currents[0]) < 0.1
    # A delta winding would pass no zero sequence; Elplek's equations do.
    currents = [abs(value) for value in result.feeder_currents[0]]
    assert min(currents) > 1000
    assert max(currents) == pytest.approx(min(currents), rel=1e-3)


def test_three_winding_transformer_counts_as_auxiliary_at_a_station() -> None:
    auxiliary = replace(THREE_WINDING, buses=(2, 3, 4), voltages=(6000, 3000, 400))
    _station(three_winding_transformers=[auxiliary])
    with pytest.raises(ValueError, match="auxiliary transformer"):
        _station(three_winding_transformers=[auxiliary], fault_bus_id=2, system_voltage=6000)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"buses": (1, 2, 2)}, "different"),
        ({"buses": (1, 2)}, "three values"),
        ({"reactances": (2.0, 0.0, 0.2)}, "reactances"),
        ({"resistances": (0.1, -0.1, 0.0)}, "resistances"),
        ({"connection": "Y-D-D"}, "connection"),
        ({"connection": "Y-Y-D", "neutrals": (0j, 0j, 1j)}, "no neutral"),
        ({"clock": 5}, "clock"),
    ],
)
def test_invalid_three_winding_transformers_are_refused(changes: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        replace(THREE_WINDING, **changes)


AUTOTRANSFORMER = IecAutotransformer(
    (1, 3, 4), (20000, 6000, 10000), (0.2 + 2j, 0.03 + 0.3j, 0.1 + 1j), 0.5 + 0.5j
)


@pytest.mark.parametrize("tertiary", ["D", "Y"])
def test_autotransformer_short_circuit_impedance(tertiary: str) -> None:
    """Elplek's value; from the windings one expects ``Z1 + r^2 Z2``."""
    source = IecFeeder(1, 20000, 1e-9j, 1e-9j, 1e-9j)
    result = solve_elplek_iec_fault(
        fault_bus_id=3,
        system_voltage=6000,
        feeders=[source],
        autotransformers=[replace(AUTOTRANSFORMER, tertiary=tertiary)],
    )
    series, common, _ = AUTOTRANSFORMER.impedances
    ratio = 14 / 6
    primary = series + common * (-(ratio**2) if tertiary == "Y" else ratio * (1 + 20 / 6))
    expected = 1.1 * 6000 / sqrt(3) / (primary * (6 / 20) ** 2)
    assert abs(result.fault.phase_currents[0]) == pytest.approx(abs(expected), rel=1e-6)


def test_autotransformer_on_the_generator_bus_ends_a_power_station() -> None:
    """From ``FindPowerStations``; not read in Elplek."""
    item = replace(AUTOTRANSFORMER, buses=(2, 3, 4), voltages=(6000, 3000, 400))
    with_item = _station(autotransformers=[item])
    with_load = _station(load_buses=[2])
    assert with_item.fault.phase_currents[0] == pytest.approx(
        with_load.fault.phase_currents[0], rel=1e-6
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"buses": (1, 3, 3)}, "different"),
        ({"impedances": (2j, 1j)}, "three values"),
        ({"voltages": (6000, 6000, 400)}, "below the primary"),
        ({"voltages": (20000, 6000, 0)}, "voltages"),
        ({"tertiary": "Z"}, "tertiary"),
    ],
)
def test_invalid_autotransformers_are_refused(changes: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        replace(AUTOTRANSFORMER, **changes)


COUPLED = IecCoupledLines(
    (IecLine(1, 2, 0.5 + 1.75j, 1.25 + 6j, 2e-3), IecLine(1, 2, 0.9 + 2.4j, 1.8 + 7.8j, 1e-3)),
    (0.75 + 4j,),
    middle=0.3,
)


def _coupled_fault(fault_type: str, **options):
    case = dict(fault_bus_id=2, system_voltage=20000, feeders=[FEEDER])
    return solve_elplek_iec_fault(fault_type=fault_type, **{**case, **options})


@pytest.mark.parametrize("fault_type", ["three_phase", "single_line_to_ground"])
def test_uncoupled_lines_equal_single_lines(fault_type: str) -> None:
    lines = tuple(replace(line, susceptance=0.0) for line in COUPLED.lines)
    group = replace(COUPLED, lines=lines, mutual=(0j,))
    grouped = _coupled_fault(fault_type, coupled_lines=[group])
    single = _coupled_fault(fault_type, lines=lines)
    assert grouped.fault.phase_currents == pytest.approx(single.fault.phase_currents, abs=1e-6)
    for left, right in zip(grouped.coupled_line_currents[0], single.line_currents, strict=True):
        for end in (0, 1):
            assert left[end] == pytest.approx(right[end], abs=1e-6)


def test_mutual_impedance_of_equal_lines() -> None:
    """Two equal lines in parallel have the zero-sequence impedance ``(Z0 + Zm) / 2``."""
    line = IecLine(1, 2, 0.5 + 1.75j, 1.25 + 6j)
    group = IecCoupledLines((line, line), (0.75 + 4j,))
    result = _coupled_fault("single_line_to_ground", coupled_lines=[group])
    equivalent = IecLine(1, 2, (0.5 + 1.75j) / 2, (2 + 10j) / 2)
    expected = _coupled_fault("single_line_to_ground", lines=[equivalent])
    assert result.fault.phase_currents[0] == pytest.approx(expected.fault.phase_currents[0])


def test_middle_nodes_with_and_without_buses() -> None:
    reduced = _coupled_fault("single_line_to_ground", coupled_lines=[COUPLED])
    group = replace(COUPLED, middle_buses=(5, 6))
    full = _coupled_fault("single_line_to_ground", coupled_lines=[group])
    assert reduced.fault.phase_currents == pytest.approx(full.fault.phase_currents, abs=1e-6)


def test_coupled_lines_on_the_generator_bus_end_a_power_station() -> None:
    """From ``FindPowerStations``; not read in Elplek."""
    lines = tuple(IecLine(2, 3, 0.1 + 0.3j, 0.3 + 1j) for _ in range(2))
    with_lines = _station(coupled_lines=[IecCoupledLines(lines, (0.1 + 0.5j,))])
    with_load = _station(load_buses=[2])
    assert with_lines.fault.phase_currents[0] == pytest.approx(
        with_load.fault.phase_currents[0], rel=1e-6
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"lines": COUPLED.lines[:1], "mutual": ()}, "two to eight"),
        ({"mutual": (1j, 1j)}, "each pair"),
        ({"mutual": (complex("nan"),)}, "finite"),
        ({"middle": 1.0}, "between 0 and 1"),
        ({"middle_buses": (5,)}, "one bus for each line"),
        ({"middle_buses": (5, 5)}, "differ"),
        ({"middle_buses": (5, 2)}, "differ"),
    ],
)
def test_invalid_coupled_lines_are_refused(changes: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        replace(COUPLED, **changes)


def _two_winding_fault(fault_type: str, bus: int = 2, **options):
    case = dict(
        fault_bus_id=bus,
        system_voltage=6000 if bus == 2 else 20000,
        feeders=[FEEDER],
        generators=[GENERATOR],
        motors=[MOTOR],
        impedance_correction=False,
    )
    return solve_elplek_iec_fault(fault_type=fault_type, **{**case, **options})


@pytest.mark.parametrize("bus", [1, 2])
@pytest.mark.parametrize("fault_type", ["three_phase", "line_to_line_ab", "single_line_to_ground"])
@pytest.mark.parametrize("connection", ["Y-Y", "Y-D", "D-Y", "D-D"])
def test_ideal_transformer_is_the_limit_of_a_small_leakage(
    connection: str, fault_type: str, bus: int
) -> None:
    changes = {"connection": connection}
    if connection[0] == "Y":
        changes["neutral"] = 0.5 + 0.5j
    if connection[-1] == "Y":
        changes["to_neutral"] = 0.05 + 0.05j
    transformer = replace(TRANSFORMER, **changes)
    ideal = _two_winding_fault(
        fault_type, bus, transformers=[transformer], ideal_transformers=True
    )
    small = replace(transformer, impedance=1e-5j, zero=1e-5j, no_load_current=1e-3)
    nearly = _two_winding_fault(fault_type, bus, transformers=[small])
    for left, right in zip(
        (ideal.fault.phase_currents, *ideal.generator_currents, *ideal.feeder_currents),
        (nearly.fault.phase_currents, *nearly.generator_currents, *nearly.feeder_currents),
        strict=True,
    ):
        assert left == pytest.approx(right, rel=1e-3, abs=2)


def test_ideal_button_leaves_autotransformers_alone() -> None:
    case = dict(fault_bus_id=3, system_voltage=20000, feeders=[FEEDER])
    case["autotransformers"] = [AUTOTRANSFORMER]
    plain = solve_elplek_iec_fault(**case)
    assert solve_elplek_iec_fault(**case, ideal_transformers=True) == plain


@pytest.mark.parametrize("clock", [1, 11])
def test_ideal_unit_is_an_ideal_wye_delta_transformer(clock: int) -> None:
    """The same currents as a 1:1 transformer with the button down."""
    unit = IecIdealTransformer(1, 2, clock=clock, grounded=True)
    transformer = replace(TRANSFORMER, to_voltage=20000, clock=clock)
    for fault_type in ("line_to_line_ab", "single_line_to_ground"):
        own = _two_winding_fault(fault_type, 1, ideal_units=[unit])
        button = _two_winding_fault(
            fault_type, 1, transformers=[transformer], ideal_transformers=True
        )
        assert own.fault.phase_currents == pytest.approx(button.fault.phase_currents)
        assert own.generator_currents[0] == pytest.approx(button.generator_currents[0])


def test_double_earth_fault_without_zero_sequence_impedance_is_exact() -> None:
    """Elplek shows the three-phase current in all phases here, see SOURCE_MAP.md."""
    case = dict(ideal_units=[IecIdealTransformer(1, 2, grounded=True)], generators=[])
    three_phase = _two_winding_fault("three_phase", 1, **case).fault.phase_currents[0]
    phases = _two_winding_fault("double_line_to_ground_ab", 1, **case).fault.phase_currents
    assert [abs(value) for value in phases] == pytest.approx(
        [sqrt(3) * abs(three_phase)] * 2 + [0], abs=1e-6
    )


def test_ideal_unit_ends_a_power_station() -> None:
    """From ``FindPowerStations``; not read in Elplek."""
    with_unit = _station(ideal_units=[IecIdealTransformer(2, 3)])
    with_load = _station(load_buses=[2])
    assert with_unit.fault.phase_currents[0] == pytest.approx(
        with_load.fault.phase_currents[0], rel=1e-6
    )


def test_ideal_unit_needs_two_buses() -> None:
    with pytest.raises(ValueError, match="different"):
        IecIdealTransformer(1, 1)


def test_delta_wye_is_the_mirrored_wye_delta() -> None:
    # A transformer without resistance, given from its other side.
    wye_delta = replace(TRANSFORMER, impedance=2j, zero=1.6j, neutral=0.5j, no_load_current=9)
    delta_wye = replace(
        wye_delta,
        from_bus=2,
        to_bus=1,
        from_voltage=6000,
        to_voltage=20000,
        impedance=2j * 0.09,
        zero=1.6j * 0.09,
        no_load_current=9 / 0.3,
        neutral=0j,
        to_neutral=0.5j,
        connection="D-Y",
        clock=11,
    )
    for sequence in ("positive", "negative", "zero"):
        first = wye_delta.admittance(sequence, 0.97, False, True)
        second = delta_wye.admittance(sequence, 0.97, False, True)[::-1, ::-1]
        # The no-load reactance includes half the leakage of the fed side.
        assert second == pytest.approx(first, rel=1e-9, abs=1e-12), sequence


def test_connections_pass_zero_sequence_as_expected() -> None:
    def zero(connection: str, **changes):
        item = replace(TRANSFORMER, connection=connection, **changes)
        return item.admittance("zero", 1.0, False, True)

    delta_delta = zero("D-D")
    assert delta_delta.tolist() == [[1e-6, 0], [0, 1e-6]]
    wye_wye = zero("Y-Y", neutral=1 + 2j, to_neutral=0.3j)
    ratio = 20000 / 6000
    series = 0.3 + 1.6j + 3 * (1 + 2j) + 3 * 0.3j * ratio**2
    assert wye_wye[0, 1] == pytest.approx(-ratio / series, rel=3e-3)
    for connection, earthed in (("Y-D", 0), ("D-Y", 1)):
        matrix = zero(connection)
        assert matrix[0, 1] == matrix[1, 0] == 0
        assert abs(matrix[earthed, earthed]) > 0.1
        assert matrix[1 - earthed, 1 - earthed] == 1e-6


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
    with pytest.raises(ValueError, match="connection"):
        replace(TRANSFORMER, connection="Y-Z")
    with pytest.raises(ValueError, match="delta winding has no neutral"):
        replace(TRANSFORMER, connection="D-Y", neutral=1j)
    with pytest.raises(ValueError, match="zero_reactance"):
        replace(TRANSFORMER, zero=0j)
    with pytest.raises(ValueError, match="nominal_voltage"):
        replace(FEEDER, nominal_voltage=0)
