"""Elplek's "Solve net with given generator OUTPUT voltage".

Elplek 0.995 (`SolveNetWithGivenOutputVoltages` in `genvolt.pas`, problem
`AdjustVolt`) keeps the network linear:

* each slack (feeder) holds its bus at a fixed voltage (`Feedmat` sets the
  feeder impedance to zero for this problem);
* each generator is an internal voltage E behind its impedance (Rs + jXd);
* each load is a constant impedance at its nominal voltage
  (`NominalLoadPar`: from VA, Vn and pf with the load and global
  multipliers, pf clipped to [0, 1]).

It solves the network once with every E at the generator's nominal voltage
``Vn`` at its angle (`FindNominalSolution`), computes dU_i/dE_j at the
generator terminals (`CalculateGeneratorVoltageDerivative`) and solves one
linear correction of E so that each terminal reaches ``Vn`` at its angle, in
magnitude and phase (`FindInternalVoltages`). Generator powers are not
specified. A generator found parallel to an earlier one (the same rule as in
the load flow, `FindParallelGenerator`) gets the same internal voltage as
that generator instead. A generator whose terminal barely responds to its
own E (``|dU/dE| <= 0.001``, for example on a slack bus) or whose nominal
source is below 0.1 keeps its nominal E. Because the network is linear, the
single correction is exact.

With no generators Elplek solves the network with its usual calculation,
which is the same linear network.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from math import isfinite, radians

import numpy as np

from .elplek_load_flow import (
    PARALLEL_DERIVATIVE_TOLERANCE,
    ElplekGenerator,
    ElplekLoad,
    ElplekLoadFlowResult,
)
from .model import Network
from .ybus import build_ybus

SMALL_SOURCE_VOLTAGE = 0.1
"""Below this nominal source magnitude Elplek keeps E (`FindInternalVoltages`).

Elplek compares phase volts with 0.1; in per unit the rule is kept as is."""


def elplek_nominal_load_admittance(load: ElplekLoad) -> complex:
    """Return the constant admittance Elplek uses for a load (`NominalLoadPar`).

    ``Z = Vn^2 / |S| * (pf + j*sqrt(1 - pf^2))`` with ``pf = P/|S|`` clipped
    to [0, 1]; a load with zero power gets no admittance here (Elplek warns
    and uses 1 VA).
    """
    power = complex(load.power)
    apparent = abs(power)
    if apparent == 0:
        return 0j
    power_factor = min(max(power.real / apparent, 0.0), 1.0)
    impedance = (
        load.nominal_voltage**2
        / apparent
        * complex(power_factor, (1.0 - power_factor**2) ** 0.5)
    )
    return 1.0 / impedance


def solve_elplek_output_voltages(
    network: Network,
    *,
    slack_voltages: Mapping[int, complex],
    generators: Sequence[ElplekGenerator] = (),
    loads: Sequence[ElplekLoad] = (),
) -> ElplekLoadFlowResult:
    """Solve the network with each generator's output voltage given.

    Returns the same result type as `solve_elplek_load_flow`, with
    ``iterations`` 1. ``slack_powers`` is the power each slack source
    supplies, including loads and generators on its bus.
    """
    index = network.bus_index
    if not slack_voltages:
        raise ValueError("Elplek's calculation requires at least one slack (feeder) bus")
    for bus_id, voltage in slack_voltages.items():
        if bus_id not in index:
            raise ValueError(f"Slack voltage references unknown bus id: {bus_id}")
        value = complex(voltage)
        if not (isfinite(value.real) and isfinite(value.imag)):
            raise ValueError("Slack voltages must be finite")
    for item in (*generators, *loads):
        if item.bus_id not in index:
            raise ValueError(f"Unknown bus id: {item.bus_id}")

    plain = build_ybus(network).astype(np.complex128)
    ybus = plain.copy()
    n_bus = len(network.buses)
    admittances = [1 / complex(generator.impedance) for generator in generators]
    for generator, admittance in zip(generators, admittances):
        ybus[index[generator.bus_id], index[generator.bus_id]] += admittance
    load_admittances = [elplek_nominal_load_admittance(load) for load in loads]
    for load, admittance in zip(loads, load_admittances):
        ybus[index[load.bus_id], index[load.bus_id]] += admittance

    slack_rows = [index[bus_id] for bus_id in slack_voltages]
    free_rows = [row for row in range(n_bus) if row not in slack_rows]
    free_position = {row: k for k, row in enumerate(free_rows)}
    slack_vector = np.array([complex(v) for v in slack_voltages.values()])
    if free_rows:
        try:
            inverse = np.linalg.inv(ybus[np.ix_(free_rows, free_rows)])
        except np.linalg.LinAlgError as error:
            raise ValueError("The network has a floating part (singular matrix)") from error
        base = -inverse @ ybus[np.ix_(free_rows, slack_rows)] @ slack_vector
    else:
        inverse = np.zeros((0, 0), dtype=np.complex128)
        base = np.zeros(0, dtype=np.complex128)

    gen_rows = [index[generator.bus_id] for generator in generators]
    n_gen = len(generators)

    def voltages_for(internal: np.ndarray) -> np.ndarray:
        voltages = np.zeros(n_bus, dtype=np.complex128)
        voltages[slack_rows] = slack_vector
        if free_rows:
            injection = np.zeros(len(free_rows), dtype=np.complex128)
            for row, admittance, source in zip(gen_rows, admittances, internal):
                if row in free_position:
                    injection[free_position[row]] += admittance * source
            voltages[free_rows] = base + inverse @ injection
        return voltages

    def response(bus_row: int, injection_row: int) -> complex:
        if bus_row not in free_position or injection_row not in free_position:
            return 0j
        return complex(inverse[free_position[bus_row], free_position[injection_row]])

    du_de = np.array(
        [[response(gen_rows[i], gen_rows[j]) * admittances[j] for j in range(n_gen)]
         for i in range(n_gen)],
        dtype=np.complex128,
    ).reshape(n_gen, n_gen)
    parallel_to: list[int | None] = [None] * n_gen
    for i in range(1, n_gen):
        for j in range(i):
            if abs(du_de[i, i] - du_de[j, i]) < PARALLEL_DERIVATIVE_TOLERANCE:
                parallel_to[i] = j
                break

    nominal = np.array(
        [
            generator.voltage_magnitude * np.exp(1j * radians(generator.angle_deg))
            for generator in generators
        ],
        dtype=np.complex128,
    )
    internal = nominal
    if n_gen:
        output = voltages_for(nominal)[gen_rows]
        matrix = np.zeros((n_gen, n_gen), dtype=np.complex128)
        rhs = np.zeros(n_gen, dtype=np.complex128)
        for i in range(n_gen):
            if abs(nominal[i]) >= SMALL_SOURCE_VOLTAGE and abs(du_de[i, i]) > (
                PARALLEL_DERIVATIVE_TOLERANCE
            ):
                p = parallel_to[i]
                if p is not None:
                    matrix[i, i] = 1.0
                    matrix[i, p] = -1.0
                    rhs[i] = nominal[p] - nominal[i]
                else:
                    matrix[i] = du_de[i]
                    rhs[i] = nominal[i] - output[i]
            else:
                matrix[i, i] = 1.0
        try:
            internal = nominal + np.linalg.solve(matrix, rhs)
        except np.linalg.LinAlgError as error:
            raise ValueError("The generator voltage equations are singular") from error

    voltages = voltages_for(internal)
    gen_voltage = voltages[gen_rows]
    gen_current = np.array(
        [(e - u) * y for e, u, y in zip(internal, gen_voltage, admittances)],
        dtype=np.complex128,
    )
    drawn = np.array(
        [voltages[index[load.bus_id]] * y for load, y in zip(loads, load_admittances)],
        dtype=np.complex128,
    )
    network_injection = plain @ voltages
    slack_powers = {}
    for bus_id in slack_voltages:
        row = index[bus_id]
        power = voltages[row] * complex(network_injection[row]).conjugate()
        for load, current in zip(loads, drawn):
            if load.bus_id == bus_id:
                power += voltages[row] * complex(current).conjugate()
        for generator, current in zip(generators, gen_current):
            if generator.bus_id == bus_id:
                power -= voltages[row] * complex(current).conjugate()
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
        iterations=1,
    )
