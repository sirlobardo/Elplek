"""Places for the texts of a diagram, so that they do not cover the drawing or each other.

This does not use Qt. A box is its left, top, right and bottom.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from math import hypot

from ..sld import SldComponent
from .symbols import Shape

Box = tuple[float, float, float, float]
Taken = tuple[Box, float]  # with how much it counts to cover it
TEXT = 4.0  # against 1 for the drawing: a wire is still clear when a text covers a part of it
_STEP = 4
_REACH = (44, 32)  # farther away a text would seem to belong to another component
_MOVES = sorted(
    (
        (dx, dy)
        for dx in range(-_REACH[0], _REACH[0] + 1, _STEP)
        for dy in range(-_REACH[1], _REACH[1] + 1, _STEP)
    ),
    key=lambda move: hypot(*move),
)

# from the corner of the component; the others have it on their right
_LABEL_PLACES = {
    "bus": (0, -16),
    "Current Transformer": (-28, 1),
    "Sum Current Transformer": (-28, 1),
}


def label_places(components: Sequence[SldComponent]) -> list[tuple[float, float]]:
    """Where the label of each component goes.

    That is the position in the file, unless it is (0, 0) or labels share it: a file that a
    program wrote may repeat one position, and then it tells nothing about the component.
    """
    count = Counter(component.label_position for component in components if component.label)
    places: list[tuple[float, float]] = []
    for component in components:
        if component.label_position != (0, 0) and count[component.label_position] < 2:
            places.append(component.label_position)
            continue
        if "relay" in component.kind:
            dx, dy = 0, component.height + 1
        else:
            dx, dy = _LABEL_PLACES.get(component.kind, (component.width + 2, component.height / 3))
        places.append((component.left + dx, component.top + dy))
    return places


def obstacles(shapes: Iterable[Shape]) -> list[Box]:
    """The boxes that the shapes of a component cover, one for each part of a line."""
    boxes = []
    for shape in shapes:
        points = shape.points
        if shape.kind == "line":
            margin = shape.width / 2
            for (x1, y1), (x2, y2) in zip(points, points[1:]):
                boxes.append((min(x1, x2) - margin, min(y1, y2) - margin,
                              max(x1, x2) + margin, max(y1, y2) + margin))  # fmt: skip
        else:
            margin = 0 if shape.kind in ("area", "words") else shape.size
            if shape.kind == "text":
                margin /= 2
            xs, ys = zip(*points)
            boxes.append((min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin))
    return boxes


def _overlap(a: Box, b: Box) -> float:
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    return width * height if width > 0 and height > 0 else 0.0


def free_place(box: Box, taken: Sequence[Taken]) -> Box:
    """The box moved to the nearest place where it covers nothing.

    When there is none within reach it goes where it covers least.
    """
    left, top, right, bottom = box
    reach = (left - _REACH[0], top - _REACH[1], right + _REACH[0], bottom + _REACH[1])
    near = [(other, weight) for other, weight in taken if _overlap(reach, other)]
    best, least = box, float("inf")
    for dx, dy in _MOVES:
        distance = hypot(dx, dy)
        if distance >= least:
            break
        moved = (left + dx, top + dy, right + dx, bottom + dy)
        covered = sum(weight * _overlap(moved, other) for other, weight in near)
        # what is covered counts more than any distance within reach
        cost = distance + (100 + covered if covered else 0)
        if cost < least:
            best, least = moved, cost
    return best
