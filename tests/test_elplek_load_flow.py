from __future__ import annotations

import pytest

from elplek import (
    Branch,
    Bus,
    ElplekGenerator,
    ElplekLoad,
    ElplekUnconnected,
    Network,
    Shunt,
    elplek_unconnected,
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


def test_conductance_at_the_loads() -> None:
    loads = [ElplekLoad(1, 0.3 + 0.1j), ElplekLoad(3, 0.2 + 0.1j), ElplekLoad(3, 0.1 + 0j)]
    result = solve_elplek_load_flow(
        _radial_network(), slack_voltages={1: 1.0}, loads=loads, load_conductance=0.01
    )
    with_shunts = _radial_network()
    with_shunts.shunts += [Shunt(1, 0.01), Shunt(3, 0.02)]
    expected = solve_elplek_load_flow(with_shunts, slack_voltages={1: 1.0}, loads=loads)
    assert result.bus_voltages == pytest.approx(expected.bus_voltages)
    assert result.slack_powers[1] == pytest.approx(expected.slack_powers[1])
    # not at a load that is isolated
    flags = ElplekUnconnected(generators=(), loads=(True, True, True))
    first, second = (
        solve_elplek_load_flow(
            _radial_network(), slack_voltages={1: 1.0}, loads=loads, unconnected=flags,
            load_conductance=conductance,
        ).slack_powers[1]
        for conductance in (0.0, 0.01)
    )  # fmt: skip
    assert first == second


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


def _network_with_isolated_buses() -> Network:
    """The radial network in ohms, plus buses 4 and 5 connected to nothing."""
    network = _radial_network()
    network.add_bus(Bus(4))
    network.add_bus(Bus(5))
    return network


def test_isolated_generator_and_load_are_flagged_and_left_out() -> None:
    generators = [
        ElplekGenerator(3, 2e5, 1000.0, GENERATOR_IMPEDANCE, angle_deg=10.0),
        ElplekGenerator(4, 1e5, 1000.0, GENERATOR_IMPEDANCE, angle_deg=20.0),
    ]
    loads = [
        ElplekLoad(2, complex(1.5e5, 6e4), 1000.0),
        ElplekLoad(5, complex(1e5, 5e4), 1000.0),
    ]
    flags = elplek_unconnected(
        _network_with_isolated_buses(),
        feeders={1: (1000.0, complex(0.001, 0.01))},
        generators=generators,
        loads=loads,
    )
    assert flags.generators == (False, True)
    assert flags.loads == (False, True)
    result = solve_elplek_load_flow(
        _network_with_isolated_buses(),
        slack_voltages={1: 1000.0},
        generators=generators,
        loads=loads,
        unconnected=flags,
        elplek_stop=True,
    )
    connected = solve_elplek_load_flow(
        _radial_network(),
        slack_voltages={1: 1000.0},
        generators=generators[:1],
        loads=loads[:1],
        elplek_stop=True,
    )
    for bus_id in (1, 2, 3):
        assert result.bus_voltages[bus_id] == pytest.approx(
            connected.bus_voltages[bus_id], abs=0.01
        )
    assert abs(result.generator_internal_voltages[1]) == pytest.approx(1000.0)
    assert abs(result.generator_currents[1]) == pytest.approx(0.0, abs=1e-6)
    assert abs(result.bus_voltages[5]) == pytest.approx(0.0, abs=1e-6)
    assert abs(result.load_currents[1]) == pytest.approx(0.0, abs=1e-6)


def test_isolated_load_without_the_flag_has_no_solution() -> None:
    with pytest.raises(ValueError, match="floating"):
        solve_elplek_load_flow(
            _network_with_isolated_buses(),
            slack_voltages={1: 1000.0},
            loads=[ElplekLoad(5, 1e5, 1000.0)],
        )


def test_flagged_connected_load_is_a_nominal_impedance() -> None:
    load = ElplekLoad(3, complex(3.0, 4.0), nominal_voltage=1000.0)
    result = solve_elplek_load_flow(
        _radial_network(),
        slack_voltages={1: 500.0},
        loads=[load],
        unconnected=ElplekUnconnected(loads=(True,)),
    )
    voltage = result.bus_voltages[3]
    power = voltage * result.load_currents[0].conjugate()
    assert power == pytest.approx(load.power * abs(voltage / 1000.0) ** 2)
    assert result.iterations == 1


@pytest.mark.parametrize(
    ("power", "voltage", "limit"),
    [
        (1e6, 3000.0, 0.07 * 1e6 / 3000.0),  # 7 % of the current of W
        (1e8, 3000.0, 3**0.5 * 3000.0 / 80),  # Vn / 80
        (1e3, 3000.0, 1.0),  # never below 1 A
    ],
)
def test_generator_flag_limit(power: float, voltage: float, limit: float) -> None:
    network = Network()
    network.add_bus(Bus(1))
    for current, flagged in ((0.99 * limit, True), (1.01 * limit, False)):
        # 1 ohm between the source and a feeder that differs by `current` volts
        flags = elplek_unconnected(
            network,
            feeders={1: (voltage - current, 0.5)},
            generators=[ElplekGenerator(1, power, voltage, 0.5)],
        )
        assert abs(flags.generator_currents[0]) == pytest.approx(current)
        assert flags.generators == (flagged,)


def test_unconnected_flags_must_match_the_components() -> None:
    with pytest.raises(ValueError, match="one flag per generator and load"):
        solve_elplek_load_flow(
            _radial_network(),
            slack_voltages={1: 1.0},
            loads=[ElplekLoad(3, 1.0)],
            unconnected=ElplekUnconnected(),
        )
