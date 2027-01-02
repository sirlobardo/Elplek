"""Inverse time characteristics of Elplek's "combined" overcurrent relays.

* `PgqCurve`: formulas in eleven groups (``PQTimeOrCurr``, ``relcurr.pas``): 1 IEC, 2 US,
  3, 7, 9 and 10 variants of IEEE, 4 and 5 polynomials, 6 formulas that change at four
  times the set current, 8 Basler and 11 a motor relay of General Electric.
* `ElectromechanicalCurve`: tables of General Electric, Mitsubishi, Westinghouse and
  English Electric relays (``elmech.pas``), one for every step of the time multiplier.
* `RecloserCurve`: 42 tables of 200 points (``recldata.pas``).
* `UserDefinedCurve`: points that the user gives (``userdef.pas``).

The tables are in ``relay_curves.json``. Between two points Elplek interpolates the
logarithms of time and current.

``time`` gives the time at a current and ``current`` the current at a time, with Elplek's
values where there is none: `MAX_TIME`, zero or a negative number. ``pickup`` is the
current above which the search for the activation time begins, and ``least`` the one that
Elplek demands of its result.

The pickup factor multiplies the set current up to `FACTOR_LIMIT`. A larger one limits the
time of the "PGQ" and recloser relays (``GetFactCrit``), but multiplies ``pickup`` too.
With user defined points it multiplies only ``least``, whatever its size.
"""
from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property, lru_cache
from importlib.resources import files
from json import loads
from math import exp, log, sqrt

from .delphi_format import single

MAX_TIME = 5000.5  # s, ``gMaxTime``
FACTOR_LIMIT = 3.0  # ``facrit``

# t = k*(A/((I/Is)^P - C) + B), as (A, B, C, P) by group and curve
_IEEE = (
    (6.407, 0.025, 1.0, 2.0), (2.855, 0.0712, 1.0, 2.0), (0.0086, 0.0185, 1.0, 0.02),
    (0.00172, 0.0037, 1.0, 0.02), (1.281, 0.005, 1.0, 2.0), (64.07, 0.250, 1.0, 2.0),
    (28.55, 0.712, 1.0, 2.0), (0.086, 0.185, 1.0, 0.02), (4.211, 0.013, 0.35, 1.8),
)  # fmt: skip
_POWERS = {
    1: (
        (0.14, 0.0, 1.0, 0.02), (13.5, 0.0, 1.0, 1.0), (80.0, 0.0, 1.0, 2.0),
        (120.0, 0.0, 1.0, 1.0), (0.05, 0.0, 1.0, 0.04), (9.4, 0.0, 1.0, 0.7),
    ),
    2: (
        (0.0104, 0.0226, 1.0, 0.02), (5.95, 0.18, 1.0, 2.0), (3.88, 0.0963, 1.0, 2.0),
        (5.67, 0.0352, 1.0, 2.0), (0.00342, 0.00262, 1.0, 0.02),
    ),
    3: _IEEE,
    7: (
        (0.0515, 0.1140, 1.0, 0.02), (19.61, 0.4910, 1.0, 2.0), (28.2, 0.1217, 1.0, 2.0),
        (0.0086, 0.0185, 1.0, 0.02), (0.086, 0.185, 1.0, 0.02), (28.55, 0.712, 1.0, 2.0),
        (64.07, 0.25, 1.0, 2.0),
    ),
    9: _IEEE,
    10: (
        (8.9341, 0.17966, 1.0, 2.0938), (0.2663, 0.03393, 1.0, 1.2969),
        (5.6143, 2.18592, 1.0, 1.0), (0.4797, 0.21359, 1.0, 1.5625),
        (0.0103, 0.0228, 1.0, 0.02), (3.922, 0.0982, 1.0, 2.0), (5.64, 0.0243, 1.0, 2.0),
    ),
}  # fmt: skip
# t = k*(A + B*x + D*x^2 + E*x^3) with x = 1/(I/Is - C), as (A, B, C, D, E)
_POLYNOMIALS = {
    4: (
        (0.0399, 0.2294, 0.5, 3.0094, 0.7222), (0.0615, 0.7989, 0.34, -0.2840, 4.0505),
        (0.0274, 2.2614, 0.3, -4.1899, 9.1272), (0.1735, 0.6791, 0.8, -0.08, 0.1271),
    ),
    5: (
        (0.004, 0.6379, 0.62, 1.7872, 0.2461), (0.09, 0.7955, 0.1, -1.2885, 7.9586),
        (0.2078, 0.8630, 0.8, -0.4180, 0.1947), (0.0428, 0.0609, 0.62, -0.001, 0.0221),
    ),
}  # fmt: skip
# group 6, as (A, B, P) up to I/Is = 4 and above it
_SPLIT = (
    ((0.14, 0.0, 0.02), (0.14, 0.0, 0.02)),
    ((0.005934, 0.418944, 0.001), (0.006881, -0.252552, 0.001)),
    ((52.95384, 0.923352, 2.11176), (28.44709, 1.007587, 1.70216)),
    ((58.13214, 0.166533, 2.1346), (58.13214, 0.166533, 2.1346)),
)
# group 8, t = k*(A/((I/Is)^N - 1) + B) + 0.028, as (A, B, N)
_BASLER = (
    (0.2663, 0.03393, 1.2969), (5.6143, 2.18592, 1.0), (0.4794, 0.21359, 1.5625),
    (0.3022, 0.12840, 0.5), (8.9341, 0.17966, 2.0938), (5.4678, 0.10814, 2.0469),
    (7.7624, 0.02758, 2.0938), (1.4636, 0.0, 1.0469), (8.2506, 0.0, 2.0469),
)  # fmt: skip
_BASLER_DELAY = 0.028
_MOTOR = (2.2116623, 0.02530337, 0.05054758)
_CURVES = {
    **{group: len(rows) for group, rows in (*_POWERS.items(), *_POLYNOMIALS.items())},
    6: len(_SPLIT), 8: len(_BASLER), 11: 1,
}  # fmt: skip
USER_EQUATIONS = 12  # the group of the user defined equations
USER_POINTS = 120  # of one user defined curve
_LEAST_MULTIPLIER = {
    1: 0.01, 2: 0.5, 3: 0.5, 4: 0.01, 5: 0.01, 6: 0.05, 7: 0.01, 8: 0.0, 9: 0.01, 10: 0.01,
}  # fmt: skip
_LARGEST_MULTIPLIER = 100.0


def _limited(value: float, least: float, largest: float) -> float:
    return min(max(value, least), largest)


@dataclass(frozen=True)
class PgqCurve:
    """The inverse time of one module of a "PGQ Overcurrent relay"."""

    start: float  # Is
    factor: float
    multiplier: float
    adder: float
    group: int
    curve: int

    def __post_init__(self) -> None:
        if self.group >= USER_EQUATIONS:
            raise ValueError("a user defined equation has an EquationCurve")
        # ``PQTimeOrCurr`` limits what is outside the tables
        object.__setattr__(self, "group", max(self.group, 1))
        object.__setattr__(self, "curve", int(_limited(self.curve, 1, _CURVES[self.group])))

    @property
    def pickup(self) -> float:
        return max(self.factor, 1.0) * self.start

    @property
    def least(self) -> float:
        return (self.factor if self.factor <= FACTOR_LIMIT else 1.0) * self.start

    @property
    def _scale(self) -> float:
        """The time multiplier in the formula."""
        least = _LEAST_MULTIPLIER.get(self.group, 0.0)
        if self.group == 3 and self.multiplier >= least:
            return (14 * min(self.multiplier, _LARGEST_MULTIPLIER) - 5) / 9
        return _limited(self.multiplier, least, _LARGEST_MULTIPLIER)

    def time(self, current: float) -> float:
        time = self._time(current)
        return min(time, self.factor) if self.factor > FACTOR_LIMIT else time

    def _time(self, current: float) -> float:
        ratio, scale, row = current / self.start, self._scale, self.curve - 1
        if self.group in _POLYNOMIALS:
            a, b, c, d, e = _POLYNOMIALS[self.group][row]
            x = ratio - c
            return scale * (a + b / x + d / x**2 + e / x**3) + self.adder if x > 0 else -1.0
        if self.group == 11:
            a, b, c = _MOTOR
            if ratio <= 1:
                return -1.0
            x = min(ratio, 8.0) - 1
            return self.multiplier * a / (b * x * x + c * x)
        if current <= 0:
            return MAX_TIME if self.group == 8 else -1.0
        adder = self.adder
        if self.group == 6:
            a, b, power = _SPLIT[row][ratio > 4]
            c = 1.0
        elif self.group == 8:
            a, b, power = _BASLER[row]
            c, adder = 1.0, adder + _BASLER_DELAY
        else:
            a, b, c, power = _POWERS[self.group][row]
        x = ratio**power - c
        return scale * (a / x + b) + adder if x > 0 else MAX_TIME

    def current(self, time: float) -> float:
        scale, row = self._scale, self.curve - 1
        if self.group in _POLYNOMIALS:
            return self._polynomial_current(time)
        if self.group == 11:
            a, b, c = _MOTOR
            if time <= 0:
                return 1.0
            x = (sqrt(c * c + 4 * self.multiplier * a * b / time) - c) / (2 * b)
            return self.start * (min(x, 7.0) + 1)
        if self.group == 6:
            # the second formula is not solved for the two curves where both are equal
            currents = []
            for a, b, power in _SPLIT[row]:
                x = time - self.adder - b * scale
                exponent = log(scale * a / x + 1) / power if x > 0 else 0.0
                currents.append(self.start * exp(min(exponent, 80.0)))
            return currents[0] if row in (0, 3) or currents[0] <= 4 * self.start else currents[1]
        if self.group == 8:
            a, b, power = _BASLER[row]
            x = time - _BASLER_DELAY - b * scale - self.adder
            if scale <= 0 or x <= 0:
                return 1.0
            exponent = log(a * scale / x + 1) / power
            return self.start * exp(exponent) if exponent < 15 else 3.2e6
        a, b, c, power = _POWERS[self.group][row]
        x = time - b * scale - self.adder
        return self.start * exp(min(log(scale * a / x + c if x > 0 else c) / power, 20.0))

    def _polynomial_current(self, time: float) -> float:
        """The current by Newton's method, at most ten steps."""
        a, b, c, d, e = _POLYNOMIALS[self.group][self.curve - 1]
        scale = self._scale
        time -= self.adder
        x = 1 / (1 - c)
        longest = scale * (a + b * x + d * x**2 + e * x**3)
        if time >= longest:
            return self.start
        above = time - scale * a
        ratio = (longest - scale * a) / x**4
        x = (above / ratio) ** 0.25 if above >= 0 and ratio > 0 else 1.0
        for _ in range(10):
            error = time - scale * (a + b * x + d * x**2 + e * x**3)
            x += error / (scale * (b + 2 * d * x + 3 * e * x**2))
            if abs(error) < 0.0005:
                break
        return self.start * (1 / x + c)


@lru_cache(maxsize=1)
def _tables() -> dict:
    """In 32 bits, as Elplek has them: where times repeat, the search depends on it."""
    text = files(__package__).joinpath("relay_curves.json").read_text(encoding="utf-8")
    return loads(text, parse_float=lambda number: single(float(number)))


def _find_interval(value: float, values: Sequence[float], first: int) -> tuple[int, int]:
    """The indices around ``value`` in falling values (``FindInterval``).

    ``value`` is not beyond the first or the last one. Where values repeat, the result
    depends on this search.
    """
    low, high = first, len(values) - 1
    t_low, t_high = values[low], values[high]
    down = t_low > t_high
    following, t_following = first + 1, values[first + 1]

    def beyond(entry: float, strict: bool) -> bool:
        if down:
            return entry < value if strict else entry <= value
        return entry >= value if strict else entry > value

    for _ in range(30):
        guess = 0.5 * (low + high)
        if t_low != t_following:
            secant = (value - t_low) * (following - low) / (t_following - t_low) + low
            if low <= secant <= high:
                guess = secant
        # Elplek truncates the index, a number of 32 bits that begins at 1
        middle = int(single(guess + 1)) - 1
        if beyond(values[middle], strict=False):
            high, t_high = middle, values[middle]
            if middle <= first:
                return high, high
            following, t_following = middle - 1, values[middle - 1]
            if not beyond(t_following, strict=True):
                return middle - 1, high
        else:
            low, t_low = middle, values[middle]
            if low >= len(values) - 1:
                return low, low
            following, t_following = middle + 1, values[middle + 1]
            if beyond(t_following, strict=False):
                return low, middle + 1
    return low, high


def _normalized(value: float, adder: float, multiplier: float) -> float:
    """The number that Elplek looks for in a table, with its roundings to 32 bits."""
    return single((single(value) - single(adder)) / single(multiplier))


def _on_logarithms(x: float, x1: float, x2: float, y1: float, y2: float) -> float:
    return exp(log(y1) + (log(x) - log(x1)) * (log(y2) - log(y1)) / (log(x2) - log(x1)))


def _time_between(current: float, currents: Sequence[float], times: Sequence[float]) -> float:
    after = min(bisect_right(currents, current), len(currents) - 1)
    return _on_logarithms(
        current, currents[after - 1], currents[after], times[after - 1], times[after]
    )


@dataclass(frozen=True)
class ElectromechanicalCurve:
    """The inverse time of one module of an "Electromechanical relay"."""

    start: float  # Is
    factor: float
    multiplier: float
    adder: float
    group: int
    curve: int

    @cached_property
    def _table(self) -> tuple[float, int, list[float]]:
        """First current, index of the first time and the times (``CheckGroupAndCurve``)."""
        groups = _tables()["electromechanical"]
        families = groups[self.group - 1 if 1 <= self.group <= 4 else 0]
        family = families[self.curve - 1 if 1 <= self.curve <= len(families) else 0]
        times, multiplier = family["times"], self.multiplier
        if self.group > 4:
            number = 0
        elif self.group == 4:  # from 0.1 in steps of 0.05
            number = round(100 * _limited(multiplier, 0.1, 1.0)) // 5 - 2
        else:  # from 0.5 in steps of 0.5
            number = round(10 * _limited(multiplier, 0.5, len(times) / 2)) // 5 - 1
        times = times[number]
        return family["first_current"], next(i for i, time in enumerate(times) if time > 0), times

    @cached_property
    def _currents(self) -> list[float]:
        """The table's currents, whole numbers after the first."""
        first, _, times = self._table
        return [first, *(float(int(first) + i) for i in range(1, len(times)))]

    @property
    def pickup(self) -> float:
        return max(self._currents[self._table[1]], self.factor) * self.start

    least = pickup

    def time(self, current: float) -> float:
        _, first, times = self._table
        currents = self._currents
        ratio = current / self.start
        if ratio < currents[first] - 0.1:
            return -1.0
        if ratio <= currents[first]:
            time = times[first]
        elif ratio >= currents[-1] - 0.1:
            time = times[-1]
        else:
            time = _time_between(ratio, currents, times)
        return time + self.adder

    def current(self, time: float) -> float:
        first_current, first, times = self._table
        time = _normalized(time, self.adder, 1.0)
        if not times[first] >= time >= times[-1]:
            return 0.0
        low, high = _find_interval(time, times, first)
        currents = self._currents
        if times[low] != times[high]:
            ratio = _on_logarithms(time, times[low], times[high], currents[low], currents[high])
        else:
            ratio = first_current if low == 0 else int(first_current) + 0.5 * (low + high)
        return ratio * self.start


@dataclass(frozen=True)
class RecloserCurve:
    """The inverse time of one module of a "Recloser relay"."""

    start: float  # Is
    factor: float
    multiplier: float
    adder: float
    curve: int

    @property
    def pickup(self) -> float:
        return max(self.factor, 1.0) * self.start

    @property
    def least(self) -> float:
        return (self.factor if self.factor <= FACTOR_LIMIT else 1.0) * self.start

    @cached_property
    def _table(self) -> tuple[list[float], list[float]] | None:
        table = _tables()["recloser"]
        curves = list(table["curves"].values())
        if not 1 <= self.curve <= len(curves):
            return None
        return table["currents"], curves[self.curve - 1]

    def _scale(self, times: Sequence[float]) -> tuple[float, float]:
        """The multiplier and the adder, which leave at least 0.011 s."""
        multiplier = _limited(self.multiplier, 0.001, 10000.0)
        return multiplier, min(max(self.adder, 0.011 - multiplier * times[-1]), 1000.0)

    def time(self, current: float) -> float:
        if self._table is None:
            return -1.0
        currents, times = self._table
        multiplier, adder = self._scale(times)
        ratio = current / max(self.start, 0.001)
        if ratio < currents[0] - 0.01:
            time = -1.0
        elif ratio < currents[0]:
            time = times[0]
        elif ratio > currents[-1] * (1 - 1e-4):
            time = times[-1]
        else:
            time = _time_between(ratio, currents, times)
        time = multiplier * time + adder
        return min(time, self.factor) if self.factor > FACTOR_LIMIT else time

    def current(self, time: float) -> float:
        if self._table is None:
            return -1.0
        currents, times = self._table
        multiplier, adder = self._scale(times)
        time = _normalized(time, adder, multiplier)
        if time > times[0] * (1 - 1e-4):
            ratio = currents[0]
        elif time < times[-1]:
            ratio = -1.0
        else:
            low, high = _find_interval(time, times, 0)
            if times[low] != times[high]:
                ratio = _on_logarithms(time, times[low], times[high], currents[low], currents[high])
            else:
                ratio = 0.5 * (currents[low] + currents[high])
        return ratio * max(self.start, 0.001)


@dataclass(frozen=True)
class UserDefinedCurve:
    """The inverse time of one module of a "User defined relay".

    ``points`` are pairs of a current, as a multiple of ``start``, and a time. Elplek
    expects rising currents and falling times; it looks for its interval by halving,
    which matters when they are not.
    """

    start: float  # Is
    factor: float
    multiplier: float
    adder: float
    points: tuple[tuple[float, float], ...]
    last: int  # number of the point that limits the adder, from 1; 0 for none

    @property
    def pickup(self) -> float:
        return self.points[0][0] * self.start if self.points else 0.0

    @property
    def least(self) -> float:
        return self.factor * self.pickup

    @cached_property
    def _table(self) -> tuple[tuple[float, float], ...]:
        return tuple((single(current), single(time)) for current, time in self.points)

    @cached_property
    def _adder(self) -> float:
        """The adder, which leaves at least 0.011 s (``CheckedTimeAdder``)."""
        least = 0.0
        if 1 <= self.last <= len(self.points):
            # without an adder Elplek forgets the multiplier here
            least = 0.011 - (self.multiplier if self.adder > 0 else 1.0) * self.points[
                self.last - 1
            ][1]
        return least if self.adder < least else min(self.adder, 1000.0)

    def _interval(self, value: float, column: int) -> tuple[int, int | None]:
        """The indices around a current (0) or time (1) (``GetUDInterval``).

        ``None`` stands for a value beyond the last point.
        """
        low, high, guess = 0, None, USER_POINTS - 1
        unset = guess  # the lowest index known to have no point
        while True:
            if guess < len(self.points):
                entry = self._table[guess][column]
                if entry >= value if column == 0 else entry <= value:
                    high = guess
                else:
                    low = guess
            else:
                unset = guess
            if high is not None:
                if high == low + 1:
                    return low, high
            elif unset <= low + 1:
                return low, None
            guess = (low + (unset if high is None else high)) // 2

    def time(self, current: float) -> float:
        ratio = _normalized(current, 0.0, self.start)
        if not self.points or ratio < self._table[0][0]:
            return -1.0
        low, high = self._interval(ratio, 0)
        x1, time = self._table[low]
        if high is not None:
            x2, after = self._table[high]
            if x1 != x2:
                time = _on_logarithms(ratio, x1, x2, time, after)
        return self.multiplier * time + self._adder

    def current(self, time: float) -> float:
        if not self.points:
            return self.start
        time = _normalized(time, self._adder, self.multiplier)
        ratio = self._table[0][0]
        if time <= self._table[0][1]:
            low, high = self._interval(time, 1)
            ratio, t1 = self._table[low]
            if high is not None:
                after, t2 = self._table[high]
                if t1 != t2:
                    ratio = _on_logarithms(time, t1, t2, ratio, after)
                else:
                    ratio = 0.5 * (ratio + after)
        return ratio * self.start
