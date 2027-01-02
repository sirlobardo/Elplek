"""Small generators in a load flow, which Elplek takes for isolated ones.

There are no values of Elplek here: that it does so is from `Unconnected` and `SolveLoadFlow`.
The complete equations, which Elplek does not have, are checked by what they have to fulfil.
"""

from __future__ import annotations

import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from elplek import (
    CompleteEquationsWarning,
    GeneratorPowerWarning,
    read_sld,
    solve_sld_load_flow,
)
from elplek.sld_load_flow import _run
from elplek.ybus import build_ybus
from elplek.gui.edit import change_parameter
from elplek.gui.language import is_known

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases"
VOLTAGE = 13800.0
COMPLETE = (
    "iec_tr_60909_4.sld",
    "iec_ideal_parallel_transformers.sld",
    "iec_power_station_connections.sld",
)


def _changed(diagram, label, **values):
    place = next(i for i, c in enumerate(diagram.components) if c.label == label)
    for name, value in values.items():
        diagram = change_parameter(diagram, place, name, repr(value))
    return diagram


def _plant(power: float):
    """A generator of this nominal power with X = 2 per unit on a 13.8 kV network of 50 MVA."""
    diagram = read_sld(CASES / "sld" / "lf_generator_load.sld")
    base, network = VOLTAGE**2 / power, VOLTAGE**2 / 50e6
    diagram = _changed(diagram, "F1", Vpp=VOLTAGE, R1=0.1 * network, X1=network)
    diagram = _changed(diagram, "T1", V1=VOLTAGE, V2=VOLTAGE, X=network / 20, R=0.0)
    diagram = _changed(diagram, "Ld1", VA=1e6, Vn=VOLTAGE)
    return _changed(diagram, "G1", Vn=VOLTAGE, Rs=0.0, X=2 * base, P=0.8 * power, VAn=power)


def _solved(diagram, **options):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = solve_sld_load_flow(diagram, **options)
    kinds = CompleteEquationsWarning, GeneratorPowerWarning
    return result, [w for w in caught if w.category in kinds]


def _check(result) -> None:
    """Each generator has its P and Vn, each load its power, and the currents of each bus add up."""
    data, flow = result.data, result.load_flow
    network = data.network(result.taps)
    voltages = np.array([flow.bus_voltages[bus] for bus in network.bus_index])
    into = -build_ybus(network) @ voltages
    for generator, current, power in zip(
        data.generators, flow.generator_currents, flow.generator_powers, strict=True
    ):
        into[network.bus_index[generator.bus_id]] += current
        assert power.real == pytest.approx(generator.power, rel=1e-5)
        voltage = abs(flow.bus_voltages[generator.bus_id])
        assert voltage == pytest.approx(generator.voltage_magnitude, rel=1e-5)
    for load, current in zip(data.loads, flow.load_currents, strict=True):
        into[network.bus_index[load.bus_id]] -= current
        power = flow.bus_voltages[load.bus_id] * current.conjugate()
        assert power == pytest.approx(load.power, rel=1e-5)
    free = [row for bus, row in network.bus_index.items() if bus not in data.slack_voltages]
    largest = max(abs(current) for current in (*flow.generator_currents, *flow.load_currents))
    assert abs(into[free]).max() < 1e-4 * largest


@pytest.mark.parametrize("angle", [0.0, 20.0])
@pytest.mark.parametrize("power", [1e5, 1e6, 3e6, 10e6])
def test_a_generator_of_any_size_gives_out_its_power(power, angle) -> None:
    diagram = _changed(_plant(power), "G1", fi=angle)
    result, told = _solved(diagram)
    _check(result)
    assert len(told) == (angle != 0 or power < 5e6)


def test_what_elplek_does_is_told() -> None:
    diagram = _plant(3e6)
    assert abs(_solved(diagram, elplek_only=True)[0].load_flow.generator_powers[0].real) < 1e3
    (one,) = _solved(diagram)[1]
    assert str(one.message).startswith("Elplek's equations leave G1 (0 of 2.4 MW) without the ")
    assert one.filename == __file__
    turned = _changed(diagram, "G1", fi=20.0)
    with pytest.raises(ValueError, match="did not converge"):
        solve_sld_load_flow(turned, elplek_only=True)
    (other,) = _solved(turned)[1]
    assert str(other.message).startswith("Elplek's equations do not converge here")
    assert is_known(str(one.message)) and is_known(str(other.message))


def test_small_generators_at_two_buses_are_not_parallel() -> None:
    """The one at the feeder's side of T1 and that behind it, both on a strong network."""
    diagram = _plant(3e6)
    bus = diagram.find("Ld1")
    extra = diagram.find("G1")
    left, top = bus.points[0][0] - extra.points[0][0], bus.points[0][1] - extra.points[0][1]
    extra = replace(extra, label="G2", left=extra.left + left, top=extra.top + top)
    diagram = replace(diagram, components=(*diagram.components, extra))
    diagram = _changed(diagram, "T1", X=2.0)
    result, told = _solved(diagram)
    assert len({generator.bus_id for generator in result.data.generators}) == 2
    assert result.load_flow.parallel_to == (None, None)
    assert told
    _check(result)


def test_with_tap_changers() -> None:
    diagram = _changed(_plant(3e6), "T1", tmin=0.9, tmax=1.1, Vs2=VOLTAGE)
    result, told = _solved(diagram, tap_changers=True)
    assert told and result.load_flow.generator_powers[0].real == pytest.approx(0.8e6, rel=1e-5)


def test_a_generator_at_a_feeder_with_another_voltage_has_no_solution() -> None:
    diagram = read_sld(CASES / "sld" / "lf_feeder_bus_generator.sld")
    place = next(c for c in diagram.components if c.label == "G2")
    diagram = _changed(diagram, "G2", X=1e5, Vn=1.0001 * place["Vn"])
    (told,) = _solved(diagram)[1]
    assert told.category is GeneratorPowerWarning and is_known(str(told.message))
    assert str(told.message).startswith("the load flow leaves G2 (")


def test_given_output_voltages_have_no_power_to_miss() -> None:
    assert not _solved(_plant(3e6), calculation="output_voltages")[1]


@pytest.mark.parametrize("path", sorted(CASES.rglob("*.sld")), ids=lambda path: path.name)
def test_the_reference_diagrams(path) -> None:
    """Three need the complete equations; where Elplek's do, both have the same voltages."""
    diagram = read_sld(path)
    try:
        result, told = _solved(diagram)
    except (NotImplementedError, ValueError):
        pytest.skip("it has no load flow")
    assert bool(told) == (path.name in COMPLETE)
    if told:
        _check(result)
        return
    try:
        complete = _run(result.data, "load_flow", False, complete=True)[0].bus_voltages
    except ValueError as error:  # no generator and no load
        pytest.skip(str(error))
    for bus, voltage in result.load_flow.bus_voltages.items():
        assert complete[bus] == pytest.approx(voltage, rel=1e-4, abs=1e-3)
