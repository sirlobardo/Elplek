"""Networks of the literature, with results that are not from Elplek."""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "python-port" / "reference-cases"))

import compare_published_networks as published  # noqa: E402

from elplek import elplek_iec60909 as iec  # noqa: E402
from elplek.gui.edit import change_parameter  # noqa: E402
from elplek.sld import read_sld  # noqa: E402
from elplek.sld_iec60909 import sld_iec_network, solve_sld_iec_fault  # noqa: E402
from elplek.sld_iec_all_buses import solve_sld_iec_all_buses  # noqa: E402

LINE_TO_EARTH = (24.6526, 15.9722, 10.4106, 9.0498, 17.0452)  # kA at B1 to B5


@pytest.mark.parametrize(
    "compare",
    [published.compare_iec, published.compare_load_flow, published.compare_fourteen_buses],
)
def test_published_results(compare) -> None:
    errors = compare()
    assert not {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]}


@pytest.fixture
def standard(monkeypatch) -> None:
    """The factors of IEC 60909-0 where Elplek has others: KT of each pair of windings, with the
    smaller of their rated powers, and KSO and KG,SO of the station with G2, whose voltage
    may be 7.5 % higher."""
    tertiary, higher = 50e6, 1.075

    def three_windings(self) -> tuple[float, float, float]:
        v1, v2, _ = self.voltages
        x12, x13, x23 = self.reactances
        other = min(self.nominal_power, tertiary)
        c = iec.iec_voltage_factor(min(self.primary_system_voltage or v1, v2))
        return tuple(
            0.95 * c / (1 + 0.6 * x * power / v1**2)
            for x, power in ((x12, self.nominal_power), (x13, other), (x23 * (v1 / v2) ** 2, other))
        )

    own_station = iec.IecTransformer.power_station_factor
    own_generator = iec.IecGenerator.correction_factor.fget

    def station(self, generators) -> float:
        first = generators[0]
        if first.nominal_power != 100e6:
            return own_station(self, generators)
        ratio = self.from_system_voltage / (first.nominal_voltage * higher)
        ratio *= self.to_voltage / self.from_voltage
        return ratio * 1.1 / (1 + first.per_unit_reactance * first.reactive_factor)

    def generator(self) -> float:
        return own_generator(self) / (higher if self.nominal_power == 100e6 else 1)

    monkeypatch.setattr(
        iec.IecThreeWindingTransformer, "correction_factors", property(three_windings)
    )
    monkeypatch.setattr(iec.IecTransformer, "power_station_factor", station)
    monkeypatch.setattr(iec.IecGenerator, "correction_factor", property(generator))


def test_only_the_factors_differ_from_the_standard(standard) -> None:
    diagram = read_sld(published.IEC)
    for place, bus in enumerate(published.BUSES):
        initial, _, _, two = published.currents(diagram, bus)
        assert initial == pytest.approx(published.INITIAL[place], rel=5e-4), bus
        assert two == pytest.approx(published.LINE_TO_LINE[place], rel=5e-4), bus


def test_peak_currents_with_the_motors_at_20_hz(standard, monkeypatch) -> None:
    own = iec._Equipment.source_impedances

    def at_20_hz(self, sequence: str, peak: bool):
        result = own(self, sequence, peak)
        first = len(self.feeders) + len(self.generators)
        for place in range(first, first + len(self.motors)):
            bus, value = result[place]
            if peak and value is not None:
                result[place] = bus, complex(value.real, value.imag * iec._FREQUENCY_RATIO)
        return result

    monkeypatch.setattr(iec._Equipment, "source_impedances", at_20_hz)
    diagram = read_sld(published.IEC)
    for place, expected in enumerate(published.PEAK):
        peak = published.currents(diagram, published.BUSES[place])[1]
        assert peak == pytest.approx(expected, rel=5e-4), published.BUSES[place]


def _factor_warnings(diagram, **options) -> list[str]:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        solve_sld_iec_fault(diagram, fault_at="B8", **options)
        solve_sld_iec_all_buses(diagram, **options)
    return sorted({str(one.message) for one in caught if "factor KT" in str(one.message)})


def test_factors_far_from_the_standard_are_told() -> None:
    # T5 and T6, with windings of the same power, are only 7 % away
    diagram = read_sld(published.IEC)
    assert _factor_warnings(diagram) == [
        f"{label}: the factor KT of X3 is 25 % smaller than in IEC 60909, because Elplek "
        "calculates it with VA and V1"
        for label in ("T3", "T4")
    ]
    assert not _factor_warnings(diagram, impedance_correction=False)


def test_a_smaller_secondary_changes_the_factor_of_x1() -> None:
    diagram = read_sld(published.IEC)
    place = next(i for i, c in enumerate(diagram.components) if c.label == "T3")
    text = " ".join(_factor_warnings(change_parameter(diagram, place, "VAs", "20e6")))
    # 1 + 0.6 * 0.21 * 20 / 350 against 1 + 0.6 * 0.21
    assert "T3: the factor KT of X1 is 11 % smaller" in text


def test_the_warned_factor_is_that_of_the_calculation(request) -> None:
    transformer = sld_iec_network(read_sld(published.IEC), fault_at="B8").three_winding_transformers
    own = transformer[0].correction_factors[1]
    request.getfixturevalue("standard")
    assert own / transformer[0].correction_factors[1] == pytest.approx(0.75, abs=0.005)


def test_line_to_earth_faults_with_the_factors_of_the_standard(standard) -> None:
    diagram = read_sld(published.IEC)
    for number, expected in enumerate(LINE_TO_EARTH, 1):
        fault = solve_sld_iec_fault(diagram, "single_line_to_ground", fault_at=f"B{number}")
        current = max(map(abs, fault.solution.fault.phase_currents)) / 1000
        assert current == pytest.approx(expected, rel=1e-3)
