"""Names that tell components apart whose labels repeat, for the lists of the interface."""

from __future__ import annotations

from collections.abc import Iterable
from itertools import count

from ..sld import SldDiagram


def distinct_names(diagram: SldDiagram, places: Iterable[int]) -> dict[int, str]:
    """The labels of these components by their places, as "R1" and "R1 [2]" if one repeats."""
    places = sorted({*places})
    labels = {diagram.components[place].label for place in places}
    names: dict[int, str] = {}
    for place in places:
        label = name = diagram.components[place].label or "–"
        numbers = count(2)
        while name in names.values() or (name != label and name in labels):
            name = f"{label} [{next(numbers)}]"
        names[place] = name
    return names
