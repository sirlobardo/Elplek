from __future__ import annotations

import cmath

import pytest

from elplek import (
    Branch,
    Bus,
    ElplekGenerator,
    ElplekLoad,
    ElplekLoadParameters,
    Network,
    elplek_nominal_load_admittance,
    solve_elplek_output_voltages,
)


def _network() -> Network:
    network = Network()
    for bus_id in (1, 2, 3):
        network.add_bus(Bus(bus_id))
    network.add_branch(Branch(1, 2, 0.01, 0.1))
    network.add_branch(Branch(2, 3, 0.02, 0.15))
    return network


LOADS = [ElplekLoad(2, complex(0.6, 0.3)), ElplekLoad(3, complex(0.4, 0.2))]


def test_generator_terminal_reaches_its_voltage_and_angle() -> None:
    generator = ElplekGenerator(3, 0.5, 1.02, 0.01 + 0.5j, angle_deg=-3.0)
    result = solve_elplek_output_voltages(
        _network(), slack_voltages={1: 1.0}, generators=[generator], loads=LOADS
    )
    assert result.bus_voltages[3] == pytest.approx(cmath.rect(1.02, -0.0523599), abs=1e-6)
    internal = result.generator_internal_voltages[0]
    current = result.generator_currents[0]
    assert internal - result.bus_voltages[3] == pytest.approx(current * (0.01 + 0.5j))
    assert result.iterations == 1


def test_loads_are_nominal_impedances() -> None:
    result = solve_elplek_output_voltages(_network(), slack_voltages={1: 1.0}, loads=LOADS)
    for load, current in zip(LOADS, result.load_currents):
        voltage = result.bus_voltages[load.bus_id]
        assert current == pytest.approx(voltage * complex(load.power).conjugate())
    drawn = sum(
        result.bus_voltages[load.bus_id] * current.conjugate()
        for load, current in zip(LOADS, result.load_currents)
    )
    assert result.slack_powers[1].real > drawn.real  # plus line losses


def test_nominal_load_admittance_clips_power_factor() -> None:
    assert elplek_nominal_load_admittance(ElplekLoad(1, complex(0.8, 0.6), 1.0)) == (
        pytest.approx(complex(0.8, -0.6))
    )
    # a generating load (P < 0) becomes a pure reactance: pf clipped to 0
    assert elplek_nominal_load_admittance(ElplekLoad(1, complex(-0.8, 0.6), 1.0)) == (
        pytest.approx(-1j)
    )
    assert elplek_nominal_load_admittance(ElplekLoad(1, 0j)) == 0


@pytest.mark.parametrize("apparent", [2.0, -2.0])
@pytest.mark.parametrize("factor", [-1.0, -0.8, 0.0, 0.8, 1.0])
def test_nominal_load_admittance_has_the_sign_of_the_power(apparent, factor) -> None:
    load = ElplekLoad(1, ElplekLoadParameters(apparent, 1.0, factor).power())
    # `NominalLoadPar`: rr = Vn^2 pf / VA and xx = Vn^2 sqrt(1 - pf^2) / VA, no pf below 0
    clipped = max(factor, 0.0)
    impedance = complex(clipped, (1 - clipped**2) ** 0.5) / apparent
    assert elplek_nominal_load_admittance(load) == pytest.approx(1 / impedance)


def test_parallel_generators_get_the_same_internal_voltage() -> None:
    generators = [
        ElplekGenerator(3, 0.5, 1.0, 0.5j),
        ElplekGenerator(3, 0.5, 1.05, 0.8j),
    ]
    result = solve_elplek_output_voltages(
        _network(), slack_voltages={1: 1.0}, generators=generators, loads=LOADS
    )
    assert result.parallel_to == (None, 0)
    first, second = result.generator_internal_voltages
    assert second == pytest.approx(first)
    assert abs(result.bus_voltages[3]) == pytest.approx(1.0)


def test_generator_on_a_slack_bus_keeps_its_nominal_source() -> None:
    generator = ElplekGenerator(1, 0.5, 1.03, 0.5j)
    result = solve_elplek_output_voltages(
        _network(), slack_voltages={1: 1.0}, generators=[generator], loads=LOADS
    )
    assert result.generator_internal_voltages[0] == pytest.approx(1.03)
    without = solve_elplek_output_voltages(_network(), slack_voltages={1: 1.0}, loads=LOADS)
    assert result.slack_powers[1] == pytest.approx(
        without.slack_powers[1] - result.generator_powers[0]
    )


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"slack_voltages": {}}, "slack"),
        ({"slack_voltages": {9: 1.0}}, "unknown bus"),
        ({"slack_voltages": {1: 1.0}, "loads": [ElplekLoad(9, 1.0)]}, "Unknown bus"),
    ],
)
def test_invalid_inputs_are_rejected(kwargs, message) -> None:
    with pytest.raises(ValueError, match=message):
        solve_elplek_output_voltages(_network(), **kwargs)
