"""What the diagram shows at the components: which quantity and which phase, without Qt.

Elplek has three buttons for this: the current, power or power factor of the current
transformers, the voltage of the buses in V or per unit, and the phase or sequence.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from math import sqrt

from ..sld import SldComponent, SldDiagram
from ..sld_notes import relay_note
from .language import tr
from .phasors import Phasors
from .settings import table, value, value_or_zero
from .study import Pieces, StudyResult, quantity

WORST, ZERO = "worst", "0"
PHASES = {
    WORST: "Worst phase",
    "a": "Phase a",
    "b": "Phase b",
    "c": "Phase c",
    "1": "Positive sequence",
    "2": "Negative sequence",
    ZERO: "Zero sequence",
}
CURRENTS = {
    "current": "Current",
    "power": "Power",
    "factor": "Power factor",
    "": "Nothing",
}
VOLTAGES = {
    "": "Nothing",
    "between": "Between phases",
    "earth": "Phase to earth",
    "pu": "Per unit",
}
_BETWEEN = {"a": "ab", "b": "bc", "c": "ca"}
_TRANSFORMER, _SUM = "Current Transformer", "Sum Current Transformer"
_BUSES = ("bus", "Voltmeter")
_LEAST_CURRENT, _LEAST_VOLTAGE = 0.05, 0.1  # below them Elplek takes a power as zero
_TIP_ROWS = 10


@dataclass(frozen=True)
class Shown:
    """The choice of what the diagram shows, with keys of the tables above."""

    phase: str = WORST
    current: str = "current"
    voltage: str = ""


def _one(values: Phasors, phase: str) -> complex:
    if phase in _BETWEEN:
        return values.phases["abc".index(phase)]
    return values.sequences()["120".index(phase)]


def _current_text(values: Phasors, phase: str) -> str:
    if phase == WORST:
        return quantity(max(map(abs, values.phases)), "A")
    return f"I{phase} {quantity(abs(_one(values, phase)), 'A')}"


def _voltage_text(component: SldComponent, values: Phasors, shown: Shown) -> tuple[str, bool]:
    """The voltage, and whether it is outside the limits of the bus.

    A sequence is always that of the voltages to earth: between phases it would have no
    zero sequence.
    """
    phase, form = shown.phase, shown.voltage
    nominal = value_or_zero(component, "Vn")
    if form == "pu" and nominal <= 0:
        form = "between"
    if phase == WORST:
        name = ""
        between = form != "earth"
        size = min(map(abs, values.between_phases() if between else values.phases))
    elif phase in _BETWEEN:
        between = form != "earth"
        name = f"U{_BETWEEN[phase] if between else phase} "
        size = abs((values.between_phases() if between else values.phases)["abc".index(phase)])
    else:
        between, name, size = False, f"U{phase} ", abs(_one(values, phase))
    if form != "pu":
        return name + quantity(size, "V"), False
    size *= (1 if between else sqrt(3)) / nominal
    outside = phase not in ("2", ZERO) and not (
        component["puVmin"] <= size <= component["puVmax"]
    )
    return f"{name}{size:.3f} pu", outside


def power(current: Phasors, voltage: Phasors) -> complex:
    """That of the three phases, as Elplek adds it."""
    return sum(
        u * i.conjugate()
        for u, i in zip(voltage.phases, current.phases)
        if abs(i) >= _LEAST_CURRENT and abs(u) >= _LEAST_VOLTAGE
    )


def _power_text(found: complex, form: str) -> str:
    if form == "power":
        return f"{quantity(found.real, 'W')}\n{quantity(found.imag, 'var')}"
    return f"pf {abs(found.real) / abs(found) if found else 0:.3g}"


def notes(
    diagram: SldDiagram, result: StudyResult, step: int, shown: Shown, method: str
) -> tuple[dict[int, str], dict[int, Pieces]]:
    """The text at each component and, as in `study.Frame`, the texts that are in pieces.

    IEC 60909 has no powers, and shows the currents instead.
    """
    frame, source = result.frames[step], result.phasors
    found, pieces = dict(frame.notes), dict(frame.pieces)
    if source is None:
        return found, pieces
    for place, component in enumerate(diagram.components):
        if not component.in_use:
            continue
        kind = component.kind
        if kind in _BUSES:
            own = found.pop(place, None) if place != result.place else found.get(place)
            text, outside = None, False
            voltage = next((p for p in source.at(place, step) if p.unit == "V"), None)
            if shown.voltage and voltage is not None:
                text, outside = _voltage_text(component, voltage, shown)
            if place == result.place and own is not None:  # the current of the fault
                own = _fault_text(result, step, shown, own)
                text = own if text is None else f"{own}\n{text}"
                outside = False
            if text is not None:
                found[place] = text
                if outside:
                    pieces[place] = ((text, "first"),)
        elif place == result.place and place in found:
            found[place] = _fault_text(result, step, shown, found[place])
        elif kind in (_TRANSFORMER, "Summing Current Transformer") and place in found:
            text = _transformer_text(source.at(place, step), kind, shown, method)
            if text is None:
                del found[place]
            elif text:
                found[place] = text
        elif kind == _SUM and shown.current != "current" and (
            not shown.current or method != "iec"
        ):  # it has no power, as in Elplek
            found.pop(place, None)
    return found, pieces


def _fault_text(result: StudyResult, step: int, shown: Shown, own: str) -> str:
    if shown.phase == WORST:
        return own
    found = result.phasors.at(None, step) or result.phasors.at(result.place, step)
    current = next((p for p in found if p.unit == "A"), None)
    return own if current is None else _current_text(current, shown.phase)


def _transformer_text(
    phasors: tuple[Phasors, ...], kind: str, shown: Shown, method: str
) -> str | None:
    """``None`` for nothing, and an empty text to leave what is there."""
    if not shown.current:
        return None
    current = next((p for p in phasors if p.unit == "A"), None)
    voltage = next((p for p in phasors if p.unit == "V"), None)
    if current is None:
        return ""
    if shown.current == "current" or method == "iec":
        return _current_text(current, shown.phase)
    if kind != _TRANSFORMER or voltage is None:  # as in Elplek
        return None
    return _power_text(power(current, voltage), shown.current)


# -- what the pointer shows


def _parameter(diagram: SldDiagram, place: int, key: str, unit: str) -> str:
    text = value(diagram, place, key) if key else ""
    if unit in ("V", "A", "W", "VA"):
        try:
            return quantity(float(text), unit)
        except ValueError:
            pass
    return f"{text} {unit}".strip()


def _results(phasors: tuple[Phasors, ...], single: bool) -> list[tuple[str, str]]:
    """A line for the current and one for the voltage of each terminal."""
    lines = []
    for entry in phasors:
        letter = "I" if entry.unit == "A" else "U"
        name = letter + (entry.name[entry.name.rfind("(") - 1 :] if entry.name.endswith(")")
                         and not single else "")  # fmt: skip
        values = entry.phases if entry.unit == "A" else entry.between_phases()
        sizes = [quantity(abs(v), entry.unit) for v in values]
        lines.append((name, sizes[0] if len(set(sizes)) == 1 else " · ".join(sizes)))
    return lines


def tip(diagram: SldDiagram, place: int, result: StudyResult | None, step: int = 0) -> str:
    """The parameters and the results of a component, for the pointer that rests on it."""
    component = diagram.components[place]
    if component.kind in ("wire", "Text"):
        return ""
    title = escape(f"{tr(component.kind)} {component.label}".strip())
    parts = [f"<b>{title}</b>" + ("" if component.in_use else tr(" (not in use)"))]
    settings = table(diagram, place)
    several = len(settings.columns) > 1
    rows = []
    for row in settings.rows:
        cells = [_parameter(diagram, place, key, row.unit) for key in row.keys]
        if any(cell and cell.split()[0] != "0" for cell in cells):  # a zero is mostly unused
            rows.append((row.name, cells))
    lines = [("", settings.columns)] if several and rows else []
    lines += rows[:_TIP_ROWS]
    if lines:
        parts.append(_html_table(lines))
    if len(rows) > _TIP_ROWS:
        parts.append(tr(f"and {len(rows) - _TIP_ROWS} more in Properties"))
    if note := relay_note(component):
        lines = "<br>".join(map(escape, note.split("\n")))
        parts.append(f"<b>{escape(tr('Notes'))}</b><br>{lines}")
    if result is not None and result.phasors is not None and component.in_use:
        phasors = result.phasors.at(place, step)
        if place == result.place and component.kind == "Short Circuit":
            phasors += result.phasors.at(None, step)
        ends = {p.name for p in phasors}
        found = [(name, (text,)) for name, text in _results(phasors, len(ends) == 1)]
        relay = "elay" in component.kind and result.frames[step].notes.get(place)
        if relay:
            acts = tr("Acts") if any(map(str.isdigit, relay)) else ""
            parts = [relay.replace("\n", " · ")] if "distance relay" in component.kind else (
                relay.split("\n")
            )
            found += [(acts, (line,)) for line in parts]
    elif result is not None and place in result.frames[step].notes:
        lines = [line.partition(" ") for line in result.frames[step].notes[place].split("\n")]
        impedances = lines[0][0].startswith("Z")
        found = [(name, (text,)) for name, _, text in lines] if impedances else [
            ("I", (result.frames[step].notes[place],))
        ]
    else:
        found = []
    if found:
        time = result.frames[step].time
        moment = "" if time is None else f", t = {time:g} s"
        parts.append(f"<b>{escape(tr(result.title))}{moment}</b>")
        parts.append(_html_table(found))
    return "".join(f"<div>{part}</div>" for part in parts)


def _html_table(lines) -> str:
    return "<table cellspacing='0'>" + "".join(
        f"<tr><td>{escape(name)}&nbsp;&nbsp;</td>"
        + "".join(f"<td>{escape(cell)}&nbsp;&nbsp;</td>" for cell in cells) + "</tr>"
        for name, cells in lines
    ) + "</table>"  # fmt: skip
