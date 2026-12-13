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
  transformers differ by more than 0.5 %; here that is an error.
* An autotransformer and the ideal 1:1 Y-D transformer do not separate levels.
* A generator's neutral is isolated unless an earthing impedance is drawn exactly
  at its neutral point (``FindZg``).
* A voltmeter or an open ``breaker-2`` on the bus of a generator counts as
  another component, so that the generator and its transformer are no power
  station (``FindPowerStations``). Buses, current transformers and relays do not
  count.
* A line with something connected to its middle has two sections.

The tap parameters are not used. Two settings of Elplek are not in the file and
are arguments: "IEC impedance correction" and the button "ideal transformer".
The option "3w trafo impedances checked" is taken as off.

Impedances, capacitors, isolating and sequence impedances, unsymmetrical loads,
current drains, terminating stars, open-line faults and mutual impedances are
refused.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, fields
from functools import partial

from .elplek_iec60909 import (
    ElplekIecFault,
    IecAutotransformer,
    IecFeeder,
    IecGenerator,
    IecIdealTransformer,
    IecInductionMotor,
    IecLine,
    IecSynchronousMotor,
    IecThreeWindingTransformer,
    IecTransformer,
    solve_elplek_iec_fault,
)
from .sequence import FaultType
from .sld import SldComponent, SldDiagram, SldError, connect_sld
from .sld_load_flow import (
    _clock,
    _line_impedance,
    _line_parts,
    _line_susceptance,
    _parallel,
    _value,
)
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
_TERMINALS = {
    **dict.fromkeys(_CONNECTIONS, 2),
    _THREE_WINDING: 3,
    "Autotrafo": 3,
    _IDEAL: 2,
    _LINE: 2,
    **dict.fromkeys(("Feeder", "Generator", "Load", _INDUCTION_MOTOR, "Synch.Motor"), 1),
}
_NOT_PORTED = (
    "Impedance",
    "Capacitor",
    "Isolating impedance",
    "Sequence Impedance",
    "Unsymmetrical load",
    "Load (current drain)",
    "Terminating Star",
    "Open line fault",
)
_INCONSISTENT = 0.005  # `TVoltComp.Trafo`
_SMALLEST_FEEDER_RESISTANCE = 1e-4  # `Feedzero`


@dataclass(frozen=True)
class SldIecNetwork:
    """The arguments of `solve_elplek_iec_fault` for a diagram.

    Buses have the node numbers of `connect_sld`. ``places`` has, for the fields
    of components, their places in ``diagram.components``; a line with two
    sections occurs twice.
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
    other_buses: tuple[int, ...]

    def solve(
        self,
        fault_type: FaultType = "three_phase",
        *,
        impedance_correction: bool = True,
        ideal_transformers: bool = False,
    ) -> ElplekIecFault:
        data = {
            field.name: getattr(self, field.name)
            for field in fields(self)
            if field.name not in ("diagram", "places")
        }
        return solve_elplek_iec_fault(
            **data,
            fault_type=fault_type,
            impedance_correction=impedance_correction,
            ideal_transformers=ideal_transformers,
        )


@dataclass(frozen=True)
class SldIecFault:
    """A fault of a diagram. ``solution`` has the currents at the fault."""

    data: SldIecNetwork
    solution: ElplekIecFault

    def __getitem__(self, label: str) -> tuple[PhaseCurrents, ...]:
        """The initial phase currents of a component, by its label.

        Feeders, generators and motors have one entry, the current into their
        bus. Lines have two, into the first end and out of the second. The
        currents of transformers are not calculated.
        """
        component = self.data.diagram.find(label)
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


def _earthing(component: SldComponent, resistance: str, reactance: str) -> complex:
    """Elplek takes a negative reactance, a capacitor, but no negative resistance."""
    return complex(max(_value(component, resistance), 0.0), _value(component, reactance))


def _system_voltage(component: SldComponent, name: str) -> float | None:
    value = _value(component, name)
    return value if value >= 1 else None


def _feeder(component: SldComponent, bus: int) -> IecFeeder:
    impedance = complex(max(_value(component, "R1"), 0.0), max(_value(component, "X1"), 0.0))
    negative = complex(_value(component, "R2"), _value(component, "X2"))
    zero = complex(max(_value(component, "R0"), 0.0), max(_value(component, "X0"), 0.0))
    if impedance == 0 or negative == 0:
        raise ValueError("a feeder without impedance is not ported")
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
    if no_load_current <= 0:
        raise ValueError("a no-load current Io1 that is not positive is not ported")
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


def _three_winding(
    component: SldComponent, buses: tuple[int, int, int]
) -> IecThreeWindingTransformer:
    """X1, X3 and X2 of the file are the reactances 1-2, 1-3 and 2-3."""
    kind = _value(component, "type")
    if kind not in (1, 2):
        raise ValueError(f"unknown type {kind:g}")
    ratios = (_value(component, name) for name in ("Z0_12", "Z0_13", "Z0_23"))
    neutrals = [_earthing(component, f"R{n}g", f"X{n}g") for n in (1, 2, 3)]
    if kind == 2:
        neutrals[2] = 0j
    return IecThreeWindingTransformer(
        buses=buses,
        voltages=tuple(_value(component, name) for name in ("V1", "V2", "V3")),
        reactances=tuple(_value(component, name) for name in ("X1", "X3", "X2")),
        resistances=tuple(max(_value(component, name), 0.0) for name in ("R1", "R2", "R3")),
        nominal_power=max(_value(component, "VA"), 1.0),
        zero_ratios=tuple(ratio if ratio > 0 else 1.0 for ratio in ratios),
        neutrals=tuple(neutrals),
        connection="Y-Y-Y" if kind == 1 else "Y-Y-D",
        clock=1 if _value(component, "phase") <= 0 else 11,
        primary_system_voltage=_system_voltage(component, "Vs1"),
    )


def _autotransformer(component: SldComponent, buses: tuple[int, int, int]) -> IecAutotransformer:
    """`AutoTrafoeqD` and `AutoTrafoeqY` take 1 V for a tertiary voltage that is not given."""
    tertiary = _value(component, "V3")
    return IecAutotransformer(
        buses=buses,
        voltages=(
            _value(component, "V1"),
            _value(component, "V2"),
            tertiary if tertiary > 0 else 1.0,
        ),
        impedances=tuple(
            complex(_value(component, f"R{n}"), _value(component, f"X{n}")) for n in (1, 2, 3)
        ),
        neutral=_earthing(component, "Rg", "Xg"),
        tertiary="D" if _value(component, "D") != 0 else "Y",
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


def _synchronous_motor(component: SldComponent, bus: int, level: float) -> IecSynchronousMotor:
    """`SMotmat`, with the checks of Xq" in `ReadSMotReact` and `ReadSMotqPar`."""
    subtransient = _value(component, 'X"')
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
    return IecSynchronousMotor(
        bus,
        nominal_voltage=_value(component, "Vn"),
        nominal_power=max(_value(component, "VAn"), 1.0),
        resistance=_value(component, "Rs"),
        subtransient_reactance=subtransient,
        quadrature_subtransient_reactance=quadrature,
        system_voltage=level,
    )


def _line_sections(component: SldComponent, nodes: Sequence[int]) -> list[IecLine]:
    impedance = _line_impedance(component, "R", "X")
    zero = _line_impedance(component, "R0", "X0")
    susceptance = _line_susceptance(component)
    return [
        IecLine(start, end, impedance * part, zero * part, susceptance * part)
        for start, end, part in _line_parts(component, nodes)
    ]


def _level(
    bus: int, components: Sequence[SldComponent], buses: dict[int, tuple[int, ...]]
) -> float:
    """The system voltage level of a bus, in the order of ``ConnectionsOfNodes``."""

    def is_transformer(place: int) -> bool:
        return components[place].kind in (*_CONNECTIONS, _THREE_WINDING)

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
    sources: list[float] = []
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
                    given = _value(component, f"Vs{side}")
                    voltage = given if given > 0 else _value(component, f"V{side}")
                    transformers.append((component.label, voltage))
                    continue
                if component.kind == "Feeder":
                    sources.append(_value(component, "Vpp"))
                elif component.kind == "Generator":
                    given = _value(component, "Vs")
                    sources.append(given if given > 0 else _value(component, "Vn"))
                known |= set(nodes)
    for label, voltage in transformers:
        first_label, first = transformers[0]
        if abs(first - voltage) > _INCONSISTENT * abs(first):
            raise SldError(
                f"transformers {first_label} and {label} give the same bus the system "
                f"voltages {first:g} V and {voltage:g} V"
            )
    if transformers:
        return transformers[0][1]
    if sources:
        return sources[0]
    raise SldError(f"nothing gives node {bus} a system voltage")


def _fault_bus(
    diagram: SldDiagram, nodes: Sequence[Sequence[int | None]], fault_at: str | None
) -> int:
    components = diagram.components
    if fault_at is None:
        places = [i for i, c in enumerate(components) if c.kind == "Short Circuit" and c.in_use]
        if len(places) != 1:
            raise SldError(f"the diagram has {len(places)} short circuits in use, not one")
        found = {nodes[places[0]][0]}
    else:
        component = diagram.find(fault_at)
        place = next(i for i, c in enumerate(components) if c is component)
        count = _TERMINALS.get(
            component.kind, 2 if component.kind in ("bus", "Impedance", "Capacitor") else 1
        )
        found = set(nodes[place][:count])
    if len(found) != 1:
        raise SldError(f"{fault_at} is connected to more than one bus")
    bus = found.pop()
    if not bus:
        raise SldError("the fault is not at a bus")
    return bus


def sld_iec_network(diagram: SldDiagram, *, fault_at: str | None = None) -> SldIecNetwork:
    """Build the data of an IEC 60909 fault from a diagram.

    The fault is at the diagram's only short circuit in use. ``fault_at`` puts
    it on the bus of the component with that label instead, as if the short
    circuit were drawn there.
    """
    nodes = connect_sld(diagram)
    components = diagram.components
    buses: dict[int, tuple[int, ...]] = {}
    others: list[int] = []
    earthings: dict[tuple[int, int], SldComponent] = {}
    for place, component in enumerate(components):
        if not component.in_use:
            continue
        if component.kind in _NOT_PORTED:
            raise NotImplementedError(f"{component.kind} {component.label} is not ported")
        if component.kind == "Grounding Impedance":
            earthings.setdefault(component.points[0], component)
        if component.kind == "Voltmeter" or component.status == "open":
            others.extend(node for node in nodes[place] if node)
        if component.kind not in _TERMINALS:
            continue
        # a line may have a third node, in its middle
        count = 3 if component.kind == _LINE else _TERMINALS[component.kind]
        terminals = tuple(int(node or 0) for node in nodes[place][:count])
        if 0 in terminals:
            raise SldError(f"{component.kind} {component.label} has an earthed terminal")
        buses[place] = terminals

    places: dict[str, tuple[int, ...]] = {}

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

    level = partial(_level, components=components, buses=buses)
    fault_bus = _fault_bus(diagram, nodes, fault_at)
    return SldIecNetwork(
        diagram=diagram,
        places=places,
        fault_bus_id=fault_bus,
        system_voltage=level(fault_bus),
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
            lambda component, bus: _synchronous_motor(component, bus, level(bus)),
            "Synch.Motor",
        ),
        three_winding_transformers=build(
            "three_winding_transformers", _three_winding, _THREE_WINDING
        ),
        autotransformers=build("autotransformers", _autotransformer, "Autotrafo"),
        ideal_units=build(
            "ideal_units",
            lambda component, ends: IecIdealTransformer(
                *ends, clock=_clock(component), grounded=_value(component, "grnd") != 0
            ),
            _IDEAL,
        ),
        other_buses=tuple(others),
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
    data = sld_iec_network(diagram, fault_at=fault_at)
    return SldIecFault(
        data,
        data.solve(
            fault_type,
            impedance_correction=impedance_correction,
            ideal_transformers=ideal_transformers,
        ),
    )
