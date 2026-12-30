"""The state of a network before a fault, also with unsymmetrical loads.

`solve_sld_initial_state` ports Elplek's button "Yv=i", "solve network as such". The network
is the one from which a dynamic fault starts without a load flow: the given voltages of
feeders and generators behind their impedances, constant impedances as loads and the tap
changers where their parameters say (``SolveNet``, ``elplex.pas``). A feeder may have no
impedance (``Feedmat``): it then holds the voltage of its bus.

An "Unsymmetrical load" has an impedance in each phase, divided by its multiplier, and one
from their common point to earth, which is not divided. Elplek calculates only this state
with such loads, and no faults or load flow. ``UnsymmLoad2`` (``allshort.pas``) finds the
currents of these loads from the voltages without them and the effect of a current at one
on the voltages at all, with the sequence networks of `sld_dynamic_fault`, and then the
network with these currents. The port does the same in these points:

* 10 uS are connected in all sequences to every bus with such a load (``UnsymmMat``). The
  current of the load is without that of this conductance.
* **With more than one unsymmetrical load, Elplek takes the effect of load 1 on load 2 for
  the one of load 2 on load 1.** These are the same unless a transformer that turns the
  phases is between them. Then the currents are wrong: they do not fit the voltages and the
  impedances of the loads. The port gives Elplek's values with an
  `UnsymmetricalLoadWarning`.
* A synchronous motor has the same impedance in the negative as in the positive sequence.
  The negative-sequence current that Elplek shows for it is the one of this impedance
  divided by 1 - jX2, with X2 = (X" + Xq")/2 in ohm: ``SMotNeg2`` is made for the generator
  that the motor is in a fault, and changes only the equation of the shown current here. A
  current transformer gets this value if the motor is on its first side and the one in the
  network otherwise.
* The voltage of the neutral point is calculated from the current to earth or, with an
  earthing impedance of 1000 ohm or more, from phase a.

Elplek does not check relays in this state. Its buttons for IEC 60909 faults and for
sequence impedances must not be down, because they change the impedances here, too.
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

from .elplek_load_flow import elplek_nominal_load_admittance
from .sld import SldComponent, SldDiagram, SldError
from .sld_dynamic_fault import (
    _ComponentResults,
    _Part,
    _hold_at_zero,
    _nominal_sources,
    _part_currents,
    _passive_parts,
    _phases,
    _sequences,
    _source_impedances,
    _synchronous_motors,
)
from .sld_load_flow import (
    _UNSYMMETRICAL,
    SldLoadFlowNetwork,
    _motor_admittance,
    _value,
    sld_load_flow_network,
    warn_of_negative_loads,
)
from .symmetrical_components import PhaseCurrents, sequence_to_phase_currents

_SMALL_ADMITTANCE = 1e-5  # ``smallY``
_NEARLY_UNEARTHED = 1000.0  # ohm
_WRONG = 1e-3  # of the voltage at a load

# phase values from the positive, negative and zero sequence
_TO_PHASES = np.array(
    [sequence_to_phase_currents(*unit) for unit in ((0, 1, 0), (0, 0, 1), (1, 0, 0))]
).T
_TO_SEQUENCES = np.linalg.inv(_TO_PHASES)


class UnsymmetricalLoadWarning(UserWarning):
    """Elplek's currents of unsymmetrical loads do not fit their impedances."""


@dataclass(frozen=True)
class _SteadyState(_ComponentResults):
    """One state of a network."""

    data: SldLoadFlowNetwork
    _rows: dict[int, int] = field(repr=False)
    _voltages: np.ndarray = field(repr=False)  # one time, sequence, row
    _into: dict[int, dict[int, np.ndarray]] = field(repr=False)

    def currents(self, label: str | int, terminal: int = 0) -> PhaseCurrents:
        """Phase currents of a component, by its label or its place in the diagram, counted
        as in `SldDynamicFault.currents`.

        An unsymmetrical load takes its current.
        """
        return _phases(self._component_currents(label, terminal))[0]

    def sequence_currents(self, label: str, terminal: int = 0) -> PhaseCurrents:
        return _sequences(self._component_currents(label, terminal))[0]

    def voltages(self, label: str | int, terminal: int = 0) -> PhaseCurrents:
        """Phase voltages at a component's terminal, by its label or its place."""
        return _phases(self._component_voltages(label, terminal))[0]

    def sequence_voltages(self, label: str, terminal: int = 0) -> PhaseCurrents:
        return _sequences(self._component_voltages(label, terminal))[0]

    def _short_circuit(self, nodes: Sequence[Sequence[int | None]], side: set) -> np.ndarray:
        return np.zeros_like(self._voltages[:, :, 0])


@dataclass(frozen=True)
class SldInitialState(_SteadyState):
    """The voltages and currents of a diagram without a fault.

    The values are rms phase values in volts and amperes, of phases a, b and c or of the
    positive, negative and zero sequence.
    """

    def neutral_voltage(self, label: str) -> complex:
        """The voltage between earth and the common point of an unsymmetrical load."""
        component = self.data.diagram.find(label)
        if component.kind != _UNSYMMETRICAL:
            raise KeyError(f"{label} is not an unsymmetrical load")
        currents = self.currents(label)
        phases, earthing = _impedances(component)
        if abs(earthing) < _NEARLY_UNEARTHED:
            return earthing * sum(currents)
        return self.voltages(label)[0] - phases[0] * currents[0]


def _impedances(load: SldComponent) -> tuple[np.ndarray, complex]:
    """Of the phases and from the common point to earth."""
    multiplier = _value(load, "m")
    phases = np.array([complex(_value(load, f"R{p}"), _value(load, f"X{p}")) for p in "abc"])
    if multiplier > 0:
        phases = phases / multiplier
    return phases, complex(_value(load, "Rg"), _value(load, "Xg"))


def _load_currents(
    loads: Sequence[SldComponent], open_voltages: np.ndarray, effects: np.ndarray
) -> np.ndarray:
    """The phase currents of the unsymmetrical loads (``EquationsForCurrents2``).

    ``open_voltages`` (load, phase) are without these loads, and ``effects`` (sequence, load,
    load) are the voltages at the first load for 1 A into the bus of the second one.
    """
    count = len(loads)
    effects = np.einsum("ps,sij,sq->ipjq", _TO_PHASES, effects, _TO_SEQUENCES)
    own = np.zeros_like(effects)
    for number, load in enumerate(loads):
        phases, earthing = _impedances(load)
        own[number, :, number] = np.diag(phases) + earthing
    size = 3 * count
    # Elplek has the loads of the effects in the wrong order
    equations = own + effects.transpose(2, 1, 0, 3)
    currents = np.linalg.solve(equations.reshape(size, size), open_voltages.reshape(size))
    error = (own + effects).reshape(size, size) @ currents - open_voltages.reshape(size)
    if np.abs(error).max() > _WRONG * np.abs(open_voltages).max():
        warnings.warn(
            "Elplek's currents of the unsymmetrical loads are wrong, because a transformer "
            "between them turns the phases",
            UnsymmetricalLoadWarning,
            stacklevel=3,
        )
    return currents.reshape(count, 3)


@dataclass(frozen=True)
class _NominalNetwork:
    """The sequence networks with the given voltages of the sources."""

    data: SldLoadFlowNetwork
    rows: dict[int, int]
    parts: dict[int, _Part]
    matrices: np.ndarray  # sequence, row, row
    injected: np.ndarray  # of the positive sequence, by row
    shunts: dict[int, tuple[int, np.ndarray]]  # row and admittances of the sequences
    given: dict[int, complex]  # current of a source without its impedance
    shown: dict[int, np.ndarray]  # the shown current for the one in the network
    # A feeder without impedance in the positive or negative sequence: its row, its
    # admittances (0 where it has no impedance) and the voltage that it holds there.
    held: dict[int, tuple[int, np.ndarray, np.ndarray]] = field(default_factory=dict)

    def currents(self, voltages: np.ndarray) -> dict[int, dict[int, np.ndarray]]:
        """The currents into the components, by their places, but not the held feeders."""
        into = _part_currents(self.data, self.parts, voltages, self.rows)
        for place, (row, admittances) in self.shunts.items():
            current = voltages[:, :, row] * admittances * self.shown.get(place, 1)
            current[:, 0] -= self.given.get(place, 0)
            into[place] = {0: current}
        return into

    def solve(self, matrix: np.ndarray, sequence: int, injected: np.ndarray) -> np.ndarray:
        """The voltages of one sequence, with the buses of held feeders at their voltage.

        ``injected`` may have more than one column; each is then solved with the held
        buses at 0 V, as the effect of a current.
        """
        held = [
            (row, voltages[sequence])
            for row, admittances, voltages in self.held.values()
            if admittances[sequence] == 0 and sequence < 2
        ]
        if not held:
            return np.linalg.solve(matrix, injected)
        matrix = matrix.copy()
        injected = injected.copy()
        rows = [row for row, _ in held]
        if injected.ndim == 1:
            injected -= matrix[:, rows] @ np.array([value for _, value in held])
        _hold_at_zero(matrix, rows)
        for row, value in held:
            injected[row] = value if injected.ndim == 1 else 0
        return np.linalg.solve(matrix, injected)

    def held_currents(
        self, matrices: np.ndarray, voltages: np.ndarray, injections: np.ndarray
    ) -> dict[int, dict[int, np.ndarray]]:
        """The currents into the held feeders: what their buses do not take otherwise."""
        into = {}
        for place, (row, admittances, _) in self.held.items():
            current = voltages[:, :, row] * admittances
            current[:, 0] -= self.given.get(place, 0)
            for sequence in (0, 1):
                if admittances[sequence] == 0:
                    taken = voltages[:, sequence] @ matrices[sequence][row]
                    current[:, sequence] = injections[sequence, row] - taken
            into[place] = {0: current}
        return into


def _nominal_network(
    data: SldLoadFlowNetwork,
    *,
    taps: Sequence[float] | None = None,
    load_admittances: Sequence[complex] | None = None,
    source_voltages: Sequence[complex] | None = None,
) -> _NominalNetwork:
    """The network with the given voltages, or with what a load flow gives in their place."""
    if not (data.feeders or data.generators):
        raise SldError("the diagram needs a feeder or a generator")
    components = data.diagram.components
    rows = {bus: row for row, bus in enumerate(data.buses)}
    parts, matrices = _passive_parts(data, data.taps if taps is None else taps, rows, True)
    if load_admittances is None:
        load_admittances = [elplek_nominal_load_admittance(load) for load in data.loads]
    if source_voltages is None:
        source_voltages = _nominal_sources(data)
    shunts: dict[int, tuple[int, np.ndarray]] = {}
    for place, load, admittance in zip(
        data.load_indices, data.loads, load_admittances, strict=True
    ):
        shunts[place] = rows[load.bus_id], np.array([admittance, admittance, 0])
    sequences = _source_impedances(data)
    sources = [(bus, z) for bus, _, z in data.feeders]
    sources += [(generator.bus_id, generator.impedance) for generator in data.generators]
    injected = np.zeros(len(rows), dtype=complex)
    given = {}
    held: dict[int, tuple[int, np.ndarray, np.ndarray]] = {}
    places = (*data.feeder_indices, *data.generator_indices)
    for place, (bus, impedance), others, voltage in zip(
        places, sources, sequences[: len(places)], source_voltages, strict=True
    ):
        admittances = np.array([1 / z if z else 0j for z in (impedance, *others)])
        if impedance:
            given[place] = voltage / impedance
            injected[rows[bus]] += given[place]
        if impedance and others[0]:
            shunts[place] = rows[bus], admittances
            continue
        if any(rows[bus] == row for row, _, _ in held.values()):
            raise SldError("two feeders without impedance on one bus are not ported")
        held[place] = rows[bus], admittances, np.array([voltage, 0, 0])
        matrices[:, rows[bus], rows[bus]] += admittances
    shown = {}
    for place, (negative, _) in zip(
        _synchronous_motors(data), sequences[len(places) :], strict=True
    ):
        admittance = _motor_admittance(components[place])
        shunts[place] = rows[data._terminals(place)[0]], np.array([admittance, admittance, 0])
        shown[place] = np.array([1, 1 / (1 - 1j * negative.imag), 1])
    for row, admittances in shunts.values():
        matrices[:, row, row] += admittances
    return _NominalNetwork(data, rows, parts, matrices, injected, shunts, given, shown, held)


def solve_sld_initial_state(
    diagram: SldDiagram, *, scenario: str | None = None
) -> SldInitialState:
    """Calculate the network without a fault, as Elplek's button "Yv=i" does.

    ``scenario`` is the load scenario "A", "B" or "C".
    """
    data = sld_load_flow_network(
        diagram, scenario=scenario, generator_powers=False, also=(_UNSYMMETRICAL,)
    )
    warn_of_negative_loads(data)
    network = _nominal_network(data)
    rows, matrices = network.rows, network.matrices
    components = diagram.components
    unsymmetrical = [
        place for place, c in enumerate(components) if c.kind == _UNSYMMETRICAL and c.in_use
    ]
    at = [rows[data._terminals(place)[0]] for place in unsymmetrical]
    for row in at:
        matrices[:, row, row] += _SMALL_ADMITTANCE

    voltages = np.zeros((1, 3, len(rows)), dtype=complex)
    currents = np.zeros((0, 3), dtype=complex)
    try:
        if at:
            voltages[0, 0] = network.solve(matrices[0], 0, network.injected)
            open_voltages = voltages[0][:, at].T @ _TO_PHASES.T
            unit = np.eye(len(rows), dtype=complex)[:, at]
            effects = np.stack(
                [network.solve(matrices[sequence], sequence, unit) for sequence in range(3)]
            )[:, at]
            loads = [components[place] for place in unsymmetrical]
            currents = _load_currents(loads, open_voltages, effects) @ _TO_SEQUENCES.T
        injections = np.zeros((3, len(rows)), dtype=complex)
        injections[0] = network.injected
        for row, current in zip(at, currents, strict=True):
            injections[:, row] -= current
        # without unsymmetrical loads there is only the positive sequence
        for sequence in range(3 if at else 1):
            voltages[0, sequence] = network.solve(
                matrices[sequence], sequence, injections[sequence]
            )
    except np.linalg.LinAlgError as exc:
        raise SldError("a part of the diagram has no connection to a source or to earth") from exc

    into = network.currents(voltages)
    into.update(network.held_currents(matrices, voltages, injections))
    for place, current in zip(unsymmetrical, currents, strict=True):
        into[place] = {0: current[None, :]}
    return SldInitialState(data, rows, voltages, into)
