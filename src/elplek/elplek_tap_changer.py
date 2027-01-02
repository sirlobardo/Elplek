"""Elplek's load flow with on-load tap changers.

Elplek 0.995 (`LoadTapCalculation` in `TapChanger.pas`, "Load flow with tap
changers") adjusts each two-winding transformer's tap so that the magnitude
of its secondary voltage reaches the secondary system voltage. The tap is an
outer Newton iteration around the load flow of `elplek_load_flow`:

1. With every tap at zero, solve the network once more as a linear network
   (`SolveNet`, problem `TapDeriv`): feeders and generators become sources
   at their nominal voltage behind 0.001j ohm, loads constant impedances at
   their nominal voltage. Move one tap at a time by 0.01 and difference the
   secondary voltage magnitudes, giving the matrix dV/dtap (`dVdTap`). The
   matrix is computed once and not updated.
2. A tap whose own derivative is below 5 % of its secondary voltage per unit
   tap (`CheckSmallDiagonalElements`) is held at zero.
3. Starting from all taps at zero, solve the load flow, then repeat at most
   eight times: the right-hand side is ``Vs2 - |V2|`` for each free tap (zero
   for a held tap or a tap at a limit), solve dV/dtap * dtap = rhs, add dtap
   and clip to the limits, solve the load flow again. Stop when the mean
   relative voltage error before the step is below 0.005, or the mean tap
   change is below 0.0005 (`epsilon`, `tapeps`).
4. A tap that reached a limit stays there (its row and column of the matrix
   become those of the identity) until the solution without limits moves it
   back by more than 0.001 (`RemoveConstraintsIf`).

Transformers whose rows of dV/dtap differ by less than 1 % are parallel
(`FindParallelTrafos`; in practice, the same secondary bus). In each group
the one with the largest own derivative keeps its voltage equation. Every
other one, i, follows it (m) instead (`ModifyMatrForParallelTrafos`,
`ModifyRhsForParallelTrafos`):

    dtap_i - a * dtap_m = b,
    a = r_m * (V1_m + dV1_m/dtap_m) / (r_i * (V1_i + dV1_i/dtap_i)),
    b = (r_m * V1_m - r_i * V1_i) / (r_i * (V1_i + dV1_i/dtap_i)),

with V1 the primary voltage magnitudes and r the rated ratios V2/V1. Elplek
means this to make the currents equal if the impedances are. b applies in
the first iteration only and comes from the solution of step 1; a is
renewed from the latest solution when a tap reaches or leaves a limit.

The tap is a fraction of the secondary voltage: tap t divides the primary
voltage, resistance, leakage reactance and magnetizing current of the
transformer by ``1 + t``. Elplek's tap-limit parameters are relative
transformation ratios ("tapmin" and "tapmax", Elplek's display ``1/(1+t)``):
"tapmin" gives the largest tap ``1/tapmin - 1`` and "tapmax" the smallest,
both ratios clipped to [0.5, 1.5] (`ReadTapLimits`).

"Output voltages and tap changers" (problem `TapVolt`) is the same
iteration around "Solve net with given generator OUTPUT voltage"
(`solve_elplek_output_voltages`); pass ``calculation="output_voltages"``.

The caller builds the network for given taps, so the transformer model is
the caller's. Not ported: three-winding transformers (Elplek leaves them
out) and Elplek's single-precision arithmetic. The 0.001j ohm of the derivative network
depends on the units, so ``source_impedance`` gives it; without it the feeders and
generators are held at their nominal voltage at their own buses.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from math import isfinite, radians

import numpy as np

from .elplek_load_flow import (
    ElplekGenerator,
    ElplekLoad,
    ElplekLoadFlowResult,
    ElplekUnconnected,
    solve_elplek_load_flow,
)
from .elplek_output_voltages import (
    elplek_nominal_load_admittance,
    solve_elplek_output_voltages,
)
from .model import Network
from .ybus import build_ybus

TAP_DERIVATIVE_STEP = 0.01
"""Elplek's tap step for the derivative dV/dtap (`dVdTap`)."""
SMALL_DERIVATIVE_FRACTION = 0.05
"""Below this relative derivative a tap is held (`CheckSmallDiagonalElements`)."""
VOLTAGE_TOLERANCE = 0.005
"""Mean relative secondary-voltage error that stops the iteration (`epsilon`)."""
TAP_TOLERANCE = 0.0005
"""Mean tap change that stops the iteration (`tapeps`)."""
MAX_TAP_ITERATIONS = 8
"""Elplek's limit on tap iterations (`miter`)."""
LIMIT_RELEASE_STEP = 0.001
"""Unlimited tap step that releases a tap from its limit (`RemoveConstraintsIf`)."""

PARALLEL_TRANSFORMER_TOLERANCE = 0.01
"""Relative difference of dV/dtap rows of parallel transformers."""


def elplek_tap_limits(minimum_ratio: float, maximum_ratio: float) -> tuple[float, float]:
    """Return (smallest, largest) tap for Elplek's "tapmin" and "tapmax".

    The parameters are relative transformation ratios, each clipped to
    [0.5, 1.5] as in `ReadTapLimits`.
    """

    def tap(ratio: float) -> float:
        if not isfinite(ratio):
            raise ValueError("Tap limit ratios must be finite")
        return 1.0 / min(max(ratio, 0.5), 1.5) - 1.0

    return tap(maximum_ratio), tap(minimum_ratio)


@dataclass(frozen=True, slots=True)
class ElplekTapChanger:
    """A tap changer holding the voltage magnitude of ``bus_id``.

    ``target_voltage`` is Elplek's secondary system voltage (the secondary
    rated voltage when none is given), in the network's units.
    ``minimum_ratio`` and ``maximum_ratio`` are Elplek's "tapmin" and
    "tapmax" parameters.

    ``primary_bus_id`` and ``rated_ratio``, the rated voltages' V2/V1 in the
    network's units, are used only for parallel transformers, which need the
    primary bus.
    """

    bus_id: int
    target_voltage: float
    minimum_ratio: float = 0.85
    maximum_ratio: float = 1.15
    name: str = ""
    primary_bus_id: int | None = None
    rated_ratio: float = 1.0

    def __post_init__(self) -> None:
        if not isfinite(self.target_voltage) or self.target_voltage <= 0:
            raise ValueError("Tap changer target voltage must be finite and positive")
        if not isfinite(self.rated_ratio) or self.rated_ratio <= 0:
            raise ValueError("Tap changer rated ratio must be finite and positive")
        elplek_tap_limits(self.minimum_ratio, self.maximum_ratio)

    @property
    def limits(self) -> tuple[float, float]:
        """(smallest, largest) tap."""
        return elplek_tap_limits(self.minimum_ratio, self.maximum_ratio)


@dataclass(frozen=True, slots=True)
class ElplekTapLoadFlowResult:
    """Taps (in tap-changer order) and the network solved with them.

    ``derivatives[i][j]`` is dV_i/dtap_j at zero taps; ``held`` flags taps
    held at zero for a small derivative; ``converged`` is False when Elplek
    would report "not converged" (the result is still the last state).
    ``parallel_to`` gives, for each tap changer, the index of the one it
    follows as a parallel transformer, or None.
    """

    taps: tuple[float, ...]
    load_flow: ElplekLoadFlowResult
    derivatives: tuple[tuple[float, ...], ...]
    held: tuple[bool, ...]
    iterations: int
    converged: bool
    parallel_to: tuple[int | None, ...] = ()


def _derivative_network_voltages(
    network: Network,
    slack_voltages: Mapping[int, complex],
    generators: Sequence[ElplekGenerator],
    loads: Sequence[ElplekLoad],
    source_impedance: complex = 0j,
) -> dict[int, complex]:
    """Solve the linear `TapDeriv` network: sources fixed, loads impedances."""
    index = network.bus_index
    ybus = build_ybus(network).astype(np.complex128)
    for load in loads:
        ybus[index[load.bus_id], index[load.bus_id]] += elplek_nominal_load_admittance(load)
    if source_impedance:
        currents = np.zeros(len(network.buses), dtype=np.complex128)
        sources = [(index[bus_id], voltage) for bus_id, voltage in slack_voltages.items()]
        for generator in generators:
            angle = radians(generator.angle_deg)
            sources.append(
                (index[generator.bus_id], generator.voltage_magnitude * np.exp(1j * angle))
            )
        for row, voltage in sources:  # several may share a bus
            ybus[row, row] += 1 / source_impedance
            currents[row] += voltage / source_impedance
        try:
            voltages = np.linalg.solve(ybus, currents)
        except np.linalg.LinAlgError as error:
            raise ValueError("The tap-derivative network is singular") from error
        return {bus.id: complex(voltages[index[bus.id]]) for bus in network.buses}
    fixed = {bus_id: complex(voltage) for bus_id, voltage in slack_voltages.items()}
    for generator in generators:
        fixed[generator.bus_id] = generator.voltage_magnitude * np.exp(
            1j * radians(generator.angle_deg)
        )
    fixed_rows = [index[bus_id] for bus_id in fixed]
    free_rows = [row for row in range(len(network.buses)) if row not in fixed_rows]
    voltages = np.zeros(len(network.buses), dtype=np.complex128)
    for bus_id, voltage in fixed.items():
        voltages[index[bus_id]] = voltage
    if free_rows:
        try:
            voltages[free_rows] = np.linalg.solve(
                ybus[np.ix_(free_rows, free_rows)],
                -ybus[np.ix_(free_rows, fixed_rows)] @ voltages[fixed_rows],
            )
        except np.linalg.LinAlgError as error:
            raise ValueError("The tap-derivative network is singular") from error
    return {bus.id: complex(voltages[index[bus.id]]) for bus in network.buses}


def _constrained(matrix: np.ndarray, rows: Sequence[bool]) -> np.ndarray:
    """`ConstantTap`: identity rows and columns for taps that must not move."""
    result = matrix.copy()
    for row, constant in enumerate(rows):
        if constant:
            result[row, :] = 0.0
            result[:, row] = 0.0
            result[row, row] = 1.0
    return result


def _parallel_transformers(derivatives: np.ndarray) -> list[int | None]:
    """`FindParallelTrafos`: the index each transformer follows, or None."""
    count = len(derivatives)
    chain: list[int | None] = [None] * count
    for i in range(count):
        size = np.abs(derivatives[i]).sum()
        for j in range(i + 1, count):
            difference = np.abs(derivatives[i] - derivatives[j]).sum()
            if size > 0 and difference / size < PARALLEL_TRANSFORMER_TOLERANCE:
                chain[j] = i
                break
    follows = chain.copy()
    checked = [False] * count
    for last in reversed(range(count)):
        if checked[last] or chain[last] is None:
            continue
        group = [last]
        while (earlier := chain[group[-1]]) is not None:
            group.append(earlier)
            checked[earlier] = True
        main = group[0]
        for member in group[1:]:
            if derivatives[member, member] > derivatives[main, main]:
                main = member
        for member in group:
            follows[member] = None if member == main else main
    return follows


def solve_elplek_tap_load_flow(
    network_for_taps: Callable[[tuple[float, ...]], Network],
    tap_changers: Sequence[ElplekTapChanger],
    *,
    slack_voltages: Mapping[int, complex],
    generators: Sequence[ElplekGenerator] = (),
    loads: Sequence[ElplekLoad] = (),
    tolerance: float = 1e-10,
    max_iterations: int = 25,
    calculation: str = "load_flow",
    unconnected: ElplekUnconnected | None = None,
    elplek_stop: bool = False,
    source_impedance: complex = 0j,
    load_conductance: float = 0.0,
    complete: bool = False,
) -> ElplekTapLoadFlowResult:
    """Solve Elplek's "Load flow with tap changers".

    ``network_for_taps`` returns the network for a tuple of taps, one per tap
    changer in order. ``tolerance``, ``max_iterations``, ``unconnected``,
    ``elplek_stop``, ``load_conductance`` and ``complete`` are passed to each
    `solve_elplek_load_flow`. Elplek takes the unconnected flags here from its tap-derivative network (sources behind
    0.001j ohm), which `elplek_unconnected` gives with those impedances. With
    ``calculation="output_voltages"`` each network solution is
    `solve_elplek_output_voltages` instead ("Output voltages and tap
    changers"), which uses no flags. ``source_impedance`` is the 0.001j ohm that
    Elplek puts behind the feeders and generators of the derivative network, in
    the network's units.
    """
    if calculation not in ("load_flow", "output_voltages"):
        raise ValueError("calculation must be 'load_flow' or 'output_voltages'")
    count = len(tap_changers)
    if count == 0:
        raise ValueError("At least one tap changer is required")

    def load_flow(taps: tuple[float, ...]) -> ElplekLoadFlowResult:
        if calculation == "output_voltages":
            return solve_elplek_output_voltages(
                network_for_taps(taps),
                slack_voltages=slack_voltages,
                generators=generators,
                loads=loads,
            )
        return solve_elplek_load_flow(
            network_for_taps(taps),
            slack_voltages=slack_voltages,
            generators=generators,
            loads=loads,
            tolerance=tolerance,
            max_iterations=max_iterations,
            unconnected=unconnected,
            elplek_stop=elplek_stop,
            load_conductance=load_conductance,
            complete=complete,
        )

    zero = (0.0,) * count
    known_buses = network_for_taps(zero).bus_index
    for changer in tap_changers:
        for bus_id in (changer.bus_id, changer.primary_bus_id):
            if bus_id is not None and bus_id not in known_buses:
                raise ValueError(f"Tap changer references unknown bus id: {bus_id}")

    def secondary(voltages: Mapping[int, complex]) -> np.ndarray:
        return np.array([abs(voltages[changer.bus_id]) for changer in tap_changers])

    def primary(voltages: Mapping[int, complex]) -> np.ndarray:
        return np.array(
            [
                0.0 if changer.primary_bus_id is None
                else abs(voltages[changer.primary_bus_id])
                for changer in tap_changers
            ]
        )

    def derivative_network(taps: tuple[float, ...]) -> dict[int, complex]:
        return _derivative_network_voltages(
            network_for_taps(taps), slack_voltages, generators, loads, source_impedance
        )

    initial = derivative_network(zero)
    base, primary_base = secondary(initial), primary(initial)
    derivatives = np.zeros((count, count))
    primary_derivatives = np.zeros(count)  # dV1_i/dtap_i
    for column in range(count):
        taps = [0.0] * count
        taps[column] = TAP_DERIVATIVE_STEP
        moved = derivative_network(tuple(taps))
        derivatives[:, column] = (secondary(moved) - base) / TAP_DERIVATIVE_STEP
        primary_derivatives[column] = (
            primary(moved)[column] - primary_base[column]
        ) / TAP_DERIVATIVE_STEP
    parallel_to = _parallel_transformers(derivatives)
    for i, main in enumerate(parallel_to):
        if main is not None and (
            tap_changers[i].primary_bus_id is None
            or tap_changers[main].primary_bus_id is None
        ):
            raise ValueError("Parallel transformers need their primary bus ids")
    ratios = np.array([changer.rated_ratio for changer in tap_changers])

    def follow(matrix: np.ndarray, primary_voltages: np.ndarray) -> np.ndarray:
        """Put the following rows into ``matrix`` and return their constants."""
        constants = np.zeros(count)
        expected = ratios * (primary_voltages + primary_derivatives)
        for i, main in enumerate(parallel_to):
            if main is not None:
                matrix[i, :] = 0.0
                matrix[i, i] = 1.0
                matrix[i, main] = -expected[main] / expected[i]
                constants[i] = (
                    ratios[main] * primary_voltages[main]
                    - ratios[i] * primary_voltages[i]
                ) / expected[i]
        return constants

    held = [
        not (base[row] > 0 and derivatives[row, row] / base[row] >= SMALL_DERIVATIVE_FRACTION)
        for row in range(count)
    ]
    # a parallel transformer follows its group even if its own effect is small
    fixed = [held[i] and parallel_to[i] is None for i in range(count)]
    unlimited = _constrained(derivatives, fixed)
    constants = follow(unlimited, primary_base)
    constrained = unlimited
    renew = True
    limits = [changer.limits for changer in tap_changers]
    targets = np.array([changer.target_voltage for changer in tap_changers])

    taps = [0.0] * count
    at_limit = [0] * count
    flow = load_flow(tuple(taps))
    converged = False
    iterations = 0
    for iterations in range(1, MAX_TAP_ITERATIONS + 1):
        voltages = np.array([abs(flow.bus_voltages[c.bus_id]) for c in tap_changers])
        error = targets - voltages
        mean_error = float(np.mean(np.abs(error) / targets))
        rhs = np.array(
            [0.0 if held[i] or at_limit[i] else error[i] for i in range(count)]
        )
        for i, main in enumerate(parallel_to):
            if main is not None:
                rhs[i] = constants[i] if iterations == 1 else 0.0
        try:
            gradient = np.linalg.solve(unlimited, rhs)
        except np.linalg.LinAlgError as exc:
            raise ValueError("The tap derivative matrix is singular") from exc
        for i in range(count):
            if parallel_to[i] is None and (
                (at_limit[i] > 0 and gradient[i] < -LIMIT_RELEASE_STEP)
                or (at_limit[i] < 0 and gradient[i] > LIMIT_RELEASE_STEP)
            ):
                renew = True
                at_limit[i] = 0
                for j in range(count):
                    if parallel_to[j] == i:
                        at_limit[j] = 0
        if renew:
            constrained = _constrained(
                derivatives, [fixed[i] or at_limit[i] != 0 for i in range(count)]
            )
            follow(constrained, primary(flow.bus_voltages))
            renew = False
        try:
            step = np.linalg.solve(constrained, rhs)
        except np.linalg.LinAlgError as exc:
            raise ValueError("The tap derivative matrix is singular") from exc
        for i, (smallest, largest) in enumerate(limits):
            tap = taps[i] + float(step[i])
            if tap > largest:
                taps[i] = largest
                renew = renew or at_limit[i] != 1
                at_limit[i] = 1
            elif tap > smallest:
                taps[i] = tap
            else:
                taps[i] = smallest
                renew = renew or at_limit[i] != -1
                at_limit[i] = -1
        mean_step = float(np.mean(np.abs(step)))
        flow = load_flow(tuple(taps))
        if mean_error < VOLTAGE_TOLERANCE or mean_step < TAP_TOLERANCE:
            converged = True
            break
    return ElplekTapLoadFlowResult(
        taps=tuple(taps),
        load_flow=flow,
        derivatives=tuple(tuple(float(v) for v in row) for row in derivatives),
        held=tuple(held),
        iterations=iterations,
        converged=converged,
        parallel_to=tuple(parallel_to),
    )
