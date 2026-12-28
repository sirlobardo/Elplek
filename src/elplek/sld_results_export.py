"""Elplek's "Save Currents with Time" and "Save Impedances with Time" of a dynamic fault.

The menu item "File", "Save Currents with Time..." (``SaveCurrMenuClick``, ``imagopas.pas``)
writes the currents of the current transformers at each time of the last fault
(``SaveCurrentsToFile``, ``skemproc.pas``): the title, the date and time, the type of the
fault, its position (``Fault_pos`` of ``DetermineNodes``, ``nodes.pas``) and, for each
"Current Transformer" and "Summing Current Transformer" in the order of the diagram, a table
of the magnitudes and angles of the phases and of their sum. After an unsymmetrical fault
the table has the positive-sequence current and three times the negative-sequence one.

The values are those that Elplek keeps for the transformers. After a three-phase fault
(``TCurrT.SaveCurr``, ``shortcmp.pas``) the three phases have the magnitude of phase a and its
angle φ, φ - 120 and φ + 120, not brought between -180 and 180 degrees, and the sum is zero;
after the other faults (``PhaseMaxOrSum``) each phase and the sum have their own magnitude
and angle. Where Elplek writes the sum of the phases in single precision, up to 1e-3 A
after a line to line fault in the reference files, the port writes three times the zero
sequence, exactly 0 there. The sequence columns are computed again from the magnitudes and
angles of the phases, and **with Elplek's slip: the imaginary part of phase c is taken with
the magnitude of phase a** (``Ic := cplx(apw*cos(fc), apu*sin(fc))``). The port keeps it, so
that its columns are those that Elplek writes.

"Save Impedances with Time" (``SaveImpedMenuClick``; ``SaveImpedancesToFile``) writes, for
each "Mho" and polygonal distance relay, the phase impedances ab, bc and ca and the ground
impedances a, b and c at each time (``GroundAndPhaseImped``, `sld_distance_relays`): from
the phase voltages of the relay's node (``SaveDistVolt``, ``SavePhaseVolt``) and the
currents of its current transformer as Elplek keeps them, above, magnitude and angle. Its
head tells the position of the button "auto", "phase" or "grnd" of Elplek's window, which
changes nothing in the values. A relay without a current transformer has no currents. After
a three-phase fault Elplek keeps no phase currents for a "Sum Current Transformer", and the
port refuses a relay on one.

Elplek asks whether to write all the transformers or relays or only those selected by a
right click; ``labels`` gives the selection. The date and time are in the format of Elplek's Windows
(``d.m.yyyy`` and ``TimeToStr``) on the computer the reference files were written on.
"""

from __future__ import annotations

import cmath
import math
from collections.abc import Sequence
from datetime import datetime
from os import PathLike

from .delphi_format import fixed, general, single
from .sld import SldError, connect_sld
from .sld_distance_relays import _MHO, _POLYGONAL, _UNDEFINED, _impedances, _phase_values
from .sld_dynamic_fault import SldDynamicFault
from .sld_relays import _current_point, _current_sources, _setting

_WRITTEN = ("Current Transformer", "Summing Current Transformer")
_FAULT_NAMES = {
    "three_phase": "Three phase fault",
    "line_to_line_ab": "Line to line fault",
    "single_line_to_ground": "Line to earth fault",
    "double_line_to_ground_ab": "Line to line to earth fault",
}
_PHI = "Ø"  # the character that Elplek's font shows as phi, 0xD8 in Latin-1
_HEADER = (
    f"  time         Ia      {_PHI}a        Ib      {_PHI}b        Ic      {_PHI}c      Isum"
    f"    {_PHI}sum"
)
_SEQUENCES = f"        I1     {_PHI}I1       3I2     {_PHI}I2"
_A = cmath.exp(2j * math.pi / 3)


def fault_position_text(result: SldDynamicFault) -> str:
    """``Fault_pos``: the position of the fault with Elplek's spaces, such as
    ``Fault at  the common point of Z1 CT1 `` (`sld_fault_position` has single ones)."""
    diagram = result.data.diagram
    components = diagram.components
    fault = components[result._fault_place]
    if fault.kind != "Short Circuit":
        raise SldError("Elplek writes the position of a drawn short circuit only")
    nodes = connect_sld(diagram, through_current_transformers=False)
    node = nodes[result._fault_place][0]
    order = sorted(range(len(components)), key=lambda i: components[i].status != "Ground")
    text, first, count = "Fault at ", "", 0
    for index in order:
        component = components[index]
        # A fault at the middle of a line names no component in Elplek's file
        # (relay_coordination_impedances_three_phase.txt): it has only the ends.
        ends = 2 if component.kind == "Transmission line/km" else 4
        if node not in nodes[index][:ends]:
            continue
        label = component.label
        if component.kind == "bus":
            text, count = "Fault at bus  " + label, 0
            break
        if component.kind == "Voltmeter":
            text, count = "Fault at Voltmeter " + label, 0
        elif label:
            count += 1
            if count == 1:
                first = label
            elif count == 2:
                text += " the common point of " + first + " " + label + " "
            else:
                text += label + " "
    if count == 1:
        text += " " + first
    return text


def _angle(value: complex) -> float:
    """``Cangle`` in degrees: 0 for zero, 180 on the negative real axis."""
    if value.real == 0 and value.imag == 0:
        return 0.0
    if value.real < 0 and value.imag == 0:
        return 180.0
    return single(math.degrees(math.atan2(value.imag, value.real)))


def _magnitude(text: float) -> str:
    return general(single(text), 4).rjust(8)


def _degrees(value: float) -> str:
    return fixed(value, 1).rjust(6)


def _rows(
    result: SldDynamicFault, label: str, unsymmetrical: bool
) -> list[tuple[float, ...]]:
    """Magnitudes and angles of phases a, b, c and of the sum, at each time."""
    rows = []
    zeros = [zero for _, _, zero in result.sequence_currents(label)]
    for (a, b, c), zero in zip(result.currents(label), zeros, strict=True):
        if not unsymmetrical:
            size, angle = single(abs(a)), _angle(a)
            rows.append((size, angle, size, angle - 120, size, angle + 120, 0.0, 0.0))
            continue
        total = 3 * zero  # Ia + Ib + Ic, without the rounding of the sum
        rows.append(
            (
                single(abs(a)), _angle(a), single(abs(b)), _angle(b),
                single(abs(c)), _angle(c), single(abs(total)), _angle(total),
            )
        )  # fmt: skip
    return rows


def _sequence_text(row: tuple[float, ...]) -> str:
    """The positive and three times the negative sequence, with Elplek's phase c."""
    ia_size, ia_angle, ib_size, ib_angle, ic_size, ic_angle = row[:6]
    fa, fb, fc = (math.radians(angle) for angle in (ia_angle, ib_angle, ic_angle))
    ia = complex(ia_size * math.cos(fa), ia_size * math.sin(fa))
    ib = complex(ib_size * math.cos(fb), ib_size * math.sin(fb))
    ic = complex(ic_size * math.cos(fc), ia_size * math.sin(fc))  # Elplek's slip
    positive = (ia + _A * ib + _A * _A * ic) / 3
    negative = (ia + _A * _A * ib + _A * ic) / 3
    return (
        "  " + _magnitude(abs(positive)) + "  " + _degrees(_angle(positive))
        + "  " + _magnitude(3 * abs(negative)) + "  " + _degrees(_angle(negative))
    )  # fmt: skip


def _head(result: SldDynamicFault, when: datetime | None) -> list[str]:
    """The title, ``DateToStr`` and ``TimeToStr`` as in the reference files, and the fault."""
    when = when or datetime.now()
    hour = when.hour % 12 or 12
    clock = f"{hour}:{when.minute:02d}:{when.second:02d} {'AM' if when.hour < 12 else 'PM'}"
    return [
        result.data.diagram.title,
        f"{when.day}.{when.month}.{when.year}   {clock}",
        _FAULT_NAMES[result.fault_type],
    ]


def format_currents_with_time(
    result: SldDynamicFault,
    *,
    when: datetime | None = None,
    labels: Sequence[str] | None = None,
) -> str:
    """The text of Elplek's "Save Currents with Time" after ``result``, lines ending in
    CR LF. ``labels`` selects current transformers; by default all are written."""
    diagram = result.data.diagram
    lines = [*_head(result, when), fault_position_text(result)]
    unsymmetrical = result.fault_type != "three_phase"
    chosen = None if labels is None else set(labels)
    for component in diagram.components:
        if not component.in_use or component.kind not in _WRITTEN:
            continue
        if chosen is not None and component.label not in chosen:
            continue
        lines.append(component.label)
        lines.append(_HEADER + (_SEQUENCES if unsymmetrical else ""))
        for time, row in zip(result.times, _rows(result, component.label, unsymmetrical),
                             strict=True):  # fmt: skip
            text = fixed(single(time), 3).rjust(7)
            for size, angle in zip(row[0::2], row[1::2], strict=True):
                text += "  " + _magnitude(size) + "  " + _degrees(angle)
            if unsymmetrical:
                text += _sequence_text(row)
            lines.append(text.replace(",", "."))
    return "".join(line + "\r\n" for line in lines)


def write_currents_with_time(
    result: SldDynamicFault,
    path: str | PathLike[str],
    *,
    when: datetime | None = None,
    labels: Sequence[str] | None = None,
) -> None:
    """Write Elplek's "Save Currents with Time" file, in Latin-1 as Elplek does."""
    text = format_currents_with_time(result, when=when, labels=labels)
    with open(path, "w", encoding="latin-1", newline="") as stream:
        stream.write(text)


_BUTTON = {
    "auto": (
        '"auto"',
        "The type 21N equation (Zgr) is used for the line to earth fault,",
        " and the type 21 equation (Zph) for the other faults.",
    ),
    "phase": (
        '"phase"',
        "The type 21 equation (Zph) is used in the short circuit calculations",
        "",
    ),
    "grnd": (
        '"grnd"',
        "The type 21N equation (Zgr) is used in the short circuit calculations",
        "",
    ),
}
_TITLE = (
    "   time Zph(ab)  phase Zph(bc)  phase Zph(ca)  phase  Zgr(a)  phase  Zgr(b)  phase"
    "  Zgr(c)  phase"
)


def _kept_currents(row: tuple[float, ...]) -> tuple[list[complex], complex]:
    """The phase currents and their sum from the magnitudes and angles of a row."""
    values = [
        complex(size * math.cos(math.radians(angle)), size * math.sin(math.radians(angle)))
        for size, angle in zip(row[0::2], row[1::2], strict=True)
    ]
    return values[:3], values[3]


def _impedance_text(value: complex) -> str:
    if value == _UNDEFINED:
        return " " + "     - " + " " + "    - "
    return " " + general(single(abs(value)), 4).rjust(7) + " " + _degrees(_angle(value))


def format_impedances_with_time(
    result: SldDynamicFault,
    *,
    button: str = "auto",
    when: datetime | None = None,
    labels: Sequence[str] | None = None,
) -> str:
    """The text of Elplek's "Save Impedances with Time" after ``result``, lines ending in
    CR LF. ``button`` is the position of Elplek's button "auto", "phase" or "grnd";
    ``labels`` selects distance relays; by default all are written."""
    if button not in _BUTTON:
        raise ValueError("button must be auto, phase or grnd")
    diagram = result.data.diagram
    position, first, second = _BUTTON[button]
    lines = _head(result, when)
    lines.append(f'NOTE: The "auto-phase-grnd"-button is in the position {position}')
    lines.append(first)
    if second:
        lines.append(second)
    lines += ["NOTE: both impedances reported here. 21 = Zph and 21N = Zgr.", " "]
    lines.append(fault_position_text(result))
    nodes = connect_sld(diagram)
    sources = _current_sources(diagram)
    unsymmetrical = result.fault_type != "three_phase"
    chosen = None if labels is None else set(labels)
    for index, relay in enumerate(diagram.components):
        if not relay.in_use or relay.kind not in (_MHO, _POLYGONAL):
            continue
        if chosen is not None and relay.label not in chosen:
            continue
        node = nodes[index][0]
        if node not in result._rows:
            raise SldError(f"{relay.label} is not at a bus of the network")
        voltages = _phase_values(result._voltages[:, :, result._rows[node]])
        place = sources.get(_current_point(relay))
        if place is None:
            rows = [(0.0,) * 8 for _ in result.times]
        else:
            transformer = diagram.components[place]
            if not unsymmetrical and transformer.kind == "Sum Current Transformer":
                raise SldError(
                    f"{relay.label}: Elplek keeps no phase currents of {transformer.label} "
                    "after a three-phase fault"
                )
            rows = _rows(result, transformer.label, unsymmetrical)
        k0 = cmath.rect(_setting(relay, "p1"), math.radians(_setting(relay, "p2")))
        lines += [relay.label, _TITLE]
        for time, voltage, row in zip(result.times, voltages, rows, strict=True):
            currents, residual = _kept_currents(row)
            ground, phases = _impedances(k0, tuple(voltage), tuple(currents), residual)
            text = fixed(single(time), 3).rjust(7)
            text += "".join(_impedance_text(value) for value in (*phases, *ground))
            lines.append(text.replace(",", "."))
    return "".join(line + "\r\n" for line in lines)


def write_impedances_with_time(
    result: SldDynamicFault,
    path: str | PathLike[str],
    *,
    button: str = "auto",
    when: datetime | None = None,
    labels: Sequence[str] | None = None,
) -> None:
    """Write Elplek's "Save Impedances with Time" file, in Latin-1 as Elplek does."""
    text = format_impedances_with_time(result, button=button, when=when, labels=labels)
    with open(path, "w", encoding="latin-1", newline="") as stream:
        stream.write(text)


__all__ = [
    "fault_position_text",
    "format_currents_with_time",
    "format_impedances_with_time",
    "write_currents_with_time",
    "write_impedances_with_time",
]
