from __future__ import annotations

import pytest

from elplek import (
    Branch,
    Bus,
    ElplekGenerator,
    ElplekLoad,
    Network,
    Shunt,
    solve_elplek_load_flow,
    solve_load_flow,
)

GENERATOR_IMPEDANCE = complex(0.01, 0.4)


def _radial_network() -> Network:
    """Slack 1 - line - bus 2 (magnetizing shunt) - line - bus 3."""
    network = Network()
    for bus_id in (1, 2, 3):
        network.add_bus(Bus(bus_id))
    network.add_branch(Branch(1, 2, 0.005, 0.05))
    network.add_branch(Branch(2, 3, 0.005, 0.05))
    network.shunts.append(Shunt(2, -0.002j))
    return network


def test_one_generator_matches_a_pv_bus_load_flow() -> None:
    network = _radial_network()
    result = solve_elplek_load_flow(
        network,
        slack_voltages={1: 1.0},
        generators=[ElplekGenerator(3, 2.0, 1.02, GENERATOR_IMPEDANCE)],
        loads=[ElplekLoad(2, complex(1.5, 0.6))],
    )
    reference = solve_load_flow(
        network,
        slack_bus_id=1,
        specified_power_injections={3: 2.0, 2: complex(-1.5, -0.6)},
        pv_bus_voltage_magnitudes={3: 1.02},
    )
    for bus_id, voltage in reference.bus_voltages.items():
        assert result.bus_voltages[bus_id] == pytest.approx(voltage, abs=1e-9)
    assert result.generator_powers[0] == pytest.approx(
        reference.bus_power_injections[3], abs=1e-9
    )
    internal = result.bus_voltages[3] + GENERATOR_IMPEDANCE * result.generator_currents[0]
    assert result.generator_internal_voltages[0] == pytest.approx(internal)
    assert result.slack_powers[1] == pytest.approx(reference.bus_power_injections[1])


def test_loads_draw_constant_power_at_their_solved_voltage() -> None:
    result = solve_elplek_load_flow(
        _radial_network(),
        slack_voltages={1: 1.0},
        loads=[ElplekLoad(3, complex(2.0, 1.5)), ElplekLoad(1, complex(1.0, 0.2))],
    )
    voltage = result.bus_voltages[3]
    assert abs(voltage) < 0.95
    assert voltage * result.load_currents[0].conjugate() == pytest.approx(complex(2.0, 1.5))
    assert result.slack_powers[1].real > 3.0  # both loads plus the losses


def test_generators_on_one_bus_are_parallel_and_hold_their_powers() -> None:
    result = solve_elplek_load_flow(
        _radial_network(),
        slack_voltages={1: 1.0},
        generators=[
            ElplekGenerator(3, 2.0, 1.0, GENERATOR_IMPEDANCE),
            ElplekGenerator(3, 1.0, 1.0, GENERATOR_IMPEDANCE),
        ],
    )
    assert result.parallel_to == (None, 0)
    assert [power.real for power in result.generator_powers] == pytest.approx([2.0, 1.0])
    assert abs(result.bus_voltages[3]) == pytest.approx(1.0)


def test_identical_parallel_generators_share_reactive_power_equally() -> None:
    result = solve_elplek_load_flow(
        _radial_network(),
        slack_voltages={1: 1.0},
        generators=[ElplekGenerator(3, 1.0, 1.03, GENERATOR_IMPEDANCE)] * 2,
    )
    first, second = result.generator_powers
    assert second == pytest.approx(first)


def test_parallel_split_follows_the_correction_condition_not_equal_voltages() -> None:
    # Unequal powers: the split is the end of Elplek's iteration path, so the
    # internal-voltage magnitudes differ (as in Elplek's two-generator case)
    result = solve_elplek_load_flow(
        _radial_network(),
        slack_voltages={1: 1.0},
        generators=[
            ElplekGenerator(3, 2.0, 1.0, GENERATOR_IMPEDANCE),
            ElplekGenerator(3, 1.0, 1.0, GENERATOR_IMPEDANCE),
        ],
    )
    first, second = (abs(v) for v in result.generator_internal_voltages)
    assert abs(first - second) > 1e-3


def test_generators_on_different_buses_are_not_parallel() -> None:
    result = solve_elplek_load_flow(
        _radial_network(),
        slack_voltages={1: 1.0},
        generators=[
            ElplekGenerator(2, 1.0, 1.0, GENERATOR_IMPEDANCE),
            ElplekGenerator(3, 1.0, 1.01, GENERATOR_IMPEDANCE),
        ],
    )
    assert result.parallel_to == (None, None)
    assert abs(result.bus_voltages[2]) == pytest.approx(1.0)
    assert abs(result.bus_voltages[3]) == pytest.approx(1.01)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"slack_voltages": {}}, "slack"),
        ({"slack_voltages": {9: 1.0}}, "unknown bus"),
        ({"slack_voltages": {1: 1.0}, "loads": [ElplekLoad(7, 1.0)]}, "Unknown bus"),
        ({"slack_voltages": {1: 1.0}, "max_iterations": 0}, "max_iterations"),
    ],
)
def test_invalid_inputs_are_rejected(kwargs: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        solve_elplek_load_flow(_radial_network(), **kwargs)


def test_nonpositive_generator_power_is_rejected_like_elplek() -> None:
    with pytest.raises(ValueError, match="positive generator power"):
        ElplekGenerator(3, 0.0, 1.0, GENERATOR_IMPEDANCE)


def test_nonconvergence_is_reported() -> None:
    with pytest.raises(ValueError, match="did not converge"):
        solve_elplek_load_flow(
            _radial_network(),
            slack_voltages={1: 1.0},
            loads=[ElplekLoad(3, complex(2.0, 1.5))],
            max_iterations=1,
        )


def test_load_parameters_follow_elplek_power_formula() -> None:
    from elplek import ElplekLoadParameters

    parameters = ElplekLoadParameters(5.0, 1.0, 0.8, multiplier=0.5)
    assert parameters.power(1.2) == pytest.approx(complex(2.4, 1.8))
    # a negative power factor reverses P but not Q
    reversed_load = ElplekLoadParameters(5.0, 1.0, -0.8)
    assert reversed_load.power() == pytest.approx(complex(-4.0, 3.0))
    with pytest.raises(ValueError, match="power factor"):
        ElplekLoadParameters(5.0, 1.0, 1.2)


def test_scenarios_replace_load_parameters_and_fall_back_without_a_line() -> None:
    from elplek import ElplekLoadParameters, elplek_load

    own = ElplekLoadParameters(2.0, 1.0, 1.0)
    scenario_b = ElplekLoadParameters(1.0, 0.95, 0.6, multiplier=3.0)
    load = elplek_load(3, own, load_multiplier=2.0, scenario="B", scenarios={"B": scenario_b})
    assert load.power == pytest.approx(complex(3.6, 4.8))
    assert load.nominal_voltage == pytest.approx(0.95)
    assert elplek_load(3, own, scenario="A", scenarios={"B": scenario_b}).power == 2.0
    assert elplek_load(3, own, scenario="N", scenarios={"B": scenario_b}).power == 2.0
    with pytest.raises(ValueError, match="scenario"):
        elplek_load(3, own, scenario="D")


def test_generator_on_a_slack_bus_follows_its_power_gradient() -> None:
    load = ElplekLoad(3, complex(1.5, 0.6))
    generator = ElplekGenerator(1, 0.8, 1.0, GENERATOR_IMPEDANCE)
    result = solve_elplek_load_flow(
        _radial_network(), slack_voltages={1: 1.0}, generators=[generator], loads=[load]
    )
    without = solve_elplek_load_flow(
        _radial_network(), slack_voltages={1: 1.0}, loads=[load]
    )
    assert result.generator_powers[0].real == pytest.approx(0.8)
    # starting from E = Vn = U, the correction stays along U * conj(y)
    gradient = 1.0 * (1 / GENERATOR_IMPEDANCE).conjugate()
    step = (result.generator_internal_voltages[0] - 1.0) / gradient
    assert step.imag == pytest.approx(0.0, abs=1e-12)
    assert result.parallel_to == (None,)
    assert result.slack_powers[1] == pytest.approx(
        without.slack_powers[1] - result.generator_powers[0]
    )


def test_fixed_terminal_generator_with_another_voltage_does_not_converge() -> None:
    # its voltage equation keeps a right-hand side it cannot remove
    with pytest.raises(ValueError, match="did not converge"):
        solve_elplek_load_flow(
            _radial_network(),
            slack_voltages={1: 1.0},
            generators=[ElplekGenerator(1, 0.8, 1.05, GENERATOR_IMPEDANCE)],
        )
