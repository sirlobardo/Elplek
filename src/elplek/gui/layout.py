"""Places for the texts of a diagram, so that they do not cover the drawing or each other.

This does not use Qt. A box is its left, top, right and bottom.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import hypot

import numpy as np

from ..sld import SldComponent
from .symbols import Shape

Box = tuple[float, float, float, float]
Taken = tuple[Box, float]  # with how much it counts to cover it
WIRE = 0.5  # for a result, which may cover a wire rather than a symbol
DOUBTFUL = 60.0  # a label that is nearer to another component than to its own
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


def within_reach(box: Box) -> Box:
    """All that `free_place` looks at for this box."""
    left, top, right, bottom = box
    return left - _REACH[0], top - _REACH[1], right + _REACH[0], bottom + _REACH[1]


def _gap(a: Box, b: Box) -> float:
    return hypot(max(a[0] - b[2], b[0] - a[2], 0.0), max(a[1] - b[3], b[1] - a[3], 0.0))


def free_place(
    box: Box, taken: Sequence[Taken], area: Box | None = None, others: Sequence[Box] = ()
) -> Box:
    """The box moved to the nearest place where it covers nothing.

    When there is none within reach it goes where it covers least. With the ``area`` of its
    component it goes above that if there is room, and else not nearer to one of the ``others``.
    """
    left, top, right, bottom = box
    reach = within_reach(box)
    if area is not None and any(_overlap(box, other) for other, _ in taken):
        for dx in (0, 4, -4, 8, -8, 12, -12):
            above = (left + dx, area[1] - 1 - (bottom - top), right + dx, area[1] - 1)
            if not any(_overlap(above, other) for other, _ in taken):
                return above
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
        if area is not None and distance and others:
            own = _gap(moved, area)
            cost += DOUBTFUL * any(_gap(moved, other) < own for other in others)
        if cost < least:
            best, least = moved, cost
    return best


# -- the results at the components

_GAPS = (3, 10, 18, 28, 40)  # between a result and its component; the first one is the usual
_ROUNDS = 6
_KEPT = 60  # the cheapest places of a result, among which it chooses
_TRIED = 5  # of them, for one that asks others to move
# what a place costs, against 1 for each unit of distance from the component
_COVERS_TEXT, _COVERS_DRAWING = 300.0, 70.0  # and more for each unit of the area
_CROSSES = 60.0  # the line to the component goes over something
_NEARER = 50.0  # it seems to belong to another component that has a result
_BESIDE = 12.0  # or to one that has none
_TOUCHES, _MARGIN = 12.0, 3  # two results so near that they seem to be one
_FROM_WANTED = 0.4  # for each unit of distance from the wanted place, up to 40


@dataclass(frozen=True)
class Note:
    """A result: the component that it is about, the place that is wanted, and its size there."""

    area: Box
    wanted: Box


def _around(note: Note) -> np.ndarray:
    """The places for a result: the wanted one, and others on the four sides of the component."""
    left, top, right, bottom = note.area
    width, height = note.wanted[2] - note.wanted[0], note.wanted[3] - note.wanted[1]
    corners = [note.wanted[:2]]
    middle_x, middle_y = (left + right - width) / 2, (top + bottom - height) / 2
    for number, gap in enumerate(_GAPS):
        step = _STEP if number < 2 else 2 * _STEP
        ys = [middle_y, *np.arange(top - height - gap, bottom + gap + 1, step)]
        xs = [middle_x, *np.arange(left - width - gap, right + gap + 1, step)]
        corners += [(x, y) for x in (left - width - gap, right + gap) for y in ys]
        corners += [(x, y) for y in (top - height - gap, bottom + gap) for x in xs]
    start = np.array(corners, dtype=float)
    return np.hstack([start, start + (width, height)])


def _covered(places: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    """The area that each place covers of each box."""
    left, top, right, bottom = places.T[:, :, None]
    left_2, top_2, right_2, bottom_2 = boxes.T
    width = np.minimum(right, right_2) - np.maximum(left, left_2)
    height = np.minimum(bottom, bottom_2) - np.maximum(top, top_2)
    return np.maximum(width, 0.0) * np.maximum(height, 0.0)


def _gaps(places: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    """The distance of each place from each box."""
    left, top, right, bottom = places.T[:, :, None]
    left_2, top_2, right_2, bottom_2 = boxes.T
    across = np.maximum(np.maximum(left - right_2, left_2 - right), 0.0)
    down = np.maximum(np.maximum(top - bottom_2, top_2 - bottom), 0.0)
    return np.hypot(across, down)


def _links(places: np.ndarray, area: Box) -> tuple[np.ndarray, np.ndarray]:
    """The ends of the shortest line from each place to the component."""
    low, high = np.array(area[:2]), np.array(area[2:])
    ends = np.clip((places[:, :2] + places[:, 2:]) / 2, low, high)
    return np.clip(ends, places[:, :2], places[:, 2:]), ends


def _crossed(starts: np.ndarray, ends: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    """Whether each line goes through each box."""
    way = ends - starts
    way = np.where(np.abs(way) < 1e-9, 1e-9, way)
    (way_x, way_y), (x, y) = way.T[:, :, None], starts.T[:, :, None]
    left, top, right, bottom = boxes.T
    first_x, second_x = (left - x) / way_x, (right - x) / way_x
    first_y, second_y = (top - y) / way_y, (bottom - y) / way_y
    # one after another for x and y: over an axis of two numpy takes several times as long
    enters = np.maximum(np.minimum(first_x, second_x), np.minimum(first_y, second_y))
    leaves = np.minimum(np.maximum(first_x, second_x), np.maximum(first_y, second_y))
    return (np.maximum(enters, 0.0) < np.minimum(leaves, 1.0)) & (leaves - enters > 1e-6)


class _Choice:
    """The places of one result, the cheapest first, with what they cost by themselves."""

    def __init__(
        self, note: Note, others: np.ndarray, boxes: np.ndarray, weight: np.ndarray
    ) -> None:
        texts = weight == TEXT
        places = _around(note)
        own = _gaps(places, np.array([note.area]))[:, 0]
        moved = np.hypot(*(places[:, :2] - note.wanted[:2]).T)
        cost = own + _FROM_WANTED * np.minimum(moved, 40)
        self.starts, self.ends = _links(places, note.area)
        far = own > _GAPS[0] + 1
        if len(boxes):
            covered = _covered(places, boxes)
            each = np.where(texts, _COVERS_TEXT, _COVERS_DRAWING * weight)
            cost += ((covered > 0.5) * each + covered * weight).sum(axis=1)
            # one that it ends at is the component itself, or touches it
            inside = _covered(np.array([note.area]), boxes)[0] > 0
            crossed = _crossed(self.starts, self.ends, boxes) & (texts | ~inside)
            cost += _CROSSES * crossed.any(axis=1) * far
            symbols = (weight == 1.0) & ~inside
            if symbols.any():
                cost += _BESIDE * (_gaps(places, boxes[symbols]) <= own[:, None]).any(axis=1)
        if len(others):
            cost += _NEARER * (_gaps(places, others) <= own[:, None]).any(axis=1)
        order = np.argsort(cost, kind="stable")[:_KEPT]
        self.places, self.cost = places[order], cost[order]
        self.starts, self.ends, self.far = self.starts[order], self.ends[order], far[order]
        # what all its places and their lines to the component are in, with some room
        low = np.minimum(self.places[:, :2].min(axis=0), note.area[:2]) - _MARGIN - 1
        high = np.maximum(self.places[:, 2:].max(axis=0), note.area[2:]) + _MARGIN + 1
        self.window = (*low, *high)


def _within(low: np.ndarray, high: np.ndarray, window: Box) -> np.ndarray:
    """Whether each box with these corners reaches into the window."""
    left, top, right, bottom = window
    across = (low[:, 0] <= right) & (high[:, 0] >= left)
    return across & (low[:, 1] <= bottom) & (high[:, 1] >= top)


def _together(places: np.ndarray, others: np.ndarray) -> np.ndarray:
    """What it costs that results cover or touch each other."""
    covered = _covered(places, others)
    grown = others + (-_MARGIN, -_MARGIN, _MARGIN, _MARGIN)
    touched = _covered(places, grown) > 0
    return (covered > 0.5) * _COVERS_TEXT + covered * TEXT + touched * _TOUCHES


class _Places:
    """The places that are chosen for the results."""

    def __init__(self, choices: Sequence[_Choice]) -> None:
        self.choices = choices
        self.chosen = [0] * len(choices)
        self.box = np.array([choice.places[0] for choice in choices])
        self.start = np.array([choice.starts[0] for choice in choices])
        self.end = np.array([choice.ends[0] for choice in choices])
        self.far = np.array([choice.far[0] for choice in choices])
        # what `cost` adds up, from the first time on: each result with the later ones, and
        # the line of each one through all of them
        self.pairs: np.ndarray | None = None
        self.crossed = np.empty(0)

    def put(self, number: int, place: int) -> None:
        choice = self.choices[number]
        self.chosen[number] = place
        self.box[number], self.far[number] = choice.places[place], choice.far[place]
        self.start[number], self.end[number] = choice.starts[place], choice.ends[place]
        if self.pairs is not None:
            self._count(number)

    def _count(self, number: int) -> None:
        """Take the new place of a result into what `cost` adds up."""
        own, later = self.box[[number]], number + 1
        self.pairs[number, later:] = _together(own, self.box[later:])[0]
        self.pairs[:number, number] = _together(self.box[:number], own)[:, 0]
        self.crossed[number] = self.far[number] and _crossed(
            self.start[[number]], self.end[[number]], self.box
        )
        self.crossed[:, number] = self.far & _crossed(self.start, self.end, own)[:, 0]

    def best(self, number: int) -> int:
        """The place of a result among the others and the lines to them."""
        choice = self.choices[number]
        # the others that are far away change nothing
        rest = _within(self.box[:, :2], self.box[:, 2:], choice.window)
        rest[number] = False
        cost = choice.cost + _together(choice.places, self.box[rest]).sum(axis=1)
        if rest.any() and choice.far.any():
            crossed = _crossed(choice.starts, choice.ends, self.box[rest]).any(axis=1)
            cost += _CROSSES * crossed * choice.far
        lines = self.far & _within(
            np.minimum(self.start, self.end), np.maximum(self.start, self.end), choice.window
        )
        lines[number] = False
        if lines.any():
            crossed = _crossed(self.start[lines], self.end[lines], choice.places)
            cost += _CROSSES * crossed.sum(axis=0)
        return int(np.argmin(cost))

    def cost(self) -> float:
        own = sum(choice.cost[place] for choice, place in zip(self.choices, self.chosen))
        if self.pairs is None:
            self.pairs = np.triu(_together(self.box, self.box), 1)
            self.crossed = self.far[:, None] & _crossed(self.start, self.end, self.box)
        return float(own + self.pairs.sum()
                     + _CROSSES * (self.crossed.sum() - self.far.sum()))  # fmt: skip

    def settle(self, order: Sequence[int]) -> None:
        """Each one takes its best place, until none wants another one."""
        for _ in range(_ROUNDS):
            changed = False
            for number in order:
                best = self.best(number)
                if best != self.chosen[number]:
                    changed = True
                    self.put(number, best)
            if not changed:
                break

    def ask(self, number: int) -> None:
        """Try better places of a result, from which those that are there go away."""
        least = self.cost()
        for place in range(min(_TRIED, self.chosen[number])):
            before = list(self.chosen)
            self.put(number, place)
            there = _together(self.box[[number]], self.box)[0] > 0
            there[number] = False
            for other in np.flatnonzero(there):
                self.put(other, self.best(other))
            cost = self.cost()
            if cost < least - 1e-6:
                return
            for other in (number, *np.flatnonzero(there)):
                self.put(other, before[other])


def note_places(notes: Sequence[Note], taken: Sequence[Taken]) -> list[Box]:
    """Places for all the results together, so that one does not push another one away.

    Each result is beside its own component and not nearer to another one that has a result.
    It covers no text and, where there is room, nothing of the drawing. ``taken`` has `TEXT` for
    a label, `WIRE` for a wire and 1 for a symbol.
    """
    if not notes:
        return []
    areas = np.array([note.area for note in notes])
    boxes = np.array([box for box, _ in taken]).reshape(-1, 4)
    weights = np.array([weight for _, weight in taken])
    choices = []
    for number, note in enumerate(notes):
        width, height = note.wanted[2] - note.wanted[0], note.wanted[3] - note.wanted[1]
        reach = np.array([width + _GAPS[-1], height + _GAPS[-1]])
        window = np.array([[*(note.area[:2] - reach), *(note.area[2:] + reach)]])
        near = _covered(window, boxes)[0] > 0
        around = _covered(window, areas)[0] > 0
        around[number] = False
        choices.append(_Choice(note, areas[around], boxes[near], weights[near]))
    places = _Places(choices)
    # those that lose most if they do not get one of their first places choose first
    order = sorted(range(len(notes)), key=lambda i: -choices[i].cost[:10].mean())
    places.settle(order)
    for number in order:
        if places.chosen[number]:
            places.ask(number)
    places.settle(order)
    return [tuple(map(float, box)) for box in places.box]
