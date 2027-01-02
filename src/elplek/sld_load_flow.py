"""Elplek's load flow directly from a single-line diagram.

`sld_load_flow_network` turns the components of an ``.sld`` file into the
network, feeders, generators, loads and tap changers of `elplek_load_flow` and
`elplek_tap_changer`. `solve_sld_load_flow` solves it and gives the voltages
and currents of every component, as Elplek's result boxes do.

The rules are those of the matrix procedures of ``elplex.pas``. Everything is
per phase in volts, amperes and ohms, each bus at its own voltage, because
Elplek's flags for unconnected components depend on the units:

* Impedances, lines and capacitors are series elements; a line has half its
  susceptance at each end, and parallel lines are combined (`AdmTrl`).
* A two-winding transformer is a T equivalent on the primary side: resistance
  and half the leakage reactance X, the magnetizing reactance, and the other
  half of X (`Trafoimp`). The no-load current is at least 0.4 % of the nominal
  current, or 1 A when the nominal power is not given
  (`CheckMagnetizingCurrent`); a negative one is taken without this check.
* Elplek's equations for a Y-Y transformer have the whole X between no load
  and load, so its secondary half is larger by X/2 * X/(2*X0), with X0 the
  no-load reactance. Those of a D-Y transformer have the resistance in the
  secondary. Those of a D-D transformer use the resistance once in one
  equation and three times in the other; here it is in the primary.
* The tap parameter is a percentage of the secondary voltage or, from 80 % of
  V1 on, the primary voltage (`TrafoTap`). It is not used by the calculations
  with tap changers, which start from zero.
* Asynchronous and synchronous motors are constant impedances (`ASMotmat`,
  `GetSMotEqpar`).
* Three-winding transformers, autotransformers and ideal Y-D transformers have
  the equations of `elplek_iec60909`, without correction factors (`Trafo3WMat`,
  `AutoTrafoMat`, `TrafoIdealYDMat`).
* A sequence impedance is its positive one here, any value as it is (`Z012Mat`).
* An isolating impedance feeds its second terminal from the voltage of the first,
  which carries no current for it (`Isolmat`).
* Lines with mutual impedances have the equations of `IecCoupledLines` (`MutualMat`).
  Their terminals are, line by line, the upstream end, the downstream end and the
  middle.
* A terminating star connects the three phases with each other, which is a short
  circuit of its bus here (`Starmat`). In the zero sequence it carries a current only
  with a grounding impedance at its neutral (`Starzero`).
* An "Open line fault" is closed: both ends have the same voltage (`OpenLineMat`). It is
  1e-6 ohm here, like the other stiff connections; the conductances of +-2 uS that Elplek
  adds to its ends are left out, since they cancel when both ends have one voltage.

Short circuits, earthing impedances, measuring transformers, relays and open
breakers have no effect on these calculations. Unsymmetrical loads and current drains
are refused, as is Elplek's button for ideal transformers, which is not in the file.
`sld_initial_state` has the calculation with unsymmetrical loads.
"""

from __future__ import annotations

import warnings
from cmath import rect
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from math import copysign, pi, radians, sqrt, tan

import numpy as np

from .asynchronous_motor import (
    AsynchronousMotorError,
    AsynchronousMotorEquivalent,
    solve_asynchronous_motor_equivalent,
)
from .elplek_iec60909 import (
    IecAutotransformer,
    IecCoupledLines,
    IecIdealTransformer,
    IecLine,
    IecThreeWindingTransformer,
)
from .elplek_load_flow import (
    LOAD_CONDUCTANCE,
    ELPLEK_LOAD_SCENARIOS,
    ElplekGenerator,
    ElplekLoad,
    ElplekLoadFlowResult,
    ElplekLoadParameters,
    elplek_load,
    elplek_nominal_load_admittance,
    elplek_unconnected,
    solve_elplek_load_flow,
)
from .elplek_output_voltages import solve_elplek_output_voltages
from .elplek_tap_changer import (
    ElplekTapChanger,
    ElplekTapLoadFlowResult,
    solve_elplek_tap_load_flow,
)
from .impedance import impedance_admittance
from .model import AdmittanceBlock, Branch, Bus, Network, Shunt, Transformer
from .sld import (
    _MUTUAL_NODES,
    DrawingOrderWarning,
    SldComponent,
    SldDiagram,
    SldError,
    _warn_of_wye_tertiaries,
    connect_sld,
)
from .ybus import build_ybus

_SQRT3 = sqrt(3)
_LINE = rect(_SQRT3, radians(30))  # phase-to-phase voltage, as displayed
_MAGNETIZING_FRACTION = 0.004  # `CheckMagnetizingCurrent`
_NEW_LOAD_SCENARIO = "1 1 1 1"  # `LoadStart`: VA, Vn, pf and m
_SMALLEST_IMPEDANCE = 1e-4  # ``rmin``
_SHORTEST_SECTION = 1e-3  # ``gssmin``
_MISSING_POWER = 0.01  # of its desired power, at least what a generator lacks to be told of
_STIFF_IMPEDANCE = 1e-6j  # in place of an impedance of zero
_TAP_SOURCE_IMPEDANCE = 0.001j  # sources of the `TapDeriv` network

_TRANSFORMERS = {
    "Transformator": ("wye", "wye"),
    "Transformator Y D": ("wye", "delta"),
    "Transformator D Y": ("delta", "wye"),
    "Transformator D D": ("delta", "delta"),
}
_SERIES = ("Impedance", "Transmission line/km", "Capacitor", "Sequence Impedance")
_THREE_WINDING = "Three-winding transformer"
_AUTOTRANSFORMER = "Autotrafo"
_IDEAL = "Ideal 1:1 YD transformer"
_ISOLATING = "Isolating impedance"
_MUTUAL = "Mutual impedance"
_UNSYMMETRICAL = "Unsymmetrical load"
_OPEN_LINE = "Open line fault"
_MUTUAL_FIRST_LINE = 91  # ``gMutuStrt``: the number of the first line's length
_MUTUAL_LINE_VALUES = 7  # length, R, X, R0, X0, B and a spare one
_STAR = "Terminating Star"
_BLOCKS = {_THREE_WINDING: 3, _AUTOTRANSFORMER: 3, _IDEAL: 2, _ISOLATING: 2, _STAR: 1}
_MOTORS = ("Asynchronous Motor or Generator", "Synch.Motor")
_TERMINALS = {
    **dict.fromkeys(_TRANSFORMERS, 2),
    **dict.fromkeys(_SERIES, 2),
    **_BLOCKS,
    _OPEN_LINE: 2,
    **dict.fromkeys((*_MOTORS, "Feeder", "Generator", "Load", _UNSYMMETRICAL), 1),
    _MUTUAL: 0,  # three for each line
}
_NOT_PORTED = (
    _UNSYMMETRICAL,
    "Load (current drain)",
)


@dataclass(frozen=True)
class SldLoadFlowNetwork:
    """The data of a load flow, per phase in volts, amperes, ohms and watts.

    Buses have the node numbers of `connect_sld`; the numbers after the last
    node are the internal points of the transformers. ``feeder_indices``,
    ``generator_indices``, ``load_indices`` and ``transformer_indices`` are
    places in ``diagram.components``, in the order of ``feeders`` (bus,
    voltage, impedance), ``generators``, ``loads`` and ``tap_changers``.
    ``taps`` has the fixed taps of the transformers' parameters.
    """

    diagram: SldDiagram
    nodes: tuple[tuple[int | None, ...], ...]
    buses: tuple[int, ...]
    feeders: tuple[tuple[int, complex, complex], ...]
    feeder_indices: tuple[int, ...]
    generators: tuple[ElplekGenerator, ...]
    generator_indices: tuple[int, ...]
    loads: tuple[ElplekLoad, ...]
    load_indices: tuple[int, ...]
    tap_changers: tuple[ElplekTapChanger, ...]
    transformer_indices: tuple[int, ...]
    passive_indices: tuple[int, ...]
    taps: tuple[float, ...]

    @property
    def slack_voltages(self) -> dict[int, complex]:
        return {bus: voltage for bus, voltage, _ in self.feeders}

    def network(self, taps: Sequence[float] | None = None) -> Network:
        """The passive network, with the transformers' own taps by default."""
        taps = self.taps if taps is None else taps
        if len(taps) != len(self.transformer_indices):
            raise ValueError("one tap per two-winding transformer is required")
        network = Network(buses=[Bus(node) for node in self.buses])
        for tap, index in zip(taps, self.transformer_indices, strict=True):
            self._add(network, index, tap)
        for index in self.passive_indices:
            self._add(network, index)
        return network

    def component_network(self, index: int, tap: float = 0.0) -> Network:
        """One transformer, series component or motor by itself."""
        buses = {node for node in self._terminals(index) if node}
        if index in self.transformer_indices:
            buses.add(self._internal_bus(index))
        elif len(self.nodes[index]) == 3 and index in self.passive_indices:
            middle = self.nodes[index][2]
            if self.diagram.components[index].kind == "Transmission line/km" and middle:
                buses.add(middle)
        network = Network(buses=[Bus(node) for node in sorted(buses)])
        self._add(network, index, tap)
        return network

    def _terminals(self, index: int) -> tuple[int, ...]:
        nodes = _terminal_nodes(self.diagram.components[index], self.nodes[index])
        return tuple(int(node or 0) for node in nodes)

    def _internal_bus(self, index: int) -> int:
        position = self.transformer_indices.index(index)
        return self.buses[len(self.buses) - len(self.transformer_indices) + position]

    def _add(self, network: Network, index: int, tap: float = 0.0) -> None:
        component = self.diagram.components[index]
        terminals = self._terminals(index)
        if component.kind in _TRANSFORMERS:
            _add_transformer(network, component, terminals, self._internal_bus(index), tap)
        elif component.kind == _STAR:
            _add_star(network, component, terminals, _star_earthing(self.diagram, component))
        elif component.kind in _BLOCKS:
            _add_block(
                network, component, terminals, self.diagram.checked_three_winding_impedances
            )
        elif component.kind == _MUTUAL:
            _add_coupled_lines(network, component, terminals)
        elif component.kind == "Sequence Impedance":
            _add_sequence_impedance(network, component, terminals)
        elif component.kind == _OPEN_LINE:
            _add_closed_line(network, component, terminals)
        elif component.kind == "Transmission line/km":
            _add_line(network, component, tuple(int(n or 0) for n in self.nodes[index]))
        elif component.kind in _MOTORS:
            admittance = _motor_admittance(component)
            if admittance:
                network.add_shunt(Shunt(terminals[0], admittance, component.label))
        elif component.kind == "Impedance":
            network.add_branch(
                Branch(*terminals, max(_value(component, "R"), 0.0), _value(component, "X"))
            )
        else:
            admittance = _capacitor_admittance(component, self.diagram.frequency)
            if admittance:
                network.add_branch(Branch(*terminals, 0.0, -1 / admittance))


class CompleteEquationsWarning(UserWarning):
    """A load flow that Elplek's equations do not solve and complete ones do."""


class GeneratorPowerWarning(UserWarning):
    """A generator that does not give out its desired power after a load flow."""


class NegativeLoadWarning(UserWarning):
    """A load with a negative VA in a calculation other than the load flow."""


def warn_of_negative_loads(data: SldLoadFlowNetwork) -> None:
    """Tell of what Elplek calls a "generating PQ bus", which it calculates all the same."""
    names = [
        data.diagram.components[place].label
        for place, load in zip(data.load_indices, data.loads, strict=True)
        if load.power != 0 and copysign(1, load.power.imag) < 0
    ]
    if names:
        warnings.warn(
            f"{', '.join(names)}: a load with a negative VA is a constant impedance here, not a "
            "constant power, and Elplek warns against its use in this calculation",
            NegativeLoadWarning,
            stacklevel=3,
        )


def _value(component: SldComponent, name: str) -> float:
    value = component[name]
    if isinstance(value, str):
        raise SldError(f"{component.kind} {component.label}: {name} is not a number")
    return value


def _terminal_nodes(
    component: SldComponent, nodes: Sequence[int | None]
) -> tuple[int | None, ...]:
    """The nodes of a component's terminals, without its internal ones."""
    if component.kind == _MUTUAL:
        return tuple(node for i, node in enumerate(nodes) if i % _MUTUAL_NODES < 3)
    return tuple(nodes[: _TERMINALS[component.kind]])


def _gives_out(component: SldComponent, terminal: int) -> bool:
    """Whether the current of a terminal is counted out of the component."""
    if component.kind == _MUTUAL:
        return terminal % 3 > 0
    return terminal > 0 or component.kind in ("Feeder", "Generator")


def _parallel(component: SldComponent, name: str) -> float:
    """Number of units; Elplek takes one when it is not positive."""
    count = _value(component, name)
    return count if count > 0 else 1.0


def _fixed_tap(component: SldComponent) -> float:
    """`TrafoTap`: the tap parameter as a fraction of the secondary voltage."""
    primary = max(_value(component, "V1"), 1.0)
    tap = _value(component, "tap")
    if tap >= 0.8 * primary:
        return (primary - tap) / tap
    return 0.01 * tap if -20 < tap <= 20 else 0.0


def _clock(component: SldComponent) -> int:
    """The clock number; "+30?" is 0 for a lag of 30 degrees and n for a lead of n * 30."""
    lead = _value(component, "+30?")
    clock = 1 if lead <= 0 else (12 - lead) % 12
    if clock % 2 != 1:
        raise SldError(
            f"transformer {component.label}: {lead} is not a phase shift of a wye-delta transformer"
        )
    return int(clock)


def _add_transformer(
    network: Network,
    component: SldComponent,
    terminals: tuple[int, ...],
    internal: int,
    tap: float,
) -> None:
    """`Trafoimp` and the matrix procedures of the two-winding transformers."""
    name = f"transformer {component.label}"
    units = _parallel(component, "parall")
    scale = 1 + tap
    if scale <= 0:
        raise SldError(f"{name}: the tap {_value(component, 'tap')} leaves no voltage")
    primary_voltage = max(_value(component, "V1"), 1.0) / scale
    secondary_voltage = _value(component, "V2") if _value(component, "V2") > 0 else 1.0
    ratio = secondary_voltage / primary_voltage
    resistance = max(_value(component, "R") / units / scale, 0.0)
    leakage = _value(component, "X") / units / scale
    no_load = abs(_value(component, "Io1")) * units / scale
    if _value(component, "Io1") > 0:
        nominal_power = _value(component, "VAn")
        if primary_voltage > 99 and nominal_power > 99:
            smallest = _MAGNETIZING_FRACTION * nominal_power / (_SQRT3 * primary_voltage)
        else:
            smallest = 1.0
        no_load = max(no_load, smallest)
    if no_load == 0:
        raise SldError(f"{name}: the no-load current is zero")
    open_circuit = primary_voltage / _SQRT3 / no_load
    if open_circuit <= resistance:
        raise SldError(f"{name}: the resistance is too large for the no-load current")
    no_load_reactance = sqrt(open_circuit**2 - resistance**2)
    if leakage / 2 >= no_load_reactance:
        raise SldError(f"{name}: the reactance is too large for the no-load current")
    primary = complex(resistance, leakage / 2)
    secondary = 1j * leakage / 2
    if component.kind == "Transformator":
        secondary *= 1 + leakage / (2 * no_load_reactance)
    elif component.kind == "Transformator D Y":
        primary, secondary = 1j * leakage / 2, primary
    secondary *= ratio**2

    clock = 0
    connections = _TRANSFORMERS[component.kind]
    if connections[0] != connections[1]:
        clock = _clock(component)
    names = {"wye": "grounded_wye", "delta": "delta"}
    network.add_branch(Branch(terminals[0], internal, primary.real, primary.imag))
    network.add_shunt(Shunt(internal, 1 / (1j * (no_load_reactance - leakage / 2))))
    network.add_transformer(
        Transformer(
            internal,
            terminals[1],
            secondary,
            secondary,
            name=component.label,
            from_connection=names[connections[0]],
            to_connection=names[connections[1]],
            vector_group_clock=clock,
            tap_ratio=1 / ratio,
        )
    )


def _earthing(component: SldComponent, resistance: str, reactance: str) -> complex:
    """Elplek takes a negative reactance, a capacitor, but no negative resistance."""
    return complex(max(_value(component, resistance), 0.0), _value(component, reactance))


def _system_voltage(component: SldComponent, name: str) -> float | None:
    value = _value(component, name)
    return value if value >= 1 else None


def _three_winding(
    component: SldComponent, buses: tuple[int, int, int], checked: bool = False
) -> IecThreeWindingTransformer:
    """X1, X3 and X2 of the file are the reactances 1-2, 1-3 and 2-3; ``checked`` is
    Elplek's option "3w trafo impedances checked"."""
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
        checked=checked,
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


def _ideal_transformer(component: SldComponent, buses: tuple[int, int]) -> IecIdealTransformer:
    return IecIdealTransformer(
        *buses, clock=_clock(component), grounded=_value(component, "grnd") != 0
    )


def _nearly_ideal(equations: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
    """The admittance matrix of C I + V U = 0.

    Equations that only tie voltages together, as those of an ideal transformer,
    have none; a small impedance in front of every terminal gives them one.
    """
    currents, voltages = equations
    return -np.linalg.solve(currents - _STIFF_IMPEDANCE * voltages, voltages)


def _add_block(
    network: Network, component: SldComponent, terminals: tuple[int, ...], checked: bool = False
) -> None:
    """`Trafo3WMat`, `AutoTrafoMat`, `TrafoIdealYDMat` and `Isolmat`, in the three sequences."""
    if len(set(terminals)) != len(terminals):
        raise SldError(f"{component.kind} {component.label} has two terminals on one bus")
    sequences = ("positive", "negative", "zero")
    try:
        if component.kind == _ISOLATING:
            # the second side takes the current, the first one does not notice it
            impedance = complex(_value(component, "R"), _value(component, "X"))
            value = impedance_admittance(impedance.real, impedance.imag)
            matrices = [np.array([[0, 0], [-value, value]])] * 3
        elif component.kind == _THREE_WINDING:
            unit = _three_winding(component, terminals, checked)
            matrices = [unit.admittance(s, (1.0, 1.0, 1.0), False, True) for s in sequences]
        else:
            make = _ideal_transformer if component.kind == _IDEAL else _autotransformer
            unit = make(component, terminals)
            matrices = [_nearly_ideal(unit.equations(s)) for s in sequences]
    except SldError:
        raise
    except ValueError as exc:
        raise SldError(f"{component.kind} {component.label}: {exc}") from exc
    positive, negative, zero = matrices
    network.add_block(AdmittanceBlock(terminals, positive, component.label, negative, zero))


def _star_earthing(diagram: SldDiagram, star: SldComponent) -> complex | None:
    """``FindZg`` and `Starzero`: ohms from the neutral of a star to earth, if any.

    The impedance is drawn at the neutral itself; Elplek does not follow a wire.
    """
    for component in diagram.components:
        if component.kind != "Grounding Impedance" or not component.in_use:
            continue
        if component.points[0] == star.points[2]:
            impedance = complex(_value(component, "R"), _value(component, "X"))
            # without a positive part it is none, even if it is a capacitor
            return impedance if impedance.real > 0 or impedance.imag > 0 else 0j
    return None


def _add_star(
    network: Network, component: SldComponent, terminals: tuple[int, ...], earthing: complex | None
) -> None:
    """`Starmat` and `Starzero`: the phases are connected with each other.

    This is a short circuit for the positive and the negative sequence.
    """
    short = np.array([[1 / _STIFF_IMPEDANCE]])
    zero = np.zeros((1, 1)) if earthing is None else 1 / (1 / short + 3 * earthing)
    network.add_block(AdmittanceBlock(terminals, short, component.label, short, zero))


def _check_stars(
    diagram: SldDiagram, nodes: Sequence[Sequence[int | None]], terminals: Mapping[int, tuple]
) -> None:
    """Refuse what makes Elplek's equations of a star singular or wrong."""
    places = [i for i in terminals if diagram.components[i].kind == _STAR]
    buses = [nodes[place][0] for place in places]
    if len(set(buses)) != len(buses):
        raise SldError("two terminating stars are on one bus")
    taken = {node for ends in terminals.values() for node in ends}
    if any(nodes[place][2] in taken for place in places):
        raise SldError("another component is at the neutral of a terminating star")


def _coupled_lines(component: SldComponent, buses: Sequence[int]) -> IecCoupledLines:
    """The lines of "Mutual impedance"; ``buses`` has three for each of them.

    Elplek makes no changes to the values, unlike those of an ordinary line.
    """
    count = round(_value(component, "p1"))

    def values(first: int, number: int) -> list[float]:
        return [_value(component, f"p{first + i}") for i in range(number)]

    if not 2 <= count <= 8:
        raise ValueError("there must be two to eight lines")
    lines = []
    for line in range(count):
        length, r, x, r0, x0, susceptance = values(
            _MUTUAL_FIRST_LINE + _MUTUAL_LINE_VALUES * line, 6
        )
        lines.append(
            IecLine(
                *buses[3 * line : 3 * line + 2],
                length * complex(r, x),
                length * complex(r0, x0),
                length * susceptance,
            )
        )
    mutual = []
    for pair in range(count * (count - 1) // 2):
        length, r, x = values(2 + 3 * pair, 3)
        mutual.append(length * complex(r, x))
    return IecCoupledLines(
        tuple(lines),
        tuple(mutual),
        middle=_value(component, f"p{_MUTUAL_FIRST_LINE - 1}"),
        middle_buses=tuple(buses[2::3]),
    )


def _add_coupled_lines(
    network: Network, component: SldComponent, terminals: tuple[int, ...]
) -> None:
    """`MutualMat` and `Mutualzero`. Several lines may end on one bus."""
    own = range(1, len(terminals) + 1)  # a bus of its own for every terminal
    try:
        unit = _coupled_lines(component, own)
        order = np.ix_(*(np.argsort(unit.buses),) * 2)
        positive, negative, zero = (
            unit.admittance(sequence)[order] for sequence in ("positive", "negative", "zero")
        )
    except SldError:
        raise
    except ValueError as exc:
        raise SldError(f"{component.kind} {component.label}: {exc}") from exc
    network.add_block(AdmittanceBlock(terminals, positive, component.label, negative, zero))


def _add_sequence_impedance(
    network: Network, component: SldComponent, terminals: tuple[int, ...]
) -> None:
    """`Z012Mat`, `Z012Neg` and `Z012Zero`, which take any value as it is."""
    through = np.array([[1, -1], [-1, 1]])
    positive, negative, zero = (
        through / (impedance or _STIFF_IMPEDANCE)
        for impedance in (
            complex(_value(component, f"R{n}"), _value(component, f"X{n}")) for n in (1, 2, 0)
        )
    )
    network.add_block(AdmittanceBlock(terminals, positive, component.label, negative, zero))


def _add_closed_line(
    network: Network, component: SldComponent, terminals: tuple[int, ...]
) -> None:
    """`OpenLineMat` outside the open line fault: both ends have the same voltage."""
    through = np.array([[1, -1], [-1, 1]]) / _STIFF_IMPEDANCE
    network.add_block(AdmittanceBlock(terminals, through, component.label, through, through))


def _line_impedance(component: SldComponent, resistance: str, reactance: str) -> complex:
    """`LineImped` and `LineZeroImped`: ohms of the whole line, not below the minimum."""
    length = max(_value(component, "len"), 0.001) / _parallel(component, "parall")
    impedance = length * complex(
        max(_value(component, resistance), 0.0), max(_value(component, reactance), 0.0)
    )
    if impedance == 0:
        return complex(_SMALLEST_IMPEDANCE)
    return impedance * max(_SMALLEST_IMPEDANCE / abs(impedance), 1.0)


def _line_susceptance(component: SldComponent) -> float:
    length = max(_value(component, "len"), 0.001)
    return max(_value(component, "S"), 0.0) * _parallel(component, "parall") * length


def _line_parts(component: SldComponent, nodes: Sequence[int]) -> list[tuple[int, int, float]]:
    """The line's sections and their share of it: two with a node in its middle."""
    if len(nodes) < 3:
        return [(nodes[0], nodes[1], 1.0)]
    first = min(max(_value(component, "s1"), _SHORTEST_SECTION), 1 - _SHORTEST_SECTION)
    return [(nodes[0], nodes[2], first), (nodes[2], nodes[1], 1 - first)]


def _add_line(network: Network, component: SldComponent, nodes: tuple[int, ...]) -> None:
    """`AdmTrl` and `TrSmat`, with the line in two parts for a middle node."""
    impedance = _line_impedance(component, "R", "X")
    susceptance = _line_susceptance(component)
    for start, end, part in _line_parts(component, nodes):
        if start or end:
            network.add_branch(
                Branch(
                    start,
                    end,
                    impedance.real * part,
                    impedance.imag * part,
                    name=component.label,
                    shunt_admittance=1j * susceptance * part,
                )
            )


def _capacitor_admittance(component: SldComponent, frequency: float) -> float:
    """`AdmCap`: the susceptance of the bank."""
    capacitance = max(_value(component, "C"), 0.0)
    units = _parallel(component, "Np") / _parallel(component, "Ns")
    return 2 * pi * frequency * capacitance * units


def _motor_equivalent(component: SldComponent) -> AsynchronousMotorEquivalent:
    try:
        return solve_asynchronous_motor_equivalent(
            nominal_voltage_ll=_value(component, "Vn"),
            nominal_power=_value(component, "Pn"),
            nominal_slip=_value(component, "sn"),
            nominal_power_factor=_value(component, "pf"),
            efficiency=_value(component, "eff"),
            locked_rotor_current_ratio=_value(component, "IsIn"),
            output_power=_value(component, "P"),
        )
    except AsynchronousMotorError as error:
        raise SldError(
            f"motor {component.label}: {error}; "
            "check Vn, Pn, sn, pf, eff, IsIn and P, the output in W"
        ) from error


def _motor_admittance(component: SldComponent) -> complex:
    """`ASMotmat` and `GetSMotEqpar` outside a fault."""
    if component.kind == "Synch.Motor":
        voltage = _value(component, "Vn") / _SQRT3
        angle = _value(component, "fi")
        if abs(angle) > 90:
            angle = 0.0
        load = _value(component, "Load") / 3 / min(max(_value(component, "ef"), 0.1), 1.0)
        if load <= 0 or voltage <= 0:
            return 0j
        return load / voltage**2 * complex(1, tan(radians(angle)))
    return 1 / _motor_equivalent(component).impedance


def _load_parameters(values: Sequence[float]) -> ElplekLoadParameters:
    """Per phase, from VA, Vn, pf and m."""
    power, voltage, power_factor, multiplier = values
    return ElplekLoadParameters(power / 3, voltage / _SQRT3, power_factor, multiplier)


def _load_scenarios(
    component: SldComponent, scenario: str | None
) -> dict[str, ElplekLoadParameters]:
    """The line of a load for the scenario A, B or C; `GetLoadParam` skips one it cannot read.

    Files up to version 0.9843 have no such lines. Their loads keep the ones of a
    new load (`LoadStart`), which are 1 VA at 1 V.
    """
    scenarios = {}
    sections = component.sections or (_NEW_LOAD_SCENARIO,) * len(ELPLEK_LOAD_SCENARIOS)
    for name, line in zip(ELPLEK_LOAD_SCENARIOS, sections):
        if name != scenario:
            continue  # what is wrong in a line that is not used does no harm
        try:
            values = [float(word.replace(",", ".")) for word in line.split()[:4]]
        except ValueError:
            continue
        if len(values) == 4:
            if values[1] <= 0 or abs(values[2]) > 1:
                raise SldError(
                    f"load {component.label}: scenario {name} needs a voltage above 0 "
                    "and a power factor between -1 and 1"
                )
            scenarios[name] = _load_parameters(values)
    return scenarios


def sld_load_flow_network(
    diagram: SldDiagram,
    *,
    scenario: str | None = None,
    generator_powers: bool = True,
    also: Sequence[str] = (),
) -> SldLoadFlowNetwork:
    """Build the data of Elplek's load flow from a diagram.

    ``scenario`` selects the load scenario "A", "B" or "C"; the file does not
    say which one Elplek has active. The load multiplier is the file's.
    ``generator_powers=False`` accepts generators without a power, as the
    calculation with given output voltages does. ``also`` has kinds of components that
    are otherwise refused; only their buses are then in the result.
    """
    nodes = connect_sld(diagram)
    components = diagram.components
    in_use = [i for i, component in enumerate(components) if component.in_use]
    for index in in_use:
        if components[index].kind in _NOT_PORTED and components[index].kind not in also:
            raise NotImplementedError(
                f"{components[index].kind} {components[index].label} is not ported"
            )
    electrical = [i for i in in_use if components[i].kind in _TERMINALS]
    terminals = {i: _terminal_nodes(components[i], nodes[i]) for i in electrical}
    for index in electrical:
        if components[index].kind not in (*_SERIES, _MUTUAL, _OPEN_LINE) and 0 in terminals[index]:
            label = f"{components[index].kind} {components[index].label}".strip()
            raise SldError(f"{label} has an earthed terminal")
    electrical = [i for i in electrical if any(terminals[i])]  # not from ground to ground
    _check_stars(diagram, nodes, {i: terminals[i] for i in electrical})
    _warn_of_wye_tertiaries(diagram)

    def of_kind(*kinds: str) -> tuple[int, ...]:
        return tuple(i for i in electrical if components[i].kind in kinds)

    used = {node for i in electrical for node in terminals[i] if node}
    for index in of_kind("Transmission line/km"):
        used.update(node for node in nodes[index][2:] if node)
    transformer_indices = of_kind(*_TRANSFORMERS)
    last = max(used, default=0)
    buses = (*sorted(used), *range(last + 1, last + 1 + len(transformer_indices)))

    feeders = []
    for index in of_kind("Feeder"):
        feeder = components[index]
        if _value(feeder, "Vpp") <= 0:
            raise SldError(f"feeder {feeder.label}: the voltage Vpp must be above 0")
        feeders.append(
            (
                int(nodes[index][0] or 0),
                rect(_value(feeder, "Vpp") / _SQRT3, radians(_value(feeder, "fi"))),
                complex(max(_value(feeder, "R1"), 0.0), max(_value(feeder, "X1"), 0.0)),
            )
        )

    generators = []
    for index in of_kind("Generator"):
        generator = components[index]
        units = max(_value(generator, "paral"), 1.0)
        power = _value(generator, "P")
        if power <= 0:
            if generator_powers:
                raise SldError(f"generator {generator.label} has no positive power P")
            power = 1.0  # not used by the calculation with given voltages
        if _value(generator, "Vn") <= 0:
            raise SldError(f"generator {generator.label}: the voltage Vn must be above 0")
        if _value(generator, "Rs") <= 0 and _value(generator, "X") <= 0:
            raise SldError(f"generator {generator.label}: Rs or X must be above 0")
        generators.append(
            ElplekGenerator(
                int(nodes[index][0] or 0),
                units * power / 3,
                _value(generator, "Vn") / _SQRT3,
                complex(max(_value(generator, "Rs"), 0.0), max(_value(generator, "X"), 0.0))
                / units,
                angle_deg=_value(generator, "fi"),
                name=generator.label,
            )
        )

    for load in (components[index] for index in of_kind("Load")):
        if _value(load, "Vn") <= 0:
            raise SldError(f"load {load.label}: the voltage Vn must be above 0")
        if abs(_value(load, "pf")) > 1:
            raise SldError(f"load {load.label}: the power factor pf must be between -1 and 1")

    loads = tuple(
        elplek_load(
            int(nodes[index][0] or 0),
            _load_parameters([_value(components[index], name) for name in ("VA", "Vn", "pf", "m")]),
            load_multiplier=diagram.load_multiplier,
            scenario=scenario,
            scenarios=_load_scenarios(components[index], scenario),
            name=components[index].label,
        )
        for index in of_kind("Load")
    )

    tap_changers = []
    for index in transformer_indices:
        transformer = components[index]
        secondary = _value(transformer, "V2")
        target = _value(transformer, "Vs2")
        if _value(transformer, "V1") <= 0:
            raise SldError(f"transformer {transformer.label}: the voltage V1 must be above 0")
        if secondary <= 0:
            raise SldError(f"transformer {transformer.label}: the voltage V2 must be above 0")
        tap_changers.append(
            ElplekTapChanger(
                int(nodes[index][1] or 0),
                (target if target > 1 else secondary) / _SQRT3,
                _value(transformer, "tmin"),
                _value(transformer, "tmax"),
                transformer.label,
                primary_bus_id=int(nodes[index][0] or 0),
                rated_ratio=secondary / _value(transformer, "V1"),
            )
        )

    return SldLoadFlowNetwork(
        diagram=diagram,
        nodes=nodes,
        buses=buses,
        feeders=tuple(feeders),
        feeder_indices=of_kind("Feeder"),
        generators=tuple(generators),
        generator_indices=of_kind("Generator"),
        loads=loads,
        load_indices=of_kind("Load"),
        tap_changers=tuple(tap_changers),
        transformer_indices=transformer_indices,
        passive_indices=of_kind(*_SERIES, *_BLOCKS, _MUTUAL, *_MOTORS, _OPEN_LINE),
        taps=tuple(_fixed_tap(components[index]) for index in transformer_indices),
    )


@dataclass(frozen=True)
class SldComponentState:
    """Voltages and currents of one component, by terminal.

    Voltages are phase to phase (V), with the 30 degrees that Elplek displays;
    currents are in amperes and ``powers`` in VA, for the three phases. Feeders
    and generators give out current, loads and motors take it. Components with
    two or three terminals take it at the first and give it out at the others. A
    mutual impedance has three terminals for each line, the upstream end, which takes
    the current, the downstream end and the middle.
    ``internal_voltage`` is that of a feeder or a generator.
    """

    voltages: tuple[complex, ...]
    currents: tuple[complex, ...]
    internal_voltage: complex | None = None

    @property
    def powers(self) -> tuple[complex, ...]:
        return tuple(
            3 * voltage / _LINE * current.conjugate()
            for voltage, current in zip(self.voltages, self.currents, strict=True)
        )


@dataclass(frozen=True)
class SldLoadFlowResult:
    """A solved diagram.

    ``states`` follows ``data.diagram.components`` and has ``None`` for the
    components without a part in the calculation; ``result["T1"]`` finds one
    by its label. ``taps`` follows ``data.tap_changers``. ``tap_load_flow`` is
    the full result of a calculation with tap changers.
    """

    data: SldLoadFlowNetwork
    load_flow: ElplekLoadFlowResult
    taps: tuple[float, ...]
    states: tuple[SldComponentState | None, ...]
    tap_load_flow: ElplekTapLoadFlowResult | None = None

    def __getitem__(self, label: str | int) -> SldComponentState:
        """The state of a component, by its label or by its place in the diagram."""
        components = self.data.diagram.components
        if isinstance(label, int):
            index = label
        else:
            component = self.data.diagram.find(label)
            # `is`, because equal components may be drawn twice
            index = next(i for i, c in enumerate(components) if c is component)
        state = self.states[index]
        if state is None:
            raise KeyError(f"{components[index].kind} {components[index].label} has no result")
        return state

    @property
    def load_admittances(self) -> tuple[complex, ...]:
        """The loads as a fault from this load flow has them, in the order of ``data.loads``.

        They are the currents by the voltages. A load without current, as behind an open
        breaker, has its nominal admittance (``LoadImped``).
        """
        flow = self.load_flow
        return tuple(
            current / flow.bus_voltages[load.bus_id]
            if current
            else elplek_nominal_load_admittance(load)
            for load, current in zip(self.data.loads, flow.load_currents, strict=True)
        )


def _warn_of_shared_reactive_power(data: SldLoadFlowNetwork) -> None:
    """Tell of different generators on one bus: the later one gets another condition."""
    at: dict[int, list[int]] = {}
    for place, generator in enumerate(data.generators):
        at.setdefault(generator.bus_id, []).append(place)
    for places in at.values():
        if len({replace(data.generators[place], name="") for place in places}) > 1:
            labels = [data.diagram.components[data.generator_indices[p]].label for p in places]
            warnings.warn(
                f"{', '.join(labels)}: how these generators on one bus share the reactive power "
                "depends on their order in the file, as in Elplek; their sum hardly does",
                DrawingOrderWarning,
                stacklevel=3,
            )


def _fed(data: SldLoadFlowNetwork) -> set[int]:
    """The buses with a path to a feeder."""
    network = data.network()
    joined = build_ybus(network) != 0
    rows = network.bus_index
    found = np.zeros(len(rows), dtype=bool)
    found[[rows[bus] for bus in data.slack_voltages]] = True
    while (more := found | joined[found].any(axis=0)).sum() > found.sum():
        found = more
    return {bus for bus, row in rows.items() if found[row]}


def _without_power(data: SldLoadFlowNetwork, flow: ElplekLoadFlowResult) -> list[str]:
    """What generators give out that Elplek takes for isolated ones although a feeder is there.

    They keep their nominal internal voltage, and the calculation ends as if all were well.
    """
    missing = [
        (data.diagram.components[index].label, generator, 3 * power.real)
        for index, generator, power in zip(
            data.generator_indices, data.generators, flow.generator_powers, strict=True
        )
        if abs(power.real - generator.power) > _MISSING_POWER * abs(generator.power)
    ]
    fed = _fed(data) if missing else ()
    return [
        f"{label} ({round(power / 1e6, 6) + 0.0:g} of {3 * generator.power / 1e6:g} MW)"
        for label, generator, power in missing
        if generator.bus_id in fed
    ]


def _component_states(
    data: SldLoadFlowNetwork, flow: ElplekLoadFlowResult, taps: Sequence[float]
) -> tuple[SldComponentState | None, ...]:
    voltages: Mapping[int, complex] = {0: 0j, **flow.bus_voltages}
    states: list[SldComponentState | None] = [None] * len(data.diagram.components)

    def line(*nodes: int) -> tuple[complex, ...]:
        return tuple(complex(voltages[node] * _LINE) for node in nodes)

    for index, (bus, voltage, impedance) in zip(data.feeder_indices, data.feeders, strict=True):
        current = complex(flow.slack_powers[bus] / voltage).conjugate()
        states[index] = SldComponentState(
            line(bus), (current,), (voltages[bus] + impedance * current) * _LINE
        )
    for place, index in enumerate(data.generator_indices):
        states[index] = SldComponentState(
            line(data.generators[place].bus_id),
            (complex(flow.generator_currents[place]),),
            complex(flow.generator_internal_voltages[place] * _LINE),
        )
    for place, index in enumerate(data.load_indices):
        states[index] = SldComponentState(
            line(data.loads[place].bus_id), (complex(flow.load_currents[place]),)
        )
    tap_of = dict(zip(data.transformer_indices, taps, strict=True))
    for index in (*data.transformer_indices, *data.passive_indices):
        network = data.component_network(index, tap_of.get(index, 0.0))
        if network.blocks:
            (block,) = network.blocks  # may have several terminals on one bus
            component = data.diagram.components[index]
            into = block.positive @ np.array([voltages[bus] for bus in block.buses])
            states[index] = SldComponentState(
                line(*block.buses),
                tuple(
                    complex(-current if _gives_out(component, terminal) else current)
                    for terminal, current in enumerate(into)
                ),
            )
            continue
        rows = network.bus_index
        inward = build_ybus(network) @ np.array([voltages[bus.id] for bus in network.buses])
        terminals = data._terminals(index)
        currents = [complex(inward[rows[node]]) if node else None for node in terminals]
        if len(currents) > 1:
            first, *others = currents
            # an earthed end returns the current of the other one
            if first is None:
                first = -others[0] if others[0] is not None else 0j
            currents = [first, *(first if other is None else -other for other in others)]
        states[index] = SldComponentState(
            line(*terminals), tuple(current or 0j for current in currents)
        )
    return tuple(states)


def _run(
    data: SldLoadFlowNetwork, calculation: str, tap_changers: bool, complete: bool = False
) -> tuple[ElplekLoadFlowResult, tuple[float, ...], ElplekTapLoadFlowResult | None]:
    """The load flow, the taps and, with tap changers, all about them."""
    known = {
        "slack_voltages": data.slack_voltages,
        "generators": data.generators,
        "loads": data.loads,
    }
    if calculation == "output_voltages" and not tap_changers:
        return solve_elplek_output_voltages(data.network(), **known), data.taps, None
    if tap_changers:
        network = data.network((0.0,) * len(data.tap_changers))
        generators = [replace(g, impedance=_TAP_SOURCE_IMPEDANCE) for g in data.generators]
    else:
        network, generators = data.network(), data.generators
    feeders = {
        bus: (voltage, _TAP_SOURCE_IMPEDANCE if tap_changers else impedance or _STIFF_IMPEDANCE)
        for bus, voltage, impedance in data.feeders
    }
    flags = elplek_unconnected(network, feeders=feeders, generators=generators, loads=data.loads)
    if complete:
        fed = _fed(data)
        pairs = zip(data.generators, flags.generators, strict=True)
        flags = replace(flags, generators=tuple(f and g.bus_id not in fed for g, f in pairs))
    options = {
        "unconnected": flags,
        "elplek_stop": True,
        "load_conductance": LOAD_CONDUCTANCE,
        "complete": complete,
    }
    if not tap_changers:
        return solve_elplek_load_flow(network, **known, **options), data.taps, None
    tapped = solve_elplek_tap_load_flow(
        data.network,
        data.tap_changers,
        calculation=calculation,
        source_impedance=_TAP_SOURCE_IMPEDANCE,
        **known,
        **options,
    )
    return tapped.load_flow, tapped.taps, tapped


def _load_flow(
    data: SldLoadFlowNetwork, tap_changers: bool, elplek_only: bool
) -> tuple[ElplekLoadFlowResult, tuple[float, ...], ElplekTapLoadFlowResult | None]:
    """The load flow with Elplek's equations or, where these fail, with complete ones."""
    error, found, missing = None, None, []
    try:
        found = _run(data, "load_flow", tap_changers)
        missing = _without_power(data, found[0])
    except ValueError as refusal:
        if elplek_only or "did not converge" not in str(refusal):
            raise
        error = refusal
    if found and not missing:
        return found
    if not elplek_only:
        try:
            better = _run(data, "load_flow", tap_changers, complete=True)
        except ValueError:
            better = None
        if better and not _without_power(data, better[0]):
            warnings.warn(
                f"Elplek's equations leave {', '.join(missing)} without the desired power: this "
                "load flow was solved with complete ones, and Elplek shows other values"
                if missing
                else "Elplek's equations do not converge here: this load flow was solved with "
                "complete ones, and Elplek shows no solution",
                CompleteEquationsWarning,
                stacklevel=3,
            )
            return better
    if error:
        raise error
    warnings.warn(
        f"the load flow leaves {', '.join(missing)} without the desired power, like Elplek, and "
        "complete equations have no solution",
        GeneratorPowerWarning,
        stacklevel=3,
    )
    return found


def solve_sld_load_flow(
    diagram: SldDiagram,
    *,
    tap_changers: bool = False,
    calculation: str = "load_flow",
    scenario: str | None = None,
    elplek_only: bool = False,
) -> SldLoadFlowResult:
    """Run one of Elplek's load-flow calculations on a diagram.

    ``calculation`` is "load_flow" or "output_voltages" ("Solve net with given
    generator OUTPUT voltage"); ``tap_changers`` selects the forms with tap
    changers. The unconnected components and the end of the iteration follow
    Elplek. Where that does not converge, or a generator on a network ends without its power,
    the load flow is solved again with complete equations and a `CompleteEquationsWarning`;
    ``elplek_only`` leaves that out. Raises ValueError where Elplek refuses the network or the
    iteration does not converge.
    """
    if calculation not in ("load_flow", "output_voltages"):
        raise ValueError("calculation must be 'load_flow' or 'output_voltages'")
    data = sld_load_flow_network(
        diagram, scenario=scenario, generator_powers=calculation == "load_flow"
    )
    if not data.feeders:
        raise SldError("the load flow needs a feeder")
    taken: set[int] = set()
    for (bus, _, _), index in zip(data.feeders, data.feeder_indices, strict=True):
        if bus in taken:
            label = diagram.components[index].label
            raise SldError(f"feeder {label} is on the bus of another feeder")
        taken.add(bus)
    if calculation == "load_flow" and not (data.generators or data.loads):
        raise SldError("the load flow needs a generator or a load")
    if calculation == "load_flow":
        _warn_of_shared_reactive_power(data)
    if calculation == "output_voltages":
        flow, taps, tapped = _run(data, calculation, tap_changers)
    else:
        flow, taps, tapped = _load_flow(data, tap_changers, elplek_only)
    return SldLoadFlowResult(data, flow, taps, _component_states(data, flow, taps), tapped)
