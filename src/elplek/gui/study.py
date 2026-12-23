"""The calculations of the graphical interface and what it shows at each component.

This does not use Qt. `run_study` calls the functions of the port directly;
``StudyResult.command`` is the `pyplek` command that does the same.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Sequence
from cmath import phase
from dataclasses import dataclass, field
from math import degrees

from ..sld import SldComponent, SldDiagram
from ..sld_dynamic_fault import SldDynamicFault, solve_sld_dynamic_fault
from ..sld_iec60909 import SldIecFault, solve_sld_iec_fault
from ..sld_load_flow import _LINE, solve_sld_load_flow
from ..sld_relays import sld_relay_activations
from ..sld_warnings import sld_warning_kinds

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
_NOISE = 1e-4  # A, V, W or var: what the calculation leaves of a value that is zero


@dataclass(frozen=True)
class Study:
    """What to calculate. ``method`` is "dynamic", "iec" or "load-flow".

    ``fault_at`` is the label of a component at the faulted bus, or ``None`` for the short
    circuit of the diagram.
    """

    method: str
    fault: str = "3ph"
    fault_at: str | None = None
    tap_changers: bool = False


@dataclass(frozen=True)
class Frame:
    """The results at a time, which is ``None`` for a study without times.

    ``notes`` has the text to show at a component, by its place in the diagram, and
    ``rows`` the table: the component, the quantity and the value.
    """

    time: float | None
    notes: dict[int, str] = field(default_factory=dict)
    rows: tuple[tuple[str, str, str], ...] = ()


@dataclass(frozen=True)
class StudyResult:
    title: str
    command: str
    frames: tuple[Frame, ...]
    messages: tuple[str, ...] = ()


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


def _command(study: Study, name: str) -> str:
    file = f'"{name}"' if " " in name else name
    if study.method == "load-flow":
        return f"pyplek load-flow {file}" + (" --tap-changers" if study.tap_changers else "")
    command = "iec" if study.method == "iec" else "fault"
    text = f"pyplek {command} {file} --type {study.fault} --ct"
    if study.fault_at is not None:
        text += f' --at "{study.fault_at}"' if " " in study.fault_at else f" --at {study.fault_at}"
    return text


def _fault_place(diagram: SldDiagram, study: Study) -> int | None:
    """The component at which the current of the fault is shown."""
    for index, component in enumerate(diagram.components):
        if study.fault_at is None:
            if component.kind == "Short Circuit" and component.in_use:
                return index
        elif component.label == study.fault_at:
            return index
    return None


def _phase_rows(label: str, values: Sequence[complex], unit: str, letter: str):
    for name, value in zip("abc", values):
        yield label, f"{letter}{name}", _polar(value, unit)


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
    diagram: SldDiagram, fault: SldDynamicFault | SldIecFault
) -> tuple[dict[int, str], list[tuple[str, str, str]]]:
    """The shortest time of each relay that acts, as a note and as a row."""
    times: dict[str, float] = {}
    for activation in sld_relay_activations(fault):
        if activation.time_s is not None and activation.relay is not None:
            known = times.get(activation.relay, activation.time_s)
            times[activation.relay] = min(known, activation.time_s)
    notes = {
        index: f"{times[component.label]:.4g} s"
        for index, component in enumerate(diagram.components)
        if component.label in times and "elay" in component.kind
    }
    return notes, [(label, "t", f"{time:.4g} s") for label, time in times.items()]


def _dynamic(diagram: SldDiagram, study: Study) -> tuple[Frame, ...]:
    fault = solve_sld_dynamic_fault(diagram, _FAULT_TYPES[study.fault], fault_at=study.fault_at)
    place = _fault_place(diagram, study)
    relay_notes, relay_rows = _relay_times(diagram, fault)
    currents = {
        index: (component.label, values)
        for index, component in _measuring(diagram)
        if (values := _available(lambda c=component: fault.currents(c.label))) is not None
    }
    frames = []
    for step, time in enumerate(fault.times):
        notes = dict(relay_notes)
        rows = list(_phase_rows("Fault", fault.fault_currents[step], "A", "I"))
        for index, (label, values) in currents.items():
            notes[index] = _measured(diagram.components[index], values[step])
            rows += _phase_rows(label, values[step], "A", "I")
        if place is not None:
            notes[place] = quantity(_largest(fault.fault_currents[step]), "A")
        frames.append(Frame(time, notes, (*rows, *relay_rows)))
    return tuple(frames)


def _iec(diagram: SldDiagram, study: Study) -> tuple[Frame, ...]:
    fault = solve_sld_iec_fault(diagram, _FAULT_TYPES[study.fault], fault_at=study.fault_at)
    solution = fault.solution
    notes, relay_rows = _relay_times(diagram, fault)
    rows = list(_phase_rows("Fault", solution.fault.phase_currents, "A", "I″"))
    rows.append(("Fault", "ip", quantity(solution.peak_current, "A")))
    if study.fault == "3ph":  # Elplek calculates it for this fault only
        rows.append(("Fault", "Ib", quantity(solution.breaking_current, "A")))
    for index, component in _measuring(diagram):
        values = _available(lambda c=component: fault[c.label])
        if values is not None:
            notes[index] = _measured(component, values[0])
            rows += _phase_rows(component.label, values[0], "A", "I″")
    place = _fault_place(diagram, study)
    if place is not None:
        notes[place] = f"I″ {quantity(_largest(solution.fault.phase_currents), 'A')}"
    return (Frame(None, notes, (*rows, *relay_rows)),)


def _load_flow(diagram: SldDiagram, study: Study) -> tuple[Frame, ...]:
    result = solve_sld_load_flow(diagram, tap_changers=study.tap_changers)
    notes: dict[int, str] = {}
    rows = []
    for index, (component, state) in enumerate(zip(diagram.components, result.states)):
        label = component.label
        if component.kind in ("bus", "Voltmeter") and component.in_use:
            voltage = result.load_flow.bus_voltages.get(result.data.nodes[index][0])
            if voltage is not None:  # phase to phase, as the others
                notes[index] = quantity(abs(voltage * _LINE), "V")
                rows.append((label, "U", _polar(voltage * _LINE, "V")))
            continue
        if state is None or not label:
            continue
        several = len(state.voltages) > 1
        ends = [f" {end + 1}" if several else "" for end in range(len(state.voltages))]
        for end, voltage in zip(ends, state.voltages):
            rows.append((label, f"U{end}", _polar(voltage, "V")))
        for end, current, power in zip(ends, state.currents, state.powers):
            rows.append((label, f"I{end}", _polar(current, "A")))
            rows.append((label, f"P{end}", quantity(power.real, "W")))
            rows.append((label, f"Q{end}", quantity(power.imag, "var")))
        if component.kind in _CURRENT_TRANSFORMERS and state.currents:
            notes[index] = quantity(abs(state.currents[0]), "A")
        elif component.kind in _POWERS and state.powers:
            power = state.powers[0]
            notes[index] = f"{quantity(power.real, 'W')}\n{quantity(power.imag, 'var')}"
    return (Frame(None, notes, tuple(rows)),)


def run_study(diagram: SldDiagram, study: Study, name: str = "diagram.sld") -> StudyResult:
    """Calculate a study. Its errors are those of the functions of the port."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        calculate = {"dynamic": _dynamic, "iec": _iec, "load-flow": _load_flow}[study.method]
        frames = calculate(diagram, study)
    messages = [line for _, line in sld_warning_kinds(diagram)]
    messages += [str(warning.message) for warning in caught]
    if study.method == "load-flow":
        title = "Load flow" + (" with tap changers" if study.tap_changers else "")
    else:
        method = "IEC 60909" if study.method == "iec" else "dynamic"
        title = f"{FAULT_NAMES[study.fault]} fault, {method}"
    return StudyResult(title, _command(study, name), frames, tuple(dict.fromkeys(messages)))
