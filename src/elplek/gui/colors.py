"""The colors of components, which mark parts of the network and change no result.

A file has the number of one of Elplek's six (``ColArr``, `Drawcomp.pas`). This does not use Qt.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from ..sld import SldDiagram
from ..sld_voltage_levels import sld_voltage_levels
from .language import tr
from .study import quantity

NAMES = {1: "black", 2: "blue", 3: "green", 4: "red", 5: "light blue", 6: "violet"}
_BLACK = 1
_ORDER = (3, 2, 6, 4, 5)  # from the highest voltage on; the levels after them stay black
_NEAR = 0.945  # to the next one: 10 kV and 10.5 kV, or 5.2, 5.5 and 5.8 kV, are one level
_BETWEEN = {  # they have several voltages, or none of their own
    "Transformator", "Transformator Y D", "Transformator D Y", "Transformator D D", "Autotrafo",
    "Three-winding transformer", "Ideal 1:1 YD transformer", "Mutual impedance", "Short Circuit",
    "Open line fault", "Voltmeter", "Text",
}  # fmt: skip


def change_color(diagram: SldDiagram, places: Iterable[int], color: int) -> SldDiagram:
    """Give the components at these places one of the colors of `NAMES`."""
    if color not in NAMES:
        raise ValueError(f"There is no color {color}")
    components = list(diagram.components)
    for place in places:
        components[place] = replace(components[place], color=color)
    return replace(diagram, components=tuple(components))


def _levels(voltages: Iterable[float]) -> list[list[float]]:
    """The voltages from the highest on, each together with the next one if that is near."""
    levels: list[list[float]] = []
    for voltage in sorted(set(voltages), reverse=True):
        if levels and voltage >= _NEAR * levels[-1][-1]:
            levels[-1].append(voltage)
        else:
            levels.append([voltage])
    return levels


def color_by_voltage(diagram: SldDiagram) -> tuple[SldDiagram, str]:
    """Color each component by its nominal voltage, and tell which color is which level.

    Transformers, relays and what is without a voltage are black.
    """
    own = [
        None if component.kind in _BETWEEN or "elay" in component.kind else voltage
        for component, voltage in zip(diagram.components, sld_voltage_levels(diagram))
    ]
    levels = _levels(voltage for voltage in own if voltage)
    if not levels:
        raise ValueError("No transformer, generator or feeder gives a voltage")
    colors: dict[float | None, int] = {}
    texts = []
    for number, level in enumerate(levels):
        color = _ORDER[number] if number < len(_ORDER) else _BLACK
        colors.update(dict.fromkeys(level, color))
        ends = dict.fromkeys(quantity(voltage, "V") for voltage in (level[0], level[-1]))
        texts.append(f"{tr(' to '.join(ends))} {tr(NAMES[color])}")
    components = tuple(
        replace(component, color=colors.get(voltage, _BLACK))
        for component, voltage in zip(diagram.components, own)
    )
    return replace(diagram, components=components), ", ".join(texts)
