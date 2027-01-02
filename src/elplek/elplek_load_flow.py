"""Elplek's load flow, in its own formulation.

Elplek 0.995 (`TLoadFlow.SolveLoadFlow` in `loadflow.pas`, with `genvolt.pas`)
does not solve bus equations. It keeps the network linear and iterates on
source terms:

* each slack (feeder) holds its bus at a fixed voltage;
* each generator is an internal voltage E behind its impedance (Rs + jXd),
  and E is an unknown;
* each load is a current drawn from its bus, and that current is an unknown.

A generator has two equations: its output power ``Re(U conj(I))`` equals its
desired power, and ``|U|^2 / 2`` equals ``Vn^2 / 2`` at its terminal. A load
has two: ``Re(U conj(J))`` and ``Im(U conj(J))`` equal its constant P and Q.
Newton's method solves them with derivatives of the linear network.

A generator whose terminal responds to an earlier generator's internal
voltage as to its own (`FindParallelGenerator`; in practice, the same bus) is
parallel to it. Its voltage equation is replaced by a condition on the
Newton corrections dE of both generators,

    dP/dEi * (dEr - dEr_p) - dP/dEr * (dEi - dEi_p) = 0,

so the difference of the two corrections stays along the generator's power
gradient. The condition has no right-hand side: the reactive split between
parallel generators is where the iteration ends, and it depends on the
starting point. The iteration starts as Elplek's does, from each generator's
nominal source ``Vn`` at its angle and each load's current at its nominal
voltage (`FindNominalSolution`, `Loadmat`).

Quantities are single-phase equivalents in any consistent unit system,
normally per unit: powers are ``U * conj(I)`` per phase in physical units, or
three-phase per-unit values. Loads draw positive power.

`ElplekLoadParameters` and `elplek_load` turn Elplek's load parameters (VA,
Vn, pf, m), its global load multiplier and its load scenarios A, B and C
into an `ElplekLoad`, as `TLoadFlow.SolveLoadFlow` and `GetLoadParam`
(`Skemadef.pas`) do.

A generator whose terminal barely responds to its own internal voltage
(``|dU/dE| <= 0.01``, for example one on a slack bus) keeps only its power
equation; its second equation becomes ``dP/dEi * dEr - dP/dEr * dEi`` with
the right-hand side of its voltage equation, so its correction follows its
power gradient. Both rows use only dI/dE of the generator's own current
(the terminal is taken as fixed) and the load columns. If also
``|dI/dE| <= 0.01`` (in the units of the call; Elplek works in amperes per
volt), the rows become those of the identity.

Before the load flow Elplek solves the network once with nominal sources and
impedance loads and flags "unconnected" components, those with a small
current there (`Unconnected`, here `elplek_unconnected`). A flagged load
stays a constant nominal impedance. A flagged generator gets the two
equations of a generator with a fixed terminal, above, and if
``|dI/dE| <= 0.01`` also a zero right-hand side, so an isolated generator
keeps its nominal E. The flag also catches connected generators whose nominal
E happens to give little current. Their target is unchanged, but the second
equation is then only an approximation of the derivative of ``|U|^2 / 2``:
the iteration converges linearly, if at all, and where Elplek stops it the
terminal can still be visibly away from ``Vn``. ``elplek_stop=True`` uses
Elplek's stopping rule and so reproduces that end point. The approximation,
the flag's currents and the 0.01 A/V limit depend on the units: to follow
Elplek there, give the network per phase in volts, amperes and ohms.

Elplek adds a conductance of 1e-7 S to the bus of each load for numerical reasons
(``load_conductance``, `LOAD_CONDUCTANCE`): 1.2 mA per load at 20 kV and 23 mA at 400 kV.

Not ported: current drains (disabled in Elplek 0.995) and Elplek's single-precision
network solution.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import copysign, isfinite, radians, sqrt

import numpy as np
from numpy.typing import NDArray

from .model import Network
from .ybus import build_ybus

PARALLEL_DERIVATIVE_TOLERANCE = 1e-3
LOAD_CONDUCTANCE = 1e-7  # S, ``smallC`` in `Loadmat`
"""Elplek's `FindParallelGenerator` threshold on |dU_i/dE_i - dU_j/dE_i|."""
FIXED_TERMINAL_TOLERANCE = 0.01
"""`SolveLoadFlow`: a generator with |dU/dE| <= 0.01 cannot change its terminal."""
_SLACK_TERMINAL = 1e-5  # the same of a complete solution: no more than a stiff connection between
UNCONNECTED_LOAD_CURRENT = 0.01
"""`Unconnected`: a load drawing less than this many amperes is unconnected."""
STOP_FRACTION = 1e-5
"""`SolveLoadFlow` stops at this mean correction, relative to the largest source."""


@dataclass(frozen=True, slots=True)
class ElplekGenerator:
    """Generator behind an impedance, holding power and terminal voltage.

    ``power`` is the desired active output power (Elplek's ``W``),
    ``voltage_magnitude`` the terminal voltage it holds (``Vn``), and
    ``angle_deg`` the angle of its starting internal voltage.
    """

    bus_id: int
    power: float
    voltage_magnitude: float
    impedance: complex
    angle_deg: float = 0.0
    name: str = ""

    def __post_init__(self) -> None:
        if not isfinite(self.power) or self.power <= 0:
            raise ValueError("Elplek's load flow requires a positive generator power")
        if not isfinite(self.voltage_magnitude) or self.voltage_magnitude <= 0:
            raise ValueError("Generator voltage magnitude must be finite and positive")
        impedance = complex(self.impedance)
        if not (isfinite(impedance.real) and isfinite(impedance.imag)) or impedance == 0:
            raise ValueError("Generator impedance must be finite and nonzero")
        if not isfinite(self.angle_deg):
            raise ValueError("Generator angle must be finite")


@dataclass(frozen=True, slots=True)
class ElplekLoad:
    """Constant-power load; ``power`` is the drawn P + jQ."""

    bus_id: int
    power: complex
    nominal_voltage: float = 1.0
    name: str = ""

    def __post_init__(self) -> None:
        power = complex(self.power)
        if not (isfinite(power.real) and isfinite(power.imag)):
            raise ValueError("Load power must be finite")
        if not isfinite(self.nominal_voltage) or self.nominal_voltage <= 0:
            raise ValueError("Load nominal voltage must be finite and positive")


@dataclass(frozen=True, slots=True)
class ElplekLoadParameters:
    """Elplek load parameters 1-4: VA, Vn, pf and the load's multiplier m.

    The load draws ``P = VA*m*M*pf`` and ``Q = VA*m*M*sqrt(1 - pf^2)``, M
    being the global load multiplier: a negative power factor reverses P but
    not Q, and a negative VA both. A capacitive load has both negative.
    Elplek skips a load with ``|pf| > 1`` ("not reasonable load"); here it is
    rejected.
    """

    apparent_power: float
    nominal_voltage: float
    power_factor: float
    multiplier: float = 1.0

    def __post_init__(self) -> None:
        for value in (self.apparent_power, self.power_factor, self.multiplier):
            if not isfinite(value):
                raise ValueError("Load parameters must be finite")
        if not isfinite(self.nominal_voltage) or self.nominal_voltage <= 0:
            raise ValueError("Load nominal voltage must be finite and positive")
        if abs(self.power_factor) > 1:
            raise ValueError("Load power factor must be between -1 and 1")

    def power(self, load_multiplier: float = 1.0) -> complex:
        """Return the drawn P + jQ with the global load multiplier."""
        if not isfinite(load_multiplier):
            raise ValueError("The load multiplier must be finite")
        apparent = self.apparent_power * self.multiplier * load_multiplier
        reactive_factor = (1.0 - self.power_factor**2) ** 0.5
        return complex(apparent * self.power_factor, apparent * reactive_factor)


def elplek_nominal_load_admittance(load: ElplekLoad) -> complex:
    """Return the constant admittance Elplek uses for a load (`NominalLoadPar`).

    ``Z = Vn^2 / VA * (pf + j*sqrt(1 - pf^2))`` with pf clipped to [0, 1]; a
    load with zero power gets no admittance here (Elplek warns and uses 1 VA).
    VA has the sign of Q, also that of a zero, as in `ElplekLoadParameters.power`.
    A capacitive load, with VA and pf negative, so is a capacitor of its whole VA.
    """
    power = complex(load.power)
    apparent = abs(power)
    if apparent == 0:
        return 0j
    apparent = copysign(apparent, power.imag)
    power_factor = min(max(power.real / apparent, 0.0), 1.0)
    impedance = (
        load.nominal_voltage**2
        / apparent
        * complex(power_factor, (1.0 - power_factor**2) ** 0.5)
    )
    return 1.0 / impedance


@dataclass(frozen=True, slots=True)
class ElplekUnconnected:
    """Elplek's "unconnected" flags, with the plain-solution currents behind them.

    Tuples follow the order of the generators and loads given.
    """

    generators: tuple[bool, ...] = ()
    loads: tuple[bool, ...] = ()
    generator_currents: tuple[complex, ...] = ()
    load_currents: tuple[complex, ...] = ()


def elplek_unconnected(
    network: Network,
    *,
    feeders: Mapping[int, tuple[complex, complex]],
    generators: Sequence[ElplekGenerator] = (),
    loads: Sequence[ElplekLoad] = (),
) -> ElplekUnconnected:
    """Flag generators and loads with a small current (`Unconnected`).

    ``feeders`` gives each feeder bus its internal voltage and nonzero
    internal impedance: unlike the load flow, the plain solution keeps the
    impedance. Generators are nominal sources behind their impedances and
    loads are nominal impedances.

    The limits are currents in amperes, so quantities must be per phase in
    volts, amperes, ohms and watts. A load is flagged below 0.01 A. A
    generator is flagged below the smaller of 7 % of the current of its power
    at its nominal voltage and ``Vn / 80`` (``Vn`` phase to phase), but that
    limit is never less than 1 A.
    """
    index = network.bus_index
    for bus_id in (*feeders, *(item.bus_id for item in (*generators, *loads))):
        if bus_id not in index:
            raise ValueError(f"Unknown bus id: {bus_id}")
    matrix = build_ybus(network).astype(np.complex128)
    sources = np.zeros(len(network.buses), dtype=np.complex128)
    for bus_id, (voltage, impedance) in feeders.items():
        if complex(impedance) == 0:
            raise ValueError("Feeder impedance must be nonzero")
        matrix[index[bus_id], index[bus_id]] += 1 / complex(impedance)
        sources[index[bus_id]] += complex(voltage) / complex(impedance)
    internal = [
        generator.voltage_magnitude * np.exp(1j * radians(generator.angle_deg))
        for generator in generators
    ]
    for generator, voltage in zip(generators, internal):
        row = index[generator.bus_id]
        matrix[row, row] += 1 / complex(generator.impedance)
        sources[row] += voltage / complex(generator.impedance)
    admittances = [elplek_nominal_load_admittance(load) for load in loads]
    for load, admittance in zip(loads, admittances):
        matrix[index[load.bus_id], index[load.bus_id]] += admittance
    for row in range(len(matrix)):
        if not matrix[row].any():
            matrix[row, row] = 1.0  # `CheckUnconnectedNodes`
    try:
        voltages = np.linalg.solve(matrix, sources)
    except np.linalg.LinAlgError as error:
        raise ValueError("The network has a floating part (singular matrix)") from error
    generator_currents = tuple(
        complex((e - voltages[index[generator.bus_id]]) / complex(generator.impedance))
        for generator, e in zip(generators, internal)
    )
    load_currents = tuple(
        complex(voltages[index[load.bus_id]] * admittance)
        for load, admittance in zip(loads, admittances)
    )
    limits = [
        max(
            1.0,
            min(
                0.07 * generator.power / generator.voltage_magnitude,
                sqrt(3) * generator.voltage_magnitude / 80,
            ),
        )
        for generator in generators
    ]
    return ElplekUnconnected(
        generators=tuple(abs(i) < limit for i, limit in zip(generator_currents, limits)),
        loads=tuple(abs(i) < UNCONNECTED_LOAD_CURRENT for i in load_currents),
        generator_currents=generator_currents,
        load_currents=load_currents,
    )


ELPLEK_LOAD_SCENARIOS = ("A", "B", "C")


def elplek_load(
    bus_id: int,
    parameters: ElplekLoadParameters,
    *,
    load_multiplier: float = 1.0,
    scenario: str | None = None,
    scenarios: Mapping[str, ElplekLoadParameters] | None = None,
    name: str = "",
) -> ElplekLoad:
    """Return the load Elplek's load flow uses for one load component.

    With ``scenario`` None or "N" the load's own parameters apply. With "A",
    "B" or "C" the parameters come from that scenario's line of the load
    (``scenarios``); like `GetLoadParam`, a load without a line for the
    scenario keeps its own parameters. The scenario's ``nominal_voltage``
    sets the starting current.
    """
    if scenario not in (None, "N", *ELPLEK_LOAD_SCENARIOS):
        raise ValueError("Load scenario must be None, 'N', 'A', 'B' or 'C'")
    chosen = parameters
    if scenario in ELPLEK_LOAD_SCENARIOS and scenarios and scenario in scenarios:
        chosen = scenarios[scenario]
    return ElplekLoad(
        bus_id,
        chosen.power(load_multiplier),
        nominal_voltage=chosen.nominal_voltage,
        name=name,
    )


@dataclass(frozen=True, slots=True)
class ElplekLoadFlowResult:
    """Solved state.

    Generator and load tuples follow the input order. Generator currents and
    powers are output (generating) quantities; load currents are drawn.
    ``parallel_to`` gives, for each generator, the index of the earlier
    generator it was found parallel to, or None. ``slack_powers`` is the
    power each slack source supplies, including loads on its bus.
    """

    bus_voltages: dict[int, complex]
    generator_internal_voltages: tuple[complex, ...]
    generator_currents: tuple[complex, ...]
    generator_powers: tuple[complex, ...]
    load_currents: tuple[complex, ...]
    parallel_to: tuple[int | None, ...]
    slack_powers: dict[int, complex]
    iterations: int


def _fixed_terminal_rows(
    matrix: NDArray,
    rhs: NDArray,
    i: int,
    u: complex,
    current: complex,
    admittance: complex,
    du_own: complex,
    du_loads: NDArray,
    n_gen: int,
    generator: ElplekGenerator,
    unconnected: bool,
    any_size: bool = False,
) -> None:
    """Rows of an unconnected or fixed-terminal generator (`SolveLoadFlow`)."""
    di = admittance * (1 - du_own)  # dI/dE of the generator's own current
    if any_size or abs(di) > FIXED_TERMINAL_TOLERANCE:
        dp_der = u.real * di.real + u.imag * di.imag
        dp_dei = -u.real * di.imag + u.imag * di.real
        matrix[2 * i, 2 * i] = dp_der
        matrix[2 * i, 2 * i + 1] = dp_dei
        matrix[2 * i + 1, 2 * i] = dp_dei
        matrix[2 * i + 1, 2 * i + 1] = -dp_der
    else:
        matrix[2 * i, 2 * i] = 1.0
        matrix[2 * i + 1, 2 * i + 1] = 1.0
    for m, du in enumerate(du_loads):
        for k, du_unit in enumerate((du, 1j * du)):
            di_load = -du_unit * admittance
            column = 2 * n_gen + 2 * m + k
            matrix[2 * i, column] = (
                u.real * di_load.real + current.real * du_unit.real
                + u.imag * di_load.imag + current.imag * du_unit.imag
            )
            matrix[2 * i + 1, column] = u.real * du_unit.real + u.imag * du_unit.imag
    if unconnected and abs(di) <= FIXED_TERMINAL_TOLERANCE:
        return  # isolated: no correction, E stays nominal
    rhs[2 * i] = generator.power - (u * current.conjugate()).real
    rhs[2 * i + 1] = 0.5 * (generator.voltage_magnitude**2 - abs(u) ** 2)


def solve_elplek_load_flow(
    network: Network,
    *,
    slack_voltages: Mapping[int, complex],
    generators: Sequence[ElplekGenerator] = (),
    loads: Sequence[ElplekLoad] = (),
    tolerance: float = 1e-10,
    max_iterations: int = 25,
    unconnected: ElplekUnconnected | None = None,
    elplek_stop: bool = False,
    load_conductance: float = 0.0,
    complete: bool = False,
) -> ElplekLoadFlowResult:
    """Solve a load flow with Elplek's internal-voltage formulation.

    ``tolerance`` bounds the mean absolute Newton correction of the unknowns
    (real and imaginary parts of internal voltages and load currents);
    Elplek's own limit of 25 iterations is the default. Raises ValueError if
    the iteration does not converge.

    ``unconnected`` holds the flags of `elplek_unconnected` for the same
    generators and loads; without it nothing is flagged. With ``elplek_stop``
    the bound is Elplek's instead of ``tolerance``: 1e-5 of the largest
    source (slack voltage, nominal E or starting load current), or 1e-5 if
    that source is below 1. ``load_conductance`` is between earth and the bus of every load that is
    not flagged, besides the load itself (`LOAD_CONDUCTANCE` in Elplek).

    ``complete`` is not in Elplek: only a generator that is flagged, or whose bus is as good as
    a slack bus, gets the equations of a fixed terminal, and being parallel does not depend on
    the size of the generator. The others have the exact derivatives of their equations.
    """
    index = network.bus_index
    if not slack_voltages:
        raise ValueError("Elplek's load flow requires at least one slack (feeder) bus")
    for bus_id, voltage in slack_voltages.items():
        if bus_id not in index:
            raise ValueError(f"Slack voltage references unknown bus id: {bus_id}")
        value = complex(voltage)
        if not (isfinite(value.real) and isfinite(value.imag)):
            raise ValueError("Slack voltages must be finite")
    for item in (*generators, *loads):
        if item.bus_id not in index:
            raise ValueError(f"Unknown bus id: {item.bus_id}")
    if not (
        isinstance(max_iterations, int)
        and not isinstance(max_iterations, bool)
        and max_iterations > 0
    ):
        raise ValueError("max_iterations must be a positive integer")
    if not isfinite(tolerance) or tolerance <= 0:
        raise ValueError("tolerance must be finite and positive")
    if unconnected is None:
        unconnected = ElplekUnconnected(
            generators=(False,) * len(generators), loads=(False,) * len(loads)
        )
    if len(unconnected.generators) != len(generators) or len(
        unconnected.loads
    ) != len(loads):
        raise ValueError("unconnected needs one flag per generator and load")

    ybus = build_ybus(network).astype(np.complex128)
    n_bus = len(network.buses)
    slack_rows = [index[bus_id] for bus_id in slack_voltages]
    free_rows = [row for row in range(n_bus) if row not in slack_rows]
    free_position = {row: k for k, row in enumerate(free_rows)}
    admittances = [1 / complex(generator.impedance) for generator in generators]
    for generator, admittance in zip(generators, admittances):
        ybus[index[generator.bus_id], index[generator.bus_id]] += admittance
    nominal_admittances = [
        elplek_nominal_load_admittance(load) if flag else 0j
        for load, flag in zip(loads, unconnected.loads)
    ]
    for load, admittance in zip(loads, nominal_admittances):
        ybus[index[load.bus_id], index[load.bus_id]] += admittance
    conductances = np.zeros(n_bus)
    for load, flag in zip(loads, unconnected.loads):
        conductances[index[load.bus_id]] += 0.0 if flag else load_conductance
    ybus[np.diag_indices(n_bus)] += conductances

    slack_vector = np.array([complex(v) for v in slack_voltages.values()])
    free_matrix = ybus[np.ix_(free_rows, free_rows)]
    if free_rows:
        try:
            inverse = np.linalg.inv(free_matrix)
        except np.linalg.LinAlgError as error:
            raise ValueError("The network has a floating part (singular matrix)") from error
        base = -inverse @ ybus[np.ix_(free_rows, slack_rows)] @ slack_vector
    else:
        inverse = np.zeros((0, 0), dtype=np.complex128)
        base = np.zeros(0, dtype=np.complex128)

    def response(bus_row: int, injection_row: int) -> complex:
        """dU(bus_row) per unit current injected at injection_row."""
        if bus_row not in free_position or injection_row not in free_position:
            return 0j
        return complex(inverse[free_position[bus_row], free_position[injection_row]])

    gen_rows = [index[generator.bus_id] for generator in generators]
    load_rows = [index[load.bus_id] for load in loads]
    n_gen, n_load = len(generators), len(loads)
    # dU_i/dE_j and dU_i/dJ_k at each generator and load terminal
    du_gen_de = np.array(
        [[response(gen_rows[i], gen_rows[j]) * admittances[j] for j in range(n_gen)]
         for i in range(n_gen)],
        dtype=np.complex128,
    ).reshape(n_gen, n_gen)
    du_gen_dj = np.array(
        [[-response(gen_rows[i], load_rows[k]) for k in range(n_load)]
         for i in range(n_gen)],
        dtype=np.complex128,
    ).reshape(n_gen, n_load)
    du_load_de = np.array(
        [[response(load_rows[k], gen_rows[j]) * admittances[j] for j in range(n_gen)]
         for k in range(n_load)],
        dtype=np.complex128,
    ).reshape(n_load, n_gen)
    du_load_dj = np.array(
        [[-response(load_rows[k], load_rows[m]) for m in range(n_load)]
         for k in range(n_load)],
        dtype=np.complex128,
    ).reshape(n_load, n_load)

    fixed_terminal = [
        unconnected.generators[i]
        or abs(du_gen_de[i, i]) <= (_SLACK_TERMINAL if complete else FIXED_TERMINAL_TOLERANCE)
        for i in range(n_gen)
    ]
    parallel_to: list[int | None] = [None] * n_gen
    for i in range(1, n_gen):
        if fixed_terminal[i]:
            continue  # Elplek reads the parallel generator only for the others
        for j in range(i):
            own = abs(du_gen_de[i, i]) if complete else 1.0
            if abs(du_gen_de[i, i] - du_gen_de[j, i]) < PARALLEL_DERIVATIVE_TOLERANCE * own:
                parallel_to[i] = j
                break

    internal = np.array(
        [
            generator.voltage_magnitude * np.exp(1j * radians(generator.angle_deg))
            for generator in generators
        ],
        dtype=np.complex128,
    )
    drawn = np.array(
        [
            0j if flag else complex(load.power).conjugate() / load.nominal_voltage
            for load, flag in zip(loads, unconnected.loads)
        ],
        dtype=np.complex128,
    )
    if elplek_stop:
        tolerance = STOP_FRACTION * max(
            1.0, *np.abs(np.concatenate([slack_vector, internal, drawn]))
        )

    def bus_voltages_now() -> NDArray[np.complex128]:
        injection = np.zeros(n_bus, dtype=np.complex128)
        for row, admittance, voltage in zip(gen_rows, admittances, internal):
            injection[row] += admittance * voltage
        for row, current in zip(load_rows, drawn):
            injection[row] -= current
        voltages = np.zeros(n_bus, dtype=np.complex128)
        voltages[slack_rows] = slack_vector
        if free_rows:
            voltages[free_rows] = base + inverse @ injection[free_rows]
        return voltages

    def as_real_columns(derivative: complex) -> tuple[complex, complex]:
        """Changes caused by a unit real and a unit imaginary correction."""
        return derivative, 1j * derivative

    n_unknown = 2 * (n_gen + n_load)
    iterations = 0
    for iterations in range(1, max_iterations + 1):
        voltages = bus_voltages_now()
        gen_voltage = voltages[gen_rows] if n_gen else np.zeros(0, np.complex128)
        load_voltage = voltages[load_rows] if n_load else np.zeros(0, np.complex128)
        gen_current = (internal - gen_voltage) * np.array(admittances)
        matrix = np.zeros((n_unknown, n_unknown))
        rhs = np.zeros(n_unknown)

        def column_blocks(du_de: NDArray, du_dj: NDArray, row: int, own: int | None):
            """Yield (column, dU, dI) for every unknown, seen from one terminal."""
            for j in range(n_gen):
                # a generator's own internal voltage drives its current directly
                di_unit = admittances[j] if own == j else 0j
                for k, (du, di) in enumerate(
                    zip(as_real_columns(du_de[row, j]), as_real_columns(di_unit))
                ):
                    yield 2 * j + k, du, di
            for m in range(n_load):
                for k, du in enumerate(as_real_columns(du_dj[row, m])):
                    yield 2 * n_gen + 2 * m + k, du, 0j

        for i in range(n_gen):
            u, current = gen_voltage[i], gen_current[i]
            admittance = admittances[i]
            if fixed_terminal[i]:
                _fixed_terminal_rows(matrix, rhs, i, u, current, admittance,
                                     du_gen_de[i, i], du_gen_dj[i], n_gen,
                                     generators[i], unconnected.generators[i],
                                     complete and not unconnected.generators[i])
                continue
            for column, du, di_own in column_blocks(du_gen_de, du_gen_dj, i, i):
                di = di_own - du * admittance  # I = (E - U) / Z
                matrix[2 * i, column] = (
                    u.real * di.real + current.real * du.real
                    + u.imag * di.imag + current.imag * du.imag
                )
                if parallel_to[i] is None:
                    matrix[2 * i + 1, column] = u.real * du.real + u.imag * du.imag
            rhs[2 * i] = generators[i].power - (u * current.conjugate()).real
            if parallel_to[i] is None:
                target = generators[i].voltage_magnitude**2
                rhs[2 * i + 1] = 0.5 * (target - abs(u) ** 2)
            else:
                p = parallel_to[i]
                dpu, dpv = matrix[2 * i, 2 * i], matrix[2 * i, 2 * i + 1]
                matrix[2 * i + 1, 2 * i] = dpv
                matrix[2 * i + 1, 2 * p] = -dpv
                matrix[2 * i + 1, 2 * i + 1] = -dpu
                matrix[2 * i + 1, 2 * p + 1] = dpu

        for k in range(n_load):
            u, current = load_voltage[k], drawn[k]
            row = 2 * n_gen + 2 * k
            if unconnected.loads[k]:  # already in the network as an impedance
                matrix[row, row] = matrix[row + 1, row + 1] = 1.0
                continue
            for column, du, _ in column_blocks(du_load_de, du_load_dj, k, None):
                dj = 0j
                if column in (row, row + 1):
                    dj = 1.0 if column == row else 1j
                # P = Re(U conj J), Q = Im(U conj J)
                matrix[row, column] = (
                    u.real * dj.real + u.imag * dj.imag
                    + current.real * du.real + current.imag * du.imag
                )
                matrix[row + 1, column] = (
                    u.imag * dj.real - u.real * dj.imag
                    + current.real * du.imag - current.imag * du.real
                )
            drawn_power = u * current.conjugate()
            goal = complex(loads[k].power)
            rhs[row] = goal.real - drawn_power.real
            rhs[row + 1] = goal.imag - drawn_power.imag

        if n_unknown == 0:
            break
        try:
            correction = np.linalg.solve(matrix, rhs)
        except np.linalg.LinAlgError as error:
            raise ValueError("Elplek load-flow equations are singular") from error
        for i in range(n_gen):
            internal[i] += complex(correction[2 * i], correction[2 * i + 1])
        for k in range(n_load):
            row = 2 * n_gen + 2 * k
            drawn[k] += complex(correction[row], correction[row + 1])
        if np.abs(correction).sum() / n_unknown <= tolerance:
            break
    else:
        raise ValueError(f"Elplek load flow did not converge in {max_iterations} iterations")

    voltages = bus_voltages_now()
    gen_voltage = voltages[gen_rows] if n_gen else np.zeros(0, np.complex128)
    gen_current = (internal - gen_voltage) * np.array(admittances)
    for k, admittance in enumerate(nominal_admittances):
        if unconnected.loads[k]:
            drawn[k] = voltages[load_rows[k]] * admittance
    network_injection = build_ybus(network) @ voltages + conductances * voltages
    slack_powers = {}
    for bus_id in slack_voltages:
        row = index[bus_id]
        power = voltages[row] * complex(network_injection[row]).conjugate()
        power += sum(
            (
                voltages[row] * complex(current).conjugate()
                for load, current in zip(loads, drawn)
                if load.bus_id == bus_id
            ),
            0j,
        )
        for generator, u, current in zip(generators, gen_voltage, gen_current):
            if generator.bus_id == bus_id:
                power -= u * complex(current).conjugate()
        slack_powers[bus_id] = complex(power)
    return ElplekLoadFlowResult(
        bus_voltages={bus.id: complex(voltages[index[bus.id]]) for bus in network.buses},
        generator_internal_voltages=tuple(complex(v) for v in internal),
        generator_currents=tuple(complex(c) for c in gen_current),
        generator_powers=tuple(
            complex(u * c.conjugate()) for u, c in zip(gen_voltage, gen_current)
        ),
        load_currents=tuple(complex(c) for c in drawn),
        parallel_to=tuple(parallel_to),
        slack_powers=slack_powers,
        iterations=iterations,
    )
