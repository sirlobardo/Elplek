"""The calculations of the graphical interface and what it shows at each component.

This does not use Qt. `run_study` calls the functions of the port directly.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Sequence
from cmath import phase
from dataclasses import dataclass, field, replace
from math import degrees

import numpy as np

from ..sld import SldComponent, SldDiagram, connect_sld
from ..sld_all_buses import solve_sld_superposition_all_buses
from ..sld_dynamic_fault import SldDynamicFault, solve_sld_dynamic_fault
from ..sld_iec60909 import SldIecFault, solve_sld_iec_fault
from ..sld_iec_all_buses import solve_sld_iec_all_buses
from ..sld_load_flow import _LINE, solve_sld_load_flow
from ..sld_load_flow_currents import sld_load_flow_current
from ..sld_relay_characteristics import sld_relay_fault_currents
from ..sld_relays import SldRelayActivation, sld_relay_activations
from ..sld_warnings import sld_warning_kinds
from .phasors import (
    PhasorSource,
    balanced,
    dynamic_phasors,
    iec_phasors,
    load_flow_phasors,
)
from .problems import no_source, unsupplied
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
)
Pieces = tuple[tuple[str, str], ...]
ALL_BUSES = "\0all"  # in place of a label: a fault at every bus, one after another
NO_LABEL = "(no label)"
_NOISE = 1e-4  # A, V, W or var: what the calculation leaves of a value that is zero


@dataclass(frozen=True)
class Study:
    """What to calculate. ``method`` is "dynamic", "iec" or "load-flow".

    ``fault_at`` is the label of a component at the faulted bus, or ``None`` for the short
    circuit of the diagram, or `ALL_BUSES`. ``three_times_negative`` tells whether the relays
    use 3*I2 or I2, and ``None`` leaves it to the file. ``scenario`` is "A", "B" or "C", or
    ``None`` for the loads' own values. IEC 60909 has no loads.
    """

    method: str
    fault: str = "3ph"
    fault_at: str | None = None
    tap_changers: bool = False
    three_times_negative: bool | None = None
    scenario: str | None = None


@dataclass(frozen=True)
class Frame:
    """The results at a time, which is ``None`` for a study without times.

    ``notes`` has the text to show at a component, by its place in the diagram. ``rows``
    has a line of the table for each component, or for each of its terminals, with an
    empty text where it has no value for one of the ``columns``. ``pieces`` has the notes of
    the relays in pieces with what each one is: "P", "G", "Q", "" for a simple relay, or
    "first" for the module that acts before all the others. ``places`` are the components of
    the rows, if their names do not tell them.
    """

    time: float | None
    notes: dict[int, str] = field(default_factory=dict)
    columns: tuple[str, ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    pieces: dict[int, Pieces] = field(default_factory=dict)
    places: tuple[int, ...] = ()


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
    """

    title: str
    frames: tuple[Frame, ...]
    messages: tuple[str, ...] = ()
    place: int | None = None
    traces: tuple[RelayTrace, ...] = ()
    phasors: PhasorSource | None = None
    apart: tuple[int, ...] = ()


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
    for index, component in enumerate(diagram.components):
        if study.fault_at is None:
            if component.kind == "Short Circuit" and component.in_use:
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
    columns = tuple(dict.fromkeys(name for line in lines for name in line))
    relays = relays or {}
    notes = {i: "".join(text for text, _ in pieces) for i, pieces in relays.items()} | notes
    rows = tuple(tuple(line.get(column, "") for column in columns) for line in lines)
    return Frame(time, notes, columns, rows, relays)


def _phases(label: str, values: Sequence[complex], letter: str) -> dict[str, str]:
    currents = {f"{letter}{name}": _polar(value, "A") for name, value in zip("abc", values)}
    return {"Component": label, **currents}


def _measured_line(component: SldComponent, values: Sequence[complex], letter: str):
    line = _phases(component.label, values, letter)
    if component.kind == "Sum Current Transformer":
        line["Sum"] = _polar(sum(values), "A")
    return line


def _bus_voltages(diagram: SldDiagram, source: PhasorSource, step: int) -> list[dict[str, str]]:
    """The voltages to earth of the buses and voltmeters, as lines of the table."""
    lines = []
    for place, component in enumerate(diagram.components):
        if component.kind not in ("bus", "Voltmeter") or not (component.in_use and component.label):
            continue
        for entry in source.at(place, step):
            line = {f"U{name}": _polar(v, "V") for name, v in zip("abc", entry.phases)}
            lines.append({"Component": component.label, **line})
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


def _relay_times(
    diagram: SldDiagram, activations: Sequence[SldRelayActivation]
) -> tuple[dict[int, Pieces], list[dict[str, str]]]:
    """The time of each module of the relays that act, as a note and as a line.

    As in Elplek, tP, tG and tQ are the times of the phase, the earth and the negative
    sequence current, and R is a fault behind a directional relay. A note has the second
    unit of a recloser relay after the first one.
    """
    times: dict[str, dict[tuple[str, int], tuple[str, str]]] = {}
    first, shortest = None, float("inf")
    for activation in activations:
        if activation.time_s is not None and activation.relay is not None:
            label, time = activation.relay, activation.time_s
            texts = (f"{time:.2f}", f"{time:.4g} s")
            if time < shortest:
                first, shortest = (label, activation.quantity or "", activation.unit), time
        elif activation.reverse:
            label, texts = activation.relays[0], ("R", "R")
        else:
            continue
        times.setdefault(label, {})[activation.quantity or "", activation.unit] = texts
    notes = {}
    for index, component in enumerate(diagram.components):
        if component.label not in times or "elay" not in component.kind:
            continue
        modules = times[component.label]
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
                is_first = (component.label, name, number) == first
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
            "Component": label,
            **{
                f"t{name}" + (" (2)" if unit == 2 else ""): modules.get((name, unit), ("", ""))[1]
                for name, unit in columns
            },
        }
        for label, modules in times.items()
    ]
    return notes, lines


def _traces(
    fault: SldDynamicFault | SldIecFault, activations: Sequence[SldRelayActivation]
) -> tuple[RelayTrace, ...]:
    traces = []
    for points, activation in zip(sld_relay_fault_currents(fault), activations):
        if activation.time_s is None:
            traces.append(RelayTrace(points))
            continue
        currents, times = zip(*points)
        current = float(np.interp(activation.time_s, times, currents))
        traces.append(RelayTrace(points, activation.time_s, current))
    return tuple(traces)


_Results = tuple[tuple[Frame, ...], tuple[RelayTrace, ...], PhasorSource | None]


def _dynamic(diagram: SldDiagram, study: Study) -> _Results:
    fault = solve_sld_dynamic_fault(
        diagram, _FAULT_TYPES[study.fault], fault_at=study.fault_at, scenario=study.scenario
    )
    place = _fault_place(diagram, study)
    activations = sld_relay_activations(fault)
    relay_notes, relay_lines = _relay_times(diagram, activations)
    currents = {
        index: (component, values)
        for index, component in _measuring(diagram)
        if (values := _available(lambda c=component: fault.currents(c.label))) is not None
    }
    source, frames = dynamic_phasors(fault), []
    for step, time in enumerate(fault.times):
        notes = {}
        lines = [_phases("Fault", fault.fault_currents[step], "I")]
        for index, (component, values) in currents.items():
            notes[index] = _measured(component, values[step])
            lines.append(_measured_line(component, values[step], "I"))
        if place is not None:
            notes[place] = quantity(_largest(fault.fault_currents[step]), "A")
        lines += relay_lines + _bus_voltages(diagram, source, step)
        frames.append(_frame(time, notes, lines, relay_notes))
    return tuple(frames), _traces(fault, activations), source


def _iec(diagram: SldDiagram, study: Study) -> _Results:
    fault = solve_sld_iec_fault(diagram, _FAULT_TYPES[study.fault], fault_at=study.fault_at)
    solution = fault.solution
    activations = sld_relay_activations(fault)
    relay_notes, relay_lines = _relay_times(diagram, activations)
    notes = {}
    lines = [_phases("Fault", solution.fault.phase_currents, "I″")]
    lines[0]["Peak ip"] = quantity(solution.peak_current, "A")
    if study.fault == "3ph":  # Elplek calculates it for this fault only
        lines[0]["Breaking Ib"] = quantity(solution.breaking_current, "A")
    for index, component in _measuring(diagram):
        values = _available(lambda c=component: fault[c.label])
        if values is not None:
            notes[index] = _measured(component, values[0])
            lines.append(_measured_line(component, values[0], "I″"))
    place = _fault_place(diagram, study)
    if place is not None:
        notes[place] = f"I″ {quantity(_largest(solution.fault.phase_currents), 'A')}"
    source = iec_phasors(fault)
    lines += relay_lines + _bus_voltages(diagram, source, 0)
    frame = _frame(None, notes, lines, relay_notes)
    return (frame,), _traces(fault, activations), source


def _load_flow(diagram: SldDiagram, study: Study) -> _Results:
    result = solve_sld_load_flow(
        diagram, tap_changers=study.tap_changers, scenario=study.scenario
    )
    notes: dict[int, str] = {}
    lines = []
    for index, (component, state) in enumerate(zip(diagram.components, result.states)):
        label = component.label
        if component.kind in ("bus", "Voltmeter") and component.in_use:
            voltage = result.load_flow.bus_voltages.get(result.data.nodes[index][0])
            if voltage is not None:  # phase to phase, as the others
                notes[index] = quantity(abs(voltage * _LINE), "V")
                lines.append({"Component": label, "U": _polar(voltage * _LINE, "V")})
            continue
        if component.kind in _CURRENT_TRANSFORMERS and component.in_use and label:
            try:
                current = sld_load_flow_current(result, label)
            except (KeyError, ValueError):  # the label is not unique, or it is bridged
                continue
            notes[index] = _measured(component, balanced(current))
            lines.append({"Component": label, "I": _polar(current, "A")})
            continue
        if state is None or not label:
            continue
        values = zip(state.voltages, state.currents, state.powers)
        for end, (voltage, current, power) in enumerate(values, start=1):
            lines.append(
                {
                    "Component": label if len(state.voltages) == 1 else f"{label} ({end})",
                    "U": _polar(voltage, "V"),
                    "I": _polar(current, "A"),
                    "P": quantity(power.real, "W"),
                    "Q": quantity(power.imag, "var"),
                }
            )
        if component.kind in _POWERS and state.powers:
            power = state.powers[0]
            notes[index] = f"{quantity(power.real, 'W')}\n{quantity(power.imag, 'var')}"
    return (_frame(None, notes, lines),), (), load_flow_phasors(result)


def _label(component: SldComponent) -> str:
    """Elplek writes a point where there is no label."""
    return component.label if component.label not in ("", ".") else NO_LABEL


def _all_buses(diagram: SldDiagram, study: Study) -> _Results:
    """Elplek's "Short Circuit all buses". The short circuit of the diagram is one of the
    places there; here it is left out if it is at a bus, which has the same current."""
    kind = _FAULT_TYPES[study.fault]
    if study.method == "iec":
        currents = solve_sld_iec_all_buses(diagram, kind).currents
    else:
        currents = solve_sld_superposition_all_buses(
            diagram, kind, scenario=study.scenario
        ).values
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
        lines.append(line)
        places.append(place)
    return (replace(_frame(None, notes, lines), places=tuple(places)),), (), None


def run_study(diagram: SldDiagram, study: Study) -> StudyResult:
    """Calculate a study. Its errors are those of the functions of the port."""
    if study.three_times_negative is not None:
        diagram = replace(diagram, three_times_negative=study.three_times_negative)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        calculate = {"dynamic": _dynamic, "iec": _iec, "load-flow": _load_flow}[study.method]
        if study.fault_at == ALL_BUSES and study.method != "load-flow":
            calculate = _all_buses
        frames, traces, phasors = calculate(diagram, study)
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
    if study.method == "load-flow":
        place = None
        title = "Load flow" + (" with tap changers" if study.tap_changers else "")
    else:
        place = _fault_place(diagram, study)
        method = "IEC 60909" if study.method == "iec" else "dynamic"
        title = f"{FAULT_NAMES[study.fault]} fault"
        if study.fault_at == ALL_BUSES:
            title += " at every bus"
            method = method if study.method == "iec" else "superposition"
        title += f", {method}"
    title += scenario
    return StudyResult(title, frames, tuple(dict.fromkeys(messages)), place, traces, phasors,
                       apart)  # fmt: skip
