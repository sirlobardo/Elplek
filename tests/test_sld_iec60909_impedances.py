from __future__ import annotations

import sys
from dataclasses import replace
from math import pi, sqrt
from pathlib import Path

import pytest

from elplek import (
    IecCapacitor,
    IecFeeder,
    IecGenerator,
    IecImpedance,
    IecSequenceImpedance,
    IecTransformer,
    solve_elplek_iec_fault,
)
from elplek.sld import SldComponent, SldDiagram, SldError
from elplek.sld_iec60909 import sld_iec_network, solve_sld_iec_fault

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_iec60909_impedances as reference  # noqa: E402
from compare_sld_iec60909_fault import SAVED, YD, _drawn  # noqa: E402

FEEDER = IecFeeder(1, 20000, 0.1 + 1j, 0.2 + 2j, 0.4 + 3j)
VOLTAGE = 1.1 * 20000 / sqrt(3)
SOURCE_IMPEDANCE = 1.1 * FEEDER.impedance  # with the voltage factor
X, Y = 160, 160


def drawn(symbol: str, label: str, x: int, y: int, **parameters: float) -> SldComponent:
    return _drawn(symbol, label, (x, y), parameters)


SOURCE = drawn("feeder_d", "F1", X, Y, Vpp=20000, R1=0.04, X1=0.4, R0=0.16, X0=1.6)
SHORT = drawn("Short_d", "", X, Y)


def diagram(*components: SldComponent) -> SldDiagram:
    return replace(SAVED, components=(SOURCE, SHORT, *components))


def test_impedances_reproduce_elplek() -> None:
    errors = reference.compare()
    assert len(errors) == 252
    assert not {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]}


@pytest.mark.parametrize(
    ("impedance", "isolating", "factor"),
    [(3 + 4j, False, 2.5), (3 - 4j, False, 0.4), (3 + 4j, True, 0.4), (3 - 4j, True, 2.5)],
)
def test_impedance_at_20_hz(impedance: complex, isolating: bool, factor: float) -> None:
    """Elplek scales the susceptance, and for an isolating impedance the wrong way."""
    item = IecImpedance(1, 2, impedance, isolating)
    for sequence in ("positive", "negative", "zero"):
        value = item.admittance(sequence)
        assert value == pytest.approx(1 / impedance)
        peak = item.admittance(sequence, peak=True)
        assert peak == pytest.approx(complex(value.real, factor * value.imag))


def test_impedances_that_elplek_changes() -> None:
    assert IecImpedance(1, 2, -3 + 4j).admittance("zero") == pytest.approx(-0.25j)
    assert IecImpedance(1, 2, 0j).admittance("zero") == pytest.approx(1e4)
    stiff = IecSequenceImpedance(1, 2, -3 + 4j, 0j, 5j)
    assert stiff.admittance("positive") == pytest.approx(1 / (-3 + 4j))
    assert abs(stiff.admittance("negative")) >= 1e6


def test_capacitor_and_sequence_impedance_at_20_hz() -> None:
    capacitor = IecCapacitor(1, 2, 0.01)
    assert capacitor.admittance("zero") == 0.01j
    assert capacitor.admittance("zero", peak=True) == pytest.approx(0.004j)
    item = IecSequenceImpedance(1, 2, 1 + 3j, 2 + 5j, 4 + 9j)
    assert item.admittance("zero", peak=True) == 1 / (4 + 9j)


def test_sequence_impedance_behind_a_feeder() -> None:
    """In series with the source in every sequence."""
    item = IecSequenceImpedance(1, 2, 1 + 3j, 2 + 5j, 4 + 9j)
    result = solve_elplek_iec_fault(
        fault_bus_id=2, system_voltage=20000, fault_type="single_line_to_ground",
        feeders=[FEEDER], impedances=[item],
    )  # fmt: skip
    source = 1.1 * (FEEDER.impedance + FEEDER.negative + FEEDER.zero)
    expected = 3 * VOLTAGE / (source + 7 + 17j)
    assert result.fault.phase_currents[0] == pytest.approx(expected)
    into, out = result.impedance_currents[0]
    assert into == out == pytest.approx(result.fault.phase_currents, abs=1e-6)


@pytest.mark.parametrize("ends", [(1, 0), (0, 1)])
def test_earthed_impedance_is_in_parallel(ends: tuple[int, int]) -> None:
    """The voltage of the fault is at the impedance, which turns the current of the source."""
    item = IecImpedance(*ends, 3 + 4j)
    result = solve_elplek_iec_fault(
        fault_bus_id=1, system_voltage=20000, feeders=[FEEDER], impedances=[item]
    )
    total = VOLTAGE * (1 / SOURCE_IMPEDANCE + 1 / (3 + 4j))
    assert result.fault.phase_currents[0] == pytest.approx(total)
    # what the fault draws through the impedance flows from earth into the bus
    into, out = result.impedance_currents[0]
    sign = 1 if ends[1] else -1
    assert into[0] == out[0] == pytest.approx(sign * VOLTAGE / (3 + 4j))


def test_isolating_impedance_has_a_current_on_one_side_only() -> None:
    def solve(bus: int):
        return solve_elplek_iec_fault(
            fault_bus_id=bus, system_voltage=20000, feeders=[FEEDER],
            impedances=[IecImpedance(1, 2, 3 + 4j, isolating=True)],
        )  # fmt: skip

    behind = solve(2)
    assert behind.fault.phase_currents[0] == pytest.approx(VOLTAGE / (3 + 4j))
    assert behind.feeder_currents[0] == (0, 0, 0)
    into, out = behind.impedance_currents[0]
    assert into == (0, 0, 0)
    assert out == pytest.approx(behind.fault.phase_currents)
    # the bus behind follows the voltage of the other one without any current
    before = solve(1)
    assert before.fault.phase_currents[0] == pytest.approx(VOLTAGE / SOURCE_IMPEDANCE)
    assert abs(before.impedance_currents[0][1][0]) < 1e-6


@pytest.mark.parametrize(
    ("item", "ends_station"),
    [
        (None, False),
        (IecImpedance(2, 3, 1 + 1j, isolating=True), False),
        (IecImpedance(2, 3, 1 + 1j), True),
        (IecImpedance(3, 2, 1 + 1j), True),
        (IecCapacitor(2, 0, 1e-9), True),
        (IecSequenceImpedance(2, 3, 1j, 1j, 1j), True),
    ],
)
def test_components_that_end_a_power_station(item, ends_station: bool) -> None:
    generator = IecGenerator(2, 6000, 5e6, 0.8, 0.002, 0.11, 0.12, 0.05)
    unit = IecTransformer(1, 2, 20000, 6000, 0.2 + 2j, 0.3 + 1.6j, 25e6, 1.0)
    result = solve_elplek_iec_fault(
        fault_bus_id=1, system_voltage=20000, generators=[generator], transformers=[unit],
        impedances=[item] if item else [],
    )  # fmt: skip
    alone = solve_elplek_iec_fault(
        fault_bus_id=1, system_voltage=20000, generators=[generator], transformers=[unit]
    )
    same = result.fault.phase_currents[0] == pytest.approx(alone.fault.phase_currents[0], rel=1e-4)
    assert same is not ends_station


def test_values_are_checked() -> None:
    with pytest.raises(ValueError, match="finite"):
        IecImpedance(1, 2, complex("inf"))
    with pytest.raises(ValueError, match="non-negative"):
        IecCapacitor(1, 2, -1)
    with pytest.raises(ValueError, match="two different buses"):
        IecSequenceImpedance(1, 1, 1j, 1j, 1j)
    with pytest.raises(ValueError, match="finite"):
        IecSequenceImpedance(1, 2, 1j, 1j, complex("nan"))


def test_parameters_from_a_diagram() -> None:
    parts = (
        drawn("imped_r", "Z1", X, Y, R=3, X=4),
        drawn("isol_a", "I1", X, Y, R=1, X=-2),
        drawn("Z012_a", "S1", X, Y, **reference.SEQUENCE),
        drawn("Cap_d", "C1", X, Y, C=1e-3, Np=3, Ns=2),
    )
    impedance, isolating, sequence, capacitor = sld_iec_network(
        replace(diagram(*parts), frequency=60)
    ).impedances
    assert (impedance.impedance, impedance.isolating) == (3 + 4j, False)
    assert (isolating.impedance, isolating.isolating) == (1 - 2j, True)
    assert (sequence.positive, sequence.negative, sequence.zero) == (1 + 3j, 2 + 5j, 4 + 9j)
    assert capacitor.susceptance == pytest.approx(2 * pi * 60 * 1.5e-3)
    assert len({item.from_bus for item in (impedance, isolating, sequence, capacitor)}) == 1


def test_ends_at_earth() -> None:
    impedance = drawn("imped_r", "Z1", X, Y, R=3, X=4)
    first, second = (drawn("ground_a", "", x, Y) for x in (X + 32, X + 64))
    beyond = drawn("imped_r", "Z2", X + 32, Y, R=3, X=4)
    network = sld_iec_network(diagram(impedance, first))
    assert network.impedances[0].to_bus == 0
    # Z2 lies between two points of the earth
    assert sld_iec_network(diagram(impedance, first, beyond, second)).impedances == (
        network.impedances
    )
    for x in (X, X + 32):
        earth = drawn("ground_a", "", x, Y + 32)
        source = drawn("isol_a", "I1", x, Y, R=3, X=4)
        link = drawn("imped_r", "Z1", X, Y, R=3, X=4)
        with pytest.raises(SldError, match="I1 has an earthed terminal"):
            sld_iec_network(diagram(link, source, earth))


@pytest.mark.parametrize("turned", [False, True])
def test_current_transformer_before_an_earthed_impedance(turned: bool) -> None:
    """Turned, the impedance and not the rest of the network is on its first side."""
    meter = drawn("CurrTrafo_l", "CT1", X + 32, Y) if turned else drawn("CurrTrafo_r", "CT1", X, Y)
    impedance = drawn("imped_r", "Z1", X + 32, Y, R=3, X=4)
    result = solve_sld_iec_fault(diagram(meter, impedance, drawn("ground_a", "", X + 64, Y)))
    assert abs(result["Z1"][0][0]) == pytest.approx(VOLTAGE / 5)
    sign = -1 if turned else 1
    assert [sign * value for value in result["CT1"][0]] == pytest.approx(result["Z1"][0])


@pytest.mark.parametrize("symbol", ["imped_d", "isol_a"])
def test_current_transformer_behind_an_impedance(symbol: str) -> None:
    """The short circuit is behind the current transformer."""
    impedance = drawn(symbol, "Z1", X, Y, R=3, X=4)
    meter = drawn("CurrTrafo_r", "CT1", X, Y + 32)
    short = drawn("Short_d", "", X + 32, Y + 32)
    result = solve_sld_iec_fault(
        replace(SAVED, components=(SOURCE, short, impedance, meter)), "single_line_to_ground"
    )
    fault = result.solution.fault.phase_currents
    assert abs(fault[0]) > 1000
    assert result["CT1"][0] == pytest.approx(fault, abs=1e-6)
    assert result["Z1"][1] == pytest.approx(fault, abs=1e-6)


@pytest.mark.parametrize(
    ("symbol", "values"),
    [
        ("imped_d", {"R": 3, "X": 4}),
        ("isol_a", {"R": 3, "X": 4}),
        ("Z012_a", reference.SEQUENCE),
        ("Cap_d", {"C": 1e-3}),
    ],
)
def test_voltage_level_crosses_the_components(symbol: str, values: dict[str, float]) -> None:
    unit = drawn("TrafoYD_u", "T1", X, Y, **{**YD, "Vs1": 21000})
    link = drawn(symbol, "Z1", X, Y, **values)
    far = replace(SHORT, top=SHORT.top + 32)
    data = sld_iec_network(replace(SAVED, components=(SOURCE, far, unit, link)))
    assert data.fault_bus_id == data.impedances[0].to_bus
    assert data.system_voltage == 21000


def test_earth_does_not_connect_voltage_levels() -> None:
    unit = drawn("TrafoYD_d", "T1", X, Y, **YD)
    earthed = (
        drawn("Cap_r", "C1", X, Y, C=1e-6),
        drawn("ground_a", "", X + 32, Y),
        drawn("Cap_r", "C2", X, Y + 32, C=1e-6),
        drawn("ground_a", "", X + 32, Y + 32),
    )
    # with side 1 at the delta side of T1, which has 6000 V
    other = drawn("TrafoYD_d", "T2", X, Y + 32, **{**YD, "V1": 6000, "V2": 400})
    data = sld_iec_network(diagram(unit, other, *earthed))
    assert [item.to_bus for item in data.impedances] == [0, 0]
    assert data.system_voltage == 20000
