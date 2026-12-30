"""The steps of a fault calculation by symmetrical components, to follow them by hand.

The fault is a three-phase one or one from line to earth, by superposition: the voltage before the
fault (`solve_sld_initial_state`) and the bus matrices (`elplek.sld_bus_matrices`), with the
subtransient reactances of the machines. This is the beginning of Elplek's dynamic fault, which
`solve_sld_dynamic_fault` calculates in another way; it is given for comparison.
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .elplek_load_flow import elplek_nominal_load_admittance
from .sld import SldDiagram, SldError
from .sld_bus_matrices import SldBusMatrices, sld_bus_matrices
from .sld_dynamic_fault import (
    _INDUCTION_MACHINE,
    _LINE,
    _ends,
    _passive_parts,
    _source_impedances,
    _synchronous_motors,
    solve_sld_dynamic_fault,
)
from .sld_iec60909 import _fault_bus
from .sld_initial_state import solve_sld_initial_state
from .sld_load_flow import _STAR, SldLoadFlowNetwork
from .sld_sequence_impedances import _generator_impedance, _motor_impedance, _subtransient
from .symmetrical_components import sequence_to_phase_currents

FAULTS = ("three_phase", "single_line_to_ground")
_INFINITE = complex(float("inf"))
_OPEN = 1e-12  # S, below which nothing flows

Three = tuple[complex, complex, complex]


@dataclass(frozen=True)
class ComponentImpedance:
    """The impedances in ohm of a component, by its ``place`` in the diagram.

    ``sides`` is empty for what is between a bus and earth. For a line or a transformer it has two
    terminals, counted from 1: the impedance is at the first one, with the second one
    short-circuited and all others open.
    """

    place: int
    sides: tuple[int, ...]
    positive: complex
    negative: complex
    zero: complex | None = None


@dataclass(frozen=True)
class SldFaultSteps:
    """The values of each step, in V, A and ohm, per phase.

    ``row`` is that of the faulted bus in the matrices. ``before`` has the voltages of phase a
    before the fault, by row. ``sequence_currents`` and ``phase_currents`` are those of the fault, and
    ``sequence_voltages`` and ``phase_voltages`` have the voltages during the fault, by row, or are
    ``None`` if a fault to earth has no way back. ``dynamic`` has the phase currents of the dynamic
    fault at its beginning.
    """

    diagram: SldDiagram
    fault_type: str
    fault_place: int
    row: int
    matrices: SldBusMatrices
    components: tuple[ComponentImpedance, ...]
    before: tuple[complex, ...]
    impedances: Three
    sequence_currents: Three
    phase_currents: Three
    sequence_voltages: tuple[Three, ...] | None
    phase_voltages: tuple[Three, ...] | None
    dynamic: Three


def _inverse(admittance: complex) -> complex:
    return 1 / admittance if abs(admittance) > _OPEN else _INFINITE


def _between(matrix: np.ndarray, first: int, second: int) -> complex:
    """The impedance at a row with another one at 0 V and no current into the rest."""
    kept = [first, second]
    rest = [row for row in range(len(matrix)) if row not in kept]
    if rest:
        inner = matrix[np.ix_(rest, rest)]
        used = [i for i in range(len(rest)) if inner[i].any()]
        rest = [rest[i] for i in used]
    own = matrix[np.ix_(kept, kept)]
    if rest:
        own = own - matrix[np.ix_(kept, rest)] @ np.linalg.lstsq(
            matrix[np.ix_(rest, rest)], matrix[np.ix_(rest, kept)], rcond=None
        )[0]  # fmt: skip
    return _inverse(own[0, 0])


def _components(data: SldLoadFlowNetwork, loads: Sequence[complex]) -> list[ComponentImpedance]:
    components = data.diagram.components
    rows = {bus: row for row, bus in enumerate(data.buses)}
    found = []
    sources = iter(_source_impedances(data))
    for place, (_, _, impedance) in zip(data.feeder_indices, data.feeders, strict=True):
        found.append(ComponentImpedance(place, (), impedance, *next(sources)))
    for place in data.generator_indices:
        own = _generator_impedance(components[place], "positive")
        found.append(ComponentImpedance(place, (), own, *next(sources)))
    for place in _synchronous_motors(data):
        own = _motor_impedance(components[place], "positive")
        found.append(ComponentImpedance(place, (), own, *next(sources)))
    for place, admittance in zip(data.load_indices, loads, strict=True):
        own = _inverse(admittance)
        found.append(ComponentImpedance(place, (), own, own, _INFINITE))
    parts, _ = _passive_parts(data, data.taps, rows, True)
    for place, part in parts.items():
        component = components[place]
        if component.kind == _INDUCTION_MACHINE:
            found.append(ComponentImpedance(place, (), _subtransient(component),
                                            _inverse(part.negative[0, 0]), _INFINITE))  # fmt: skip
            continue
        if part.block is not None and component.kind == _LINE:
            continue  # lines that are coupled have one matrix together
        ends = [part.rows.index(rows[node]) for node in _ends(data, place) if node]
        if len(ends) == 1:
            found.append(ComponentImpedance(
                place, (), *(_inverse(m[ends[0], ends[0]]) for m in (
                    part.positive, part.negative, part.zero))
            ))  # fmt: skip
            continue
        if component.kind == _LINE:  # what is in series, without the capacitance
            ends = ends[:2]
            series = [_inverse(-m[ends[0], ends[1]])
                      for m in (part.positive, part.negative, part.zero)]  # fmt: skip
            found.append(ComponentImpedance(place, (1, 2), *series))
            continue
        for first in range(len(ends)):
            for second in range(len(ends)):
                if first != second:
                    values = [_between(m, ends[first], ends[second])
                              for m in (part.positive, part.negative, part.zero)]  # fmt: skip
                    found.append(ComponentImpedance(place, (first + 1, second + 1), *values))
    return sorted(found, key=lambda one: (one.place, one.sides))


def sld_fault_steps(
    diagram: SldDiagram,
    fault_type: str = "three_phase",
    *,
    fault_at: str | None = None,
    scenario: str | None = None,
) -> SldFaultSteps:
    """The values of a fault, step by step. The arguments are as in `solve_sld_dynamic_fault`."""
    if fault_type not in FAULTS:
        raise ValueError("the calculation is only shown for three-phase and line-to-earth faults")
    if any(c.kind == _STAR and c.in_use for c in diagram.components):
        raise SldError("the calculation is not shown for diagrams with a terminating star")
    dynamic = solve_sld_dynamic_fault(
        diagram, fault_type, fault_at=fault_at, scenario=scenario, times=(0.0,)
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # the same ones again
        matrices = sld_bus_matrices(diagram, scenario=scenario)
        state = solve_sld_initial_state(diagram, scenario=scenario)
    data = dynamic.data
    bus, place = _fault_bus(diagram, data.nodes, fault_at)
    row = matrices.nodes.index(bus)
    before = tuple(complex(state._voltages[0, 0, state._rows[node]]) for node in matrices.nodes)
    columns = [matrices.impedance[name][:, row] for name in ("positive", "negative", "zero")]
    z1, z2, z0 = (complex(column[row]) for column in columns)
    if z1 == 0:
        raise SldError("the fault is at a feeder without impedance: its current has no limit")
    if fault_type == "three_phase":
        currents = before[row] / z1, 0j, 0j
    elif np.isfinite(z0):
        currents = (before[row] / (z1 + z2 + z0),) * 3
    else:
        currents = 0j, 0j, 0j
    voltages = None
    if fault_type == "three_phase" or np.isfinite(z0):
        voltages = tuple(
            tuple((before[i] if n == 0 else 0) - (complex(column[i]) * current if current else 0)
                  for n, (column, current) in enumerate(zip(columns, currents)))
            for i in range(len(matrices.nodes))
        )  # fmt: skip
    loads = [elplek_nominal_load_admittance(load) for load in data.loads]
    return SldFaultSteps(
        diagram, fault_type, place, row, matrices, tuple(_components(data, loads)), before,
        (z1, z2, z0), currents, _phases(currents),
        voltages, None if voltages is None else tuple(_phases(one) for one in voltages),
        tuple(complex(value) for value in dynamic.fault_currents[0]),
    )  # fmt: skip


def _phases(sequences: Three) -> Three:
    one, two, zero = sequences
    return tuple(complex(value) for value in sequence_to_phase_currents(zero, one, two))
