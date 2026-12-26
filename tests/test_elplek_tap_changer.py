from __future__ import annotations

import numpy as np
import pytest

from elplek import (
    Branch,
    Bus,
    ElplekLoad,
    ElplekTapChanger,
    Network,
    Transformer,
    elplek_tap_limits,
    solve_elplek_tap_load_flow,
)
from elplek.elplek_tap_changer import VOLTAGE_TOLERANCE, _parallel_transformers


def _network(taps: tuple[float, ...]) -> Network:
    (tap,) = taps
    network = Network()
    for bus_id in (1, 2, 3):
        network.add_bus(Bus(bus_id))
    network.add_branch(Branch(1, 2, 0.01, 0.1))
    network.transformers.append(
        Transformer(2, 3, 0.08j, 0.08j, tap_ratio=1 / (1 + tap))
    )
    return network


def _solve(changer: ElplekTapChanger, bus_id: int = 3):
    return solve_elplek_tap_load_flow(
        _network,
        [changer],
        slack_voltages={1: 1.0},
        loads=[ElplekLoad(bus_id, complex(0.8, 0.4))],
    )


def test_tap_brings_secondary_voltage_to_target() -> None:
    result = _solve(ElplekTapChanger(3, 1.0))
    assert result.converged
    assert result.taps[0] > 0
    # Elplek stops on a 0.5 % mean error, measured before the last step
    assert abs(result.load_flow.bus_voltages[3]) == pytest.approx(1.0, abs=VOLTAGE_TOLERANCE)
    assert not result.held[0]
    assert result.derivatives[0][0] > 0


def test_tap_stops_at_its_limit() -> None:
    result = _solve(ElplekTapChanger(3, 1.2, minimum_ratio=0.97, maximum_ratio=1.03))
    assert result.taps[0] == pytest.approx(1 / 0.97 - 1)
    assert result.converged
    assert abs(result.load_flow.bus_voltages[3]) < 1.2


def test_tap_with_small_effect_on_its_bus_is_held_at_zero() -> None:
    # bus 2 is on the primary side: the tap barely changes its voltage
    result = _solve(ElplekTapChanger(2, 1.0), bus_id=3)
    assert result.held == (True,)
    assert result.taps == (0.0,)


def test_tap_limits_follow_elplek_ratio_parameters() -> None:
    smallest, largest = elplek_tap_limits(0.85, 1.15)
    assert smallest == pytest.approx(1 / 1.15 - 1)
    assert largest == pytest.approx(1 / 0.85 - 1)
    assert elplek_tap_limits(0.2, 3.0) == pytest.approx((1 / 1.5 - 1, 1.0))


@pytest.mark.parametrize(
    ("changers", "message"),
    [
        ([], "At least one"),
        ([ElplekTapChanger(9, 1.0)], "unknown bus"),
        ([ElplekTapChanger(3, 1.0, primary_bus_id=9)], "unknown bus"),
    ],
)
def test_invalid_tap_changers_are_rejected(changers, message) -> None:
    with pytest.raises(ValueError, match=message):
        solve_elplek_tap_load_flow(_network, changers, slack_voltages={1: 1.0})


def test_target_voltage_must_be_positive() -> None:
    with pytest.raises(ValueError, match="target voltage"):
        ElplekTapChanger(3, 0.0)
    with pytest.raises(ValueError, match="rated ratio"):
        ElplekTapChanger(3, 1.0, rated_ratio=0.0)


def test_output_voltage_mode_uses_constant_impedance_loads() -> None:
    changer = ElplekTapChanger(3, 1.0)
    power = solve_elplek_tap_load_flow(
        _network, [changer], slack_voltages={1: 1.0}, loads=[ElplekLoad(3, complex(0.8, 0.4))]
    )
    impedance = solve_elplek_tap_load_flow(
        _network,
        [changer],
        slack_voltages={1: 1.0},
        loads=[ElplekLoad(3, complex(0.8, 0.4))],
        calculation="output_voltages",
    )
    assert impedance.converged
    # a constant impedance draws less below its nominal voltage, so less tap
    assert 0 < impedance.taps[0] < power.taps[0]
    with pytest.raises(ValueError, match="calculation"):
        solve_elplek_tap_load_flow(
            _network, [changer], slack_voltages={1: 1.0}, calculation="other"
        )


def _parallel_network(reactances: tuple[float, ...]):
    """Transformers between buses 2 and 3, one per reactance."""

    def build(taps: tuple[float, ...]) -> Network:
        network = Network()
        for bus_id in (1, 2, 3):
            network.add_bus(Bus(bus_id))
        network.add_branch(Branch(1, 2, 0.01, 0.1))
        for reactance, tap in zip(reactances, taps):
            network.transformers.append(
                Transformer(2, 3, 1j * reactance, 1j * reactance, tap_ratio=1 / (1 + tap))
            )
        return network

    return build


def _solve_parallel(reactances: tuple[float, ...], **changer):
    return solve_elplek_tap_load_flow(
        _parallel_network(reactances),
        [ElplekTapChanger(3, 1.0, primary_bus_id=2, **changer) for _ in reactances],
        slack_voltages={1: 1.0},
        loads=[ElplekLoad(3, complex(0.8, 0.4))],
    )


def test_identical_parallel_transformers_share_one_tap() -> None:
    result = _solve_parallel((0.16, 0.16))
    single = _solve(ElplekTapChanger(3, 1.0))  # the same 0.08 in one transformer
    assert sum(main is None for main in result.parallel_to) == 1
    assert result.taps[0] == pytest.approx(result.taps[1], rel=1e-6)
    assert result.taps[0] == pytest.approx(single.taps[0], abs=1e-3)


def test_transformer_with_the_largest_effect_leads_the_group() -> None:
    assert _solve_parallel((0.3, 0.1, 0.2)).parallel_to == (1, None, 1)


def test_parallel_transformers_stop_at_their_limits_together() -> None:
    result = _solve_parallel((0.1, 0.2), minimum_ratio=0.99)
    assert result.taps == pytest.approx((1 / 0.99 - 1, 1 / 0.99 - 1))
    assert abs(result.load_flow.bus_voltages[3]) < 1.0


def test_only_similar_derivative_rows_are_parallel() -> None:
    close = np.array([[0.6, 0.4], [0.601, 0.4]])
    apart = np.array([[0.6, 0.4], [0.62, 0.4]])
    assert _parallel_transformers(close) == [None, 0]
    assert _parallel_transformers(apart) == [None, None]


def test_parallel_transformers_need_their_primary_buses() -> None:
    with pytest.raises(ValueError, match="primary bus"):
        solve_elplek_tap_load_flow(
            _parallel_network((0.1, 0.2)),
            [ElplekTapChanger(3, 1.0), ElplekTapChanger(3, 1.0)],
            slack_voltages={1: 1.0},
        )
