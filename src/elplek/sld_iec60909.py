"""Elplek's IEC 60909 faults directly from a single-line diagram.

`sld_iec_network` turns the components of an ``.sld`` file into the data of
`solve_elplek_iec_fault`, and `solve_sld_iec_fault` calculates the fault at the
diagram's short circuit. What callers of that function have to find by hand
comes from the drawing here, with the rules of the Delphi source:

* The voltage level of a bus (``TVoltComp`` in ``nodes.pas``) belongs to all the
  buses that are connected without a transformer. It is the system voltage of
  a transformer on that level or, if that is not given, its rated one. Without
  a transformer it is the voltage of a feeder or a generator. With several,
  Elplek takes the first one it meets, and so does this. It warns when
  transformers differ by more than 0.5 %; here that is an error. Elplek says nothing when
  feeders and generators of one level differ; here a `SourceVoltageWarning` comes when they
  do by more than 1 %, and the result is still Elplek's. A fault at a bus without any level
  has no current, with a `NoVoltageLevelWarning`.
* An autotransformer and the ideal 1:1 Y-D transformer do not separate levels.
* A generator's neutral is isolated unless an earthing impedance is drawn exactly
  at its neutral point (``FindZg``).
* A voltmeter or an open ``breaker-2`` on the bus of a generator counts as
  another component, so that the generator and its transformer are no power
  station (``FindPowerStations``). Buses, current transformers and relays do not
  count.
* For a fault on the bus of a power station with an auxiliary transformer, `sld_station`
  finds whether it is drawn on the branch to that transformer. Elplek asks this for one
  generator after the other and keeps the last answer, so that the answer is no if the last
  generator of the diagram is elsewhere.
* A line with something connected to its middle has two sections.
* The current of a current transformer is what everything on its first side gives out,
  as far as other current transformers lead (``TComp.SumCurr``). The zero sequence
  charging current that Elplek adds to the ends of a line, but not to the network,
  counts there.
* Impedances, capacitors, isolating and sequence impedances connect buses of one level.
  Their ends may be at earth, except those of an isolating impedance.
* Lines with mutual impedances always have a node in their middle. Their ends and
  middles count as connected, so that all have the same voltage level.

The tap parameters are not used. Two settings of Elplek are not in the file and
are arguments: "IEC impedance correction" and the button "ideal transformer".
The option "3w trafo impedances checked" is
``SldDiagram.checked_three_winding_impedances``.

A terminating star carries no current in these faults (``Starmat``, ``Starzero``): Elplek
leaves it out, and so does the port, with a `TerminatingStarWarning`.

An "Open line fault" is closed (``OpenLineMat`` outside the open line fault): its ends are
one bus here. It still counts as another component on the bus of a generator, and a current
transformer beside it measures what passes it (``OpenLineres``). An end at earth is refused.

Unsymmetrical loads and current drains are refused.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, fields, replace
from functools import partial

from .elplek_iec60909 import (
    _LOAD_CONDUCTANCE,
    ElplekIecFault,
    IecAutotransformer,
    IecCapacitor,
    IecCoupledLines,
    IecFeeder,
    IecGenerator,
    IecIdealTransformer,
    IecImpedance,
    IecInductionMotor,
    IecLine,
    IecPassive,
    IecSequenceImpedance,
    IecSynchronousMotor,
    IecThreeWindingTransformer,
    IecTransformer,
    _equipment,
    phase_lags,
    solve_elplek_iec_fault,
)
from .relative_phases import relative_clocks
from .sequence import FaultType
from .sld import (
    DrawingOrderWarning,
    SldComponent,
    SldDiagram,
    SldError,
    _current_transformer_side,
    _warn_of_wye_tertiaries,
    _warn_reversed_secondary,
    connect_sld,
)
from .sld_load_flow import (
    _ISOLATING,
    _MUTUAL,
    _autotransformer,
    _capacitor_admittance,
    _clock,
    _coupled_lines,
    _earthing,
    _ideal_transformer,
    _line_impedance,
    _line_parts,
    _line_susceptance,
    _parallel,
    _system_voltage,
    _terminal_nodes,
    _three_winding,
    _value,
)
from .sld_load_flow import _TERMINALS as _LOAD_FLOW_TERMINALS
from .sld_station import fault_at_auxiliary
from .sld_summing import SUMMING_TRANSFORMER, summed_currents
from .symmetrical_components import PhaseCurrents

_CONNECTIONS = {
    "Transformator": "Y-Y",
    "Transformator Y D": "Y-D",
    "Transformator D Y": "D-Y",
    "Transformator D D": "D-D",
}
_THREE_WINDING = "Three-winding transformer"
_LINE = "Transmission line/km"
_INDUCTION_MOTOR = "Asynchronous Motor or Generator"
_IDEAL = "Ideal 1:1 YD transformer"
_SMALLEST_MOTOR_REACTANCE = 0.001  # ohm, X" of a synchronous motor in `SMotmat`
_NO_POWER = 1000.0  # VA; new components have 1 VA
_FACTOR_DEVIATION = 0.1  # of KT, from which on it is told
_EARTHED = ("Impedance", "Capacitor", "Sequence Impedance")  # may have an end at earth
_MEASURING = ("Current Transformer", "Sum Current Transformer", SUMMING_TRANSFORMER)
_GROUND_CURRENT = "Ground current trafo"
_TERMINALS = {
    **dict.fromkeys(_CONNECTIONS, 2),
    _THREE_WINDING: 3,
    "Autotrafo": 3,
    _IDEAL: 2,
    _LINE: 2,
    **dict.fromkeys((*_EARTHED, _ISOLATING), 2),
    _MUTUAL: 0,  # three for each line
    **dict.fromkeys(("Feeder", "Generator", "Load", _INDUCTION_MOTOR, "Synch.Motor"), 1),
}
_NOT_PORTED = (
    "Unsymmetrical load",
    "Load (current drain)",
)
_STAR = "Terminating Star"
_OPEN_LINE = "Open line fault"


class TerminatingStarWarning(UserWarning):
    """Elplek leaves out the current of a terminating star.

    It does so in a current transformer of a load flow and of a dynamic fault, and in IEC 60909
    faults.
    """


def _warn_star_left_out(label: str) -> None:
    warnings.warn(
        f"{label} shows a current without that of the terminating star on its first side, as in "
        "Elplek",
        TerminatingStarWarning,
        stacklevel=5,
    )

class SourceVoltageWarning(UserWarning):
    """Feeders and generators of one voltage level have different voltages.

    Elplek takes all buses that are connected without a transformer for one level, the lines
    of a "Mutual impedance" included, and calculates a fault on any of them with one voltage.
    """


class NoVoltageLevelWarning(UserWarning):
    """No transformer, feeder or generator gives the faulted bus a voltage level.

    Elplek calculates with 0 V, so that a fault there has no current, whatever motors are at
    the bus. That is not the current of a real fault.
    """


_INCONSISTENT = 0.005  # `TVoltComp.Trafo`
_INCONSISTENT_SOURCES = 0.01  # commented out in `TVoltComp.Source`
_SMALLEST_FEEDER_RESISTANCE = 1e-4  # `Feedzero`


@dataclass(frozen=True)
class SldIecNetwork:
    """The arguments of `solve_elplek_iec_fault` for a diagram.

    Buses have the node numbers of `connect_sld`. ``places`` has, for the fields
    of components, their places in ``diagram.components``; a line with two
    sections occurs twice. "fault" is the place of the component at the fault.
    """

    diagram: SldDiagram
    places: dict[str, tuple[int, ...]]
    fault_bus_id: int
    system_voltage: float
    feeders: tuple[IecFeeder, ...]
    generators: tuple[IecGenerator, ...]
    transformers: tuple[IecTransformer, ...]
    motors: tuple[IecInductionMotor, ...]
    lines: tuple[IecLine, ...]
    load_buses: tuple[int, ...]
    synchronous_motors: tuple[IecSynchronousMotor, ...]
    three_winding_transformers: tuple[IecThreeWindingTransformer, ...]
    autotransformers: tuple[IecAutotransformer, ...]
    ideal_units: tuple[IecIdealTransformer, ...]
    coupled_lines: tuple[IecCoupledLines, ...]
    other_buses: tuple[int, ...]
    impedances: tuple[IecPassive, ...]
    fault_at_auxiliary: bool = False
    bus_clocks: dict[int, int] = field(default_factory=dict)

    def _arguments(self) -> dict:
        return {
            one.name: getattr(self, one.name)
            for one in fields(self)
            if one.name not in ("diagram", "places")
        }

    def solve(
        self,
        fault_type: FaultType = "three_phase",
        *,
        impedance_correction: bool = True,
        ideal_transformers: bool = False,
    ) -> ElplekIecFault:
        try:
            return solve_elplek_iec_fault(
                **self._arguments(),
                fault_type=fault_type,
                impedance_correction=impedance_correction,
                ideal_transformers=ideal_transformers,
            )
        except ValueError as exc:
            if str(exc).startswith("Unknown fault bus"):
                raise SldError("nothing in use is connected to the fault") from exc
            raise


@dataclass(frozen=True)
class SldIecFault:
    """A fault of a diagram. ``solution`` has the currents at the fault."""

    data: SldIecNetwork
    solution: ElplekIecFault
    fault_type: FaultType = "three_phase"

    def __getitem__(self, label: str | int) -> tuple[PhaseCurrents, ...]:
        """The initial phase currents of a component, by its label or, as labels may
        repeat, by its place in the diagram.

        Feeders, generators and motors have one entry, the current into their
        bus. Lines, impedances and capacitors have two, into the first end and out of
        the second; at its first end an isolating impedance has none. A
        mutual impedance has these two for each of its lines. Transformers have one
        for each side, into its bus. A current transformer, also one for the sum,
        has one, from its first terminal to its second one. A summing current transformer
        has its weighted sum.
        """
        diagram = self.data.diagram
        component = diagram.components[label] if isinstance(label, int) else diagram.find(label)
        if component.kind in _MEASURING and component.in_use:
            place = next(i for i, c in enumerate(self.data.diagram.components) if c is component)
            return (self._measured(place),)
        currents = {
            "feeders": self.solution.feeder_currents,
            "generators": self.solution.generator_currents,
            "motors": self.solution.motor_currents,
            "synchronous_motors": self.solution.synchronous_motor_currents,
        }
        components = self.data.diagram.components
        for name, values in currents.items():
            for place, value in zip(self.data.places[name], values, strict=True):
                if components[place] is component:
                    return (value,)
        for place, group in zip(
            self.data.places["coupled_lines"], self.solution.coupled_line_currents, strict=True
        ):
            if components[place] is component:
                return tuple(current for ends in group for current in ends)
        for place, ends in zip(
            self.data.places["impedances"], self.solution.impedance_currents, strict=True
        ):
            if components[place] is component:
                return ends
        for name, units in self._transformer_currents().items():
            for place, unit in zip(self.data.places[name], units, strict=True):
                if components[place] is component:
                    return unit
        sections = [
            value
            for place, value in zip(
                self.data.places["lines"], self.solution.line_currents, strict=True
            )
            if components[place] is component
        ]
        if sections:
            return sections[0][0], sections[-1][1]
        raise KeyError(f"{component.kind} {label} has no result")

    def _transformer_currents(self) -> dict[str, tuple[tuple[PhaseCurrents, ...], ...]]:
        return {
            "transformers": self.solution.transformer_currents,
            "three_winding_transformers": self.solution.three_winding_currents,
            "autotransformers": self.solution.autotransformer_currents,
            "ideal_units": self.solution.ideal_unit_currents,
        }

    def _measured(self, place: int) -> PhaseCurrents:
        """What the current transformer at this place measures, maybe a weighted sum."""
        diagram = self.data.diagram
        if diagram.components[place].kind != SUMMING_TRANSFORMER:
            return self._through(place)
        added = [
            [factor * current for current in self._through(other)]
            for other, factor in summed_currents(diagram, place)
        ]
        a, b, c = (sum(phase) for phase in zip(*added, strict=True))
        return a, b, c

    def _through(self, place: int) -> PhaseCurrents:
        """The current through the current transformer at this place."""
        components = self.data.diagram.components
        nodes, side = _current_transformer_side(self.data.diagram, place)
        side = _across_open_lines(self.data.diagram, nodes, side)
        solution, places = self.solution, self.data.places
        # what every component gives out at its nodes
        flows: list[tuple[int | None, int, PhaseCurrents]] = [
            (nodes[places["fault"][0]][0], -1, solution.fault.phase_currents)
        ]
        groups = {
            "feeders": [(value,) for value in solution.feeder_currents],
            "generators": [(value,) for value in solution.generator_currents],
            "motors": [(value,) for value in solution.motor_currents],
            "synchronous_motors": [(value,) for value in solution.synchronous_motor_currents],
            **self._transformer_currents(),
        }
        for name, units in groups.items():
            for other, unit in zip(places[name], units, strict=True):
                # a transformer may have internal nodes after its terminals
                flows += [(node, 1, value) for node, value in zip(nodes[other], unit, strict=False)]
                if name == "autotransformers" and nodes[other][1] in side:
                    # `AutoTrafoRes` reverses the secondary current
                    _warn_reversed_secondary(components[place].label)
                    flows.append((nodes[other][1], -2, unit[1]))
        if self.fault_type in ("single_line_to_ground", "double_line_to_ground_ab"):
            given = dict(zip(places["generators"], solution.generator_currents, strict=True))
            found = _ground_current_transformers(self.data.diagram, nodes, places["generators"])
            flows += [(nodes[other][0], 1, given[host]) for other, host in found.items()]
        for other, bus in zip(places["load_buses"], self.data.load_buses, strict=True):
            # the small conductance in place of a load, which has no zero sequence
            changes = solution.voltage_changes[bus]
            zero = sum(changes) / 3
            a, b, c = (-_LOAD_CONDUCTANCE * (change - zero) for change in changes)
            flows.append((nodes[other][0], 1, (a, b, c)))
        for other, (into, out) in zip(
            places["impedances"], solution.impedance_currents, strict=True
        ):
            flows += [(nodes[other][0], -1, into), (nodes[other][1], 1, out)]
        seen: set[int] = set()
        for other, ends in zip(places["lines"], solution.line_currents, strict=True):
            sending, receiving = ends
            first, second, *middle = nodes[other]
            if middle:
                first, second = (middle[0], second) if other in seen else (first, middle[0])
            seen.add(other)
            flows += [(first, -1, sending), (second, 1, receiving)]
        for other, group, middles in zip(
            places["coupled_lines"],
            solution.coupled_line_currents,
            solution.coupled_middle_currents,
            strict=True,
        ):
            own = iter(_terminal_nodes(components[other], nodes[other]))
            for (sending, receiving), middle_current in zip(group, middles, strict=True):
                flows += [(next(own), -1, sending), (next(own), 1, receiving)]
                flows.append((next(own), 1, middle_current))
        a, b, c = (
            sum((sign * value[phase] for node, sign, value in flows if node in side), 0j)
            for phase in range(3)
        )
        return a, b, c


def _ground_current_transformers(
    diagram: SldDiagram,
    nodes: Sequence[Sequence[int | None]],
    hosts: Sequence[int],
) -> dict[int, int]:
    """The generator or star whose earthing each "Ground current trafo" is at, by place.

    ``FindGrCurrT`` gives an earthing impedance the first one in the drawing whose second
    point is on its node; ``grCTres`` gives it the current of the generator or terminating
    star in each sequence, given out at its first point. The link is made when the zero
    sequence of the host is built (``Generzero``, ``Starzero``), in the order of the
    drawing, so that a later host takes the wire from an earlier one.
    """
    components = diagram.components
    found: dict[int, int] = {}
    for host in sorted(hosts):
        neutral = components[host].points[2]
        earthing = next(
            (
                place
                for place, c in enumerate(components)
                if c.in_use and c.kind == "Grounding Impedance" and c.points[0] == neutral
            ),
            None,
        )
        if earthing is None:
            continue
        node = nodes[earthing][0]
        place = next(
            (
                place
                for place, c in enumerate(components)
                if c.in_use and c.kind == _GROUND_CURRENT and nodes[place][1] == node
            ),
            None,
        )
        if place is not None:
            found[place] = host
    return found


def _close_open_lines(
    diagram: SldDiagram, nodes: tuple[tuple[int | None, ...], ...]
) -> tuple[tuple[int | None, ...], ...]:
    """The nodes with both ends of every open line in use joined into one."""
    joined: dict[int, int] = {}

    def root(node: int) -> int:
        while node in joined:
            node = joined[node]
        return node

    for component, own in zip(diagram.components, nodes, strict=True):
        if component.kind != _OPEN_LINE or not component.in_use:
            continue
        if not all(own[:2]):
            raise NotImplementedError(
                f"{component.kind} {component.label} with an end at earth is not ported"
            )
        first, second = sorted(root(int(node or 0)) for node in own[:2])
        if first != second:
            joined[second] = first
    return tuple(
        tuple(node if node is None else root(node) for node in own) for own in nodes
    )


def _across_open_lines(
    diagram: SldDiagram, nodes: Sequence[Sequence[int | None]], side: set[int | None]
) -> set[int | None]:
    """The side of a current transformer with what the open lines in use pass to it."""
    ends = [
        set(own[:2])
        for component, own in zip(diagram.components, nodes, strict=True)
        if component.kind == _OPEN_LINE and component.in_use
    ]
    side = set(side)
    while True:
        reached = {node for pair in ends if side & pair for node in pair}
        if reached <= side:
            return side
        side |= reached


def _feeder(component: SldComponent, bus: int) -> IecFeeder:
    """A feeder may have no impedance: a voltage source, as in ``Feedmat``."""
    impedance = complex(max(_value(component, "R1"), 0.0), max(_value(component, "X1"), 0.0))
    negative = complex(_value(component, "R2"), _value(component, "X2"))
    zero = complex(max(_value(component, "R0"), 0.0), max(_value(component, "X0"), 0.0))
    return IecFeeder(
        bus,
        _value(component, "Vpp"),
        impedance,
        negative,
        zero or complex(_SMALLEST_FEEDER_RESISTANCE),
        _earthing(component, "Rg", "Xg"),
    )


def _generator(component: SldComponent, bus: int, earthing: SldComponent | None) -> IecGenerator:
    """`GenCorPar`, `GeneratNeg2` and `Generzero`."""
    subtransient = _value(component, 'X"')
    negative = _value(component, "X2")
    return IecGenerator(
        bus,
        nominal_voltage=_value(component, "Vn"),
        nominal_power=max(_value(component, "VAn"), 1.0),
        power_factor=_value(component, "pf"),
        resistance=max(_value(component, "Rs"), 0.0),
        subtransient_reactance=subtransient,
        negative_reactance=negative if negative >= 0 else subtransient,
        zero_reactance=_value(component, "X0"),
        neutral=None if earthing is None else _earthing(earthing, "R", "X"),
        system_voltage=_system_voltage(component, "Vs"),
        parallel=max(_value(component, "paral"), 1.0),
    )


def _transformer(component: SldComponent, buses: tuple[int, int]) -> IecTransformer:
    connection = _CONNECTIONS[component.kind]
    primary, secondary = connection.split("-")
    no_load_current = _value(component, "Io1")
    if no_load_current == 0:
        raise ValueError("the no-load current is zero")
    zero = 0j
    if connection != "D-D":
        zero = complex(_value(component, "R0"), _value(component, "X0"))
    return IecTransformer(
        *buses,
        _value(component, "V1"),
        _value(component, "V2"),
        impedance=complex(max(_value(component, "R"), 0.0), _value(component, "X")),
        zero=zero,
        nominal_power=max(_value(component, "VAn"), 1.0),
        no_load_current=no_load_current,
        neutral=_earthing(component, "Rg1", "Xg1") if primary == "Y" else 0j,
        clock=_clock(component) if primary != secondary else 1,
        from_system_voltage=_system_voltage(component, "Vs1"),
        to_system_voltage=_system_voltage(component, "Vs2"),
        connection=connection,
        to_neutral=_earthing(component, "Rg2", "Xg2") if secondary == "Y" else 0j,
        parallel=_parallel(component, "parall"),
    )


def _induction_motor(component: SldComponent, bus: int) -> IecInductionMotor:
    """`AsMotPar` warns of these values and takes others."""
    efficiency, power_factor = _value(component, "eff"), _value(component, "pf")
    if not 0.699 <= efficiency < 1 - _value(component, "sn"):
        raise ValueError(f"Elplek does not accept the efficiency {efficiency:g}")
    if not 0.4 <= power_factor <= 0.995:
        raise ValueError(f"Elplek does not accept the power factor {power_factor:g}")
    if _value(component, "IsIn") <= 1.2:
        raise ValueError("Elplek does not accept a starting current of 1.2 In or less")
    return IecInductionMotor(
        bus,
        nominal_voltage=_value(component, "Vn"),
        nominal_power=_value(component, "Pn"),
        power_factor=power_factor,
        efficiency=efficiency,
        starting_current_ratio=_value(component, "IsIn"),
        pole_pairs=max(_value(component, "m"), 1.0),
    )


def _quadrature_subtransient(component: SldComponent, subtransient: float) -> float:
    """Xq" of a synchronous motor with this X", by `ReadSMotReact` and `ReadSMotqPar`, which
    replace reactances out of order."""
    transient = _value(component, "X'")
    if transient <= subtransient:
        transient = 1.5 * subtransient
    steady = _value(component, "Xd")
    if steady <= transient:
        steady = 1.5 * transient
    quadrature = steady
    for name in ("Xq'", 'Xq"'):
        value = _value(component, name)
        quadrature = value if 0 < value < quadrature else 0.5 * quadrature
    return quadrature


def _synchronous_motor(component: SldComponent, bus: int, level: float) -> IecSynchronousMotor:
    """`SMotmat` and `SMotNeg2`."""
    subtransient = _value(component, 'X"')
    if subtransient < _SMALLEST_MOTOR_REACTANCE:
        raise ValueError(
            f"Elplek does not accept an X\" below {_SMALLEST_MOTOR_REACTANCE:g} ohm"
        )
    return IecSynchronousMotor(
        bus,
        nominal_voltage=_value(component, "Vn"),
        nominal_power=max(_value(component, "VAn"), 1.0),
        resistance=_value(component, "Rs"),
        subtransient_reactance=subtransient,
        quadrature_subtransient_reactance=_quadrature_subtransient(component, subtransient),
        system_voltage=level,
    )


def _passive(component: SldComponent, buses: tuple[int, int], frequency: float) -> IecPassive:
    if component.kind == "Capacitor":
        return IecCapacitor(*buses, _capacitor_admittance(component, frequency))
    if component.kind == "Sequence Impedance":
        return IecSequenceImpedance(
            *buses,
            *(complex(_value(component, f"R{n}"), _value(component, f"X{n}")) for n in (1, 2, 0)),
        )
    impedance = complex(_value(component, "R"), _value(component, "X"))
    return IecImpedance(*buses, impedance, isolating=component.kind == _ISOLATING)


def _line_sections(component: SldComponent, nodes: Sequence[int]) -> list[IecLine]:
    impedance = _line_impedance(component, "R", "X")
    zero = _line_impedance(component, "R0", "X0")
    susceptance = _line_susceptance(component)
    return [
        IecLine(start, end, impedance * part, zero * part, susceptance * part)
        for start, end, part in _line_parts(component, nodes)
    ]


def _with_open_breakers(
    components: Sequence[SldComponent],
    nodes: Sequence[Sequence[int | None]],
    buses: dict[int, tuple[int, ...]],
) -> dict[int, tuple[int, ...]]:
    """``buses`` and the ends of the open breakers, in the order of the file.

    ``ConnectionsOfNodes`` and ``DetermineRelativePhase`` (``nodes.pas``) go through all
    components that are not wires, and an open breaker is none: the buses behind it have the
    voltage level and the phase before it.
    """
    breakers = {
        place: tuple(int(node or 0) for node in nodes[place])
        for place, component in enumerate(components)
        if component.in_use
        and component.kind in ("Breaker", "breaker-2")
        and component.status in ("Breaker", "open")
    }
    return dict(sorted((buses | breakers).items()))


def _level(
    bus: int,
    components: Sequence[SldComponent],
    buses: dict[int, tuple[int, ...]],
    *,
    nominal: bool = False,
    unknown: float | None = None,
) -> float:
    """The system voltage level of a bus, in the order of ``ConnectionsOfNodes``.

    ``nominal`` gives the level by the rated voltages instead of the system voltages.
    ``unknown`` is the level of a bus without a transformer or source; without it that is
    an error. Open breakers in ``buses`` connect, as in Elplek.
    """

    def is_transformer(place: int) -> bool:
        return components[place].kind in (*_CONNECTIONS, _THREE_WINDING)

    # earth does not connect
    buses = {place: tuple(node for node in nodes if node) for place, nodes in buses.items()}
    group = {bus}
    while True:
        joined = {
            node
            for place, nodes in buses.items()
            if not is_transformer(place) and group & set(nodes)
            for node in nodes
        }
        if joined <= group:
            break
        group |= joined

    # From the lowest node on, Elplek scans nodes upwards as they become known.
    transformers: list[tuple[str, float]] = []
    sources: list[tuple[str, float]] = []
    known, scanned = {min(group)}, set()
    while known - scanned:
        for node in sorted(group):
            if node not in known or node in scanned:
                continue
            scanned.add(node)
            for place, nodes in buses.items():
                if node not in nodes:
                    continue
                component = components[place]
                if is_transformer(place):
                    side = nodes.index(node) + 1
                    given = 0.0 if nominal else _value(component, f"Vs{side}")
                    voltage = given if given > 0 else _value(component, f"V{side}")
                    transformers.append((component.label, voltage))
                    continue
                if component.kind == "Feeder":
                    sources.append((component.label, _value(component, "Vpp")))
                elif component.kind == "Generator":
                    given = 0.0 if nominal else _value(component, "Vs")
                    voltage = given if given > 0 else _value(component, "Vn")
                    sources.append((component.label, voltage))
                known |= set(nodes)
    for label, voltage in () if nominal else transformers:
        first_label, first = transformers[0]
        if abs(first - voltage) > _INCONSISTENT * abs(first):
            raise SldError(
                f"transformers {first_label} and {label} give the same bus the system "
                f"voltages {first:g} V and {voltage:g} V"
            )
    if not transformers and not sources and unknown is not None:
        return unknown
    if not transformers and not sources:
        raise SldError(f"nothing gives node {bus} a system voltage")
    chosen = (transformers or sources)[0][1]
    for label, voltage in () if nominal else sources:
        first_label, first = sources[0]
        if abs(first - voltage) > _INCONSISTENT_SOURCES * abs(first):
            warnings.warn(
                f"{first_label} ({first:g} V) and {label} ({voltage:g} V) are on one voltage "
                f"level; like Elplek, the calculation uses {chosen:g} V for all of it",
                SourceVoltageWarning,
                stacklevel=3,
            )
            break
    return chosen


def _fault_bus(
    diagram: SldDiagram, nodes: Sequence[Sequence[int | None]], fault_at: str | int | None
) -> tuple[int, int]:
    """The bus of the fault and the place of the component that marks it."""
    components = diagram.components
    if fault_at is None:
        places = [i for i, c in enumerate(components) if c.kind == "Short Circuit" and c.in_use]
        if len(places) != 1:
            raise SldError(f"the diagram has {len(places)} short circuits in use, not one")
        place = places[0]
        found = {nodes[place][0]}
    else:
        if isinstance(fault_at, int):
            place, component = fault_at, components[fault_at]
        else:
            component = diagram.find(fault_at)
            place = next(i for i, c in enumerate(components) if c is component)
        if component.kind in _LOAD_FLOW_TERMINALS:
            found = set(_terminal_nodes(component, nodes[place]))
        else:
            found = set(nodes[place][: 2 if component.kind == "bus" else 1])
    if len(found) != 1:
        raise SldError(f"{fault_at} is connected to more than one bus")
    bus = found.pop()
    if not bus:
        raise SldError("the fault is not at a bus")
    return bus, place


def _at_auxiliary(data: SldIecNetwork, nodes: Sequence[Sequence[int | None]]) -> bool:
    """``short_aux`` of ``FindPowerStations``.

    Elplek goes through the generators in the order of the diagram, those of a power station
    at once, and every step replaces the answer of the one before. Only the last one counts,
    so a `DrawingOrderWarning` tells of a yes that is lost.
    """
    arguments = data._arguments()
    for name in ("fault_bus_id", "system_voltage", "fault_at_auxiliary"):
        del arguments[name]
    equipment = _equipment(**arguments)
    stations = {bus: (unit, members) for bus, unit, members in equipment.power_stations()}
    buses = [item.bus_id for item in data.generators]
    bus = data.fault_bus_id
    if bus not in stations or not equipment.has_auxiliary(bus):
        return False
    last = [
        i for i, other in enumerate(buses) if other not in stations or other not in buses[:i]
    ][-1]
    position, members = stations[bus]
    unit = data.places["transformers"][position]
    transformers = data.places["transformers"] + data.places["three_winding_transformers"]
    found = fault_at_auxiliary(
        data.diagram,
        nodes,
        bus,
        data.places["fault"][0],
        [data.places["generators"][i] for i in members],
        unit,
        [
            place
            for place in transformers
            if place != unit
            and bus in _terminal_nodes(data.diagram.components[place], nodes[place])
        ],
    )
    if found and buses[last] != bus:
        label = data.diagram.components[data.places["generators"][last]].label
        warnings.warn(
            f"{label}: this generator comes last in the file and is not at the power station with "
            "the fault; because of that, like Elplek, the calculation does not take the fault as "
            "one on the branch to an auxiliary transformer",
            DrawingOrderWarning,
            stacklevel=3,
        )
        return False
    return found


def sld_iec_network(
    diagram: SldDiagram, *, fault_at: str | int | None = None
) -> SldIecNetwork:
    """Build the data of an IEC 60909 fault from a diagram.

    The fault is at the diagram's only short circuit in use. ``fault_at`` puts
    it on the bus of the component with that label instead, as if the short
    circuit were drawn there, or of the component at that place in
    ``diagram.components``.
    """
    nodes = _close_open_lines(diagram, connect_sld(diagram))
    components = diagram.components
    buses: dict[int, tuple[int, ...]] = {}
    others: list[int] = []
    earthings: dict[tuple[int, int], SldComponent] = {}
    for place, component in enumerate(components):
        if not component.in_use:
            continue
        if component.kind in _NOT_PORTED:
            raise NotImplementedError(f"{component.kind} {component.label} is not ported")
        if component.kind == _STAR:
            warnings.warn(
                "Elplek leaves out the terminating star in IEC 60909 faults",
                TerminatingStarWarning,
                stacklevel=2,
            )
        if component.kind == "Grounding Impedance":
            earthings.setdefault(component.points[0], component)
        if component.kind in ("Voltmeter", _OPEN_LINE) or component.status == "open":
            others.extend(node for node in nodes[place] if node)
        if component.kind not in _TERMINALS:
            continue
        # a line may have a third node, in its middle
        own = nodes[place] if component.kind == _LINE else _terminal_nodes(component, nodes[place])
        terminals = tuple(int(node or 0) for node in own)
        if component.kind in _EARTHED and not any(terminals):
            continue  # from earth to earth
        if 0 in terminals and component.kind not in _EARTHED:
            raise SldError(f"{component.kind} {component.label} has an earthed terminal")
        buses[place] = terminals

    fault_bus, fault_place = _fault_bus(diagram, nodes, fault_at)
    places: dict[str, tuple[int, ...]] = {"fault": (fault_place,)}

    def build(name: str, make: Callable, *kinds: str) -> tuple:
        """All components of these kinds; ``make`` gives one or, for lines, several."""
        found, origin = [], []
        for place, terminals in buses.items():
            component = components[place]
            if component.kind not in kinds:
                continue
            single = _TERMINALS[component.kind] == 1
            try:
                made = make(component, terminals[0] if single else terminals)
            except SldError:
                raise
            except ValueError as exc:
                raise SldError(f"{component.kind} {component.label}: {exc}") from exc
            items = made if isinstance(made, list) else [made]
            found += items
            origin += [place] * len(items)
        places[name] = tuple(origin)
        return tuple(found)

    levels = _with_open_breakers(components, nodes, buses)
    level = partial(_level, components=components, buses=levels)
    system_voltage = level(fault_bus, unknown=0.0)
    if system_voltage == 0:
        warnings.warn(
            "nothing gives the faulted bus a system voltage; like Elplek, the calculation "
            "uses 0 V, which gives no current",
            NoVoltageLevelWarning,
            stacklevel=2,
        )
    _warn_of_wye_tertiaries(diagram)
    data = SldIecNetwork(
        diagram=diagram,
        places=places,
        fault_bus_id=fault_bus,
        system_voltage=system_voltage,
        feeders=build("feeders", _feeder, "Feeder"),
        generators=build(
            "generators",
            lambda component, bus: _generator(component, bus, earthings.get(component.points[2])),
            "Generator",
        ),
        transformers=build("transformers", _transformer, *_CONNECTIONS),
        motors=build("motors", _induction_motor, _INDUCTION_MOTOR),
        lines=build("lines", _line_sections, _LINE),
        load_buses=build("load_buses", lambda _, bus: bus, "Load"),
        synchronous_motors=build(
            "synchronous_motors",
            # ``SMotmat`` takes 1 V when nothing gives a level
            lambda component, bus: _synchronous_motor(component, bus, level(bus, unknown=1.0)),
            "Synch.Motor",
        ),
        three_winding_transformers=build(
            "three_winding_transformers",
            lambda component, terminals: _three_winding(
                component, terminals, diagram.checked_three_winding_impedances
            ),
            _THREE_WINDING,
        ),
        autotransformers=build("autotransformers", _autotransformer, "Autotrafo"),
        ideal_units=build("ideal_units", _ideal_transformer, _IDEAL),
        coupled_lines=build("coupled_lines", _coupled_lines, _MUTUAL),
        other_buses=tuple(others),
        impedances=build(
            "impedances",
            partial(_passive, frequency=diagram.frequency),
            *_EARTHED,
            _ISOLATING,
        ),
    )
    units = [
        *zip(places["transformers"], data.transformers),
        *zip(places["three_winding_transformers"], data.three_winding_transformers),
    ]
    lags = {place: phase_lags(item) for place, item in sorted(units, key=lambda unit: unit[0])}
    data = replace(data, bus_clocks=relative_clocks(levels, lags))
    return replace(data, fault_at_auxiliary=_at_auxiliary(data, nodes))


def warn_of_three_winding_factors(diagram: SldDiagram) -> None:
    """Tell of factors KT that are far from those of IEC 60909-0.

    Elplek divides X12 (X1), X13 (X3) and X23 (X2) by V1^2/VA. The standard takes the smaller
    rated power of the two windings, and X23 at the voltage of side 2.
    """
    for component in diagram.components:
        if component.kind != _THREE_WINDING or not component.in_use:
            continue
        v1, v2, power = (_value(component, name) for name in ("V1", "V2", "VA"))
        if min(v1, v2) <= 0 or power <= _NO_POWER:
            continue
        second, third = (
            given if given > _NO_POWER else power  # a power that is not given
            for given in (_value(component, "VAs"), _value(component, "VAt"))
        )
        for name, base in (
            ("X1", v1**2 / min(power, second)),
            ("X3", v1**2 / min(power, third)),
            ("X2", v2**2 / min(second, third)),
        ):  # fmt: skip
            reactance = _value(component, name)
            if reactance <= 0:
                continue
            ratio = (1 + 0.6 * reactance / base) / (1 + 0.6 * reactance * power / v1**2)
            if abs(ratio - 1) <= _FACTOR_DEVIATION:
                continue
            side = "smaller" if ratio < 1 else "larger"
            warnings.warn(
                f"{component.label}: the factor KT of {name} is {100 * abs(ratio - 1):.0f} % "
                f"{side} than in IEC 60909, because Elplek calculates it with VA and V1",
                stacklevel=3,
            )


def solve_sld_iec_fault(
    diagram: SldDiagram,
    fault_type: FaultType = "three_phase",
    *,
    fault_at: str | None = None,
    impedance_correction: bool = True,
    ideal_transformers: bool = False,
) -> SldIecFault:
    """Calculate an IEC 60909 fault of a diagram as Elplek does.

    ``fault_at`` is described at `sld_iec_network` and the other arguments at
    `solve_elplek_iec_fault`.
    """
    if impedance_correction and not ideal_transformers:
        warn_of_three_winding_factors(diagram)
    data = sld_iec_network(diagram, fault_at=fault_at)
    return SldIecFault(
        data,
        data.solve(
            fault_type,
            impedance_correction=impedance_correction,
            ideal_transformers=ideal_transformers,
        ),
        fault_type,
    )
