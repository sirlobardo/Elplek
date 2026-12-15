"""Elplek's sequence impedances at a fault, its button "Z012", from a single-line diagram.

`solve_sld_sequence_impedances` ports what ``ZthButClick`` (``imagopas.pas``) starts:
``IECEarthFault`` (``iec.pas``) with ``appl_but = 15``. Elplek builds the network of an
IEC 60909 line-to-earth fault, but ``VoltageFactor`` gives c = 1 and every correction
factor is 1. The other rules of the IEC calculation do not hold either:

* transformers are at the position of their tap parameter (``Trafoimp``);
* loads have their nominal impedance (``Loadmat``, ``LoadImped``) and lines their
  capacitance (``TrSmat``);
* terminating stars are left out, as in IEC 60909 faults (``Starmat``).

The positive sequence is solved three times, each with a test current at the fault:

* ``thevenin`` with the "normal" impedances: Rs + jXd of generators and synchronous motors
  (``GetACSpar``, ``SMotmat``) and the equivalent circuit at its slip of an asynchronous
  machine (``Zapp``);
* ``transient`` with Rs + jX' and without the asynchronous machines (``1e6 + j1e6`` ohm in
  ``ASMotmat``), and its negative sequence ``transient_negative``;
* ``positive`` with Rs + jX" and the asynchronous machine's R1 + j(X1 + X2 X3/(X2 + X3))
  (``Zdd``), with ``negative`` and ``zero``: the subtransient impedances.

The generators' X' and X" are those of ``ReadGenReact``: divided by the number of units,
X" at least 0 and X' at least 1.5 X" when it is not above X". Their Xd is that of
``GetACSpar``. A synchronous motor's X" is at least 0.001 ohm (``SMotmat``). The negative
and zero sequences are those of the dynamic faults (`sld_dynamic_fault`), with the loads at
their nominal impedances. A feeder may have no impedance; its bus is then at 0 V.
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from .elplek_load_flow import elplek_nominal_load_admittance
from .elplek_unbalanced_fault import asynchronous_negative_sequence_impedance
from .sld import SldComponent, SldDiagram, SldError
from .sld_dynamic_fault import (
    _INDUCTION_MACHINE,
    _hold_at_zero,
    _passive_parts,
    _source_impedances,
    _synchronous_motors,
)
from .sld_iec60909 import TerminatingStarWarning, _fault_bus
from .sld_load_flow import _STAR, _motor_equivalent, _value, sld_load_flow_network

_SMALLEST_MOTOR_REACTANCE = 0.001  # ohm, X" of a synchronous motor in ``SMotmat``
_VARIANTS = ("thevenin", "transient", "positive")


@dataclass(frozen=True, slots=True)
class SldSequenceImpedances:
    """The impedances in ohm that Elplek's "Z012" shows at the fault."""

    fault_bus_id: int
    thevenin: complex
    transient: complex
    transient_negative: complex
    positive: complex
    negative: complex
    zero: complex


def _generator_impedance(component: SldComponent, variant: str) -> complex:
    """``GetACSpar`` for Xd, ``ReadGenReact`` for X' and X"."""
    units = max(_value(component, "paral"), 1.0)
    resistance = max(_value(component, "Rs"), 0.0) / units
    if variant == "thevenin":
        return complex(resistance, max(_value(component, "X"), 0.0) / units)
    subtransient = max(_value(component, 'X"') / units, 0.0)
    if variant == "positive":
        return complex(resistance, subtransient)
    transient = _value(component, "X'") / units
    return complex(resistance, transient if transient > subtransient else 1.5 * subtransient)


def _motor_impedance(component: SldComponent, variant: str) -> complex:
    """``SMotmat``: Rs + jXd, Rs + jX' or Rs + jX"."""
    reactance = {
        "thevenin": _value(component, "Xd"),
        "transient": _value(component, "X'"),
        "positive": max(_value(component, 'X"'), _SMALLEST_MOTOR_REACTANCE),
    }[variant]
    return complex(_value(component, "Rs"), reactance)


def _subtransient(component: SldComponent) -> complex:
    """``Zdd`` of ``ASMotmat``: R1 + j(X1 + X2 X3/(X2 + X3))."""
    unit = _motor_equivalent(component)
    rotor, magnetizing = unit.rotor_reactance, unit.magnetizing_reactance
    return complex(
        unit.stator_resistance,
        unit.stator_reactance + rotor * magnetizing / (rotor + magnetizing),
    )


def _thevenin(matrix: np.ndarray, row: int, held: Sequence[int]) -> complex:
    """The voltage at ``row`` for a current of 1 A into it, with ``held`` at 0 V."""
    if row in held:
        return 0j
    matrix = matrix.copy()
    _hold_at_zero(matrix, held)
    unit = np.zeros(len(matrix), dtype=complex)
    unit[row] = 1
    try:
        return complex(np.linalg.solve(matrix, unit)[row])
    except np.linalg.LinAlgError as exc:
        raise SldError("a part of the diagram has no connection to a source or to earth") from exc


def _without_stars(diagram: SldDiagram) -> SldDiagram:
    if not any(c.kind == _STAR and c.in_use for c in diagram.components):
        return diagram
    warnings.warn(
        "Elplek leaves out the terminating star in its sequence impedances",
        TerminatingStarWarning,
        stacklevel=3,
    )
    return replace(diagram, components=tuple(
        replace(c, in_use=False) if c.kind == _STAR else c for c in diagram.components
    ))  # fmt: skip


def solve_sld_sequence_impedances(
    diagram: SldDiagram, *, fault_at: str | None = None, scenario: str | None = None
) -> SldSequenceImpedances:
    """Calculate what Elplek's button "Z012" shows, at the short circuit in use.

    ``fault_at`` names another component for the fault, and ``scenario`` is the load
    scenario "A", "B" or "C".
    """
    diagram = _without_stars(diagram)
    data = sld_load_flow_network(diagram, scenario=scenario, generator_powers=False)
    if not (data.feeders or data.generators):
        raise SldError("the diagram needs a feeder or a generator")
    components = diagram.components
    fault_bus, _ = _fault_bus(diagram, data.nodes, fault_at)
    rows = {bus: row for row, bus in enumerate(data.buses)}
    if fault_bus not in rows:
        raise SldError("nothing in use is connected to the fault")
    fault = rows[fault_bus]
    _, (passive, negative, zero) = _passive_parts(data, data.taps, rows, True)
    for load in data.loads:
        value = elplek_nominal_load_admittance(load)
        passive[rows[load.bus_id], rows[load.bus_id]] += value
        negative[rows[load.bus_id], rows[load.bus_id]] += value

    held_positive = [rows[bus] for bus, _, impedance in data.feeders if impedance == 0]
    for bus, _, impedance in data.feeders:
        if impedance:
            passive[rows[bus], rows[bus]] += 1 / impedance
    sequences = _source_impedances(data, ideal=True)
    sources = [bus for bus, _, _ in data.feeders]
    sources += [g.bus_id for g in data.generators]
    sources += [data._terminals(place)[0] for place in _synchronous_motors(data)]
    held_negative = []
    for bus, (second, earthed) in zip(sources, sequences, strict=True):
        if second:
            negative[rows[bus], rows[bus]] += 1 / second
        else:
            held_negative.append(rows[bus])
        zero[rows[bus], rows[bus]] += 1 / earthed

    machines = [
        (rows[data._terminals(place)[0]], components[place])
        for place in data.passive_indices
        if components[place].kind == _INDUCTION_MACHINE
    ]
    transient_negative = negative.copy()
    for row, component in machines:
        transient_negative[row, row] -= 1 / asynchronous_negative_sequence_impedance(
            _motor_equivalent(component)
        )

    found = {}
    for variant in _VARIANTS:
        matrix = passive.copy()
        for place in data.generator_indices:
            row = rows[data._terminals(place)[0]]
            matrix[row, row] += 1 / _generator_impedance(components[place], variant)
        for place in _synchronous_motors(data):
            row = rows[data._terminals(place)[0]]
            matrix[row, row] += 1 / _motor_impedance(components[place], variant)
        if variant != "thevenin":
            for row, component in machines:
                matrix[row, row] -= 1 / _motor_equivalent(component).impedance
                if variant == "positive":
                    matrix[row, row] += 1 / _subtransient(component)
        found[variant] = _thevenin(matrix, fault, held_positive)
    return SldSequenceImpedances(
        fault_bus_id=fault_bus,
        thevenin=found["thevenin"],
        transient=found["transient"],
        transient_negative=_thevenin(transient_negative, fault, held_negative),
        positive=found["positive"],
        negative=_thevenin(negative, fault, held_negative),
        zero=_thevenin(zero, fault, []),
    )

