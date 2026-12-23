"""Changes to a diagram, each of which gives a new one.

This does not use Qt. A diagram is never changed itself, so that undoing a change is to show
the diagram from before it. Every change is written and read back once: what Elplek's file
format cannot hold is refused here and not when the diagram is saved.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import replace
from math import isfinite
from pathlib import Path

from ..delphi_format import remove_spaces
from ..sld import SldComponent, SldDiagram, parse_sld
from ..sld_symbols import SLD_PARAMETERS
from ..sld_write import VERSION, format_sld
from .parameters import MEANINGS

BREAKERS = ("Breaker", "breaker-2")
_LARGEST = 3.4e38  # of the single precision numbers of Elplek


def losses(diagram: SldDiagram) -> list[str]:
    """What saving over the file that was read would change besides the user's changes."""
    found = []
    if f"{diagram.version:g}" != VERSION:
        found.append(f"The file will be of version {VERSION}, not {diagram.version:g}.")
    if diagram.ignored_lines:
        number = len(diagram.ignored_lines)
        found.append(f"Lines that Elplek does not read will be left out: {number}.")
    numbers = (v for c in diagram.components for v in c.parameters if not isinstance(v, str))
    if any(float(remove_spaces(value)) != value for value in numbers):
        found.append("Numbers will be rounded to six digits, as Elplek does.")
    return found


def save_diagram(diagram: SldDiagram, path: Path) -> bytes:
    """Write the file, as Elplek 0.995 does, and give its contents.

    The text is read back before anything is written, and the old file is there until the
    new one is complete.
    """
    text = format_sld(diagram)
    try:
        contents = text.encode("latin-1")
    except UnicodeEncodeError:
        raise ValueError("The diagram has characters that Elplek's file cannot hold") from None
    back = parse_sld(text)
    if len(back.components) != len(diagram.components) or format_sld(back) != text:
        raise ValueError("The diagram would not be the same when it is read again")
    path = path.resolve()  # a link stays a link
    handle, name = tempfile.mkstemp(".tmp", path.name + ".", path.parent)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(contents)
        if path.exists():
            os.chmod(name, path.stat().st_mode)
        elif os.name != "nt":  # a temporary file is private; a saved one is as any new file
            mask = os.umask(0)
            os.umask(mask)
            os.chmod(name, 0o666 & ~mask)
        os.replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise
    return contents


def can_edit(component: SldComponent) -> bool:
    """Whether the parameters can be changed.

    Those of current transformers, of combined and distance relays and of mutual
    impedances cannot. They depend on each other or are repeated in the parameter groups of
    the relay, and the change of only one would not agree with the rest of the file.
    """
    return component.kind in MEANINGS


def is_closed(component: SldComponent) -> bool:
    if component.kind == "Breaker":
        return component.status in ("wire", "nowire")
    return component.status != "open"


def _number(text: str) -> float:
    """A number as Elplek keeps it in the file, with six digits."""
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"{text.strip()!r} is not a number") from None
    if not isfinite(value) or abs(value) > _LARGEST:
        raise ValueError(f"{text.strip()!r} is not a number that Elplek can keep")
    return float(remove_spaces(value))


def _changed(diagram: SldDiagram, place: int, component: SldComponent) -> SldDiagram:
    """The diagram with another component at this place, if a file can hold it."""
    try:
        text = format_sld(replace(diagram, components=(component,), other_lines=()))
        (back,) = parse_sld(text.encode("latin-1").decode("latin-1")).components
        same = (
            back.label == component.label
            and back.status == component.status
            and back.in_use == component.in_use
            and len(back.parameters) == len(component.parameters)
            and [v for v in back.parameters if isinstance(v, str)]
            == [v for v in component.parameters if isinstance(v, str)]
        )
    except (UnicodeEncodeError, ValueError):
        same = False
    if not same:
        raise ValueError("Elplek's file format cannot hold this text")
    components = list(diagram.components)
    components[place] = component
    return replace(diagram, components=tuple(components))


def change_parameter(diagram: SldDiagram, place: int, name: str, text: str) -> SldDiagram:
    """Give a parameter the value of ``text``, with a decimal point or comma."""
    component = diagram.components[place]
    if not can_edit(component):
        raise ValueError(f"The parameters of a {component.kind} cannot be changed yet")
    number = SLD_PARAMETERS[component.kind][0].index(name)
    values = list(component.parameters)
    values[number] = text if isinstance(values[number], str) else _number(text)
    return _changed(diagram, place, replace(component, parameters=tuple(values)))


def change_label(diagram: SldDiagram, place: int, label: str) -> SldDiagram:
    """Rename a component. One without a name has a period, as in Elplek."""
    label = label.strip() or "."
    return _changed(diagram, place, replace(diagram.components[place], label=label))


def change_use(diagram: SldDiagram, place: int, in_use: bool) -> SldDiagram:
    """Take a component into the calculations or out of them (``ChangeInUseState``)."""
    component = diagram.components[place]
    status = component.status
    if status in ("wire", "nowire"):  # also a closed breaker
        status = "wire" if in_use else "nowire"
    return _changed(diagram, place, replace(component, in_use=in_use, status=status))


def change_breaker(diagram: SldDiagram, place: int, closed: bool) -> SldDiagram:
    """Open or close a breaker (``Breaker_open_close``)."""
    component = diagram.components[place]
    if component.kind not in BREAKERS:
        raise ValueError(f"A {component.kind} cannot be opened")
    if component.kind == "Breaker":
        closed_status = "wire" if component.in_use else "nowire"
        status = closed_status if closed else "Breaker"
    else:
        status = "breaker-2" if closed else "open"
    return _changed(diagram, place, replace(component, status=status))
