"""Changes to a diagram, each of which gives a new one.

This does not use Qt. A diagram is never changed itself, so that undoing a change is to show
the diagram from before it. Every change is written and read back once: what Elplek's file
format cannot hold is refused here and not when the diagram is saved.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import replace
from pathlib import Path

from ..delphi_format import eng_format, remove_spaces
from ..sld import SldComponent, SldDiagram, parse_sld
from ..sld_summing import SUMMING_TRANSFORMER
from ..sld_symbols import SLD_PARAMETERS, SLD_SYMBOLS
from ..sld_write import VERSION, format_sld
from .language import current, use
from .settings import (
    added_places,
    changed,
    coefficients,
    number,
    table,
    value,
    with_coefficients,
)

BREAKERS = ("Breaker", "breaker-2")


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


def _contents(diagram: SldDiagram) -> bytes:
    """What the file of a diagram has, which gives the same diagram when it is read."""
    text = format_sld(diagram)
    contents = encoded(text)
    back = parse_sld(text)
    if len(back.components) != len(diagram.components) or format_sld(back) != text:
        raise ValueError("The diagram would not be the same when it is read again")
    return contents


def encoded(text: str) -> bytes:
    try:
        return text.encode("latin-1")
    except UnicodeEncodeError:
        raise ValueError("The diagram has characters that Elplek's file cannot hold") from None


def check_change(before: SldDiagram, after: SldDiagram) -> None:
    """Refuse a change that could not be saved, while one still knows what it was."""
    old = set(map(id, before.components))
    changed = tuple(one for one in after.components if id(one) not in old)
    _contents(replace(after, components=changed))


def save_diagram(diagram: SldDiagram, path: Path) -> bytes:
    """Write the file, as Elplek 0.995 does, and give its contents.

    The text is read back before anything is written, and the old file is there until the
    new one is complete.
    """
    contents = _contents(diagram)
    path = path.resolve()  # a link stays a link
    handle, name = tempfile.mkstemp(".tmp", path.name + ".", path.parent)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(contents)
            file.flush()
            os.fsync(file.fileno())  # or a computer that goes off could leave it empty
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


def change_title(diagram: SldDiagram, title: str) -> SldDiagram:
    """Give the diagram a title, which is one line of the file."""
    title = title.strip()
    try:
        title.encode("latin-1")
    except UnicodeEncodeError:
        raise ValueError("Elplek's file format cannot hold this title") from None
    if any(character in title for character in "\r\n"):
        raise ValueError("The title is one line")
    return replace(diagram, title=title)


def change_load_multiplier(diagram: SldDiagram, text: str) -> SldDiagram:
    """The factor of all the loads. Elplek takes any number, also zero or a negative one.

    It is kept as the file has it, below 1 with five digits, to calculate the same later.
    """
    kept = float(eng_format(number(text)))
    return replace(diagram, load_multiplier=kept)


def open_breakers(diagram: SldDiagram) -> list[int]:
    """The places of the breakers that are open."""
    components = enumerate(diagram.components)
    return [i for i, c in components if c.kind in BREAKERS and not is_closed(c)]


def is_closed(component: SldComponent) -> bool:
    if component.kind == "Breaker":
        return component.status in ("wire", "nowire")
    return component.status != "open"


def _changed(diagram: SldDiagram, place: int, component: SldComponent) -> SldDiagram:
    """The diagram with another component at this place, if a file can hold it."""
    try:
        text = format_sld(replace(diagram, components=(component,), other_lines=()))
        (back,) = parse_sld(text.encode("latin-1").decode("latin-1")).components
        same = (
            back.label == component.label
            and back.descriptions == component.descriptions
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


def change_parameter(diagram: SldDiagram, place: int, key: str, text: str) -> SldDiagram:
    """Give a parameter, or another cell of `settings.table`, the value of ``text``."""
    result = changed(diagram, place, key, text)
    return _changed(result, place, result.components[place])


IN_USE = "in_use"  # beside the parameters: whether the calculations have the component


def _lines(diagram: SldDiagram, place: int) -> tuple[dict[str, tuple[str, ...]], tuple[str, ...]]:
    """The keys of the lines of a component by their names in the table, and its columns.

    The names of the file for the settings of relays and current transformers are only numbers,
    such as p7. A name that several lines have is left out.
    """
    cells = table(diagram, place)
    found: dict[str, tuple[str, ...]] = {}
    for name in (names := [row.name for row in cells.rows if row.keys]):
        if names.count(name) == 1:
            found[name] = next(r.keys for r in cells.rows if r.keys and r.name == name)
    return found, cells.columns


def _visible(diagram: SldDiagram, place: int, name: str) -> tuple[str | None, str]:
    """The key of what the table calls ``name``, in English or in the language of the window, or
    a text with the names that there are. "Set current G" is a line and its column."""
    language, known = current(), ""
    for one in dict.fromkeys((language, "en")):
        use(one)
        try:
            lines, columns = _lines(diagram, place)
        finally:
            use(language)
        for line, keys in lines.items():
            if name == line and len(keys) == 1:
                return keys[0], ""
            if name == line:
                return None, " or ".join(f"{line} {column}" for column in columns)
            for column, key in zip(columns, keys):
                if len(keys) > 1 and name == f"{line} {column}":
                    return key, ""
        known = known or ", ".join(
            f"{line} {'/'.join(columns)}" if len(keys) > 1 else line
            for line, keys in lines.items()
        )
    return None, known


def _setting(diagram: SldDiagram, text: str) -> tuple[int, str, str, str]:
    """The place, the parameter, its name as it was written and the new value of
    ``LABEL.PARAMETER=VALUE``."""
    left, _, new = (part.strip() for part in text.rpartition("="))
    label, _, name = (part.strip() for part in left.rpartition("."))
    if not (label and name and new):
        raise ValueError(f"{text}: write it as LABEL.PARAMETER=VALUE, such as F1.X1=0.45")
    places = [i for i, c in enumerate(diagram.components) if c.label == label]
    if len(places) != 1:
        raise ValueError(f"{text}: {len(places)} components are labelled {label!r}")
    kind, key = diagram.components[places[0]].kind, name
    if name == IN_USE:
        if new not in ("0", "1"):
            raise ValueError(f"{text}: {IN_USE} is 1 or 0")
    elif name not in SLD_PARAMETERS.get(kind, ((),))[0]:
        key, known = _visible(diagram, places[0], name)
        if key is None:
            if IN_USE not in known.split(", ") and " or " not in known:
                known += f", {IN_USE}"
            raise ValueError(f"{text}: {label} ({kind}) has no {name!r}, but {known}")
    return places[0], key, name, new


def set_value(diagram: SldDiagram, text: str) -> SldDiagram:
    """The diagram with a change that is written as ``LABEL.PARAMETER=VALUE``."""
    place, key, _, new = _setting(diagram, text)
    if key == IN_USE:
        return change_use(diagram, place, new == "1")
    try:
        return change_parameter(diagram, place, key, new)
    except ValueError as error:
        raise ValueError(f"{text}: {error}") from None


def value_of(diagram: SldDiagram, text: str) -> tuple[int, str, str]:
    """The place of such a change, what it is of, and the value that this diagram has there."""
    place, key, name, _ = _setting(diagram, text)
    component = diagram.components[place]
    now = f"{component.in_use:d}" if key == IN_USE else value(diagram, place, key)
    return place, f"{component.label}.{name}", now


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
    result = _changed(diagram, place, replace(component, in_use=in_use, status=status))
    for index, summing in enumerate(diagram.components):  # its coefficients stay with theirs
        if summing.kind == SUMMING_TRANSFORMER:
            order = added_places(diagram, index)
            if place in order:
                result = with_coefficients(result, index, coefficients(summing, order))
    return result


def change_marked(diagram: SldDiagram, place: int, marked: bool) -> SldDiagram:
    """Put a component in the reports, which is Elplek's filter with the flag in the label."""
    component = diagram.components[place]
    if not SLD_SYMBOLS[component.symbol].has_label:
        return diagram
    return _changed(diagram, place, replace(component, marked=marked))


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
