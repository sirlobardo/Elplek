"""The reports of Elplek: the results of a study, and the parameters of the components.

A report is made of facts and tables, which `as_text` and `as_html` write. This does not use Qt.
"""

from __future__ import annotations

import re
import textwrap
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from html import escape
from itertools import groupby

from ..sld import SldComponent, SldDiagram
from ..sld_relay_groups import _PARAMETER_SETS
from ..sld_symbols import SLD_SYMBOLS
from . import settings
from .edit import BREAKERS, is_closed
from .language import tr
from .notes import Shown, _voltage_text, power
from .phasors import Phasors
from .study import (
    ALL_BUSES,
    PhasorSource,
    Study,
    StudyResult,
    _polar,
    quantity,
)

_CURRENT_TRANSFORMERS = settings.CURRENT_TRANSFORMERS
_WITHOUT_REPORT = ("wire", "Ground", "Text", "Terminating Star", "Short Circuit", "Open line fault")
_NEW_BUS = 1000.0  # V, the nominal voltage of a bus until it is changed
_FEW = 8  # parameters, up to which each component has a line, and not a column
_WIDE = 100  # characters of a line of a table, above which a page is turned
# of the withstand curves of transformers: how they are drawn, and the factors of 1
_DRAWING = ("color_", "thickness_", "spare_", "nameV_", "nameT_")
_FACTORS = ("curr_factor_", "time_factor_")
_ACTIVATION = re.compile(r"([\d.]+(?:e[+-]?\d+)?) s")


@dataclass(frozen=True)
class Table:
    """The first column has names, and the others have values. ``remark`` is a line above it."""

    title: str
    columns: tuple[str, ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    remark: str = ""


@dataclass(frozen=True)
class Fraction:
    over: str
    under: str


@dataclass(frozen=True)
class Formula:
    """An equation, whose parts are texts and fractions. ``Z_1`` is a Z with a small 1 below."""

    title: str
    parts: tuple[str | Fraction, ...]
    remark: str = ""


@dataclass(frozen=True)
class Report:
    """Its texts are in the language of the window already."""

    title: str
    facts: tuple[tuple[str, str], ...] = ()
    messages: tuple[str, ...] = ()
    tables: tuple[Table | Formula, ...] = ()


def marked(diagram: SldDiagram) -> tuple[int, ...]:
    """The components of the reports, if not all of them are wanted."""
    return tuple(i for i, c in enumerate(diagram.components) if c.marked)


def _name(component: SldComponent) -> str:
    return component.label or tr(component.kind)


def _table(
    title: str, lines: Sequence[dict[str, str]], remark: str = "", order: Sequence[str] = ()
) -> Table:
    """A table with the columns that have a value in one of the lines, first those of ``order``."""
    columns = [name for name in dict.fromkeys((*order, *(n for line in lines for n in line)))
               if any(line.get(name) for line in lines)]  # fmt: skip
    rows = tuple(tuple(line.get(name, "") for name in columns) for line in lines)
    return Table(_heading(title), tuple(map(tr, columns)), rows, tr(remark))


def _heading(title: str) -> str:
    title = tr(title)
    return title[:1].upper() + title[1:]


def _facts(
    diagram: SldDiagram, file: str, comments: str, now: datetime | None
) -> list[tuple[str, str]]:
    facts = [("Title", diagram.title), ("File", file)]
    facts.append(("Date", f"{now or datetime.now():%Y-%m-%d %H:%M}"))
    facts.append(("Frequency", f"{diagram.frequency:g} Hz"))
    facts.append(("Components", str(len(diagram.components))))
    opened = [_name(c) for c in diagram.components if c.kind in BREAKERS and not is_closed(c)]
    facts.append(("Open breakers", ", ".join(opened) or tr("None")))
    facts.append(("Comments", comments.strip()))
    return facts


def _written(facts: Iterable[tuple[str, str]]) -> tuple[tuple[str, str], ...]:
    return tuple((tr(name), text) for name, text in facts if text)


# -- the results


def _time(line: dict[str, str]) -> float:
    """When the first module of a relay acts."""
    found = [float(match[1]) for name, text in line.items()
             if name.startswith("t") and (match := _ACTIVATION.fullmatch(text))]  # fmt: skip
    return min(found, default=float("inf"))


def _phasors(source: PhasorSource, place: int | None, step: int, unit: str) -> list[Phasors]:
    return [entry for entry in source.at(place, step) if entry.unit == unit]


def _sequence_line(entry: Phasors, letter: str) -> dict[str, str]:
    one, two, zero = entry.sequences()
    values = (("1", one), ("2", two), ("0", zero))
    line = {f"{letter}{name}": _polar(value, entry.unit) for name, value in values}
    return {"Component": entry.name, **line}


def _group_title(kind: str) -> str:
    if kind in _CURRENT_TRANSFORMERS:
        return "Currents of the current transformers"
    if kind in settings.DISTANCE:
        return "Distance relays"
    if "elay" in kind:
        return "Activation times of the relays"
    if kind in ("bus", "Voltmeter"):
        return "Voltages of the buses"
    return "Currents and powers"


def _with_powers(source: PhasorSource, place: int, step: int) -> dict[str, str]:
    """The power through a current transformer, where Elplek has it."""
    current = next(iter(_phasors(source, place, step, "A")), None)
    voltage = next(iter(_phasors(source, place, step, "V")), None)
    if current is None or voltage is None:
        return {}
    found = power(current, voltage)
    return {"P": quantity(found.real, "W"), "Q": quantity(found.imag, "var")}


def _per_unit(source: PhasorSource, component: SldComponent, place: int, step: int):
    """The least voltage between phases, and whether it is outside the limits of the bus."""
    voltage = next(iter(_phasors(source, place, step, "V")), None)
    if voltage is None or settings.value_or_zero(component, "Vn") <= 0:
        return {}
    text, outside = _voltage_text(component, voltage, Shown(voltage="pu"))
    nominal = settings.value_or_zero(component, "Vn")
    least = min(map(abs, voltage.between_phases())) / nominal
    if nominal == _NEW_BUS and (0.01 < least < 0.5 or least > 2):
        return {"Limits": tr("Vn is still 1000 V")}
    return {"Per unit": text, "Limits": tr("outside the limits") if outside else ""}


def results_report(
    diagram: SldDiagram,
    result: StudyResult,
    study: Study,
    *,
    step: int = 0,
    places: Sequence[int] | None = None,
    file: str = "",
    comments: str = "",
    now: datetime | None = None,
) -> Report:
    """What Elplek's report has, for one time of the study.

    ``places`` are the components that are wanted, or ``None`` for all of them. The fault is
    always there.
    """
    frame, source, components = result.frames[step], result.phasors, diagram.components
    wanted = set(range(len(components)) if places is None else places)
    facts = _facts(diagram, file, comments, now)
    facts.insert(3, ("Calculation", tr(result.title)))
    if frame.time is not None:
        facts.insert(4, ("Time", f"{frame.time:g} s"))
    if study.is_fault or study.method in ("coordination", "open-line"):
        if study.fault_at == ALL_BUSES:
            pass
        elif study.fault_at is not None:
            facts.insert(4, ("Place of the fault", study.fault_at))
        elif result.place is not None:
            place = components[result.place]
            drawn = place.kind in ("Short Circuit", "Open line fault")
            name = tr("At the symbol in the diagram") if drawn else _name(place)
            facts.insert(4, ("Place of the fault", name))
    groups: dict[str, list[dict[str, str]]] = {}
    at_places = frame.row_places or (None,) * len(frame.rows)
    steady = study.method in ("initial-state", "open-line")
    single = study.fault_at == ALL_BUSES or study.method == "z012"
    for row, place in zip(frame.rows, at_places):
        if place is not None and place not in wanted:
            continue
        line = {name: text for name, text in zip(frame.columns, row) if text}
        component = None if place is None else components[place]
        if component is None or line["Component"] in ("Fault", "(no label)"):
            line["Component"] = tr(line["Component"])
        if single:
            title = "Sequence impedances" if study.method == "z012" else "Fault currents"
        elif component is None:
            title = "Current of the fault"
        else:
            title = _group_title(component.kind)
            if source is not None and steady and component.kind == "Current Transformer":
                line |= _with_powers(source, place, step)
            no_fault = study.method in ("load-flow", "initial-state")
            if source is not None and no_fault and component.kind == "bus":
                line |= _per_unit(source, component, place, step)
            if title == "Currents and powers":
                title = component.kind
        groups.setdefault(title, []).append(line)
    if "Activation times of the relays" in groups:
        groups["Activation times of the relays"].sort(key=_time)
    if "Distance relays" in groups:
        groups["Distance relays"].sort(key=_time)
    tables = [_table(title, lines, order=frame.columns) for title, lines in groups.items()]
    if source is not None and not single:
        if study.is_fault or study.method == "coordination":
            tables += _other_currents(diagram, source, step, wanted)
        if study.method not in ("load-flow", "initial-state") and study.fault != "3ph" or (
            study.method == "open-line"
        ):
            tables += _sequences(diagram, source, step, wanted, study)
    return Report(tr("Report of results"), _written(facts), tuple(map(tr, result.messages)),
                  tuple(tables))  # fmt: skip


def _other_currents(
    diagram: SldDiagram, source: PhasorSource, step: int, wanted: set[int]
) -> list[Table]:
    """The currents of the sources, lines, transformers and so on during a fault."""
    groups: dict[str, list[dict[str, str]]] = {}
    for place, component in enumerate(diagram.components):
        kind = component.kind
        if place not in wanted or kind in (*_CURRENT_TRANSFORMERS, "bus", "Voltmeter"):
            continue
        if kind in _WITHOUT_REPORT or "elay" in kind or not component.in_use:
            continue
        for number, entry in enumerate(_phasors(source, place, step, "A")):
            if kind == settings.MUTUAL and number % 3 == 2:
                continue  # the middle of a line
            line = {f"I{phase}": _polar(value, "A") for phase, value in zip("abc", entry.phases)}
            groups.setdefault(kind, []).append({"Component": entry.name, **line})
    return [_table(kind, lines) for kind, lines in groups.items()]


def _sequences(
    diagram: SldDiagram, source: PhasorSource, step: int, wanted: set[int], study: Study
) -> list[Table]:
    """The symmetrical components, which a balanced fault does not need."""
    currents, voltages = [], []
    if study.method != "open-line":
        currents += [_sequence_line(entry, "I") for entry in _phasors(source, None, step, "A")]
        voltages += [_sequence_line(entry, "U") for entry in _phasors(source, None, step, "V")]
    for place, component in enumerate(diagram.components):
        if place not in wanted or not (component.in_use and component.label):
            continue
        if component.kind in _CURRENT_TRANSFORMERS:
            currents += [_sequence_line(e, "I") for e in _phasors(source, place, step, "A")]
        elif component.kind in ("bus", "Voltmeter"):
            voltages += [_sequence_line(e, "U") for e in _phasors(source, place, step, "V")]
    remark = "Positive (1), negative (2) and zero (0) sequence"
    return [
        _table(title, lines, remark)
        for title, lines in (("Symmetrical components of the currents", currents),
                             ("Symmetrical components of the voltages", voltages))
        if lines
    ]  # fmt: skip


# -- the parameters


def parameter_report(
    diagram: SldDiagram,
    *,
    places: Sequence[int] | None = None,
    all_groups: bool = True,
    meanings: bool = False,
    zeros: bool = False,
    file: str = "",
    comments: str = "",
    now: datetime | None = None,
) -> Report:
    """The data of the components by kind, as in Elplek's parameter report.

    Relays with groups of settings have all of them, or with ``all_groups`` off only the one in
    use. ``meanings`` adds what each parameter is, and ``zeros`` those that are zero.
    """
    wanted = range(len(diagram.components)) if places is None else places
    kinds: dict[str, list[int]] = {}
    for place in wanted:
        kind = diagram.components[place].kind
        if kind not in _WITHOUT_REPORT:
            kinds.setdefault(kind, []).append(place)
    tables = []
    if kinds:
        numbers = [{"Kind": _heading(kind), "Number": str(len(found))}
                   for kind, found in kinds.items()]  # fmt: skip
        tables.append(_table("Components", numbers))
    for kind, found in kinds.items():
        if kind in BREAKERS:
            tables.append(_table(kind, [
                {"Component": _named(diagram, i),
                 "State": tr("Closed" if is_closed(diagram.components[i]) else "Open")}
                for i in found
            ]))  # fmt: skip
        elif kind in settings.COMBINED or kind in settings.DISTANCE:
            for place in found:
                tables += _relay_tables(diagram, place, all_groups, meanings, zeros)
        else:
            tables += _kind_tables(diagram, kind, found, meanings, zeros)
    messages = () if zeros else (tr("Parameters that are zero are left out"),)
    return Report(tr("Report of parameters"), _written(_facts(diagram, file, comments, now)),
                  messages, tuple(table for table in tables if table.rows))  # fmt: skip


def _named(diagram: SldDiagram, place: int) -> str:
    component = diagram.components[place]
    return _name(component) + ("" if component.in_use else f" ({tr('not in use')})")


def _without_meaning(name: str, text: str) -> bool:
    return (text in ("", "0") or name.startswith(_DRAWING)
            or name.startswith(_FACTORS) and text == "1")  # fmt: skip


def _kind_tables(
    diagram: SldDiagram, kind: str, places: Sequence[int], meanings: bool, zeros: bool
) -> list[Table]:
    """A line for each component if it has few parameters, and otherwise a column."""
    rows: dict[str, settings.Row] = {}
    values: dict[tuple[str, int], str] = {}
    for place in places:
        for row in settings.table(diagram, place).rows:
            texts = [settings.value(diagram, place, key) for key in row.keys]
            text = " / ".join(filter(None, texts))
            if zeros or not _without_meaning(row.name, text):
                rows.setdefault(row.name, row)
                values[row.name, place] = text
    if not rows:
        lines = [{"Component": _named(diagram, place)} for place in places]
        return [_table(kind, lines)] if SLD_SYMBOLS[
            diagram.components[places[0]].symbol].has_label else []  # fmt: skip
    # the order of the parameters, which the first component may not have all of
    order = [row.name for place in places for row in settings.table(diagram, place).rows]
    names = [name for name in dict.fromkeys(order) if name in rows]
    if len(names) <= _FEW and not meanings:
        lines = []
        for place in places:
            line = {"Component": _named(diagram, place)}
            for name in names:
                unit = f" ({rows[name].unit})" if rows[name].unit else ""
                line[name + unit] = values.get((name, place), "0" if name in rows else "")
            lines.append(line)
        return [_table(kind, lines)]
    tables, together = [], 3 if meanings else 5
    for start in range(0, len(places), together):
        part = places[start : start + together]
        lines = []
        for name in names:
            if not any((name, place) in values for place in part):
                continue
            row = rows[name]
            lines.append((name, *(values.get((name, place), "0") for place in part), row.unit,
                          *([row.meaning] if meanings else [])))  # fmt: skip
        columns = (tr("Parameter"), *(_named(diagram, place) for place in part), tr("Unit"),
                   *([tr("Meaning")] if meanings else []))  # fmt: skip
        tables.append(Table(_heading(kind), columns, tuple(lines)))
    return tables


def _relay_tables(
    diagram: SldDiagram, place: int, all_groups: bool, meanings: bool, zeros: bool
) -> list[Table]:
    relay = diagram.components[place]
    in_use = settings._group(relay)[1]
    groups = [in_use]
    if all_groups and len(relay.sections) >= _PARAMETER_SETS:
        groups = list(range(1, _PARAMETER_SETS + 1))
    tables, empty = [], []
    title = f"{_heading(relay.kind)} {_named(diagram, place)}"
    for group in groups:
        there = diagram
        if group != in_use:
            components = list(diagram.components)
            components[place] = settings._in_group(relay, group)
            there = replace(diagram, components=tuple(components))
        cells = settings.table(there, place)
        lines, has_settings, part = [], False, ""
        for row in cells.rows:
            if not row.keys:  # the title of the lines after it
                part = row.name
                continue
            texts = [settings.value(there, place, key) for key in row.keys]
            used = any(text not in ("", "0") for text in texts)
            common = row.name in (tr("Settings group"), tr("Automatic"))
            has_settings |= used and not common
            if common and group != in_use or not (used or zeros):
                continue
            texts += [""] * (len(cells.columns) - len(texts))
            if part:
                lines.append((part, *[""] * (len(cells.columns) + 1 + meanings)))
                part = ""
            lines.append((row.name, *texts, row.unit, *([row.meaning] if meanings else [])))
        if not has_settings and group != in_use:
            empty.append(str(group))
            continue
        columns = (tr("Parameter"), *cells.columns, tr("Unit"),
                   *([tr("Meaning")] if meanings else []))  # fmt: skip
        note = tr(f"Group {group}, in use" if group == in_use else f"Group {group}")
        tables.append(Table(title, columns, tuple(lines), note))
    if empty:
        last = tables[-1]
        text = tr(f"Groups without settings: {', '.join(empty)}")
        tables[-1] = replace(last, remark=f"{last.remark}. {text}")
    return tables


# -- what is written


def widest(report: Report) -> int:
    """The characters of the widest line of the tables."""
    tables = [table for table in report.tables if isinstance(table, Table)]
    return max((sum(_widths(table)) + 2 * len(table.columns) for table in tables), default=0)


def is_wide(report: Report) -> bool:
    return widest(report) > _WIDE


def _widths(table: Table) -> list[int]:
    lines = [table.columns, *table.rows]
    return [min(max(map(len, column)), 60) for column in zip(*lines)]


def _formula_text(formula: Formula) -> str:
    """The equation in one line, where a fraction is a/b."""
    def part(text: str) -> str:
        text = text.replace("_", "")
        return f"({text})" if re.search(r" [+−·∠] ", text) else text

    return " ".join(
        f"{part(one.over)} / {part(one.under)}" if isinstance(one, Fraction)
        else one.replace("_", "") for one in formula.parts
    )  # fmt: skip


def _formula_html(formula: Formula) -> str:
    def written(text: str) -> str:
        return re.sub(r"_(\w+)", r"<sub>\1</sub>", escape(text)).replace(" ", "&nbsp;")

    cells = []
    for one in formula.parts:
        if isinstance(one, Fraction):
            cells.append(
                "<td><table cellspacing='0' cellpadding='1'>"
                f"<tr><td align='center' class='over'>{written(one.over)}</td></tr>"
                f"<tr><td align='center'>{written(one.under)}</td></tr></table></td>"
            )
        else:
            cells.append(f"<td style='vertical-align: middle'>{written(one)}</td>")
    return f"<table cellspacing='0' cellpadding='2'><tr>{''.join(cells)}</tr></table>"


def as_text(report: Report) -> str:
    """Columns that are aligned in a font whose letters have one width."""
    lines = [report.title, "=" * len(report.title), ""]
    width = max((len(name) for name, _ in report.facts), default=0) + 2
    for name, text in report.facts:
        first, *more = text.splitlines()
        lines.append(f"{name + ':':<{width}}{first}")
        lines += [" " * width + line for line in more]
    if report.messages:
        lines.append("")
        for message in report.messages:
            lines += textwrap.wrap(message, 98, initial_indent="* ", subsequent_indent="  ")
    for title, tables in groupby(report.tables, key=lambda table: table.title):
        lines += ["", title, "-" * len(title)]
        for number, table in enumerate(tables):
            lines += [""] * (number > 0)
            if table.remark:
                lines += textwrap.wrap(table.remark, 98)
            if isinstance(table, Formula):
                lines.append("  " + _formula_text(table))
                continue
            widths = _widths(table)
            for row in (table.columns, *table.rows):
                name, *values = row
                values = [text if table.columns[number] == tr("Meaning") else
                          f"{text:>{widths[number]}}"
                          for number, text in enumerate(values, start=1)]  # fmt: skip
                lines.append("  ".join([f"{name:<{widths[0]}}", *values]).rstrip())
    return "\n".join(lines) + "\n"


_STYLE = """
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 9pt; color: #1F2937; }
h1 { font-size: 16pt; font-weight: 600; margin-bottom: 6px; }
h2 { font-size: 11pt; font-weight: 600; margin-top: 16px; margin-bottom: 4px; color: #1E3A8A; }
p { margin-top: 4px; margin-bottom: 4px; }
td, th { padding-left: 6px; padding-right: 6px; }
th { background-color: #E8EDF5; font-weight: 600; }
td.odd { background-color: #F6F8FB; }
td.over { border-bottom: 1px solid #1F2937; }
.quiet { color: #4B5563; }
"""


def as_html(report: Report) -> str:
    """The report as a page, with what the text documents of Qt know of HTML."""
    out = [f"<html><head><meta charset='utf-8'><title>{escape(report.title)}</title>"
           f"<style>{_STYLE}</style></head><body><h1>{escape(report.title)}</h1>"]  # fmt: skip
    out.append("<table cellspacing='0' cellpadding='2'>")
    for name, text in report.facts:
        shown = escape(text).replace("\n", "<br>")
        out.append(f"<tr><td class='quiet'>{escape(name)}&nbsp;&nbsp;</td><td>{shown}</td></tr>")
    out.append("</table>")
    out += [f"<p class='quiet'>• {escape(message)}</p>" for message in report.messages]
    for title, tables in groupby(report.tables, key=lambda table: table.title):
        out.append(f"<h2>{escape(title)}</h2>")
        for table in tables:
            if table.remark:
                out.append(f"<p class='quiet'>{escape(table.remark)}</p>")
            if isinstance(table, Formula):
                out.append(_formula_html(table))
                continue
            out.append("<table cellspacing='0' cellpadding='3'><thead><tr>")
            left = {0} | {i for i, name in enumerate(table.columns) if name == tr("Meaning")}
            for number, name in enumerate(table.columns):
                side = "left" if number in left else "right"
                out.append(f"<th align='{side}'>{escape(name)}</th>")
            out.append("</tr></thead><tbody>")
            for line, row in enumerate(table.rows):
                odd = " class='odd'" if line % 2 else ""
                cells = []
                for number, text in enumerate(row):
                    side = "left" if number in left else "right"
                    shown = escape(text)
                    if len(text) < 40:  # a value stays in one line
                        shown = shown.replace(" ", "&nbsp;")
                    cells.append(f"<td align='{side}'{odd}>{shown}</td>")
                out.append(f"<tr>{''.join(cells)}</tr>")
            out.append("</tbody></table><p></p>")
    out.append("</body></html>")
    return "\n".join(out)
