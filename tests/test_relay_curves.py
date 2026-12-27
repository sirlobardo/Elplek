from __future__ import annotations

from math import exp, log

import pytest

from elplek.relay_curves import (
    _CURVES,
    MAX_TIME,
    ElectromechanicalCurve,
    PgqCurve,
    RecloserCurve,
    UserDefinedCurve,
    _tables,
)


def pgq(group: int, curve: int, multiplier: float = 1.0, **options: float) -> PgqCurve:
    settings = {"start": 100.0, "factor": 1.0, "adder": 0.0, **options}
    return PgqCurve(multiplier=multiplier, group=group, curve=curve, **settings)


def test_pgq_formulas() -> None:
    # published constants of IEC 60255 and IEEE C37.112, at 5 times the set current
    assert pgq(1, 1).time(500) == pytest.approx(0.14 / (5**0.02 - 1))
    assert pgq(1, 2, 0.5).time(500) == pytest.approx(0.5 * 13.5 / 4)
    assert pgq(1, 3).time(500) == pytest.approx(80 / 24)
    assert pgq(7, 2).time(500) == pytest.approx(19.61 / 24 + 0.491)
    assert pgq(7, 3, adder=0.3).time(500) == pytest.approx(28.2 / 24 + 0.1217 + 0.3)
    # group 3 has another scale of the multiplier
    assert pgq(3, 1, 2.0).time(500) == pytest.approx(23 / 9 * (6.407 / 24 + 0.025))
    # group 6 has another formula above 4 times the current
    assert pgq(6, 3).time(400) == pytest.approx(52.95384 / (4**2.11176 - 1) + 0.923352)
    assert pgq(6, 3).time(500) == pytest.approx(28.44709 / (5**1.70216 - 1) + 1.007587)


PGQ_CURVES = [(group, curve + 1) for group, count in _CURVES.items() for curve in range(count)]


@pytest.mark.parametrize(("group", "curve"), PGQ_CURVES)
def test_pgq_current_at_a_time(group: int, curve: int) -> None:
    for ratio in (1.5, 3.0, 6.0):
        relay = pgq(group, curve, 2.0, adder=0.0 if group == 11 else 0.1)
        time = relay.time(100 * ratio)
        assert time > 0
        assert relay.current(time) == pytest.approx(100 * ratio, rel=2e-3)


def test_pgq_limits() -> None:
    assert pgq(1, 99) == pgq(1, 6)
    assert pgq(0, 0) == pgq(1, 1)
    assert pgq(1, 1).time(100) == MAX_TIME
    assert pgq(4, 1).time(40) == -1
    assert pgq(11, 1).time(100) == -1
    # the motor relay stays at 8 times the current
    assert pgq(11, 1).time(900) == pgq(11, 1).time(800)
    with pytest.raises(ValueError, match="user defined"):
        pgq(12, 1)


@pytest.mark.parametrize("kind", ["pgq", "recloser"])
def test_a_large_factor_limits_the_time(kind: str) -> None:
    def curve(factor: float) -> PgqCurve | RecloserCurve:
        if kind == "pgq":
            return pgq(1, 1, 1.0, factor=factor)
        return RecloserCurve(100.0, factor, 50.0, 0.0, 20)

    free, limited = curve(3.0), curve(4.0)
    assert free.time(200) > 4
    assert limited.time(200) == 4
    assert (free.pickup, free.least) == (300, 300)
    # the search begins at the factor all the same
    assert (limited.pickup, limited.least) == (400, 100)


def electromechanical(group: int, curve: int, multiplier: float, **options: float):
    settings = {"start": 100.0, "factor": 1.0, "adder": 0.0, **options}
    return ElectromechanicalCurve(multiplier=multiplier, group=group, curve=curve, **settings)


def test_electromechanical_tables() -> None:
    family = _tables()["electromechanical"][0][1]
    first, times = int(family["first_current"]), family["times"][5]  # at 3.0
    relay = electromechanical(1, 2, 3.0, adder=0.2)
    here, after = times[4 - first], times[5 - first]
    assert relay.time(400) == pytest.approx(here + 0.2)
    share = log(4.5 / 4) / log(5 / 4)
    between = exp(log(here) + share * (log(after) - log(here)))
    assert relay.time(450) == pytest.approx(between + 0.2)
    assert relay.current(between + 0.2) == pytest.approx(450)
    # the multiplier has steps, and the last time lasts
    assert electromechanical(1, 2, 3.4, adder=0.2).time(400) == relay.time(400)
    assert electromechanical(1, 2, 3.5).time(400) > here
    assert relay.time(1e6) == pytest.approx(times[-1] + 0.2)
    assert relay.time(50) == -1
    assert relay.current(1e6) == 0


def test_electromechanical_steps_of_english_electric() -> None:
    times = _tables()["electromechanical"][3][2]["times"]
    for multiplier, number in ((0.05, 0), (0.1, 0), (0.33, 4), (1.0, 18), (2.0, 18)):
        relay = electromechanical(4, 3, multiplier)
        assert relay.time(1e6) == times[number][-1]


def test_electromechanical_pickup() -> None:
    first = _tables()["electromechanical"][0][1]["first_current"]
    assert electromechanical(1, 2, 3.0).pickup == pytest.approx(100 * first)
    assert electromechanical(1, 2, 3.0, factor=4.0).pickup == pytest.approx(400)


def test_electromechanical_times_that_begin_later() -> None:
    """Some tables have zeros at their first currents."""
    family = _tables()["electromechanical"][2][3]
    times, first = family["times"][14], family["first_current"]
    count = sum(time == 0 for time in times)
    assert count == 3
    relay = electromechanical(3, 4, 7.5)
    assert relay.pickup == 100 * (int(first) + count)
    assert relay.time(relay.pickup - 20) == -1
    assert relay.time(relay.pickup) == times[count]


def test_recloser_tables() -> None:
    tables = _tables()["recloser"]
    currents, curves = tables["currents"], list(tables["curves"].values())
    assert (len(currents), len(curves)) == (200, 42)
    for number, times in enumerate(curves, start=1):
        assert len(times) == 200
        relay = RecloserCurve(100.0, 1.0, 2.0, 0.5, number)
        time = relay.time(100 * currents[80])
        assert time == pytest.approx(2 * times[80] + 0.5)
        if times[80] > times[-1]:  # at the shortest time a rounding may leave no solution
            assert relay.time(relay.current(time)) == pytest.approx(time)
    relay = RecloserCurve(100.0, 1.0, 1.0, 0.0, 1)
    assert relay.time(100 * (currents[0] - 0.02)) == pytest.approx(-1, abs=0.011)
    # at least 0.011 s are left
    fast = RecloserCurve(100.0, 1.0, 0.001, 0.0, 1)
    assert fast.time(100 * currents[-1]) == pytest.approx(0.011)
    assert RecloserCurve(100.0, 1.0, 1.0, 0.0, 43).time(500) == -1


def user(points: tuple[tuple[float, float], ...], last: int | None = None, **options: float):
    settings = {"start": 100.0, "factor": 1.0, "multiplier": 1.0, "adder": 0.0, **options}
    return UserDefinedCurve(points=points, last=len(points) if last is None else last, **settings)


STEPS = ((1, 10), (2, 4), (2, 1.5), (4, 1.5), (6, 0.3))


def test_user_defined_curve_at_a_current() -> None:
    curve = user(STEPS)
    assert curve.time(99) == -1
    assert curve.time(100) == pytest.approx(10)
    # halfway between the logarithms
    assert curve.time(100 * 2**0.5) == pytest.approx(40**0.5)
    # at a vertical part the longest time, and beyond the last point its time
    assert curve.time(200) == pytest.approx(4)
    assert curve.time(300) == pytest.approx(1.5)
    assert curve.time(600) == pytest.approx(0.3)
    assert curve.time(5000) == pytest.approx(0.3)
    assert user(STEPS, multiplier=2, adder=0.5).time(300) == pytest.approx(3.5)
    assert user(((2, 1),)).time(300) == 1
    assert user(((1, 3), (1, 2), (2, 1))).time(100) == 3
    assert user(()).time(300) == -1


def test_user_defined_curve_at_a_time() -> None:
    curve = user(STEPS)
    assert curve.current(11) == curve.current(10) == pytest.approx(100)
    assert curve.current(40**0.5) == pytest.approx(100 * 2**0.5)
    assert curve.current(2) == pytest.approx(200)
    assert curve.current(0.3) == curve.current(0.1) == pytest.approx(600)
    assert user(STEPS, multiplier=2, adder=0.5).current(2 * 40**0.5 + 0.5) == pytest.approx(
        100 * 2**0.5
    )
    # the middle of a level part in which the search ends
    assert user(((1, 2), (3, 2))).current(2) == pytest.approx(200)
    assert user(()).current(2) == 100


def test_user_defined_curve_that_turns_back() -> None:
    """Halving the interval does not find the first one that has the current."""
    bent = user(((1, 8), (2, 4), (3, 2), (2.5, 1), (4, 0.6), (6, 0.3)))
    share = log(2.7 / 2.5) / log(4 / 2.5)
    assert bent.time(270) == pytest.approx(0.6**share)


def test_least_time_of_a_user_defined_curve() -> None:
    fast = ((1.5, 0.5), (6, 0.004))
    # without an adder the multiplier does not count for the limit
    assert user(fast, multiplier=3).time(600) == pytest.approx(0.012 + 0.007)
    assert user(fast, multiplier=0.1, adder=0.001).time(600) == pytest.approx(0.011)
    assert user(fast, multiplier=3, adder=0.001).time(600) == pytest.approx(0.013)
    assert user(fast, adder=-1).time(600) == pytest.approx(0.011)
    assert user(fast, adder=1500).time(600) == pytest.approx(1000.004)
    # the limit needs the number of the last point
    for last in (0, 3):
        assert user(fast, last=last).time(600) == pytest.approx(0.004)


def test_least_currents_of_a_user_defined_curve() -> None:
    for factor in (1.5, 150.0):
        curve = user(((2, 1),), factor=factor)
        assert (curve.pickup, curve.least) == (200, 200 * factor)
    assert user(()).pickup == 0
