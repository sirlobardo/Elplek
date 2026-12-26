"""Writer of Elplek's single-line diagrams (``.sld`` files).

It writes a diagram as Elplek 0.995 saves one, by ``SaveDiagram`` (``Skemproc.pas``) and
``TComp.WriteComp`` (``Skemadef.pas``): the version 0.995, the load multiplier and the
descriptions of the load scenarios, the components, the title, the frequency, the setting
of 3 I2 or I2 for relays, the note block and the lines that the reader keeps as they are.
The format is in ``python-port/SLD_FORMAT.md``.

Numbers are written as Elplek writes them, with six significant digits of the single
precision value (``RemoveSpaces``). The writer writes what the reader gives: parameters
with the defaults and conversions of older versions, which are then those of 0.995, and
the lines of the components and of the end of the file as they were read. The lines that
the reader skips are left out, as Elplek leaves them out.
"""

from __future__ import annotations

from os import PathLike
from pathlib import Path

from .delphi_format import eng_format, remove_spaces
from .sld import MARK, SldComponent, SldDiagram
from .sld_load_flow import _NEW_LOAD_SCENARIO

VERSION = "0.995"
_MAX_LENGTH = 70  # MaxLength of Skemadef.pas
_CONTINUED = "\\"
_DESCRIPTIONS = 12
_SCENARIOS = 4  # none, A, B and C
_PARAMETER_SETS = 6
_RELAY_CURVES = 6
# The order in which SaveDiagram writes the lines after the notes: coordination lists,
# lists of Mho and of polygonal distance relays, conditions for the parameter groups of
# relays, drawing elements, equations of PQ relays.
_LAST_LINES = "}\xa4\x80]^\xbd"
_COMBINED_RELAYS = (
    "PGQ Overcurrent relay",
    "Electromechanical relay",
    "Recloser relay",
    "User defined relay",
)
_WITH_INFORMATION = ("PGQ Overcurrent relay", "Recloser relay", "User defined relay")
_DISTANCE_RELAYS = ("Mho distance relay", "Polygonal distance relay")


def _split(line: str) -> list[str]:
    """``WriteSeveralLines``: 70 characters a line, a backslash where it goes on."""
    if len(line) <= _MAX_LENGTH:
        return [line]
    lines = [line[start : start + _MAX_LENGTH] for start in range(0, len(line), _MAX_LENGTH)]
    return [text + _CONTINUED for text in lines[:-1]] + [lines[-1]]


def _parameter(value: float | str) -> str:
    if isinstance(value, str):  # a text, with Elplek's character in place of its spaces
        return "T" + value.replace(" ", "\xa4")
    return remove_spaces(value)


def _sections(component: SldComponent) -> list[str]:
    """The lines between the "in use" line and the ``2``."""
    kind, sections = component.kind, list(component.sections)
    if kind in _COMBINED_RELAYS:
        groups = sections[:_PARAMETER_SETS]
        if len(groups) < _PARAMETER_SETS:
            raise NotImplementedError(f"{component.label}: relays of files before 0.9612")
        rest = sections[_PARAMETER_SETS:]
        descriptions = rest[:_PARAMETER_SETS]
        rest = rest[_PARAMETER_SETS:]
        # files from 0.9612 to 0.9614 have no descriptions; Elplek's are empty
        descriptions += ["0" + ";" * _DESCRIPTIONS] * (_PARAMETER_SETS - len(descriptions))
        lines = [part for group in groups for part in _split(group)] + descriptions
        if kind == "User defined relay":
            count = _PARAMETER_SETS * _RELAY_CURVES
            # WriteParamGroups looks at the length of the last group, not of the curve
            long = len(groups[-1]) > _MAX_LENGTH
            for curve in rest[:count]:
                lines += _split(curve) if long else [curve]
            rest = rest[count:]
        if kind in _WITH_INFORMATION:
            lines += [*rest, "end of info"]
        return lines
    if kind in _DISTANCE_RELAYS or kind == "Transformator":
        if not sections and kind == "Transformator":  # Elplek's for no damage curve
            sections = ["0"] * 3
        return [part for line in sections for part in _split(line)]
    if kind == "Load" and not sections:  # a load of a file without scenarios
        return [_NEW_LOAD_SCENARIO] * 3
    return sections


def _component(component: SldComponent) -> list[str]:
    place = (
        f"{component.left} {component.top} {component.width} {component.height} "
        f"{component.color}"
    )
    if component.image_offset is not None:
        place += f"  {component.image_offset[0]}  {component.image_offset[1]}"
    lines = [";", component.symbol + "_m", place, str(len(component.parameters))]
    if component.parameters:
        lines += _split("".join(_parameter(value) + "  " for value in component.parameters))
    descriptions = list(component.descriptions[:_DESCRIPTIONS])
    descriptions += [""] * (_DESCRIPTIONS - len(descriptions))
    lines += [
        ";".join([(component.label or ".") + MARK * component.marked, *descriptions]),
        f"{component.label_position[0]} {component.label_position[1]}",
        f"{component.status};{component.identifier}",
        *("&" + comment for comment in component.comments),
        f"{remove_spaces(component.reference_voltage)}  "
        f"{remove_spaces(component.reference_power)}  {component.extra_parameter}  "
        f"{0 if component.in_use else 1}",
        *_sections(component),
        "2",
    ]
    return lines


def format_sld(diagram: SldDiagram) -> str:
    """The text of the ``.sld`` file of a diagram, with CR LF line ends."""
    scenarios = list(diagram.scenarios[:_SCENARIOS])
    scenarios += [""] * (_SCENARIOS - len(scenarios))
    lines = ["?", f"version {VERSION}", ")", eng_format(diagram.load_multiplier)]
    for scenario in scenarios:
        lines += ["\xa3", scenario]
    for component in diagram.components:
        lines += _component(component)
    lines += ["!", diagram.title, "#", f"{diagram.frequency:5.1f}"]
    # Elplek uses 3 I2 unless a file or the menu says otherwise
    lines += ["\xa7", "1" if diagram.three_times_negative is False else "0"]
    lines += ["%" + note for note in diagram.notes]
    lines += sorted(diagram.other_lines, key=lambda line: _LAST_LINES.index(line[0]))
    return "".join(line + "\r\n" for line in lines)


def write_sld(diagram: SldDiagram, path: str | PathLike[str]) -> None:
    """Write a diagram to an ``.sld`` file, in Elplek's one-byte encoding."""
    Path(path).write_bytes(format_sld(diagram).encode("latin-1"))
