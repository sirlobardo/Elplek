"""Elplek's IEC 60909 short-circuit calculation (``iec.pas``, ``elplex.pas``).

In IEC mode Elplek sets every source to zero and puts the voltage
``-c Un / sqrt(3)`` at the fault, with these impedances in ohms:

* feeder: its impedance times the voltage factor c of its nominal voltage; without
  impedance it holds its bus at 0 V (``PutFeedmat``);
* generator: ``Kg (Rs + jXd'')`` with ``Kg = c (Vs/Vn) / (1 + xd'' sin phi)``;
* transformer: ``KT (R + jX)`` with ``KT = 0.95 c / (1 + 0.6 xT)`` and c of the
  lower of its two system voltages; its no-load reactance is kept;
* power station, that is generators whose bus has nothing else but a
  transformer that steps their voltage up: the same factor for generators and
  transformer, ``KS = (Vs/Vg)^2 (Vt/V)^2 c / (1 + |xd'' - xT| sin phi)``, with
  Vs and V the system and rated voltage of the far side and Vt the rated
  voltage of the transformer's generator side;
* three-winding transformer: a KT for each of its three reactances, all with
  ``xT`` at the voltage of side 1;
* line: its series impedance, without capacitance or correction;
* mutually coupled lines: two pi sections each, with their susceptance and, in the
  zero sequence, the mutual impedances (see ``IecCoupledLines``);
* ideal transformers, Elplek's button for all transformers or its 1:1 wye-delta
  component: their ratio, phase shift and neutral impedances only;
* synchronous motor: as a generator with power factor 0.8, an isolated neutral
  and the negative-sequence reactance ``(Xd'' + Xq'') / 2``;
* induction motor: the impedance of its starting current, with a fixed R/X;
* impedance, capacitor and sequence impedance: their own admittance, without correction;
* isolating impedance: the same, but its first bus does not feel its current;
* load: 1 microsiemens, so that no bus is left floating.

Loads and the prefault state have no other effect. ``solve_elplek_iec_fault``
returns the initial current, the peak current of the "20 Hz" method (method c)
and the breaking current at 0.1 s.

Where Elplek departs from a plain reading of the method, the port follows
Elplek:

* in the 20 Hz network an induction motor keeps its 50 Hz reactance, and so do
  autotransformers, coupled lines and sequence impedances;
* for an impedance R + jX that network has the susceptance of 50 Hz times 2.5, or 0.4 if
  X is negative, and the same conductance. This is right only for R = 0. An isolating
  impedance has the two factors exchanged;
* the negative-sequence resistance of a synchronous machine has its correction applied
  twice (``Kg^2 Rs``), because Elplek corrects the already corrected matrix;
* neutral impedances are not corrected;
* a fault on the bus of any generator leaves every power station in the network
  with KT = 1 and its generators with Kg, also stations elsewhere. If the fault is on the
  branch to an auxiliary transformer, KT is ``c / (1 - xT sin phi)`` in all of them;
* the zero-sequence current shown at the ends of a line includes the charging
  current of its susceptance, which the calculation itself leaves out;
* the peak factor of an unbalanced fault is that of the three-phase fault, and
  its breaking current equals its initial current.

* the delta winding of a transformer is connected to earth through 1 Mohm in
  the zero sequence;
* the resistance and zero-sequence impedance of a transformer enter only one of
  its two winding equations (see ``IecTransformer.admittance``);
* for a fault to earth on the delta side of a Y-Y-D transformer, the equation of
  winding 2 keeps the zero-sequence voltage of the delta bus. The other two
  sides then show large zero-sequence currents, even where the fault current is
  zero. They are not physical;
* parallel generators and transformers become one unit. In a power station Elplek
  corrects the generators with the per-unit reactance of one transformer, and the
  transformers with that reactance divided by their number, so that the two
  factors differ;
* an autotransformer does not change the voltage level: a fault on any side, and a
  synchronous motor there, takes the level found for the whole group of buses.
  Give that level as ``system_voltage`` to reproduce Elplek, or the real one;
* its delta tertiary holds the zero-sequence voltage of its bus at zero, so a
  fault to earth there draws a large current even if nothing is earthed. A wye
  tertiary does not get its rated voltage at no load (see ``IecAutotransformer``);
* the component "Ideal 1:1 YD transformer" is not a transformer to Elplek's rules
  for voltage levels, power stations and the breaking current (see
  ``IecIdealTransformer``).

One result of Elplek is not followed. Where the zero-sequence impedance at the fault is
exactly zero, as at an ideal wye-delta transformer with a solidly earthed neutral, its
line-to-line-to-earth fault loses the zero-sequence current to single precision and
shows the three-phase currents. The port returns the exact solution.

At a power station with an auxiliary transformer the place of the fault matters: on the
branch to that transformer or between the generator and the unit transformer. Both are one
bus here, so that ``fault_at_auxiliary`` must tell; `sld_iec60909` finds it in a diagram.
"""
from __future__ import annotations

from cmath import exp as complex_exp
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from math import exp, isfinite, log, pi, sqrt

import numpy as np

from .impedance import impedance_admittance
from .model import Branch, Bus, Network, Shunt
from .relative_phases import relative_clocks
from .sequence import FaultType, SequenceFaultResult, solve_sequence_fault
from .symmetrical_components import PhaseCurrents, sequence_to_phase_currents
from .ybus import build_sequence_ybus, rows_apart, solve_nearly_unearthed

_LOAD_CONDUCTANCE = 1e-6
_DELTA_EARTH_CONDUCTANCE = 1e-6
# An ideal winding without zero-sequence current may leave its bus floating. Elplek's
# matrix solver then puts 1e-10 in place of the zero on the diagonal.
_FLOATING_CONDUCTANCE = 1e-10
_STIFF_IMPEDANCE = 1e-6j  # in place of a sequence impedance of zero
_FREQUENCY_RATIO = 0.4  # 20 Hz / 50 Hz
_CONNECTIONS = ("Y-Y", "Y-D", "D-Y", "D-D")
_FAULT_TYPES = (
    "three_phase",
    "single_line_to_ground",
    "line_to_line_ab",
    "double_line_to_ground_ab",
)


def iec_voltage_factor(voltage: float) -> float:
    """Elplek's ``VoltageFactor``: cmax for a system voltage in volts."""
    if voltage > 1000:
        return 1.1
    return 1.05 if voltage > 100 else 1.0


def _positive(**values: float) -> None:
    for name, value in values.items():
        if not isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")


def _at_least_one(parallel: float) -> None:
    if not isfinite(parallel) or parallel < 1:
        raise ValueError("parallel must be finite and at least 1")


def _clock_turn(clock: int, sequence: str) -> complex:
    """The second side's voltage relative to the first in this sequence."""
    return complex_exp(-1j * clock * pi / 6 * (1 if sequence == "positive" else -1))


def _equations(currents: list, voltages: list) -> tuple[np.ndarray, np.ndarray]:
    return np.array(currents, dtype=complex), np.array(voltages, dtype=complex)


def phase_lags(item: IecTransformer | IecThreeWindingTransformer) -> tuple[int, ...]:
    """The lag of every side behind the first one, in steps of 30 degrees."""
    if isinstance(item, IecTransformer):
        return (0, item.clock if item.connection in ("Y-D", "D-Y") else 0)
    return (0, 0, item.clock if item.connection == "Y-Y-D" else 0)


def _separate_windings(neutrals: Sequence[complex | None]) -> tuple[np.ndarray, np.ndarray]:
    """Zero-sequence equations of an ideal transformer with a delta winding.

    A wye is short-circuited to its neutral; ``None`` is a winding without current.
    """
    currents = [-1 if value is None else -3 * value for value in neutrals]
    voltages = [_FLOATING_CONDUCTANCE if value is None else 1 for value in neutrals]
    return np.diag(currents).astype(complex), np.diag(voltages).astype(complex)


@dataclass(frozen=True, slots=True)
class IecFeeder:
    """A network feeder; ``zero`` is Z0 alone and excludes ``neutral``."""

    bus_id: int
    nominal_voltage: float
    impedance: complex
    negative: complex
    zero: complex
    neutral: complex = 0j

    def __post_init__(self) -> None:
        _positive(nominal_voltage=self.nominal_voltage)


@dataclass(frozen=True, slots=True)
class IecGenerator:
    """A synchronous generator. ``neutral`` is None when it is not earthed.

    ``parallel`` equal units, each with the data given and a neutral impedance of
    its own, make one generator. ``generator_currents`` holds their sum.
    """

    bus_id: int
    nominal_voltage: float
    nominal_power: float
    power_factor: float
    resistance: float
    subtransient_reactance: float
    negative_reactance: float
    zero_reactance: float
    neutral: complex | None = None
    system_voltage: float | None = None
    parallel: float = 1.0

    def __post_init__(self) -> None:
        _positive(
            nominal_voltage=self.nominal_voltage,
            nominal_power=self.nominal_power,
            subtransient_reactance=self.subtransient_reactance,
        )
        _at_least_one(self.parallel)

    def group(self) -> IecGenerator:
        """The single generator that Elplek puts in place of the parallel ones."""
        if self.parallel == 1:
            return self
        return replace(
            self,
            nominal_power=self.nominal_power * self.parallel,
            resistance=self.resistance / self.parallel,
            subtransient_reactance=self.subtransient_reactance / self.parallel,
            negative_reactance=self.negative_reactance / self.parallel,
            zero_reactance=self.zero_reactance / self.parallel,
            neutral=None if self.neutral is None else self.neutral / self.parallel,
            parallel=1.0,
        )

    @property
    def network_voltage(self) -> float:
        return self.system_voltage or self.nominal_voltage

    @property
    def correction_factor(self) -> float:
        """Kg of a generator that is not part of a power station."""
        return (
            iec_voltage_factor(self.network_voltage)
            * (self.network_voltage / self.nominal_voltage)
            / (1 + self.per_unit_reactance * self.reactive_factor)
        )

    @property
    def per_unit_reactance(self) -> float:
        return self.subtransient_reactance * self.nominal_power / self.nominal_voltage**2

    @property
    def reactive_factor(self) -> float:
        """sin phi; Elplek keeps the power factor in 0.1..1."""
        return sqrt(1 - min(max(self.power_factor, 0.1), 1.0) ** 2)

    @property
    def peak_resistance(self) -> float:
        """The fictitious resistance used for the peak current."""
        if self.network_voltage < 1000:
            ratio = 0.15
        else:
            ratio = 0.07 if self.nominal_power < 1e8 else 0.05
        return ratio * self.subtransient_reactance


@dataclass(frozen=True, slots=True)
class IecSynchronousMotor:
    """A synchronous motor, reactances in ohms, with an isolated neutral.

    ``nominal_power`` is its apparent power ("VAn"). ``system_voltage`` is the
    line voltage level of its bus, which Elplek takes from the transformer on
    that level: the system voltage of that side if given, else its rated one.
    """

    bus_id: int
    nominal_voltage: float
    nominal_power: float
    resistance: float
    subtransient_reactance: float
    quadrature_subtransient_reactance: float
    system_voltage: float

    def __post_init__(self) -> None:
        _positive(
            nominal_voltage=self.nominal_voltage,
            nominal_power=self.nominal_power,
            subtransient_reactance=self.subtransient_reactance,
            quadrature_subtransient_reactance=self.quadrature_subtransient_reactance,
            system_voltage=self.system_voltage,
        )
        if not isfinite(self.resistance) or self.resistance < 0:
            raise ValueError("resistance must be finite and non-negative")

    @property
    def correction_factor(self) -> float:
        """Kg; unlike for a generator, c belongs to the rated voltage."""
        per_unit = self.subtransient_reactance * self.nominal_power / self.nominal_voltage**2
        return (
            iec_voltage_factor(self.nominal_voltage)
            * (self.system_voltage / self.nominal_voltage)
            / (1 + per_unit * 0.6)
        )

    @property
    def negative_reactance(self) -> float:
        return (self.subtransient_reactance + self.quadrature_subtransient_reactance) / 2

    @property
    def peak_resistance(self) -> float:
        """The fictitious resistance used for the peak current."""
        if self.nominal_voltage < 1000:
            ratio = 0.15
        else:
            ratio = 0.07 if self.nominal_power < 1e8 else 0.05
        return ratio * self.subtransient_reactance


@dataclass(frozen=True, slots=True)
class IecTransformer:
    """A two-winding transformer with impedances in ohms of the "from" side.

    ``connection`` names the "from" winding first. Every wye is earthed:
    ``neutral`` is the impedance of the "from" neutral in ohms of that side and
    ``to_neutral`` that of the "to" neutral in ohms of the "to" side; Elplek
    has no switch for an isolated neutral, only large values. ``zero`` is not
    used for D-D. ``clock``, for
    Y-D and D-Y, is 12 minus Elplek's "+30?", or 1 when that is 0.

    ``parallel`` equal units, each with the data given, including the neutral
    impedances, make one transformer. A negative ``no_load_current`` is
    taken as its magnitude, without Elplek's lower limit.
    """

    from_bus: int
    to_bus: int
    from_voltage: float
    to_voltage: float
    impedance: complex
    zero: complex
    nominal_power: float
    no_load_current: float
    neutral: complex = 0j
    clock: int = 1
    from_system_voltage: float | None = None
    to_system_voltage: float | None = None
    connection: str = "Y-D"
    to_neutral: complex = 0j
    parallel: float = 1.0

    def __post_init__(self) -> None:
        _at_least_one(self.parallel)
        _positive(
            from_voltage=self.from_voltage,
            to_voltage=self.to_voltage,
            nominal_power=self.nominal_power,
            reactance=complex(self.impedance).imag,
        )
        if self.connection not in _CONNECTIONS:
            raise ValueError(f"connection must be one of {', '.join(_CONNECTIONS)}")
        if self.connection != "D-D":
            _positive(zero_reactance=complex(self.zero).imag)
        for winding, value in zip(
            self.connection.split("-"), (self.neutral, self.to_neutral), strict=True
        ):
            if winding == "D" and value != 0:
                raise ValueError("A delta winding has no neutral")

    def group(self) -> IecTransformer:
        """The single transformer that Elplek puts in place of the parallel ones.

        It keeps the power of one unit, so that its per-unit reactance, and with
        it the correction, is that of one unit divided by their number. The lower
        limit of the no-load current is also that of one unit.
        """
        if self.parallel == 1:
            return self
        return replace(
            self,
            impedance=self.impedance / self.parallel,
            zero=self.zero / self.parallel,
            no_load_current=self.no_load_current * self.parallel,
            neutral=self.neutral / self.parallel,
            to_neutral=self.to_neutral / self.parallel,
            parallel=1.0,
        )

    @property
    def correction_factor(self) -> float:
        """KT of a transformer that is not part of a power station."""
        return 0.95 * self.voltage_factor / (1 + 0.6 * self.per_unit_reactance / self.parallel)

    @property
    def voltage_factor(self) -> float:
        """c of the lower of the two system voltages."""
        return iec_voltage_factor(
            min(
                self.from_system_voltage or self.from_voltage,
                self.to_system_voltage or self.to_voltage,
            )
        )

    @property
    def per_unit_reactance(self) -> float:
        """xT from the impedance and power given."""
        return self.impedance.imag * self.nominal_power / self.from_voltage**2

    def power_station_factor(self, generators: Sequence[IecGenerator]) -> float:
        """KS of this transformer with the given generators on one side.

        Elplek takes the generators as equal and reads the first one. With
        parallel transformers it corrects the generators with the xT of one unit,
        as this does, and the transformers with that of their ``group()``.
        """
        generator = generators[0]
        sides = [
            (self.from_voltage, self.from_system_voltage or self.from_voltage),
            (self.to_voltage, self.to_system_voltage or self.to_voltage),
        ]
        rated = generator.nominal_voltage
        if abs(self.from_voltage - rated) >= abs(self.to_voltage - rated):
            sides.reverse()
        (near, _), (far, system) = sides
        difference = generator.per_unit_reactance / len(generators) - self.per_unit_reactance
        return (
            (system * near / (rated * far)) ** 2
            * self.voltage_factor
            / (1 + abs(difference) * generator.reactive_factor)
        )

    def auxiliary_fault_factor(self, generators: Sequence[IecGenerator]) -> float:
        """KT of this unit transformer for a fault on the branch to an auxiliary one."""
        return self.voltage_factor / (1 - self.per_unit_reactance * generators[0].reactive_factor)

    @property
    def magnetizing_current(self) -> float:
        """The no-load current, raised to Elplek's lower limit.

        ``CheckMagnetizingCurrent`` uses at least 0.4 % of the nominal
        current, or 1 A when the power is not given. ``Trafoimp`` does not
        call it for a negative current and takes the magnitude.
        """
        if self.no_load_current < 0:
            return -self.no_load_current
        if self.from_voltage > 99 and self.nominal_power > 99:
            limit = 0.004 * self.nominal_power / (sqrt(3) * self.from_voltage)
        else:
            limit = 1.0
        return max(self.no_load_current, limit)

    def _coil_reactances(self, factor: float) -> tuple[float, float, float]:
        """x11, x22 and x12 of the coupled coils of ``Trafoimp``, for equivalent wyes."""
        ratio = self.to_voltage / self.from_voltage
        resistance = factor * self.impedance.real
        no_load = self.from_voltage / (sqrt(3) * self.magnetizing_current)
        reactance = factor * self.impedance.imag
        if no_load <= resistance:
            raise ValueError("the resistance of a transformer is above its no-load impedance")
        x11 = sqrt(no_load**2 - resistance**2)
        if reactance / 2 >= x11:
            raise ValueError("the reactance of a transformer is above twice its no-load reactance")
        return x11, ratio**2 * x11, ratio * (x11 - reactance / 2)

    def admittance(self, sequence: str, factor: float, peak: bool, shifted: bool) -> np.ndarray:
        """The 2x2 admittance matrix of Elplek's winding equations.

        ``Trafoimp`` makes the transformer two coupled coils with half the
        leakage on each side. One winding gives its own equation, the other a
        combination of both in which the resistance and, in the zero sequence,
        R0 and X0 enter; the two differ slightly from one exact circuit. The
        equations are written here for equivalent wyes.
        """
        scale = _FREQUENCY_RATIO if peak else 1.0
        ratio = self.to_voltage / self.from_voltage
        resistance = factor * self.impedance.real
        reactance = factor * self.impedance.imag * scale
        x11, x22, x12 = (scale * value for value in self._coil_reactances(factor))
        leakage = x11 * x22 - x12**2
        zero = sequence == "zero"
        combined_resistance = resistance
        reactance_ratio = 1.0
        if zero:
            # Elplek scales the positive-sequence values, so R0 needs an R.
            combined_resistance = factor * self.zero.real if resistance > 0 else 0.0
            reactance_ratio = self.zero.imag / self.impedance.imag

        if self.connection == "Y-Y":
            currents = np.array(
                [
                    [resistance + 1j * x11, 1j * x12],
                    [-combined_resistance * x12, 1j * reactance_ratio * reactance * x22],
                ]
            )
            voltages = np.array([[1, 0], [-x12, x11]], dtype=complex)
            if zero:
                currents = currents + voltages @ np.diag([3 * self.neutral, 3 * self.to_neutral])
            return np.linalg.solve(currents, voltages)

        if zero:
            result = np.diag([_DELTA_EARTH_CONDUCTANCE + 0j] * 2)
            if self.connection == "Y-D":
                series = combined_resistance + 1j * reactance_ratio * leakage / x22
                result[0, 0] = 1 / (series + 3 * self.neutral)
            elif self.connection == "D-Y":
                series = combined_resistance * ratio**2 + 1j * reactance_ratio * leakage / x11
                result[1, 1] = 1 / (series + 3 * self.to_neutral)
            return result

        if self.connection == "D-Y":
            currents = np.array(
                [[1j * x12, 1j * x22], [0, resistance * ratio**2 * x11 + 1j * leakage]]
            )
            voltages = np.array([[0, 1], [-x12, x11]], dtype=complex)
        else:
            # The D-D primary equation holds R per delta branch, the other 3 R.
            own = resistance / 3 if self.connection == "D-D" else resistance
            currents = np.array([[own + 1j * x11, 1j * x12], [resistance * x22 + 1j * leakage, 0]])
            voltages = np.array([[1, 0], [x22, -x12]], dtype=complex)
        result = np.linalg.solve(currents, voltages)
        if shifted and self.connection != "D-D":
            angle = self.clock * pi / 6 * (1 if sequence == "positive" else -1)
            result[0, 1] *= complex_exp(1j * angle)
            result[1, 0] *= complex_exp(-1j * angle)
        return result

    def ideal_equations(self, sequence: str, shifted: bool) -> tuple[np.ndarray, np.ndarray]:
        """C and V of C I + V U = 0 with Elplek's button "ideal transformer" down.

        Only the ratio, the phase shift and the neutral impedances are left.
        """
        ratio = self.to_voltage / self.from_voltage
        if sequence == "zero":
            if self.connection == "Y-Y":
                currents = [[3 * ratio * self.neutral, -3 * self.to_neutral], [1, ratio]]
                return _equations(currents, [[-ratio, 1], [0, 0]])
            windings = zip(
                self.connection.split("-"), (self.neutral, self.to_neutral), strict=True
            )
            return _separate_windings([None if kind == "D" else z for kind, z in windings])
        turn = 1.0
        if shifted and self.connection in ("Y-D", "D-Y"):
            turn = _clock_turn(self.clock, sequence)
        return _equations([[0, 0], [1, ratio / turn]], [[-ratio * turn, 1], [0, 0]])


@dataclass(frozen=True, slots=True)
class IecIdealTransformer:
    """Elplek's component "Ideal 1:1 YD transformer".

    Both sides have the same voltage. ``clock`` is 12 minus Elplek's "+30?", or 1
    when that is 0. ``grounded`` connects the wye solidly to earth. Elplek does not
    count this component as a transformer: it does not separate voltage levels, it
    ends a power station, and its phase shift is not removed from the machine
    currents that enter the breaking current.
    """

    from_bus: int
    to_bus: int
    clock: int = 1
    grounded: bool = False

    def __post_init__(self) -> None:
        if self.from_bus == self.to_bus:
            raise ValueError("The two buses must be different")

    @property
    def buses(self) -> tuple[int, int]:
        return self.from_bus, self.to_bus

    def equations(self, sequence: str) -> tuple[np.ndarray, np.ndarray]:
        """C and V of C I + V U = 0, from ``TrafoYDeqIdeal`` and ``IdealYDzero``."""
        if sequence == "zero":
            return _separate_windings([0j if self.grounded else None, None])
        turn = _clock_turn(self.clock, sequence)
        return _equations([[0, 0], [1, 1 / turn]], [[-turn, 1], [0, 0]])


def largest_leakage(x12: float, x13: float, x23: float, ratio: float) -> tuple[int, float, float]:
    """The part of ``CheckW3Imped`` that finds the largest leakage reactance of a
    three-winding transformer: 1 (X12), 2 (X23) or 3 (X13), its value in ohms of side 1
    and the sum of the other two. ``ratio`` is V1/V2."""
    first, second, third = x12, x23 * ratio**2, x13
    if first > second and first > third:
        return 1, first, second + third
    if first <= second and second > third:
        return 2, second, first + third
    return 3, third, first + second


def _checked_leakages(
    x12: float, x13: float, x23: float, x31: float, ratio: float
) -> tuple[float, float, float]:
    """``CheckW3Imped``: X12, X23 and X31 with the largest of the three, in ohms of
    side 1, reduced to 0.99 times the sum of the other two, if it is not smaller.

    X13 is X31 in ohms of side 1 and ``ratio`` is V1/V2. Elplek's comparisons pick
    the last of equal values.
    """
    place, largest, rest = largest_leakage(x12, x13, x23, ratio)
    if largest < rest or largest <= 0:
        return x12, x23, x31
    factor = 0.99 * rest / largest
    if place == 1:
        return x12 * factor, x23, x31
    if place == 2:
        return x12, x23 * factor, x31
    return x12, x23, x31 * factor


@dataclass(frozen=True, slots=True)
class IecThreeWindingTransformer:
    """A Y-Y-Y or Y-Y-D transformer; the tuples hold windings 1, 2 and 3.

    ``reactances`` are X12, X13 and X23 and ``zero_ratios`` their Z0/Z1. X12 and
    X13 are in ohms of side 1 and X23 in ohms of side 2; ``resistances`` and
    ``neutrals`` belong to one winding, in ohms of its own side. Both or all
    three wyes are earthed. ``nominal_power`` is the primary power, the only one
    that Elplek uses. ``clock``, for Y-Y-D, is 1 for the phase shift -30 and 11
    for +30 degrees. ``checked`` is Elplek's option "3w trafo impedances
    checked" (``CheckW3Imped``, `elplex.pas`): when the largest of X12, X13 and
    X23, all in ohms of side 1, is not smaller than the sum of the other two, it
    is reduced to 0.99 times that sum. Without it the reactances are used as
    given.
    """

    buses: tuple[int, int, int]
    voltages: tuple[float, float, float]
    reactances: tuple[float, float, float]
    resistances: tuple[float, float, float]
    nominal_power: float
    zero_ratios: tuple[float, float, float] = (1.0, 1.0, 1.0)
    neutrals: tuple[complex, complex, complex] = (0j, 0j, 0j)
    connection: str = "Y-Y-Y"
    clock: int = 1
    primary_system_voltage: float | None = None
    checked: bool = False

    def __post_init__(self) -> None:
        for name in ("buses", "voltages", "reactances", "resistances", "zero_ratios", "neutrals"):
            if len(getattr(self, name)) != 3:
                raise ValueError(f"{name} must have three values")
        if len(set(self.buses)) != 3:
            raise ValueError("The three buses must be different")
        _positive(nominal_power=self.nominal_power)
        for name in ("voltages", "reactances", "zero_ratios"):
            for value in getattr(self, name):
                _positive(**{name: value})
        if not all(isfinite(value) and value >= 0 for value in self.resistances):
            raise ValueError("resistances must be finite and non-negative")
        if self.connection not in ("Y-Y-Y", "Y-Y-D"):
            raise ValueError("connection must be Y-Y-Y or Y-Y-D")
        if self.connection == "Y-Y-D" and self.neutrals[2] != 0:
            raise ValueError("A delta winding has no neutral")
        if self.clock not in (1, 11):
            raise ValueError("clock must be 1 or 11")

    @property
    def correction_factors(self) -> tuple[float, float, float]:
        """KT of X12, X13 and X23.

        Elplek relates X23, an impedance of side 2, to the voltage of side 1,
        and takes c from the system voltage of side 1 and the rated one of
        side 2, whichever is lower.
        """
        voltage = min(self.primary_system_voltage or self.voltages[0], self.voltages[1])
        base = self.voltages[0] ** 2 / self.nominal_power
        return tuple(
            0.95 * iec_voltage_factor(voltage) / (1 + 0.6 * value / base)
            for value in self.reactances
        )

    def admittance(
        self, sequence: str, factors: tuple[float, float, float], peak: bool, shifted: bool
    ) -> np.ndarray:
        """The 3x3 admittance matrix of ``TrafoYYYMat`` or ``TrafoYYDMat``.

        The names follow the source: xNM are coil reactances, x1, x2 and x3 the
        leakages 1-2, 2-3 and 3-1 (the last seen from winding 3), and aNM the
        coefficients of its first two equations. Their unknowns are the winding
        currents; the third current of a delta is that of its branch.
        """
        v1, v2, v3 = self.voltages
        delta = self.connection == "Y-Y-D"
        zero = sequence == "zero"
        # The correction comes in the order 12, 13, 23, also for the resistances.
        x12_given, x13, x23_given = (
            k * x for k, x in zip(factors, self.reactances, strict=True)
        )
        # Y-Y-Y resistances are not corrected in the 20 Hz network.
        kept = peak and not delta
        r1, r2, r3 = (
            r if kept else k * r for k, r in zip(factors, self.resistances, strict=True)
        )
        x1, x2, x3 = x12_given, x23_given, x13 * (v3 / v1) ** 2
        if self.checked:
            x1, x2, x3 = _checked_leakages(x1, x13, x2, x3, v1 / v2)
        if delta:
            v3 *= sqrt(3)
            x3 *= 3
            r3 *= 3
        ratio12, ratio13, ratio23 = self.zero_ratios if zero else (1.0, 1.0, 1.0)

        phase_voltage = v1 / sqrt(3)
        x11 = phase_voltage / max(0.04, 0.002 * sqrt(phase_voltage))
        x22 = x11 * (v2 / v1) ** 2
        x33 = x11 * (v3 / v1) ** 2
        # The mutual reactance 1-2 keeps the leakage without its correction, and
        # every mutual one its 50 Hz leakage in the 20 Hz network.
        mutual12 = v2 / v1 * (x11 - self.reactances[0] * ratio12 / 2)
        mutual23_positive = v3 / v2 * (x22 - x2 / 2)
        mutual23 = v3 / v2 * (x22 - x2 * ratio23 / 2)
        mutual31 = v1 / v3 * (x33 - x3 * ratio13 / 2)
        if peak:
            x1, x2, x3 = (_FREQUENCY_RATIO * value for value in (x1, x2, x3))
        if zero:
            x1, x2, x3 = x1 * ratio12, x2 * ratio23, x3 * ratio13
            # Combined resistances at side 1, scaled, and separated again.
            at1 = (r1, r2 * (v1 / v2) ** 2, r3 * (v1 / v3) ** 2)
            pair12 = (at1[0] + at1[1]) * ratio12
            pair13 = (at1[0] + at1[2]) * ratio13
            # In Y-Y-D Elplek scales winding 2 twice and keeps winding 3.
            pair23 = (at1[1] * (ratio12 if delta else 1.0) + at1[2]) * ratio23
            r1 = (pair12 + pair13 - pair23) / 2
            r2 = (pair12 + pair23 - pair13) / 2 * (v2 / v1) ** 2
            if not delta:
                r3 = (pair13 + pair23 - pair12) / 2 * (v3 / v1) ** 2

        a11 = v2 / v1 * (mutual12 * x1 + v2 / v1 * x1**2 / 4)
        a22 = v3 / v2 * (mutual23_positive * x2 + v3 / v2 * x2**2 / 4)
        a13 = -v1 * x3 * x22 / (2 * v3) + v3 / v1 * (x2 * x11 + x1 * x22 - x1 * x2 / 2) / 2
        a21 = -v2 * x1 * x33 / (2 * v1) + v1 / v2 * (x3 * x22 + x2 * x33 - x2 * x3 / 2) / 2
        currents = np.array(
            [
                [-a11 + 1j * r1 * x22, -1j * r2 * mutual12, -a13],
                [-a21, -a22 + 1j * r2 * x33, -1j * r3 * mutual23],
                [1j * mutual31, 1j * mutual23, r3 + 1j * x33],
            ]
        )
        voltages = np.array(
            [[-1j * x22, 1j * mutual12, 0], [0, -1j * x33, 1j * mutual23], [0, 0, -1]],
            dtype=complex,
        )
        if not delta:
            if zero:
                currents = currents - voltages @ np.diag([3 * value for value in self.neutrals])
            return -np.linalg.solve(currents, voltages)

        # Branch voltage sqrt(3) exp(j angle) U3; the terminal current is the
        # conjugate turn of the branch current.
        angle = 0.0
        if shifted or zero:
            angle = pi / 6 if self.clock == 1 else -pi / 6
            if sequence == "negative":
                angle = -angle
        turn = sqrt(3) * complex_exp(1j * angle)
        if zero:
            neutrals = np.diag([3 * self.neutrals[0], 3 * self.neutrals[1], 0])
            currents = currents - voltages @ neutrals
            # No voltage drives the delta, but Elplek leaves a term of U3 in the
            # second equation, with the same turn for either phase shift.
            voltages[1, 2] = 1j * mutual23 * sqrt(3) * complex_exp(1j * pi / 6)
            voltages[2, 2] = 0
            result = -np.linalg.solve(currents, voltages)
            result[2] = (0, 0, _DELTA_EARTH_CONDUCTANCE)
            return result
        result = -np.linalg.solve(currents, voltages * np.array([1, 1, turn]))
        result[2] *= turn.conjugate()
        return result

    def ideal_equations(self, sequence: str, shifted: bool) -> tuple[np.ndarray, np.ndarray]:
        """As ``IecTransformer.ideal_equations``."""
        v1, v2, v3 = self.voltages
        delta = self.connection == "Y-Y-D"
        zero = sequence == "zero"
        if zero and delta:
            return _separate_windings([self.neutrals[0], self.neutrals[1], None])
        turn = _clock_turn(self.clock, sequence) if shifted and delta else 1.0
        voltages = np.array([[-v2 / v1, 1, 0], [0, -v3 / v2 * turn, 1], [0, 0, 0]], dtype=complex)
        currents = np.array([[0, 0, 0], [0, 0, 0], [1, v2 / v1, v3 / v1 / turn]], dtype=complex)
        if zero:
            currents -= voltages @ np.diag([3 * value for value in self.neutrals])
        return currents, voltages


@dataclass(frozen=True, slots=True)
class IecAutotransformer:
    """An autotransformer; the tuples hold primary, secondary and tertiary.

    ``impedances`` are those of the series winding, of the common winding and of
    the tertiary, each in ohms of its own winding. The zero sequence has the same
    values. ``neutral`` is the impedance between the common winding and earth.
    ``tertiary`` is ``D`` or ``Y``; the wye is solidly earthed. The tertiary needs a
    bus of its own even when nothing is connected to it. Elplek applies no
    impedance correction to this component and keeps its 50 Hz reactances in the
    20 Hz network of the peak current.

    At no load and rated voltages a delta tertiary has V3; with a wye, Elplek's
    equation gives ``V3 (V2/V1 + (V1 - V2)/V2)`` instead. With r = (V1 - V2)/V2 the
    short-circuit impedance between primary and secondary should be ``Z1 + r^2 Z2``;
    Elplek has ``Z1 - r^2 Z2`` with a wye and ``Z1 + r (r + 2) Z2`` with a delta
    tertiary. The port keeps all this.
    """

    buses: tuple[int, int, int]
    voltages: tuple[float, float, float]
    impedances: tuple[complex, complex, complex]
    neutral: complex = 0j
    tertiary: str = "D"

    def __post_init__(self) -> None:
        for name in ("buses", "voltages", "impedances"):
            if len(getattr(self, name)) != 3:
                raise ValueError(f"{name} must have three values")
        if len(set(self.buses)) != 3:
            raise ValueError("The three buses must be different")
        for value in self.voltages:
            _positive(voltages=value)
        if self.voltages[1] >= self.voltages[0]:
            raise ValueError("The secondary voltage must be below the primary voltage")
        if self.tertiary not in ("D", "Y"):
            raise ValueError("tertiary must be D or Y")

    def equations(self, sequence: str) -> tuple[np.ndarray, np.ndarray]:
        """C and V of C I + V U = 0, the winding equations of ``AutoTrafoeq``.

        U are the bus voltages and I the currents into the transformer. With a
        delta the tertiary voltage follows the secondary one exactly, so there is
        no admittance matrix.
        """
        v1, v2, v3 = self.voltages
        series, common, third = self.impedances
        ratio = (v1 - v2) / v2
        earth = 3 * self.neutral if sequence == "zero" else 0j
        if self.tertiary == "Y":
            drop = common - earth
            currents = [
                [-series - ratio * drop, -ratio * drop, 0],
                [1, v2 / v1, v3 / v1],
                [0, 0, -third],
            ]
            # For U1 = V1 and U2 = V2 this is not U3 = V3.
            voltages = [[1, -v1 / v2, 0], [0, 0, 0], [-ratio * v3 / v1, -v3 / v1, 1]]
        elif sequence == "zero":
            # The delta closes the windings on themselves and holds U3 at zero.
            currents = [[-series, 0, 0], [common - earth, -common - earth, 0], [0, 0, 0]]
            voltages = [[1, -1, 0], [0, 1, 0], [0, 0, 1]]
        else:
            # Elplek takes the drop in the common winding from the difference of
            # the currents where the wye has their sum, and leaves Z3 out.
            turn = complex_exp(1j * pi / 6 * (1 if sequence == "positive" else -1))
            currents = [
                [-series - ratio * common, ratio * common, 0],
                [1, v2 / v1, v3 / v1 * turn],
                [0, 0, 0],
            ]
            voltages = [[1, -v1 / v2, 0], [0, 0, 0], [0, -v3 / v2, turn]]
        return np.array(currents, dtype=complex), np.array(voltages, dtype=complex)


@dataclass(frozen=True, slots=True)
class IecLine:
    """A line with total values: ohms and siemens of the whole length.

    ``susceptance`` is the sum of both ends. It does not change any fault
    current; it only enters the ``line_currents`` of faults to earth. For a
    fault along the line, give its two sections as two lines.
    """

    from_bus: int
    to_bus: int
    impedance: complex
    zero: complex
    susceptance: float = 0.0

    def __post_init__(self) -> None:
        if self.from_bus == self.to_bus:
            raise ValueError("A line must connect two different buses")
        for value in (self.impedance, self.zero):
            if not (value.real >= 0 and value.imag >= 0 and 0 < abs(value) < float("inf")):
                raise ValueError("Line impedances must be finite, non-negative and not zero")
        if not (isfinite(self.susceptance) and self.susceptance >= 0):
            raise ValueError("susceptance must be finite and non-negative")


@dataclass(frozen=True, slots=True)
class IecImpedance:
    """Elplek's "Impedance", the same in all sequences; bus 0 is earth.

    An ``isolating`` one feeds ``to_bus`` from the voltage of ``from_bus``, which carries no
    current for it.
    """

    from_bus: int
    to_bus: int
    impedance: complex
    isolating: bool = False

    def __post_init__(self) -> None:
        if not isfinite(abs(self.impedance)):
            raise ValueError("impedance must be finite")

    def admittance(self, sequence: str, peak: bool = False) -> complex:
        """`AdmImp`, and `Impedmat` or `Isolmat` for the 20 Hz network."""
        value = impedance_admittance(self.impedance.real, self.impedance.imag)
        if not peak:
            return value
        inductive = value.imag < 0
        divided = inductive != self.isolating
        scale = 1 / _FREQUENCY_RATIO if divided else _FREQUENCY_RATIO
        return complex(value.real, value.imag * scale)


@dataclass(frozen=True, slots=True)
class IecCapacitor:
    """A series capacitor, or with bus 0, which is earth, one that is earthed."""

    from_bus: int
    to_bus: int
    susceptance: float
    isolating: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        if not (isfinite(self.susceptance) and self.susceptance >= 0):
            raise ValueError("susceptance must be finite and non-negative")

    def admittance(self, sequence: str, peak: bool = False) -> complex:
        """`Capmat`."""
        return 1j * self.susceptance * (_FREQUENCY_RATIO if peak else 1.0)


@dataclass(frozen=True, slots=True)
class IecSequenceImpedance:
    """An impedance with a value for each sequence; bus 0 is earth."""

    from_bus: int
    to_bus: int
    positive: complex
    negative: complex
    zero: complex
    isolating: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        if self.from_bus == self.to_bus:
            raise ValueError("A sequence impedance must connect two different buses")
        if not all(isfinite(abs(z)) for z in (self.positive, self.negative, self.zero)):
            raise ValueError("impedances must be finite")

    def admittance(self, sequence: str, peak: bool = False) -> complex:
        """`Z012Mat`, `Z012Neg` and `Z012Zero`, with any value as it is."""
        return 1 / (getattr(self, sequence) or _STIFF_IMPEDANCE)


IecPassive = IecImpedance | IecCapacitor | IecSequenceImpedance


def _through(item: IecPassive, voltages: Sequence[complex], sequence: str) -> complex:
    """The current from the first bus to the second one."""
    return item.admittance(sequence) * (voltages[0] - voltages[1])


@dataclass(frozen=True, slots=True)
class IecCoupledLines:
    """Parallel lines with mutual impedances, Elplek's "Mutual impedance".

    ``lines`` have the total values of ``IecLine``. ``mutual`` has the total
    zero-sequence impedance of each pair in Elplek's order: 1-2, 1-3, 2-3, 1-4,
    2-4, 3-4 and so on. Every line has a middle node at ``middle``, the same share of
    its length from ``from_bus``; ``middle_buses`` gives these nodes a bus, for a
    fault along a line. Half of the susceptance is at the middle node and the
    other half at the ends, in proportion to the sections.

    Unlike ``IecLine``, the susceptance takes part in the calculation, in every
    sequence, and the reactances stay at 50 Hz in the 20 Hz network.
    """

    lines: tuple[IecLine, ...]
    mutual: tuple[complex, ...]
    middle: float = 0.5
    middle_buses: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        count = len(self.lines)
        if not 2 <= count <= 8:
            raise ValueError("There must be two to eight coupled lines")
        if len(self.mutual) != count * (count - 1) // 2:
            raise ValueError("mutual must have one value for each pair of lines")
        if not all(isfinite(abs(value)) for value in self.mutual):
            raise ValueError("mutual impedances must be finite")
        if not 0 < self.middle < 1:
            raise ValueError("middle must be between 0 and 1")
        if self.middle_buses:
            if len(self.middle_buses) != count:
                raise ValueError("middle_buses must have one bus for each line")
            ends = {bus for line in self.lines for bus in (line.from_bus, line.to_bus)}
            if len(set(self.middle_buses) - ends) != count:
                raise ValueError("middle_buses must differ from each other and from the ends")

    @property
    def buses(self) -> tuple[int, ...]:
        """The bus of every row of ``admittance``."""
        return (
            *(line.from_bus for line in self.lines),
            *(line.to_bus for line in self.lines),
            *self.middle_buses,
        )

    def admittance(self, sequence: str) -> np.ndarray:
        """Currents into the group per volt, for all first ends, then all second
        ends, then the middle nodes if they have buses."""
        count = len(self.lines)
        zero = sequence == "zero"
        impedance = np.diag([line.zero if zero else line.impedance for line in self.lines])
        if zero:
            pairs = ((i, j) for i in range(count) for j in range(i))
            for (i, j), value in zip(pairs, self.mutual, strict=True):
                impedance[i, j] = impedance[j, i] = value
        try:
            series = np.linalg.inv(impedance)
        except np.linalg.LinAlgError as exc:
            raise ValueError("The coupled lines have a singular impedance matrix") from exc
        first, second = series / self.middle, series / (1 - self.middle)
        half = np.diag([0.5j * line.susceptance for line in self.lines])
        empty = np.zeros_like(series)
        result = np.block(
            [
                [first + half * self.middle, empty, -first],
                [empty, second + half * (1 - self.middle), -second],
                [-first, -second, first + second + half],
            ]
        )
        if self.middle_buses:
            return result
        ends = 2 * count
        return result[:ends, :ends] - result[:ends, ends:] @ np.linalg.solve(
            result[ends:, ends:], result[ends:, :ends]
        )


@dataclass(frozen=True, slots=True)
class IecInductionMotor:
    """An induction motor; ``nominal_power`` is its mechanical power."""

    bus_id: int
    nominal_voltage: float
    nominal_power: float
    power_factor: float
    efficiency: float
    starting_current_ratio: float
    pole_pairs: float = 1.0

    def __post_init__(self) -> None:
        _positive(
            nominal_voltage=self.nominal_voltage,
            nominal_power=self.nominal_power,
            power_factor=self.power_factor,
            efficiency=self.efficiency,
            starting_current_ratio=self.starting_current_ratio,
            pole_pairs=self.pole_pairs,
        )

    @property
    def nominal_current(self) -> float:
        return self.nominal_power / (
            sqrt(3) * self.nominal_voltage * self.efficiency * self.power_factor
        )

    @property
    def impedance(self) -> complex:
        """The short-circuit impedance from the starting current."""
        if self.nominal_voltage > 1000:
            ratio = 0.1 if self.nominal_power / self.pole_pairs >= 1e6 else 0.15
        else:
            ratio = 0.42
        magnitude = self.nominal_voltage / (
            sqrt(3) * self.nominal_current * self.starting_current_ratio
        )
        reactance = magnitude / sqrt(1 + ratio**2)
        return complex(ratio * reactance, reactance)


def _breaking_factor(current_ratio: float) -> float:
    """Elplek's mu at 0.1 s for I''/In."""
    return 1.0 if current_ratio <= 2 else 0.62 + 0.72 * exp(-0.32 * current_ratio)


def _motor_factor(motor: IecInductionMotor) -> float:
    """Elplek's q at 0.1 s, from the megawatts per pole pair."""
    return min(max(0.57 + 0.12 * log(1e-6 * motor.nominal_power / motor.pole_pairs), 0.0), 1.0)


@dataclass(frozen=True, slots=True)
class ElplekIecFault:
    """Currents in amperes.

    ``fault`` holds the initial currents into the fault. The component
    currents flow from each component into its bus, as phases (a, b, c), in
    the order the components were given. ``line_currents`` holds for each line
    the current into its "from" end and the current out of its "to" end, as
    Elplek shows them. The currents of transformers flow from each side into its bus,
    in the order of the buses, and so do those of the middle nodes of coupled lines, if
    they have a bus. ``impedance_currents`` are like ``line_currents``; the first one is
    zero for an isolating impedance. ``peak_current`` and
    ``breaking_current`` belong to phase a, which is always a faulted phase.
    ``voltage_changes`` has for every bus what the fault adds to its voltages between
    phases and earth, and ``prefault_voltage`` is that of phase a at the fault.
    """

    fault: SequenceFaultResult
    peak_factor: float
    peak_current: float
    breaking_current: float
    feeder_currents: tuple[PhaseCurrents, ...]
    generator_currents: tuple[PhaseCurrents, ...]
    motor_currents: tuple[PhaseCurrents, ...]
    line_currents: tuple[tuple[PhaseCurrents, PhaseCurrents], ...] = ()
    synchronous_motor_currents: tuple[PhaseCurrents, ...] = ()
    coupled_line_currents: tuple[tuple[tuple[PhaseCurrents, PhaseCurrents], ...], ...] = ()
    coupled_middle_currents: tuple[tuple[PhaseCurrents, ...], ...] = ()
    transformer_currents: tuple[tuple[PhaseCurrents, ...], ...] = ()
    three_winding_currents: tuple[tuple[PhaseCurrents, ...], ...] = ()
    autotransformer_currents: tuple[tuple[PhaseCurrents, ...], ...] = ()
    ideal_unit_currents: tuple[tuple[PhaseCurrents, ...], ...] = ()
    impedance_currents: tuple[tuple[PhaseCurrents, PhaseCurrents], ...] = ()
    prefault_voltage: float = 0.0
    voltage_changes: dict[int, PhaseCurrents] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class _Equipment:
    feeders: tuple[IecFeeder, ...]
    generators: tuple[IecGenerator, ...]
    transformers: tuple[IecTransformer, ...]
    motors: tuple[IecInductionMotor, ...]
    lines: tuple[IecLine, ...]
    load_buses: tuple[int, ...]
    synchronous_motors: tuple[IecSynchronousMotor, ...]
    synchronous_motor_factors: tuple[float, ...]
    generator_factors: tuple[float, ...]
    transformer_factors: tuple[float, ...]
    three_windings: tuple[IecThreeWindingTransformer, ...]
    three_winding_factors: tuple[tuple[float, float, float], ...]
    single_transformers: tuple[IecTransformer, ...]
    autotransformers: tuple[IecAutotransformer, ...]
    coupled_lines: tuple[IecCoupledLines, ...]
    ideal_units: tuple[IecIdealTransformer, ...]
    ideal: bool
    other_buses: tuple[int, ...] = ()
    impedances: tuple[IecPassive, ...] = ()
    bus_clocks: dict[int, int] | None = None

    def clocks(self) -> dict[int, int]:
        """The lag of the buses in steps of 30 degrees, see `relative_clocks`."""
        if self.bus_clocks is not None:
            return self.bus_clocks
        units = (*self.transformers, *self.three_windings)
        ends = [
            item.buses if hasattr(item, "buses") else (item.from_bus, item.to_bus)
            for item in (
                *units, *self.lines, *self.autotransformers, *self.coupled_lines,
                *self.ideal_units, *self.impedances,
            )
        ]  # fmt: skip
        return relative_clocks(
            dict(enumerate(ends)), {i: phase_lags(item) for i, item in enumerate(units)}
        )

    @property
    def buses(self) -> set[int]:
        result = {
            item.bus_id
            for item in (*self.feeders, *self.generators, *self.motors, *self.synchronous_motors)
        }
        result.update(self.load_buses)
        for item in (*self.transformers, *self.lines):
            result.update((item.from_bus, item.to_bus))
        for group in (
            *self.three_windings,
            *self.autotransformers,
            *self.coupled_lines,
            *self.ideal_units,
        ):
            result.update(group.buses)
        result.update(bus for item in self.impedances for bus in (item.from_bus, item.to_bus))
        return result - {0}

    def power_stations(self) -> list[tuple[int, int, list[int]]]:
        """(bus, transformer index, generator indices) of every power station."""
        others = {*self.load_buses, *self.other_buses}
        others.update(
            item.bus_id for item in (*self.feeders, *self.motors, *self.synchronous_motors)
        )
        others.update(bus for item in self.lines for bus in (item.from_bus, item.to_bus))
        for group in (*self.autotransformers, *self.coupled_lines, *self.ideal_units):
            others.update(group.buses)
        for item in self.impedances:
            if not item.isolating:
                others.update((item.from_bus, item.to_bus))
        result = []
        for bus in dict.fromkeys(item.bus_id for item in self.generators):
            if bus in others:
                continue
            members = [i for i, item in enumerate(self.generators) if item.bus_id == bus]
            rated = self.generators[members[0]].nominal_voltage
            for position, item in enumerate(self.transformers):
                far = {item.from_bus: item.to_voltage, item.to_bus: item.from_voltage}.get(bus)
                if far is not None and far > 1.2 * rated:
                    result.append((bus, position, members))
                    break
        return result

    def has_auxiliary(self, bus: int) -> bool:
        """Whether a power station's bus has more than its unit transformer."""
        connected = sum(bus in (item.from_bus, item.to_bus) for item in self.transformers)
        return connected + sum(bus in item.buses for item in self.three_windings) > 1

    def corrected(self, fault_bus: int, at_auxiliary: bool | None = None) -> _Equipment:
        """Return the equipment with its Kg and KT for a fault on ``fault_bus``."""
        generator_factors = [item.correction_factor for item in self.generators]
        transformer_factors = [item.correction_factor for item in self.transformers]
        fault_at_generator = any(item.bus_id == fault_bus for item in self.generators)
        for bus, position, members in self.power_stations():
            generators = [self.generators[i] for i in members]
            if fault_at_generator:
                if at_auxiliary is None and bus == fault_bus and self.has_auxiliary(bus):
                    raise ValueError(
                        f"Fault on bus {bus} of a power station with an auxiliary transformer: "
                        "fault_at_auxiliary must tell whether it is on the branch to that one"
                    )
                transformer_factors[position] = (
                    self.transformers[position].auxiliary_fault_factor(generators)
                    if at_auxiliary
                    else 1.0
                )
                continue
            transformer_factors[position] = self.transformers[position].power_station_factor(
                generators
            )
            factor = self.single_transformers[position].power_station_factor(generators)
            for i in members:
                generator_factors[i] = factor
        return replace(
            self,
            synchronous_motor_factors=tuple(
                item.correction_factor for item in self.synchronous_motors
            ),
            generator_factors=tuple(generator_factors),
            transformer_factors=tuple(transformer_factors),
            three_winding_factors=tuple(item.correction_factors for item in self.three_windings),
        )

    def source_impedances(self, sequence: str, peak: bool) -> list[tuple[int, complex | None]]:
        """(bus, impedance) of feeders, generators, induction and synchronous motors."""
        scale = _FREQUENCY_RATIO if peak else 1.0
        result: list[tuple[int, complex | None]] = []
        for feeder in self.feeders:
            value = {
                "positive": feeder.impedance,
                "negative": feeder.negative,
                "zero": feeder.zero,
            }[sequence]
            value = complex(value.real, value.imag * scale)
            value *= iec_voltage_factor(feeder.nominal_voltage)
            if sequence == "zero":
                value += 3 * feeder.neutral
            result.append((feeder.bus_id, value))
        for generator, factor in zip(self.generators, self.generator_factors, strict=True):
            if sequence == "positive":
                resistance = generator.peak_resistance if peak else generator.resistance
                value = factor * complex(resistance, generator.subtransient_reactance * scale)
            elif sequence == "negative":
                value = factor * complex(
                    factor * generator.resistance, generator.negative_reactance
                )
            elif generator.neutral is None:
                value = None
            else:
                value = factor * complex(generator.resistance, generator.zero_reactance)
                value += 3 * generator.neutral
            result.append((generator.bus_id, value))
        for motor in self.motors:
            result.append((motor.bus_id, None if sequence == "zero" else motor.impedance))
        for machine, factor in zip(
            self.synchronous_motors, self.synchronous_motor_factors, strict=True
        ):
            if sequence == "positive":
                resistance = machine.peak_resistance if peak else machine.resistance
                value = factor * complex(resistance, machine.subtransient_reactance * scale)
            elif sequence == "negative":
                value = factor * complex(factor * machine.resistance, machine.negative_reactance)
            else:
                value = None
            result.append((machine.bus_id, value))
        return result

    def network(self, peak: bool) -> Network:
        """The lines and loads as a network, without machines and transformers."""
        scale = _FREQUENCY_RATIO if peak else 1.0
        result = Network()
        for bus in sorted(self.buses):
            result.add_bus(Bus(bus))
        result.shunts.extend(
            Shunt(bus, _LOAD_CONDUCTANCE, zero_sequence_admittance=0j) for bus in self.load_buses
        )
        for line in self.lines:
            result.add_branch(
                Branch(
                    line.from_bus,
                    line.to_bus,
                    line.impedance.real,
                    line.impedance.imag * scale,
                    zero_sequence_impedance=complex(line.zero.real, line.zero.imag * scale),
                )
            )
        return result

    def transfer(
        self, fault_bus: int, sequence: str, *, peak: bool = False
    ) -> tuple[np.ndarray, dict[int, int], list[np.ndarray], dict[int, complex]]:
        """Voltage at every bus for 1 A injected at the fault, and where to find it.

        The third result has the currents that transformers draw at their buses: those
        with two windings, with three, the autotransformers and the ideal units. The
        last one has, for each source without impedance, what V/Z is for the others: the
        current from its bus into it, by its place among the sources. Elplek's
        ``PutFeedmat`` writes V = 0 for it, with its current as a further unknown.
        """
        network = self.network(peak)
        index = network.bus_index
        admittance = build_sequence_ybus(network, sequence).copy()
        held = {}
        for place, (bus, impedance) in enumerate(self.source_impedances(sequence, peak)):
            if impedance == 0:
                held[place] = index[bus]
            elif impedance is not None:
                admittance[index[bus], index[bus]] += 1 / impedance
        # These have no admittance matrix; their currents are further unknowns.
        extra = [(item.buses, *item.equations(sequence)) for item in self.autotransformers]
        extra += [(item.buses, *item.equations(sequence)) for item in self.ideal_units]
        separate = len(extra)
        parts = []
        for item, factor in zip(self.transformers, self.transformer_factors, strict=True):
            if self.ideal:
                buses = (item.from_bus, item.to_bus)
                extra.append((buses, *item.ideal_equations(sequence, True)))
                continue
            ends = [index[item.from_bus], index[item.to_bus]]
            parts.append((ends, item.admittance(sequence, factor, peak, True)))
        for unit, factors in zip(self.three_windings, self.three_winding_factors, strict=True):
            if self.ideal:
                extra.append((unit.buses, *unit.ideal_equations(sequence, True)))
                continue
            ends = [index[bus] for bus in unit.buses]
            parts.append((ends, unit.admittance(sequence, factors, peak, True)))
        for ends, part in parts:
            admittance[np.ix_(ends, ends)] += part
        for group in self.coupled_lines:
            part = group.admittance(sequence)
            ends = [index[bus] for bus in group.buses]
            # Lines may share a bus, so the same place can occur more than once.
            np.add.at(admittance, np.ix_(ends, ends), part)
        for item in self.impedances:
            value = item.admittance(sequence, peak)
            for bus, other in ((item.from_bus, item.to_bus), (item.to_bus, item.from_bus)):
                if not bus or (item.isolating and bus == item.from_bus):
                    continue
                admittance[index[bus], index[bus]] += value
                if other:
                    admittance[index[bus], index[other]] -= value
        size = len(index)
        total = size + sum(len(buses) for buses, _, _ in extra) + len(held)
        matrix = np.zeros((total, total), dtype=complex)
        matrix[:size, :size] = admittance
        for row, node in enumerate(held.values(), start=total - len(held)):
            matrix[node, row] = 1  # the current from its bus into the source, as V/Z
            matrix[row, node] = 1  # and its voltage, which is 0
        first = size
        for buses, currents, voltages in extra:
            ends = [index[bus] for bus in buses]
            rows = list(range(first, first + len(buses)))
            first += len(buses)
            matrix[ends, rows] = 1
            matrix[np.ix_(rows, rows)] = currents
            matrix[np.ix_(rows, ends)] = voltages
        injected = np.zeros(total, dtype=complex)
        injected[index[fault_bus]] = 1
        # A part without the fault has no voltage. In the zero sequence it may also have no
        # earth, as a load behind an open breaker, and its equations no solution.
        apart = rows_apart(matrix, index[fault_bus])
        matrix[apart] = 0
        matrix[apart, apart] = 1
        try:
            if sequence == "zero":
                solution = solve_nearly_unearthed(matrix, injected, index[fault_bus])
            else:
                solution = np.linalg.solve(matrix, injected)
        except np.linalg.LinAlgError as exc:
            raise ValueError(f"Singular {sequence}-sequence network") from exc
        drawn = [part @ solution[ends] for ends, part in parts]
        unknown = []
        for buses, _, _ in extra:
            unknown.append(solution[size : size + len(buses)])
            size += len(buses)
        drawn += unknown[separate:] + unknown[:separate]
        given = dict(zip(held, solution[total - len(held) :], strict=True))
        return solution[: len(index)], index, drawn, given


def _equipment(
    *,
    feeders: Sequence[IecFeeder] = (),
    generators: Sequence[IecGenerator] = (),
    transformers: Sequence[IecTransformer] = (),
    motors: Sequence[IecInductionMotor] = (),
    lines: Sequence[IecLine] = (),
    load_buses: Sequence[int] = (),
    synchronous_motors: Sequence[IecSynchronousMotor] = (),
    three_winding_transformers: Sequence[IecThreeWindingTransformer] = (),
    autotransformers: Sequence[IecAutotransformer] = (),
    coupled_lines: Sequence[IecCoupledLines] = (),
    ideal_units: Sequence[IecIdealTransformer] = (),
    other_buses: Sequence[int] = (),
    impedances: Sequence[IecPassive] = (),
    bus_clocks: dict[int, int] | None = None,
    ideal_transformers: bool = False,
) -> _Equipment:
    """The equipment without correction factors."""
    return _Equipment(
        tuple(feeders),
        tuple(item.group() for item in generators),
        tuple(item.group() for item in transformers),
        tuple(motors),
        tuple(lines),
        tuple(load_buses),
        tuple(synchronous_motors),
        (1.0,) * len(synchronous_motors),
        (1.0,) * len(generators),
        (1.0,) * len(transformers),
        tuple(three_winding_transformers),
        ((1.0, 1.0, 1.0),) * len(three_winding_transformers),
        tuple(transformers),
        tuple(autotransformers),
        tuple(coupled_lines),
        tuple(ideal_units),
        ideal_transformers,
        tuple(other_buses),
        tuple(impedances),
        bus_clocks,
    )


def solve_elplek_iec_fault(
    *,
    fault_bus_id: int,
    system_voltage: float,
    fault_type: FaultType = "three_phase",
    feeders: Sequence[IecFeeder] = (),
    generators: Sequence[IecGenerator] = (),
    transformers: Sequence[IecTransformer] = (),
    motors: Sequence[IecInductionMotor] = (),
    lines: Sequence[IecLine] = (),
    load_buses: Sequence[int] = (),
    synchronous_motors: Sequence[IecSynchronousMotor] = (),
    three_winding_transformers: Sequence[IecThreeWindingTransformer] = (),
    autotransformers: Sequence[IecAutotransformer] = (),
    coupled_lines: Sequence[IecCoupledLines] = (),
    ideal_units: Sequence[IecIdealTransformer] = (),
    other_buses: Sequence[int] = (),
    impedances: Sequence[IecPassive] = (),
    fault_at_auxiliary: bool | None = None,
    bus_clocks: dict[int, int] | None = None,
    impedance_correction: bool = True,
    ideal_transformers: bool = False,
) -> ElplekIecFault:
    """Calculate a fault as Elplek does in IEC mode.

    ``system_voltage`` is the line voltage level Un of the faulted bus. Elplek
    takes it from a transformer on that voltage level: its system voltage if
    given, else its rated voltage.
    ``fault_type`` is ``three_phase``, ``single_line_to_ground`` (phase a),
    ``line_to_line_ab`` or ``double_line_to_ground_ab``.
    ``impedance_correction=False`` is Elplek's option of that name switched
    off; it removes Kg, KT and KS, not the feeder's voltage factor.
    ``ideal_transformers=True`` is Elplek's button "ideal transformer": every two-
    and three-winding transformer, not the autotransformers, keeps only its ratio,
    phase shift and neutral impedances. ``ideal_units`` are components of their own.
    ``other_buses`` have a component without any current, such as a voltmeter, which
    still keeps a generator there from forming a power station. ``impedances`` do so too,
    except isolating ones.
    ``fault_at_auxiliary`` is needed for a fault on the bus of a power station that has an
    auxiliary transformer too: True if it is on the branch to that transformer, False if it
    is between the generators and the unit transformer. It does nothing unless the fault is
    on the bus of a generator.
    ``bus_clocks`` has the lag of every bus in steps of 30 degrees, for the breaking current. It is
    found without it too; only where transformers of different shifts are in one loop, the order of
    all of them in Elplek's file matters.
    """
    if fault_type not in _FAULT_TYPES:
        raise ValueError(f"fault_type must be one of {', '.join(_FAULT_TYPES)}")
    if not isfinite(system_voltage) or system_voltage < 0:
        raise ValueError("system_voltage must be finite and not negative")
    if not (feeders or generators or motors or synchronous_motors):
        raise ValueError("At least one feeder, generator or motor is required")
    equipment = _equipment(
        feeders=feeders,
        generators=generators,
        transformers=transformers,
        motors=motors,
        lines=lines,
        load_buses=load_buses,
        synchronous_motors=synchronous_motors,
        three_winding_transformers=three_winding_transformers,
        autotransformers=autotransformers,
        coupled_lines=coupled_lines,
        ideal_units=ideal_units,
        other_buses=other_buses,
        impedances=impedances,
        bus_clocks=bus_clocks,
        ideal_transformers=ideal_transformers,
    )
    if fault_bus_id not in equipment.buses:
        raise ValueError(f"Unknown fault bus id: {fault_bus_id}")
    if impedance_correction:
        equipment = equipment.corrected(fault_bus_id, fault_at_auxiliary)

    voltage = iec_voltage_factor(system_voltage) * system_voltage / sqrt(3)
    positive, index, drawn, given = equipment.transfer(fault_bus_id, "positive")
    node = index[fault_bus_id]
    sources = equipment.source_impedances("positive", False)
    if any(bus == fault_bus_id and impedance == 0 for bus, impedance in sources):
        raise ValueError("the fault is at a feeder without impedance: its current has no limit")
    negative = zero = np.zeros_like(positive)
    drawn_negative = drawn_zero = [np.zeros_like(values) for values in drawn]
    given_negative: dict[int, complex] = {}
    given_zero: dict[int, complex] = {}
    if fault_type != "three_phase":
        negative, _, drawn_negative, given_negative = equipment.transfer(
            fault_bus_id, "negative"
        )
        if fault_type != "line_to_line_ab":
            zero, _, drawn_zero, given_zero = equipment.transfer(fault_bus_id, "zero")
    fault = solve_sequence_fault(
        fault_type,
        phase_voltage=voltage,
        z1=complex(positive[node]),
        z2=complex(negative[node]),
        z0=complex(zero[node]),
    )
    sequences = (
        ("positive", positive, fault.positive_current),
        ("negative", negative, fault.negative_current),
        ("zero", zero, fault.zero_current),
    )
    givens = {"positive": given, "negative": given_negative, "zero": given_zero}
    impedances = {name: equipment.source_impedances(name, False) for name, _, _ in sequences}
    currents: list[PhaseCurrents] = []
    for position, (bus, _) in enumerate(impedances["positive"]):
        parts = {}
        for name, transfer, current in sequences:
            impedance = impedances[name][position][1]
            if impedance is None:
                parts[name] = 0j
            elif impedance == 0:
                parts[name] = complex(givens[name].get(position, 0j) * current)
            else:
                parts[name] = complex(transfer[index[bus]] * current / impedance)
        currents.append(
            sequence_to_phase_currents(parts["zero"], parts["positive"], parts["negative"])
        )

    line_currents = []
    for line in equipment.lines:
        ends: tuple[dict[str, complex], dict[str, complex]] = ({}, {})
        for name, transfer, current in sequences:
            impedance = line.zero if name == "zero" else line.impedance
            charging = 0.5j * line.susceptance if name == "zero" else 0j
            sending, receiving = (
                -complex(transfer[index[bus]] * current) for bus in (line.from_bus, line.to_bus)
            )
            series = (sending - receiving) / impedance
            ends[0][name] = series + sending * charging
            ends[1][name] = series - receiving * charging
        line_currents.append(
            tuple(
                sequence_to_phase_currents(end["zero"], end["positive"], end["negative"])
                for end in ends
            )
        )

    coupled_currents, coupled_middles = [], []
    for group in equipment.coupled_lines:
        flows = {
            name: group.admittance(name)
            @ np.array([-transfer[index[bus]] * current for bus in group.buses])
            for name, transfer, current in sequences
        }
        count = len(group.lines)
        # As for single lines: into the first end, out of the second.
        coupled_currents.append(
            tuple(
                tuple(
                    sequence_to_phase_currents(
                        sign * complex(flows["zero"][row]),
                        sign * complex(flows["positive"][row]),
                        sign * complex(flows["negative"][row]),
                    )
                    for sign, row in ((1, position), (-1, count + position))
                )
                for position in range(count)
            )
        )
        coupled_middles.append(
            tuple(
                sequence_to_phase_currents(
                    *(-complex(flows[name][row]) for name in ("zero", "positive", "negative"))
                )
                for row in range(2 * count, len(group.buses))
            )
        )

    impedance_currents = []
    for item in equipment.impedances:
        into = {}
        for name, transfer, current in sequences:
            ends = [
                -complex(transfer[index[bus]] * current) if bus else 0j
                for bus in (item.from_bus, item.to_bus)
            ]
            into[name] = _through(item, ends, name)
        out = sequence_to_phase_currents(into["zero"], into["positive"], into["negative"])
        impedance_currents.append(((0j, 0j, 0j) if item.isolating else out, out))

    # What a unit draws while current is injected at the fault, it gives out in the fault.
    unit_currents = [
        tuple(
            sequence_to_phase_currents(
                complex(zero_part * fault.zero_current),
                complex(positive_part * fault.positive_current),
                complex(negative_part * fault.negative_current),
            )
            for positive_part, negative_part, zero_part in zip(*parts, strict=True)
        )
        for parts in zip(drawn, drawn_negative, drawn_zero, strict=True)
    ]

    peak_transfer, _, _, _ = equipment.transfer(fault_bus_id, "positive", peak=True)
    peak_impedance = complex(peak_transfer[node])
    if peak_impedance.imag == 0:
        raise ValueError("the impedance at the fault has no reactance: kappa needs R/X")
    ratio = _FREQUENCY_RATIO * abs(peak_impedance.real / peak_impedance.imag)
    peak_factor = 1.02 + 0.98 * exp(-3 * ratio)
    initial = abs(fault.phase_currents[0])
    breaking = initial
    if fault_type == "three_phase":
        breaking = _breaking_current(equipment, fault_bus_id, voltage) if voltage else 0.0

    first_generator = len(equipment.feeders)
    first_motor = first_generator + len(equipment.generators)
    first_synchronous = first_motor + len(equipment.motors)
    first_three_winding = len(equipment.transformers)
    first_autotransformer = first_three_winding + len(equipment.three_windings)
    first_ideal = first_autotransformer + len(equipment.autotransformers)
    return ElplekIecFault(
        fault=fault,
        peak_factor=peak_factor,
        peak_current=peak_factor * sqrt(2) * initial,
        breaking_current=breaking,
        feeder_currents=tuple(currents[:first_generator]),
        generator_currents=tuple(currents[first_generator:first_motor]),
        motor_currents=tuple(currents[first_motor:first_synchronous]),
        line_currents=tuple(line_currents),
        synchronous_motor_currents=tuple(currents[first_synchronous:]),
        coupled_line_currents=tuple(coupled_currents),
        coupled_middle_currents=tuple(coupled_middles),
        transformer_currents=tuple(unit_currents[:first_three_winding]),
        three_winding_currents=tuple(unit_currents[first_three_winding:first_autotransformer]),
        autotransformer_currents=tuple(unit_currents[first_autotransformer:first_ideal]),
        ideal_unit_currents=tuple(unit_currents[first_ideal:]),
        impedance_currents=tuple(impedance_currents),
        prefault_voltage=voltage,
        voltage_changes={
            bus: sequence_to_phase_currents(
                -complex(zero[row] * fault.zero_current),
                -complex(positive[row] * fault.positive_current),
                -complex(negative[row] * fault.negative_current),
            )
            for bus, row in index.items()
        },
    )


@dataclass(frozen=True, slots=True)
class BreakingPart:
    """What a machine has to do with the breaking current of a three-phase fault.

    ``current`` is its initial current and ``ratio`` that by its nominal one. The breaking current
    has ``(1 - mu * q) * j * reactance * current**2 / voltage`` less than the initial current.
    """

    current: complex
    nominal: float
    ratio: float
    mu: float
    q: float
    reactance: float


def _breaking_parts(
    equipment: _Equipment, fault_bus: int, voltage: float
) -> tuple[complex, list[BreakingPart]]:
    """The initial current of the fault, and the machines in the order of the sources.

    Elplek turns each machine current back by the relative phase between it and the fault.
    """
    transfer, index, _, _ = equipment.transfer(fault_bus, "positive")
    clocks = equipment.clocks()
    fault_current = voltage / complex(transfer[index[fault_bus]])
    parts = []
    impedances = equipment.source_impedances("positive", False)[len(equipment.feeders) :]
    for machine, (bus, impedance) in zip(
        (*equipment.generators, *equipment.motors, *equipment.synchronous_motors),
        impedances,
        strict=True,
    ):
        assert impedance is not None
        current = complex(transfer[index[bus]]) * fault_current / impedance
        current *= _clock_turn(clocks.get(fault_bus, 0) - clocks.get(bus, 0), "positive")
        if isinstance(machine, (IecGenerator, IecSynchronousMotor)):
            nominal = machine.nominal_power / (sqrt(3) * machine.nominal_voltage)
            q = 1.0
        else:
            nominal = machine.nominal_current
            q = _motor_factor(machine)
        ratio = abs(current) / nominal
        parts.append(
            BreakingPart(current, nominal, ratio, _breaking_factor(ratio), q, impedance.imag)
        )
    return fault_current, parts


def _breaking_current(equipment: _Equipment, fault_bus: int, voltage: float) -> float:
    """Elplek's ``BreakingCurrent``: the three-phase current at 0.1 s."""
    fault_current, parts = _breaking_parts(equipment, fault_bus, voltage)
    reduction = sum(
        (1 - part.mu * part.q) * 1j * part.reactance * part.current**2 / voltage for part in parts
    )
    return abs(fault_current - reduction)
