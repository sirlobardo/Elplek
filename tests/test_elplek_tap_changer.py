from __future__ import annotations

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
from elplek.elplek_tap_changer import VOLTAGE_TOLERANCE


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
        ([ElplekTapChanger(3, 1.0), ElplekTapChanger(3, 1.0)], "same bus"),
        ([ElplekTapChanger(9, 1.0)], "unknown bus"),
    ],
)
def test_invalid_tap_changers_are_rejected(changers, message) -> None:
    with pytest.raises(ValueError, match=message):
        solve_elplek_tap_load_flow(_network, changers, slack_voltages={1: 1.0})


def test_target_voltage_must_be_positive() -> None:
    with pytest.raises(ValueError, match="target voltage"):
        ElplekTapChanger(3, 0.0)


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
