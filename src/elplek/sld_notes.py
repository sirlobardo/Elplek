"""The notes that a user writes about a relay.

Elplek shows them when the pointer is at the relay. Those of a distance relay are one of its
descriptions, with a ``£`` after each line, and those of the combined relays are the lines with a
``&`` in the file (`SldComponent.comments`). The notes about the whole diagram are
`SldDiagram.notes`.
"""

from __future__ import annotations

from dataclasses import replace

from .sld import SldComponent

DISTANCE_RELAYS = ("Mho distance relay", "Polygonal distance relay")
COMBINED_RELAYS = (
    "PGQ Overcurrent relay",
    "Electromechanical relay",
    "Recloser relay",
    "User defined relay",
)
RELAYS_WITH_NOTE = (*DISTANCE_RELAYS, *COMBINED_RELAYS)
_NOTE = 4  # `G2` of `PutDescrG`, `Skemadef.pas`
_LINE_END = "\xa3"


def relay_note(component: SldComponent) -> str:
    """The notes about a relay, which may have several lines."""
    if component.kind in COMBINED_RELAYS:
        return "\n".join(component.comments).rstrip()
    if component.kind in DISTANCE_RELAYS and len(component.descriptions) > _NOTE:
        return component.descriptions[_NOTE].replace(_LINE_END, "\n").rstrip()
    return ""


def with_relay_note(component: SldComponent, text: str) -> SldComponent:
    """The relay with other notes, or without any for an empty text."""
    if component.kind not in RELAYS_WITH_NOTE:
        raise ValueError(f"A {component.kind} has no notes")
    text = "\n".join(line.rstrip() for line in text.splitlines()).rstrip()
    distance = component.kind in DISTANCE_RELAYS
    refused = unwritable(text) + ("".join(c for c in ";" + _LINE_END if c in text) * distance)
    if refused:
        raise ValueError(f"Elplek's file format cannot hold these characters: {refused}")
    lines = text.split("\n") if text else []
    if not distance:
        return replace(component, comments=tuple(lines))
    descriptions = [*component.descriptions, *[""] * 12][: max(12, len(component.descriptions))]
    descriptions[_NOTE] = "".join(line + _LINE_END for line in lines)
    return replace(component, descriptions=tuple(descriptions))


def unwritable(text: str) -> str:
    """The characters that Elplek's one-byte files do not have, each once."""
    return "".join(dict.fromkeys(c for c in text if ord(c) > 255))
