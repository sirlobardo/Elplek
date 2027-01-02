"""The calculations of the graphical interface and what it shows at each component.

This does not use Qt. `run_study` calls the functions of the port directly.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Sequence
from cmath import phase
from dataclasses import dataclass, field, replace
from math import degrees, inf, nextafter

import numpy as np

from ..sld import SldComponent, SldDiagram, SldError, connect_sld
from ..sld_ampacity import exceeded_ampacity
from ..sld_all_buses import solve_sld_superposition_all_buses
from ..sld_distance_relays import SldDistanceRelay, sld_distance_relays
from ..sld_dynamic_fault import SldDynamicFault, solve_sld_dynamic_fault
from ..sld_iec60909 import SldIecFault, solve_sld_iec_fault
from ..sld_iec_all_buses import solve_sld_iec_all_buses
from ..sld_initial_state import solve_sld_initial_state
from ..sld_load_flow import _LINE, solve_sld_load_flow
from ..sld_load_flow_currents import sld_load_flow_current
from ..sld_open_line import solve_sld_open_line_fault
from ..sld_relay_characteristics import sld_relay_fault_currents
from ..sld_relays import SldRelayActivation, sld_relay_activations
from ..sld_sequence_impedances import solve_sld_sequence_impedances
from ..sld_warnings import sld_warning_kinds
from .coordination import Coordination, coordinate
from .language import tr
from .phasors import (
    PhasorSource,
    balanced,
    dynamic_phasors,
    iec_phasors,
    load_flow_phasors,
    steady_phasors,
)
from .problems import drawing_errors, far_voltages, no_earth, no_earth_at, no_source, unsupplied
from .settings import loads_without

FAULT_NAMES = {
    "3ph": "Three-phase",
    "ll": "Line-to-line",
    "le": "Line-to-earth",
    "lle": "Double line-to-earth",
}
_FAULT_TYPES = {
    "3ph": "three_phase",
    "ll": "line_to_line_ab",
    "le": "single_line_to_ground",
    "lle": "double_line_to_ground_ab",
}
_CURRENT_TRANSFORMERS = (
    "Current Transformer",
    "Sum Current Transformer",
    "Summing Current Transformer",
)
_POWERS = (
    "Feeder",
    "Generator",
    "Load",
    "Synch.Motor",
    "Asynchronous Motor or Generator",
    "Transmission line/km",
    "Transformator",
    "Transformator Y D",
    "Transformator D Y",
    "Transformator D D",
    "Three-winding transformer",
    "Autotrafo",
)
Pieces = tuple[tuple[str, str], ...]
ALL_BUSES = "\0all"  # in place of a label: a fault at every bus, one after another
NO_LABEL = "(no label)"
_AT = "\0at"  # the place of a line of the table, among its columns
_NO_CURRENT = 0.999e6  # ohm
_MILLIOHM = 0.1  # ohm, below which impedances are in milliohm
_NOISE = 1e-4  # A, V, W or var: what the calculation leaves of a value that is zero


@dataclass(frozen=True)
class Study:
    """What to calculate.

    ``method`` is "dynamic" or "iec" for a fault, "load-flow", "initial-state" for the network
    without a fault, "open-line" with ``open_phases`` of 1 or 2, "z012" for the sequence
    impedances, or "coordination" with that.

    ``fault_at`` is the label of a component at the faulted bus, or ``None`` for the short
    circuit of the diagram, or `ALL_BUSES`. ``three_times_negative`` tells whether the relays
    use 3*I2 or I2, and ``None`` leaves it to the file. ``scenario`` is "A", "B" or "C", or
    ``None`` for the loads' own values. IEC 60909 has no loads. With ``output_voltages`` the load
    flow is Elplek's "Solve net with given generator OUTPUT voltage". IEC 60909 corrects the
    impedances of generators and transformers, unless ``impedance_correction`` is off.
    """

    method: str
    fault: str = "3ph"
    fault_at: str | None = None
    tap_changers: bool = False
    three_times_negative: bool | None = None
    scenario: str | None = None
    open_phases: int = 1
    coordination: Coordination | None = None
    output_voltages: bool = False
    impedance_correction: bool = True

    @property
    def is_fault(self) -> bool:
        return self.method in ("dynamic", "iec")

    @property
    def has_place(self) -> bool:
        return self.is_fault or self.method == "z012"


@dataclass(frozen=True)
class Frame:
    """The results at a time, which is ``None`` for a study without times.

    ``notes`` has the text to show at a component, by its place in the diagram. ``rows``
    has a line of the table for each component, or for each of its terminals, with an
    empty text where it has no value for one of the ``columns``. ``pieces`` has the notes of
    the relays in pieces with what each one is: "P", "G", "Q", "" for a simple relay, "own"
    for what is no relay, or "first" for the module that acts before all the others. ``places`` are the components of
    the rows, if their names do not tell them. ``row_places`` are those of every row, with
    ``None`` for the fault. ``distances`` is what the distance relays measure.
    """

    time: float | None
    notes: dict[int, str] = field(default_factory=dict)
    columns: tuple[str, ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    pieces: dict[int, Pieces] = field(default_factory=dict)
    places: tuple[int, ...] = ()
    distances: tuple[SldDistanceRelay, ...] = ()
    row_places: tuple[int | None, ...] = ()


@dataclass(frozen=True)
class RelayTrace:
    """The current of a relay during a fault, as (primary current in A, time in s).

    ``time`` is when the relay acts, or ``None``, and ``current`` the current then.
    """

    points: tuple[tuple[float, float], ...]
    time: float | None = None
    current: float = 0.0


@dataclass(frozen=True)
class StudyResult:
    """``place`` is that of the component where the fault is shown.

    ``apart`` are the components that the study leaves out, because they have no source.
    ``traces`` are in the order of `elplek.sld_relay_characteristics.sld_relay_characteristics`.
    ``summary`` is the result of a coordination in words, and ``can_increase`` tells whether a
    larger fault impedance is of use there. ``fault`` is that of the dynamic calculation, whose
    currents and impedances with time can be saved.
    """

    title: str
    frames: tuple[Frame, ...]
    messages: tuple[str, ...] = ()
    place: int | None = None
    traces: tuple[RelayTrace, ...] = ()
    phasors: PhasorSource | None = None
    apart: tuple[int, ...] = ()
    summary: tuple[str, ...] = ()
    can_increase: bool = False
    fault: SldDynamicFault | None = None


def quantity(value: float, unit: str) -> str:
    """A value with four digits and a suitable prefix: ``quantity(12345, "A")`` is 12.35 kA."""
    for factor, prefix in ((1e9, "G"), (1e6, "M"), (1e3, "k")):
        if abs(value) >= 0.99995 * factor:
            return f"{value / factor:.4g} {prefix}{unit}"
    return f"{0.0 if abs(value) < _NOISE else value:.4g} {unit}"


def _polar(value: complex, unit: str) -> str:
    angle = 0.0 if abs(value) < _NOISE else degrees(phase(value))
    return f"{quantity(abs(value), unit)} ∠ {angle:.1f}°"


def _largest(values: Sequence[complex]) -> float:
    return max(abs(value) for value in values)


def _measured(component: SldComponent, values: Sequence[complex]) -> str:
    """The largest phase current or, at a sum current transformer, that of the sum."""
    if component.kind == "Sum Current Transformer":
        return f"Σ {quantity(abs(sum(values)), 'A')}"
    return quantity(_largest(values), "A")


def _fault_place(diagram: SldDiagram, study: Study) -> int | None:
    """The component at which the current of the fault is shown."""
    symbol = "Open line fault" if study.method == "open-line" else "Short Circuit"
    for index, component in enumerate(diagram.components):
        if study.fault_at is None:
            if component.kind == symbol and component.in_use:
                return index
        elif component.label == study.fault_at:
            return index
    return None


def _frame(
    time: float | None,
    notes: dict[int, str],
    lines: list[dict[str, str]],
    relays: dict[int, Pieces] | None = None,
) -> Frame:
    """A frame whose table has the columns of the lines, in the order of their appearance."""
    columns = tuple(dict.fromkeys(name for line in lines for name in line if name != _AT))
    relays = relays or {}
    notes = {i: "".join(text for text, _ in pieces) for i, pieces in relays.items()} | notes
    rows = tuple(tuple(line.get(column, "") for column in columns) for line in lines)
    at = tuple(line.get(_AT) for line in lines)
    return Frame(time, notes, columns, rows, relays, row_places=at)


def _phases(label: str, values: Sequence[complex], letter: str) -> dict[str, str]:
    currents = {f"{letter}{name}": _polar(value, "A") for name, value in zip("abc", values)}
    return {"Component": label, **currents}


def _sum(component: SldComponent, currents: Sequence[complex]) -> dict[str, str]:
    """What a sum current transformer measures, which its phase currents do not tell."""
    summed = component.kind == "Sum Current Transformer"
    return {"Sum": _polar(sum(currents), "A")} if summed else {}


def _measured_line(component: SldComponent, values: Sequence[complex], letter: str):
    return _phases(component.label, values, letter) | _sum(component, values)


def _bus_voltages(diagram: SldDiagram, source: PhasorSource, step: int) -> list[dict[str, str]]:
    """The voltages to earth of the buses and voltmeters, as lines of the table."""
    lines = []
    for place, component in enumerate(diagram.components):
        if component.kind not in ("bus", "Voltmeter") or not (component.in_use and component.label):
            continue
        for entry in source.at(place, step):
            line = {f"U{name}": _polar(v, "V") for name, v in zip("abc", entry.phases)}
            lines.append({"Component": component.label, _AT: place, **line})
    return lines


def _available(value: Callable[[], Sequence]) -> Sequence | None:
    """The values, or ``None`` where the component has none or its label is not unique."""
    try:
        return value()
    except KeyError:
        return None


def _measuring(diagram: SldDiagram) -> list[tuple[int, SldComponent]]:
    return [
        (index, component)
        for index, component in enumerate(diagram.components)
        if component.kind in _CURRENT_TRANSFORMERS and component.in_use and component.label
    ]


def _activations(fault: SldDynamicFault | SldIecFault) -> tuple[SldRelayActivation, ...]:
    try:
        return sld_relay_activations(fault)
    except SldError as error:  # the currents are of use without them
        warnings.warn(f"Without the overcurrent relays: {error}", stacklevel=2)
        return ()


def _relay_times(
    diagram: SldDiagram, activations: Sequence[SldRelayActivation], before: float = inf
) -> tuple[dict[int, Pieces], list[dict[str, str]]]:
    """The time of each module of the relays that act, as a note and as a line.

    As in Elplek, tP, tG and tQ are the times of the phase, the earth and the negative
    sequence current, and R is a fault behind a directional relay. A note has the second
    unit of a recloser relay after the first one. None of them is the first to act if a
    distance relay does so ``before``.
    """
    times: dict[int, dict[tuple[str, int], tuple[str, str]]] = {}
    first, shortest = None, before
    for activation in activations:
        if activation.time_s is not None and activation.acting_place is not None:
            place, time = activation.acting_place, activation.time_s
            texts = (f"{time:.2f}", f"{time:.4g} s")
            if time < shortest:
                first, shortest = (place, activation.quantity or "", activation.unit), time
        elif activation.reverse:
            place, texts = activation.relay_places[0], ("R", "R")
        else:
            continue
        times.setdefault(place, {})[activation.quantity or "", activation.unit] = texts
    notes = {}
    for index, modules in times.items():
        pieces: list[tuple[str, str]] = []
        for name in dict.fromkeys(name for name, _ in modules):
            units = [modules.get((name, unit), ("–", ""))[0] for unit in (1, 2)]
            if units[1] == "–":
                units.pop()
            unit = "" if set(units) <= {"R", "–"} else " s"
            pieces.append((f"\nt{name} " if pieces else f"t{name} ", name))
            for number, text in enumerate(units, start=1):
                if number == 2:
                    pieces.append((" · ", name))
                is_first = (index, name, number) == first
                pieces.append((text, "first" if is_first else name))
            pieces.append((unit, name))
        notes[index] = tuple(pieces)
    columns = [
        (name, unit)
        for name in ("", "P", "G", "Q")
        for unit in (1, 2)
        if any((name, unit) in modules for modules in times.values())
    ]
    lines = [
        {
            "Component": diagram.components[place].label,
            _AT: place,
            **{
                f"t{name}" + (" (2)" if unit == 2 else ""): modules.get((name, unit), ("", ""))[1]
                for name, unit in columns
            },
        }
        for place, modules in times.items()
    ]
    return notes, lines


def _in_ohm(value: complex) -> tuple[complex, str]:
    """A small impedance, as at low voltage, is in milliohm (Elplek has a button for that)."""
    return (value * 1e3, "mΩ") if 0 < abs(value) < _MILLIOHM else (value, "Ω")


def _ohm(value: complex) -> str:
    """R + jX, where a part that is only the rounding of the other one is zero."""
    value, unit = _in_ohm(value)
    parts = [0.0 if abs(x) < 1e-9 * abs(value) else x for x in (value.real, value.imag)]
    return f"{parts[0]:.4g} {'-' if parts[1] < 0 else '+'} j{abs(parts[1]):.4g} {unit}"


def _measured_impedance(value: complex | None) -> str:
    """1e6 ohm stands for a current of nearly zero, as in Elplek."""
    if value is None or abs(value) >= _NO_CURRENT:
        return "–"
    value, unit = _in_ohm(value)
    return f"{abs(value):.4g} {unit} ∠ {degrees(phase(value)):.1f}°"


def _distance_relays(
    fault: SldDynamicFault | SldIecFault, time: float = 0.0
) -> tuple[SldDistanceRelay, ...]:
    try:
        return sld_distance_relays(fault, time_s=time)
    except SldError as error:  # the currents are of use without them
        warnings.warn(f"Without the distance relays: {error}", stacklevel=2)
        return ()


def _distance(
    diagram: SldDiagram, relays: Sequence[SldDistanceRelay], shortest: float
) -> tuple[dict[int, Pieces], list[dict[str, str]]]:
    """The zone and the time of the distance relays, as notes and as lines.

    The impedances are those that Elplek shows: to earth after a line-to-earth fault, and
    between phases after the others. ``shortest`` is the time of the first overcurrent relay.
    """
    times = [r.shown.time_s for r in relays if r.shown.time_s is not None]
    shortest = min([shortest, *times])
    notes: dict[int, Pieces] = {}
    lines = []
    for relay in relays:
        shown = relay.shown
        names = ("a", "b", "c") if relay.function == "ground" else ("ab", "bc", "ca")
        line = {"Component": relay.relay}
        line |= {f"Z{n}": _measured_impedance(z) for n, z in zip(names, shown.impedances)}
        text = ""
        if shown.zone is not None:
            text = tr(f"zone {shown.zone}")
            line["Zone"] = str(shown.zone)
            if shown.time_s is not None:
                text += f"\n{shown.time_s:.4g} s"
                line["t"] = f"{shown.time_s:.4g} s"
        elif any(z is not None and abs(z) < _NO_CURRENT for z in shown.impedances):
            text = tr("outside the zones")
        line[_AT] = relay.place
        lines.append(line)
        if text:
            kind = "first" if shown.time_s is not None and shown.time_s <= shortest else ""
            notes[relay.place] = ((text, kind),)
    return notes, lines


def _relays(
    fault: SldDynamicFault | SldIecFault,
    activations: Sequence[SldRelayActivation],
    time: float = 0.0,
) -> tuple[dict[int, Pieces], list[dict[str, str]], tuple[SldDistanceRelay, ...]]:
    """Those of the overcurrent relays, and what the distance relays measure at a time."""
    diagram, distance = fault.data.diagram, _distance_relays(fault, time)
    times = [a.time_s for a in activations if a.time_s is not None and a.relay is not None]
    zones = [r.shown.time_s for r in distance if r.shown.time_s is not None]
    notes, lines = _relay_times(diagram, activations, min(zones, default=inf))
    more, distances = _distance(diagram, distance, min(times, default=inf))
    return notes | more, lines + distances, distance


def _traces(
    fault: SldDynamicFault | SldIecFault, activations: Sequence[SldRelayActivation]
) -> tuple[RelayTrace, ...]:
    traces = []
    if not activations:  # there are no relays, or their times could not be calculated
        return ()
    for points, activation in zip(sld_relay_fault_currents(fault), activations):
        if activation.time_s is None:
            traces.append(RelayTrace(points))
            continue
        currents, times = zip(*points)
        current = float(np.interp(activation.time_s, times, currents))
        traces.append(RelayTrace(points, activation.time_s, current))
    return tuple(traces)


_Results = tuple[tuple[Frame, ...], tuple[RelayTrace, ...], PhasorSource | None]


def _tell_of_no_earth(diagram: SldDiagram, study: Study, currents: Sequence[complex]) -> None:
    if study.fault in ("le", "lle"):
        for line in no_earth(diagram, study.fault_at, currents):
            warnings.warn(line, stacklevel=1)  # `run_study` takes them as messages


def _dynamic(
    diagram: SldDiagram, study: Study
) -> tuple[tuple[Frame, ...], tuple[RelayTrace, ...], PhasorSource, SldDynamicFault]:
    fault = solve_sld_dynamic_fault(
        diagram, _FAULT_TYPES[study.fault], fault_at=study.fault_at, scenario=study.scenario
    )
    _tell_of_no_earth(diagram, study, fault.fault_currents[0])
    place = _fault_place(diagram, study)
    activations = _activations(fault)
    currents = {
        index: (component, values)
        for index, component in _measuring(diagram)
        if (values := _available(lambda i=index: fault.currents(i))) is not None
    }
    source, frames = dynamic_phasors(fault), []
    for step, time in enumerate(fault.times):
        notes = {}
        lines = [_phases("Fault", fault.fault_currents[step], "I")]
        for index, (component, values) in currents.items():
            notes[index] = _measured(component, values[step])
            lines.append(_measured_line(component, values[step], "I") | {_AT: index})
        if place is not None:
            notes[place] = quantity(_largest(fault.fault_currents[step]), "A")
        # they are given up to the last time, but not at it
        at = min(time, nextafter(fault.times[-1], 0)) if step else 0.0
        relay_notes, relay_lines, distances = _relays(fault, activations, at)
        lines += relay_lines + _bus_voltages(diagram, source, step)
        frame = _frame(time, notes, lines, relay_notes)
        frames.append(replace(frame, distances=distances))
    return tuple(frames), _traces(fault, activations), source, fault


def _iec(diagram: SldDiagram, study: Study) -> _Results:
    fault = solve_sld_iec_fault(
        diagram, _FAULT_TYPES[study.fault], fault_at=study.fault_at,
        impedance_correction=study.impedance_correction,
    )  # fmt: skip
    solution = fault.solution
    _tell_of_no_earth(diagram, study, solution.fault.phase_currents)
    activations = _activations(fault)
    relay_notes, relay_lines, distances = _relays(fault, activations)
    notes = {}
    lines = [_phases("Fault", solution.fault.phase_currents, "I″")]
    lines[0]["Peak ip"] = quantity(solution.peak_current, "A")
    if study.fault == "3ph":  # Elplek calculates it for this fault only
        lines[0]["Breaking Ib"] = quantity(solution.breaking_current, "A")
    for index, component in _measuring(diagram):
        values = _available(lambda i=index: fault[i])
        if values is not None:
            notes[index] = _measured(component, values[0])
            lines.append(_measured_line(component, values[0], "I″") | {_AT: index})
    place = _fault_place(diagram, study)
    if place is not None:
        notes[place] = f"I″ {quantity(_largest(solution.fault.phase_currents), 'A')}"
    source = iec_phasors(fault)
    lines += relay_lines + _bus_voltages(diagram, source, 0)
    frame = replace(_frame(None, notes, lines, relay_notes), distances=distances)
    return (frame,), _traces(fault, activations), source


def _load_flow(diagram: SldDiagram, study: Study) -> _Results:
    result = solve_sld_load_flow(
        diagram, tap_changers=study.tap_changers, scenario=study.scenario,
        calculation="output_voltages" if study.output_voltages else "load_flow",
    )  # fmt: skip
    notes: dict[int, str] = {}
    pieces: dict[int, Pieces] = {}
    taps = dict(zip(result.data.transformer_indices, result.taps)) if study.tap_changers else {}
    lines = []
    for index, (component, state) in enumerate(zip(diagram.components, result.states)):
        label = component.label
        if component.kind in ("bus", "Voltmeter") and component.in_use:
            voltage = result.load_flow.bus_voltages.get(result.data.nodes[index][0])
            if voltage is not None:  # phase to phase, as the others
                notes[index] = quantity(abs(voltage * _LINE), "V")
                lines.append(
                    {"Component": label, _AT: index, "U": _polar(voltage * _LINE, "V")}
                )
            continue
        if component.kind in _CURRENT_TRANSFORMERS and component.in_use and label:
            try:
                current = sld_load_flow_current(result, index)
            except (KeyError, ValueError):  # it is bridged
                continue
            phases = balanced(current)
            notes[index] = _measured(component, phases)
            lines.append({"Component": label, _AT: index, "I": _polar(current, "A")})
            lines[-1] |= _sum(component, phases)
            continue
        if state is None or not label:
            continue
        limit = exceeded_ampacity(component, state.currents[:1])
        others = {}
        if index in taps:
            ratio, change = 1 / (1 + taps[index]), 100 * taps[index]
            others["Tap"] = f"{ratio:.4g} ({change:+.2f} %)"
        if limit:
            others["Limit"] = _limit_text(component, limit)
        values = zip(state.voltages, state.currents, state.powers)
        for end, (voltage, current, power) in enumerate(values, start=1):
            lines.append(
                {
                    "Component": label if len(state.voltages) == 1 else f"{label} ({end})",
                    _AT: index,
                    "U": _polar(voltage, "V"),
                    "I": _polar(current, "A"),
                    "P": quantity(power.real, "W"),
                    "Q": quantity(power.imag, "var"),
                    **(others if end == 1 else {}),
                }
            )
        if component.kind in _POWERS and state.powers:
            power = state.powers[0]  # what goes into a line or a transformer
            notes[index] = f"{quantity(power.real, 'W')}\n{quantity(power.imag, 'var')}"
        if index in taps:
            notes[index] += f"\ntap {ratio:.4g}"
        if limit:
            _add_limit(notes, pieces, index, limit)
    return (_frame(None, notes, lines, pieces),), (), load_flow_phasors(result)


def _limit_text(component: SldComponent, limit: int) -> str:
    return f"I > A{limit} = {quantity(float(component[f'A{limit}']), 'A')}"


def _add_limit(notes: dict[int, str], pieces: dict[int, Pieces], place: int, limit: int) -> None:
    """The ampacity limit that is exceeded, in red below what the note has."""
    own = [(line if number == 0 else f"\n{line}", "own")
           for number, line in enumerate(notes.pop(place).split("\n") if place in notes else ())]
    pieces[place] = (*own, ("\n" * bool(own) + f"I > A{limit}", "first"))  # fmt: skip


def _label(component: SldComponent) -> str:
    """Elplek writes a point where there is no label."""
    return component.label if component.label not in ("", ".") else NO_LABEL


def to_earth(
    diagram: SldDiagram, method: str, fault: str, currents: dict[int, Sequence[complex]]
) -> dict[int, float]:
    """The size of the current to earth of a fault "le" or "lle" at every place."""
    if method == "iec" and fault == "lle":
        # only the sizes of the phase currents are known, and they do not tell of the earth
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # the same ones again
            others = solve_sld_iec_all_buses(diagram, _FAULT_TYPES["le"]).currents
        currents = {place: others.get(place, values) for place, values in currents.items()}
    return {place: abs(sum(values)) for place, values in currents.items()}


def _all_buses(diagram: SldDiagram, study: Study) -> _Results:
    """Elplek's "Short Circuit all buses". The short circuit of the diagram is one of the
    places there; here it is left out if it is at a bus, which has the same current."""
    kind = _FAULT_TYPES[study.fault]
    if study.method == "iec":
        currents = solve_sld_iec_all_buses(
            diagram, kind, impedance_correction=study.impedance_correction
        ).currents
    else:
        currents = solve_sld_superposition_all_buses(
            diagram, kind, scenario=study.scenario
        ).values
    if study.fault in ("le", "lle"):
        for line in no_earth_at(diagram, to_earth(diagram, study.method, study.fault, currents)):
            warnings.warn(line, stacklevel=1)  # `run_study` takes them as messages
    nodes = connect_sld(diagram)
    at_buses = {nodes[i][0] for i in currents if diagram.components[i].kind == "bus"}
    notes, lines, places = {}, [], []
    for place, values in currents.items():
        component = diagram.components[place]
        is_bus = component.kind == "bus"
        if not is_bus and nodes[place][0] in at_buses:
            continue
        notes[place] = quantity(_largest(values), "A")
        line = {"Component": _label(component) if is_bus else "Fault"}
        if study.method == "iec":  # Elplek has the sizes only
            line |= {f"I″{p}": quantity(v, "A") for p, v in zip("abc", values)}
        else:
            line |= {f"I{p}": _polar(v, "A") for p, v in zip("abc", values)}
        lines.append(line | {_AT: place})
        places.append(place)
    return (replace(_frame(None, notes, lines), places=tuple(places)),), (), None


def _steady(diagram: SldDiagram, study: Study) -> _Results:
    """The network without a fault, Elplek's "Yv=i", or with an open line."""
    place = None
    if study.method == "initial-state":
        state = solve_sld_initial_state(diagram, scenario=study.scenario)
    else:
        place = _fault_place(diagram, study)
        if place is not None and diagram.components[place].label in ("", "."):
            # its results are found by its label, which it has not in Elplek
            components = list(diagram.components)
            components[place] = replace(components[place], label=tr("Open line fault"))
            diagram = replace(diagram, components=tuple(components))
        state = solve_sld_open_line_fault(diagram, study.open_phases, scenario=study.scenario)
    source = steady_phasors(state)
    notes, lines = {}, []
    pieces: dict[int, Pieces] = {}
    for index, component in enumerate(diagram.components):
        if not component.label:
            continue
        found: dict[str, dict[str, str]] = {}
        entries = source.at(index)
        for entry in entries:
            line = found.setdefault(entry.name, {"Component": entry.name, _AT: index})
            letter = "I" if entry.unit == "A" else "U"
            line |= {
                f"{letter}{p}": _polar(v, entry.unit) for p, v in zip("abc", entry.phases)
            }
        limit = 0
        if current := next((e for e in entries if e.unit == "A"), None):
            next(iter(found.values())).update(_sum(component, current.phases))
            if limit := exceeded_ampacity(component, current.phases):
                next(iter(found.values()))["Limit"] = _limit_text(component, limit)
        lines += found.values()
        current = next((e.phases for e in entries if e.unit == "A"), None)
        voltage = next((e.phases for e in entries if e.unit == "V"), None)
        if current is None:
            continue
        if component.kind in _CURRENT_TRANSFORMERS or index == place:
            notes[index] = _measured(component, current)
        elif component.kind in _POWERS and voltage is not None:
            power = sum(u * i.conjugate() for u, i in zip(voltage, current))
            notes[index] = f"{quantity(power.real, 'W')}\n{quantity(power.imag, 'var')}"
        if limit:
            _add_limit(notes, pieces, index, limit)
    return (_frame(None, notes, lines, pieces),), (), source


def _sequence_impedances(diagram: SldDiagram, study: Study) -> _Results:
    """Elplek's "Z012" at the fault, or at one bus after another."""
    if study.fault_at == ALL_BUSES:
        apart = set(unsupplied(diagram, breakers=False))
        places = [
            i
            for i, c in enumerate(diagram.components)
            if c.kind == "bus" and c.in_use and i not in apart
        ]
        # a label that no other bus has, to find them by
        named = list(diagram.components)
        for i in places:
            named[i] = replace(named[i], label=f"\0{i}")
        solved = replace(diagram, components=tuple(named))
        labels = [f"\0{i}" for i in places]
    else:
        solved, labels = diagram, [study.fault_at]
        places = [_fault_place(diagram, study)]  # without one, the solver tells why
    notes, lines = {}, []
    for label, place in zip(labels, places):
        found = solve_sld_sequence_impedances(solved, fault_at=label, scenario=study.scenario)
        component = diagram.components[place]
        lines.append(
            {
                "Component": "Fault" if component.kind == "Short Circuit" else _label(component),
                "Z1 (X″)": _ohm(found.positive),
                "Z2 (X″)": _ohm(found.negative),
                "Z0": _ohm(found.zero),
                "Z1 (X′)": _ohm(found.transient),
                "Z2 (X′)": _ohm(found.transient_negative),
                "Z1 (Xd)": _ohm(found.thevenin),
                _AT: place,
            }
        )
        if study.fault_at == ALL_BUSES:  # the others are in the table
            size, unit = _in_ohm(abs(found.positive))
            notes[place] = f"Z1 {size:.4g} {unit}"
        else:
            notes[place] = "\n".join(
                f"Z{n} {_ohm(z)}"
                for n, z in ((1, found.positive), (2, found.negative), (0, found.zero))
            )
    if not lines:
        raise SldError("the diagram has no bus with a source")
    return (replace(_frame(None, notes, lines), places=tuple(places)),), (), None


_CALCULATIONS = {
    "dynamic": _dynamic,
    "iec": _iec,
    "load-flow": _load_flow,
    "initial-state": _steady,
    "open-line": _steady,
    "z012": _sequence_impedances,
}


def _coordination(diagram: SldDiagram, study: Study) -> StudyResult:
    """The fault that is found, with all that a dynamic fault there shows."""
    wanted = study.coordination
    found = coordinate(
        diagram, wanted, _FAULT_TYPES[study.fault], study.scenario, quantity
    )
    title = f"Relay coordination, {FAULT_NAMES[study.fault].lower()} fault"
    frames: tuple[Frame, ...] = (Frame(None),)
    traces, phasors, place = (), None, None
    messages = found.summary
    places = [
        next((i for i, c in enumerate(diagram.components) if c.label == label), None)
        for label in (wanted.downstream, wanted.upstream)
    ]
    if found.diagram is not None:
        there = Study("dynamic", study.fault, scenario=study.scenario)
        frames, traces, phasors, _ = _dynamic(found.diagram, there)
        short = _fault_place(found.diagram, there)
        place = found.place
        if short < len(diagram.components) and (
            diagram.components[short] == found.diagram.components[short]
        ):
            place = short  # it is drawn there already
        dynamic = [frames[0].notes.get(i, "") for i in places]
        simple = [quantity(value, "A") for value in found.currents]
        if (study.fault == "3ph" or wanted.current == "largest") and dynamic != simple:
            messages += (
                "The search takes the voltage before the fault in a simple way, as Elplek does. "
                f"The full calculation in the diagram gives {' and '.join(dynamic)}.",
            )
        moved = []
        for frame in frames:
            notes = dict(frame.notes)
            notes[place] = f"{100 * found.share:.1f} %\n{notes.pop(short)}"
            moved.append(replace(frame, notes=notes))
        frames = tuple(moved)
    elif found.currents is not None:
        labels = wanted.downstream, wanted.upstream
        texts = [quantity(value, "A") for value in found.currents]
        lines = [{"Component": label, "I": text} for label, text in zip(labels, texts)]
        frames = (_frame(None, dict(zip(places, texts)), lines),)
    messages += tuple(drawing_errors(diagram))
    return StudyResult(title, frames, messages, place, traces, phasors,
                       summary=found.summary, can_increase=found.can_increase)  # fmt: skip


def _steady_voltage(source: PhasorSource) -> Callable[[int], complex | None]:
    """The positive sequence voltage at the bus at a place."""

    def read(place: int) -> complex | None:
        found = source.at(place)
        return found[0].sequences()[0] if found else None

    return read


def _voltage_before(fault: SldDynamicFault) -> Callable[[int], complex | None]:
    """The voltage before the fault at the bus at a place."""
    nodes = connect_sld(fault.data.diagram)

    def read(place: int) -> complex | None:
        row = fault._rows.get(nodes[place][0])
        return None if row is None else complex(fault._prefault[row])

    return read


def run_study(diagram: SldDiagram, study: Study) -> StudyResult:
    """Calculate a study. Its errors are those of the functions of the port."""
    if study.three_times_negative is not None:
        diagram = replace(diagram, three_times_negative=study.three_times_negative)
    if study.method == "coordination":
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # each fault of the search has the same ones
            return _coordination(diagram, study)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        calculate = _CALCULATIONS[study.method]
        if study.fault_at == ALL_BUSES and study.is_fault:
            calculate = _all_buses
        frames, traces, phasors, *others = calculate(diagram, study)
    messages = [line for _, line in sld_warning_kinds(diagram)]
    messages += [str(warning.message) for warning in caught]
    scenario = f", scenario {study.scenario}" if study.scenario else ""
    if study.method == "iec":
        scenario = ""
    elif scenario and (loads := loads_without(diagram, study.scenario)):
        labels = ", ".join(_label(diagram.components[i]) for i in loads)
        messages.append(f"Without values in scenario {study.scenario}, where Elplek takes 1 VA "
                        f"at 1 V: {labels}")  # fmt: skip
    apart = unsupplied(diagram, breakers=False)
    if apart:  # the study leaves them out without a word
        messages.append(no_source(diagram, apart))
    messages += drawing_errors(diagram, loads=study.method != "iec")
    if study.method in ("load-flow", "initial-state"):
        messages += filter(None, [far_voltages(diagram, _steady_voltage(phasors))])
    elif study.method == "dynamic" and others:
        messages += filter(None, [far_voltages(diagram, _voltage_before(others[0]))])
    if study.method == "load-flow":
        place = None
        title = "Given terminal voltages" if study.output_voltages else "Load flow"
        title += (" with tap changers" if study.tap_changers else "")
    elif study.method == "initial-state":
        place, title = None, "Network without a fault"
    elif study.method == "open-line":
        place = _fault_place(diagram, study)
        title = "Phase c open" if study.open_phases == 1 else "Phases b and c open"
    elif study.method == "z012":
        place = _fault_place(diagram, study)
        title = "Sequence impedances" + (" at every bus" if study.fault_at == ALL_BUSES else "")
    else:
        place = _fault_place(diagram, study)
        method = "IEC 60909" if study.method == "iec" else "dynamic"
        title = f"{FAULT_NAMES[study.fault]} fault"
        if study.fault_at == ALL_BUSES:
            title += " at every bus"
            method = method if study.method == "iec" else "superposition"
        title += f", {method}"
        if study.method == "iec" and not study.impedance_correction:
            title += ", without impedance correction"
    title += scenario
    return StudyResult(title, frames, tuple(dict.fromkeys(messages)), place, traces, phasors,
                       apart, fault=others[0] if others else None)  # fmt: skip
