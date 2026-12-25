"""Taking components apart that are drawn on top of each other, without Qt.

Elplek's grid is coarse, and a file may have a relay on a load, for example, where neither can
be read. One of them moves then, or everything beyond it, by a few steps of the grid. The wires
follow as they do when one moves a component with the mouse, so that what is connected stays so.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, replace

import numpy as np

from ..sld import SldComponent, SldDiagram, connect_sld
from ..sld_symbols import SLD_SYMBOLS
from .draw import GRID, MUTUAL, direction
from .follow import _EARTHING, _PROBES, _box, _signals, _touch, follow, taken_along
from .phasors import measuring_places

_EDGE = 3  # the frames of symbols that touch each other are over each other by less
_ROOM = 8  # between a symbol and the wires and symbols that it is not connected to
_FARTHEST = 6  # steps of the grid in one move
_MOST = 40  # moves
_PAIRS = 3  # that are looked at for each move
# what a wire over a symbol costs, a wire, a step of it, two close symbols and a step of a move
_PAIR = 60  # what two components on each other cost, besides the area
_CROSSED, _WIRE, _LENGTH, _CLOSE, _FAR = 40, 10, 4, 15, 4
_THROUGH = ("Current Transformer", "Sum Current Transformer", "Summing Current Transformer",
            "Breaker", "breaker-2", "Impedance", "Sequence Impedance")  # fmt: skip
Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class Separated:
    """``diagram`` has ``moves`` more moves than the old one, and still ``left`` pairs of
    components on top of each other."""

    diagram: SldDiagram
    moves: int
    left: int


def _solid(component: SldComponent) -> bool:
    return not direction(component) and component.kind != "Text"


def _frame(component: SldComponent, edge: int = _EDGE) -> Box:
    shape = SLD_SYMBOLS[component.symbol]
    left, top = component.left, component.top
    right, bottom = left + shape.width, top + shape.height
    if component.kind == MUTUAL:  # as many lines as it has
        right = max(right, max(x for x, _ in component.points))
        bottom = max(bottom, max(y for _, y in component.points))
    return left + edge, top + edge, right - edge, bottom - edge


def _areas(ones: Sequence[Box] | np.ndarray, others: Sequence[Box] | np.ndarray) -> np.ndarray:
    """The areas that each of some boxes has in common with each of others."""
    first = np.asarray(ones, dtype=int).reshape(-1, 1, 4)
    second = np.asarray(others, dtype=int).reshape(1, -1, 4)
    size = np.minimum(first[..., 2:], second[..., 2:]) - np.maximum(first[..., :2], second[..., :2])
    size = np.clip(size, 0, None)
    return size[..., 0] * size[..., 1]


def _belong(one: SldComponent, other: SldComponent) -> bool:
    """Whether one is put on the other: a short circuit, a voltmeter or what earths a neutral."""
    if one.kind in _PROBES or other.kind in _PROBES:
        return True
    earths = one.kind in _EARTHING or other.kind in _EARTHING
    return earths and bool({*one.points} & {*other.points})


def overlaps(diagram: SldDiagram) -> list[tuple[int, int, int]]:
    """The pairs of components on top of each other, with the area that they share."""
    solid = [(i, c) for i, c in enumerate(diagram.components) if _solid(c)]
    frames = [_frame(c) for _, c in solid]
    areas = np.tril(_areas(frames, frames), -1)
    found = []
    for later, earlier in np.argwhere(areas):
        (i, one), (j, other) = solid[later], solid[earlier]
        if not _belong(one, other):
            found.append((j, i, int(areas[later, earlier])))
    return found


def _nets(diagram: SldDiagram) -> list[tuple[int, ...]]:
    """What is connected with what, whatever the wires are, and which transformer each relay has.

    A wire around a current transformer or a breaker would change nothing in the network, but
    much for the relay or once the breaker is open. So both sides of them are told apart.
    """
    solid = [i for i, component in enumerate(diagram.components) if component.kind != "wire"]
    order = {place: number for number, place in enumerate(solid)}
    opened = replace(diagram, components=tuple(
        replace(c, in_use=False) if c.kind in ("Breaker", "breaker-2") else c
        for c in diagram.components
    ))  # fmt: skip
    found = []
    for one in (diagram, opened):
        numbers: dict[int, int] = {}
        nets = connect_sld(one, through_current_transformers=False)
        for place in solid:
            component = diagram.components[place]
            signals = _signals(component)  # they only seem to be on something
            points = [*component.points, *[None] * len(nets[place])]  # the middle has no point
            found.append(tuple(
                -1 if node is None or point in signals
                else 0 if node == 0  # the earth
                else numbers.setdefault(node, len(numbers) + 1)
                for node, point in zip(nets[place], points)
            ))  # fmt: skip
    relays = measuring_places(diagram)
    found += sorted((order[relay], order[place]) for relay, place in relays.items())
    return found


def _misleading(diagram: SldDiagram) -> int:
    """How often something touches a component between its two ends, where it would seem to be
    connected."""
    lines, points = [], []
    for place, component in enumerate(diagram.components):
        if direction(component):
            points.append((place, _box(*component.points[:2])))
            continue
        signals = _signals(component)
        points += [(place, _box(p)) for p in component.points[:2] if p not in signals]
        if component.kind in _THROUGH:
            (a, b), (c, d) = component.points[:2]
            if a == c or b == d:
                x, y = (a > c) - (a < c), (b > d) - (b < d)  # from the second to the first
                lines.append((place, _box((a - x, b - y), (c + x, d + y))))
    return sum(_touch(box, line) for own, line in lines for place, box in points if place != own)


def _untidiness(diagram: SldDiagram) -> float:
    """What makes a drawing hard to read besides: wires over symbols, long ways, many corners,
    and symbols that are close to each other."""
    solid = [c for c in diagram.components if _solid(c)]
    wires = []
    value = 0.0
    for component in diagram.components:
        if component.kind == "wire" and direction(component):
            (a, b), (c, d) = component.points[:2]
            wires.append((min(a, c), min(b, d), max(a, c) + 1, max(b, d) + 1))
            value += _WIRE + _LENGTH * (abs(a - c) + abs(b - d)) / GRID
    value += _CROSSED * int(np.count_nonzero(_areas(wires, [_frame(c) for c in solid])))
    around = [_frame(c, -_ROOM // 2) for c in solid]
    for one, other in np.argwhere(np.triu(_areas(around, around), 1)):
        if not {*solid[one].points} & {*solid[other].points}:
            value += _CLOSE
    return value


def _with_free_labels(diagram: SldDiagram) -> SldDiagram:
    """Labels that share one position are drawn at their usual places; they have none then.

    Otherwise the position would count as soon as the first of them has moved.
    """
    count = Counter(c.label_position for c in diagram.components if c.label)
    return replace(diagram, components=tuple(
        replace(c, label_position=(0, 0)) if count[c.label_position] > 1 else c
        for c in diagram.components
    ))  # fmt: skip


def _cost(diagram: SldDiagram) -> tuple[int, float]:
    pairs = overlaps(diagram)
    return sum(area for *_, area in pairs) + _PAIR * len(pairs), _untidiness(diagram)


def _ways(diagram: SldDiagram, pair: Sequence[int]) -> Iterator[tuple[tuple[int, ...], int, int]]:
    """What can move, and by how much: one of the two, or all from it to the edge."""
    components = diagram.components
    for steps in range(1, _FARTHEST + 1):
        for place in pair:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                yield (place,), dx * steps * GRID, dy * steps * GRID
    for steps in range(1, _FARTHEST + 1):
        for place in pair:
            for axis in (0, 1):
                start = components[place].points[0][axis]
                for sign in (1, -1):
                    beyond = tuple(
                        i for i, c in enumerate(components)
                        if c.points and all(sign * (p[axis] - start) >= 0 for p in c.points[:2])
                    )  # fmt: skip
                    shift = sign * steps * GRID
                    yield beyond, *((shift, 0) if axis == 0 else (0, shift))


class _Frames:
    """The frames of a diagram's symbols, to know what a move does to them before any wire is
    looked at, which takes far longer."""

    def __init__(self, diagram: SldDiagram) -> None:
        solid = [(i, c) for i, c in enumerate(diagram.components) if _solid(c)]
        self.places = np.array([i for i, _ in solid], dtype=int)
        self.boxes = np.array([_frame(c) for _, c in solid], dtype=int).reshape(-1, 4)
        self.apart = np.array([[not _belong(one, other) for _, other in solid] for _, one in solid])

    def cost(self, moving: Collection[int], dx: int, dy: int) -> int:
        """That of the overlaps once these are moved, the first number of `_cost`."""
        boxes = self.boxes + np.isin(self.places, list(moving))[:, None] * [dx, dy, dx, dy]
        areas = np.triu(_areas(boxes, boxes) * self.apart, 1)
        return int(areas.sum()) + _PAIR * int(np.count_nonzero(areas))


def separate(diagram: SldDiagram) -> Separated:
    """Take the components apart as far as that is possible with everything still connected."""
    diagram = _with_free_labels(diagram)
    nets, moves, misleading = _nets(diagram), 0, _misleading(diagram)
    cost = _cost(diagram)
    while moves < _MOST:
        found: list[tuple[tuple[float, int], SldDiagram, tuple[int, float]]] = []
        frames, movers, seen = _Frames(diagram), {}, set()
        for *pair, _ in sorted(overlaps(diagram), key=lambda p: -p[2])[:_PAIRS]:
            for places, dx, dy in _ways(diagram, pair):
                if not places or len(places) == len(diagram.components):
                    continue
                if places not in movers:
                    movers[places] = taken_along(diagram, places)
                mover = movers[places]
                move = frozenset(mover.moving), dx, dy
                if move in seen or frames.cost(mover.moving, dx, dy) >= cost[0]:
                    continue
                seen.add(move)
                result = follow(diagram, places, dx, dy, mover)
                if result.left:
                    continue
                new = _cost(result.diagram)
                far = (abs(dx) + abs(dy)) // GRID
                value = new[0] + new[1] + _FAR * far, len(result.diagram.components)
                if new[0] < cost[0]:
                    found.append((value, result.diagram, new))
        # the best one that connects the same; to look at that takes long too
        found.sort(key=lambda entry: entry[0])
        best = next((entry for entry in found if _nets(entry[1]) == nets
                     and _misleading(entry[1]) <= misleading), None)  # fmt: skip
        if best is None:
            break
        _, diagram, cost = best
        moves += 1
    return Separated(diagram, moves, len(overlaps(diagram)))
