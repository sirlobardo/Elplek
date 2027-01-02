"""Moving components with the wires that are connected to them, without Qt.

Elplek leaves the wires behind; here they get longer or shorter, or a corner. In Elplek two
wires that cross are connected, so a wire may only go where it touches nothing of another
node. What was connected before a move is connected after it, and nothing else is, except
where the moved components themselves were put on something.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field, replace
from heapq import heappop, heappush

from ..sld import SldComponent, SldDiagram
from ..sld_relays import _current_point
from ..sld_symbols import SLD_SYMBOLS
from .draw import (
    GRID,
    Point,
    _has_current_point,
    _identifiers,
    _moved,
    _outputs,
    _straight,
    direction,
    joined,
    move,
    nearest,
)

_PROBES = ("Short Circuit", "Voltmeter")  # they are put on something, and taken from it
_EARTHING = ("Grounding Impedance", "Ground current trafo")  # at the neutral of another
_INSIDE = 3  # so far within the frame of a symbol a wire would cross it
_AROUND = 10  # steps of the grid around the ends of a wire where a way is looked for
_CORNER, _OVER = 3, 40  # what a corner and a step over a symbol cost, in steps
_LARGEST_AREA = 20000  # places of the grid
_SHUT_IN = 60  # places around an end that are looked at first
Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class Followed:
    """A diagram after a move.

    ``places`` are the components that were to be moved, in the new diagram. ``moved`` and
    ``replaced`` are places in the old one: all that moved, and the wires that ``wires``
    replaces. ``left`` is the number of connections that could not follow, and ``shift``
    how far the components went.
    """

    diagram: SldDiagram
    places: tuple[int, ...]
    moved: frozenset[int]
    replaced: frozenset[int] = frozenset()
    wires: tuple[SldComponent, ...] = ()
    left: int = 0
    shift: Point = (0, 0)


def _box(*points: Point) -> Box:
    xs, ys = [x for x, _ in points], [y for _, y in points]
    return min(xs), min(ys), max(xs), max(ys)


def _touch(one: Box, other: Box) -> bool:
    return (one[0] <= other[2] and other[0] <= one[2]
            and one[1] <= other[3] and other[1] <= one[3])  # fmt: skip


def _into(point: Point, box: Box) -> Point:
    """The nearest point of a line or, for a box without a size, that point."""
    return min(max(point[0], box[0]), box[2]), min(max(point[1], box[1]), box[3])


def _along(point: Point, line: Box) -> Point:
    """The nearest point of a line where a wire can end, which is on the grid.

    A file may have a bus that ends between two places of the grid.
    """
    found = list(_into(point, line))
    for axis in (0, 1):
        first, last = -(-line[axis] // GRID) * GRID, line[axis + 2] // GRID * GRID
        if first <= last:
            found[axis] = min(max(found[axis], first), last)
    return found[0], found[1]


@dataclass(eq=False)
class _Part:
    """A connection point of a component or, if ``line``, a whole wire or bus."""

    place: int
    box: Box
    line: bool = False
    net: _Part | None = None  # another one of the same node

    def root(self) -> _Part:
        part = self
        while part.net is not None:
            part = part.net
        return part

    def join(self, other: _Part) -> None:
        one, two = self.root(), other.root()
        if one is not two:
            one.net = two

    def shifted(self, dx: int, dy: int) -> Box:
        return self.box[0] + dx, self.box[1] + dy, self.box[2] + dx, self.box[3] + dy


@dataclass(eq=False)
class _Connection:
    """What has to stay connected: a way from something that stays to something that moves."""

    way: list[Point]  # as it was; one point if they touch each other
    wires: list[tuple[_Part, Box]]  # which it was made of, from the moved end
    cut: _Part | None  # the wire of which it was the last part
    moved: list[_Part]
    net: _Part
    like: SldComponent  # for the color and the symbol of new wires


def _connecting(component: SldComponent) -> bool:
    """Whether a component is a wire that connects in all its length."""
    return component.kind == "wire" and component.in_use and bool(direction(component))


def _parts(place: int, component: SldComponent) -> list[_Part]:
    points = component.points
    if direction(component):
        return [_Part(place, _box(*points[:2]), True)] if component.in_use else []
    signals = _signals(component)
    found = [_Part(place, _box(point)) for point in points if point not in signals]
    if component.kind == "Transmission line/km":  # something can be connected to its middle
        (a, b), (c, d) = points[:2]
        found.append(_Part(place, _box(((a + c) // 2, (b + d) // 2))))
    return found


def _signals(component: SldComponent) -> list[Point]:
    """Points that are for the currents of relays only.

    A simple relay has none: when it is not at a transformer, it connects as a wire does.
    """
    if component.kind.startswith("relay"):
        return []
    current = [_current_point(component)] if _has_current_point(component) else []
    return [*_outputs(component), *current]


def _input(component: SldComponent) -> Point | None:
    """Where a relay gets its current."""
    if component.kind.startswith("relay"):
        return component.points[0]
    return _current_point(component) if _has_current_point(component) else None


def _join_touching(parts: Sequence[tuple[_Part, Box]]) -> None:
    near: list[tuple[_Part, Box]] = []  # that reach as far to the right as the next one begins
    for one, box in sorted(parts, key=lambda entry: entry[1][0]):
        near = [entry for entry in near if entry[1][2] >= box[0]]
        for other, place in near:
            if place[1] <= box[3] and box[1] <= place[3]:
                one.join(other)
        near.append((one, box))


def _near(
    ones: list[tuple[_Part, Box]], others: list[tuple[_Part, Box]]
) -> tuple[list[tuple[_Part, Box]], list[tuple[_Part, Box]]]:
    """Those that may touch one of the others; most of a large diagram is far from a move."""
    for _ in range(2):
        if not ones or not others:
            return [], []
        around = _box(*(p for _, box in ones for p in (box[:2], box[2:])))
        ones, others = [entry for entry in others if _touch(entry[1], around)], ones
    return ones, others


def _on_grid(point: Point) -> bool:
    return point[0] % GRID == point[1] % GRID == 0


def _meeting(one: _Part, other: _Part) -> Point:
    """The point where two parts touch each other."""
    return max(one.box[0], other.box[0]), max(one.box[1], other.box[1])


@dataclass
class _Mover:
    components: list[SldComponent]
    moving: set[int]
    parts: list[_Part] = field(init=False)
    split: set[int] = field(default_factory=set)  # wires of which only a part moves

    def __post_init__(self) -> None:
        self._find_parts()

    def _find_parts(self) -> None:
        self.parts = [p for i, c in enumerate(self.components) for p in _parts(i, c)]

    def take_along(self) -> None:
        """Move what hangs on the moved components too: relays, earthings and loose wires."""
        while self._take_hanging() or self._take_wires():
            pass

    def resting(self) -> list[_Part]:
        return [part for part in self.parts if part.place not in self.moving]

    def moved(self) -> list[_Part]:
        return [part for part in self.parts if part.place in self.moving]

    def kind(self, part: _Part) -> str:
        return self.components[part.place].kind

    def contacts(self) -> dict[Point, tuple[list[_Part], list[_Part]]]:
        """The points where something that moves touches something that stays."""
        near = _near([(p, p.box) for p in self.moved()], [(p, p.box) for p in self.resting()])
        moving, resting = ([part for part, _ in entries] for entries in near)
        found: dict[Point, tuple[list[_Part], list[_Part]]] = {}
        for part in moving:
            for other in resting:
                if _touch(part.box, other.box):
                    moved, _ = found.setdefault(_meeting(part, other), ([], []))
                    if part not in moved:
                        moved.append(part)
        for point, (moved, stays) in found.items():
            here = _box(point)
            stays += [other for other in resting if _touch(here, other.box)]
            for part in moving:
                if _touch(here, part.box) and part not in moved:
                    moved.append(part)
        return found

    def _wire_end(self, part: _Part, point: Point) -> bool:
        component = self.components[part.place]
        return part.line and _connecting(component) and point in component.points[:2]

    def _take_hanging(self) -> bool:
        before = len(self.moving)
        given = {p for i in self.moving for p in _outputs(self.components[i])}
        for place, component in enumerate(self.components):
            if place not in self.moving and _input(component) in given:
                self.moving.add(place)
        for point, (_, stays) in self.contacts().items():
            for part in stays:
                kind = self.kind(part)
                others = [other for other in stays if other is not part]
                lone = not others or len(others) == 1 and self._wire_end(others[0], point)
                if (kind in _EARTHING and not _on_grid(point)) or (kind in _PROBES and lone):
                    self.moving.add(part.place)
        return len(self.moving) > before

    def _take_wires(self) -> bool:
        """Move the wires that connect the moved components only with each other, or nothing.

        Of a wire that is connected to more, the piece between the moved components moves.
        """
        moved, resting = self.moved(), self.resting()
        pieces: list[_Part] = []
        held: set[Point] = set()  # where the moved components are connected
        for wire in resting:
            if not wire.line or not _connecting(self.components[wire.place]):
                continue
            cuts = {wire.box[:2], wire.box[2:]}
            for part in moved:
                if _touch(part.box, wire.box):
                    ends = _into(part.box[:2], wire.box), _into(part.box[2:], wire.box)
                    cuts.update(ends)
                    held.update(ends)
            places = sorted(cuts)
            pieces += [_Part(wire.place, _box(a, b), True) for a, b in zip(places, places[1:])]
        solids = [part for part in moved if self.kind(part) != "wire"]
        rest = [p for p in resting if not (p.line and _connecting(self.components[p.place]))]
        going: list[_Part] = []
        left = list(pieces)
        while left:
            group = [left.pop()]
            for piece in group:  # which grows
                near = [p for p in left if _touch(p.box, piece.box)
                        and _meeting(p, piece) not in held]  # fmt: skip
                group += near
                left = [p for p in left if not any(p is other for other in near)]
            if any(_touch(p.box, part.box) and _meeting(p, part) not in held
                   for p in group for part in rest):  # fmt: skip
                continue
            points = {point for p in group for point in (p.box[:2], p.box[2:]) if point in held}
            solid = any(_touch(_box(point), part.box) for point in points for part in solids)
            if solid or len(points) > 1:
                going += group
        self._split(pieces, going)
        return bool(going)

    def _split(self, pieces: Sequence[_Part], going: Sequence[_Part]) -> None:
        chosen = {id(piece) for piece in going}
        for place in {piece.place for piece in going}:
            runs: list[tuple[bool, Box]] = []
            for piece in pieces:
                if piece.place != place:
                    continue
                goes = id(piece) in chosen
                if runs and runs[-1][0] == goes:
                    runs[-1] = goes, _box(runs[-1][1][:2], piece.box[2:])
                else:
                    runs.append((goes, piece.box))
            old = self.components[place]
            if len(runs) > 1:
                self.split.add(place)
            for number, (goes, box) in enumerate(runs):
                if number:
                    place = len(self.components)
                    self.components.append(old)
                if len(runs) > 1:
                    self.components[place] = _reshaped(
                        old, _straight("wire", box[:2], box[2:])[0]
                    )
                if goes:
                    self.moving.add(place)
        self._find_parts()


class _Router:
    """Finds ways for wires among everything else, as it is after the move."""

    def __init__(self, mover: _Mover, dx: int, dy: int) -> None:
        components = mover.components
        self.mover, self.shift = mover, (dx, dy)
        _join_touching([(part, part.box) for part in mover.parts])
        self.fixed: list[tuple[_Part, Box]] = [(part, part.box) for part in mover.resting()]
        self.starts: set[Point] = set()  # of the ways, which have to stay on something
        self.loose = 0
        self.connections = self._connections()
        # where something that moves is put on something, they are connected from now on
        moved = [(part, part.shifted(dx, dy)) for part in mover.moved()]
        near, fixed = _near(moved, self.fixed)
        for part, box in near:
            for other, place in fixed:
                used = components[part.place].in_use and components[other.place].in_use
                if used and _touch(box, place):
                    part.join(other)
        self.fixed += moved
        self.signals: set[Point] = set()
        self.bodies: list[Box] = []
        for place, component in enumerate(components):
            x, y = (dx, dy) if place in mover.moving else (0, 0)
            self.signals.update((a + x, b + y) for a, b in _signals(component))
            if direction(component) or component.kind == "Text":
                continue
            shape = SLD_SYMBOLS[component.symbol]
            left, top = component.left + x + _INSIDE, component.top + y + _INSIDE
            self.bodies.append((
                left, top,
                left + shape.width - 2 * _INSIDE, top + shape.height - 2 * _INSIDE,
            ))  # fmt: skip

    def _connections(self) -> list[_Connection]:
        mover, found = self.mover, []
        for point, (moved, stays) in mover.contacts().items():
            if not _on_grid(point):
                self.loose += 1  # an earthing that is taken from its neutral
                continue
            here = _box(point)
            stays = [part for part, box in self.fixed if _touch(here, box)]
            if not stays:
                continue
            if all(mover.kind(part).startswith("relay") for part in moved + stays):
                continue  # one gives its current to the other
            net, way, wires, cut = stays[0], [point], [], None
            if len(stays) == 1 and self._ends_at(stays[0], point):
                way, wires, cut = self._follow_wires(stays[0], point)
            elif all(mover.kind(part) in _PROBES for part in moved):
                continue
            self.starts.add(way[0])
            line = next((part for part in stays if part.line), moved[0])
            like = mover.components[line.place]
            found.append(_Connection(way, wires, cut, moved, net, like))
        return found

    def _follow_wires(
        self, wire: _Part, point: Point
    ) -> tuple[list[Point], list[tuple[_Part, Box]], _Part | None]:
        """The way from ``point`` along wires to the first thing that stays.

        The wires are taken away; of one that something is connected to between its ends,
        a part stays.
        """
        mover, start = self.mover, point
        way: list[Point] = [point]
        wires: list[tuple[_Part, Box]] = []
        while True:
            whole = next(box for part, box in self.fixed if part is wire)
            self.fixed = [entry for entry in self.fixed if entry[0] is not wire]
            ends = whole[:2], whole[2:]
            far = ends[0] if point == ends[1] else ends[1]
            others = [entry for entry in self.fixed if _touch(entry[1], whole)]
            moved = [part for part in mover.moved() if _touch(part.box, whole)]
            # also where other moved things are connected, which are looked at by themselves
            places = [_into(point, box) for box in [*(b for _, b in others),
                                                    *(part.box for part in moved)]]  # fmt: skip
            places += [place for place in self.starts if _touch(_box(place), whole)]
            places = [place for place in places if place not in (point, start)] + [far]
            near = min(places, key=lambda p: abs(p[0] - point[0]) + abs(p[1] - point[1]))
            way.append(near)
            if near != far:
                self.fixed.append((wire, _box(near, far)))
                return way[::-1], wires, wire
            wires.append((wire, whole))
            following = [part for part, box in others if _touch(box, _box(far))]
            held = any(_touch(part.box, _box(far)) for part in moved)
            held = held or far in self.starts
            if held or len(following) != 1 or not self._ends_at(following[0], far):
                return way[::-1], wires, None
            wire, point = following[0], far

    def _ends_at(self, part: _Part, point: Point) -> bool:
        box = next(box for other, box in self.fixed if other is part)
        wire = part.line and _connecting(self.mover.components[part.place])
        return wire and point in (box[:2], box[2:])

    def restore(self, connection: _Connection) -> None:
        """Put the wires of a connection back where they were."""
        self.fixed += connection.wires
        if connection.cut:
            whole = _box(*connection.way[:2])
            self.fixed = [
                (part, _box(box[:2], box[2:], whole[:2], whole[2:]))
                if part is connection.cut else (part, box)
                for part, box in self.fixed
            ]  # fmt: skip

    def allowed(self, way: Sequence[Point], net: _Part) -> bool:
        root = net.root()
        for a, b in zip(way, way[1:]):
            box = _box(a, b)
            if any(_touch(box, _box(p)) and p not in (way[0], way[-1]) for p in self.signals):
                return False
            if any(_touch(box, place) and part.root() is not root for part, place in self.fixed):
                return False
        return True

    def clear(self, way: Sequence[Point]) -> bool:
        """Whether a way goes over no symbol."""
        boxes = [_box(a, b) for a, b in zip(way, way[1:])]
        return not any(_touch(box, body) for box in boxes for body in self.bodies)

    def route(self, connection: _Connection) -> list[Point] | None:
        """The new way, with no points if it is not needed, or ``None`` if there is none."""
        dx, dy = self.shift
        old, net = connection.way, connection.net
        start, end = old[0], old[-1]
        lines = [part for part in connection.moved if part.line]
        target = lines[0].shifted(dx, dy) if lines else _box((end[0] + dx, end[1] + dy))
        begin = _box(start)
        at_start = [
            (part, box) for part, box in self.fixed
            if _touch(box, begin) and part.place not in self.mover.moving
        ]  # fmt: skip
        if any(_touch(box, target) for _, box in at_start) or _touch(begin, target):
            return []
        ends = [_along((end[0] + dx, end[1] + dy), target)]
        if lines:
            ends.append(_along(end, target))
            if self.mover.kind(lines[0]) == "bus":
                ends.reverse()
        rails = [box for part, box in at_start if part.line]
        across = _axis(rails[0]) if rails else _axis(target) if lines else None
        ways = []
        for place in dict.fromkeys(ends):
            if place == end:
                ways.append(old)
            ways += _shapes(old, place, rails, across)
        ways = [joined(way) for way in ways]
        good = [way for way in ways if self.allowed(way, net)]
        free = [way for way in good if self.clear(way)]
        if not free and good and not self.clear(old):
            return good[0]  # it was drawn over a symbol before
        way = free[0] if free else None
        return way or self._search(start, ends[0], net) or (good[0] if good else None)

    def _search(self, start: Point, end: Point, net: _Part) -> list[Point] | None:
        """The shortest way on the grid around everything else, with few corners."""
        left, top, right, bottom = _box(start, end)
        margin, root = _AROUND * GRID, net.root()
        left, top, right, bottom = left - margin, top - margin, right + margin, bottom + margin
        if (right - left) * (bottom - top) > _LARGEST_AREA * GRID**2:
            return None

        def places(box: Box) -> Iterable[Point]:
            first = max(box[0], left), max(box[1], top)
            for x in range(-(-first[0] // GRID) * GRID, min(box[2], right) + 1, GRID):
                for y in range(-(-first[1] // GRID) * GRID, min(box[3], bottom) + 1, GRID):
                    yield x, y

        taken = {p for part, box in self.fixed if part.root() is not root for p in places(box)}
        taken |= self.signals
        # the neutral of a transformer, for one, is between the places of the grid
        between = set()
        for part, (x, y, *_) in self.fixed:
            if part.root() is not root and (x % GRID == 0) != (y % GRID == 0):
                a, b = (x // GRID * GRID, y // GRID * GRID), (-(-x // GRID) * GRID,
                                                              -(-y // GRID) * GRID)  # fmt: skip
                between |= {(a, b), (b, a)}
        over = {place for body in self.bodies for place in places(body)}

        def least(x: int, y: int) -> int:
            """The steps from there to the end if nothing were in the way (A*)."""
            return (abs(x - end[0]) + abs(y - end[1])) // GRID

        steps = ((0, GRID, 0), (0, -GRID, 0), (1, 0, GRID), (1, 0, -GRID))
        # most ends that no way leads to are shut in, which is found sooner from there
        near, new_ones = {end}, [end]
        while new_ones and len(near) < _SHUT_IN and start not in near:
            x, y = new_ones.pop()
            for _, a, b in steps:
                to = x + a, y + b
                inside = left <= to[0] <= right and top <= to[1] <= bottom
                if (inside and to not in near and (to not in taken or to == start)
                        and ((x, y), to) not in between):  # fmt: skip
                    near.add(to)
                    new_ones.append(to)
        if not new_ones and start not in near:
            return None

        # the least cost of a whole way, that of the way until here, and where it is
        queue: list[tuple[int, int, Point, int, tuple]] = [(least(*start), 0, start, -1, ())]
        done: set[tuple[Point, int]] = set()
        cheapest: dict[tuple[Point, int], int] = {}
        while queue:
            _, cost, (x, y), axis, before = heappop(queue)
            if ((x, y), axis) in done:
                continue
            done.add(((x, y), axis))
            trail = ((x, y), before)
            if (x, y) == end:
                way = []
                while trail:
                    way.append(trail[0])
                    trail = trail[1]
                way = joined(way[::-1])
                return way if self.allowed(way, net) else None
            for along, a, b in steps:
                to = x + a, y + b
                inside = left <= to[0] <= right and top <= to[1] <= bottom
                if not inside or (to in taken and to != end) or ((x, y), to) in between:
                    continue
                if (to, along) in done:
                    continue
                new = cost + 1 + _CORNER * (axis not in (-1, along)) + _OVER * (to in over)
                if new > cheapest.get((to, along), new):
                    continue
                cheapest[to, along] = new
                heappush(queue, (new + least(*to), new, to, along, trail))
        return None


def _axis(box: Box) -> int:
    """The axis across a line."""
    return 1 if box[1] == box[3] else 0


def _shapes(
    old: Sequence[Point], end: Point, rails: Sequence[Box], across: int | None
) -> list[list[Point]]:
    """Ways to another end, the one that changes the drawing least first."""
    start, ways = old[0], []
    if len(old) > 2:  # the last part goes aside, and the one before it gets longer
        corner = list(old[-2])
        axis = 0 if old[-2][1] == old[-1][1] else 1
        corner[1 - axis] = end[1 - axis]
        before = old[-3]
        if before[0] == corner[0] or before[1] == corner[1]:
            ways.append([*old[:-2], (corner[0], corner[1]), end])
    axes = [0 if old[-2][1] == old[-1][1] else 1] if len(old) > 1 else (
        [across] if across is not None
        else [0, 1] if abs(end[0] - start[0]) > abs(end[1] - start[1]) else [1, 0]
    )  # fmt: skip
    for begin in [*(_along(end, rail) for rail in rails), start]:
        if begin[0] == end[0] or begin[1] == end[1]:
            ways.append([begin, end])
            continue
        for axis in axes:
            half = nearest((begin[axis] + end[axis]) / 2)
            if abs(end[axis] - begin[axis]) >= 2 * GRID:
                a = (half, begin[1]) if axis == 0 else (begin[0], half)
                b = (half, end[1]) if axis == 0 else (end[0], half)
                ways.append([begin, a, b, end])
        corners = [(end[0], begin[1]), (begin[0], end[1])]
        ways += [[begin, corner, end] for corner in corners[:: 1 if axes[0] else -1]]
    return ways


def taken_along(diagram: SldDiagram, places: Collection[int]) -> _Mover:
    """The components and what hangs on them, for `follow` to move by several distances."""
    mover = _Mover(list(diagram.components), set(places))
    mover.take_along()
    return mover


def follow(
    diagram: SldDiagram, places: Collection[int], dx: int, dy: int, mover: _Mover | None = None
) -> Followed:
    """Move components by steps of the grid; their wires stay connected.

    Relays at a moved current transformer, earthings at a moved neutral and wires that are
    connected to nothing else go along. A wire that is moved alone, between two others, moves
    to the side only. ``mover`` is what `taken_along` gives for the same components.
    """
    dx, dy = nearest(dx), nearest(dy)
    components = diagram.components
    places = tuple(places)
    if len(places) == 1 and components[places[0]].kind == "wire":
        wire = components[places[0]]
        contacts = _Mover(list(components), {places[0]}).contacts()
        if direction(wire) and all(end in contacts for end in wire.points[:2]):
            dx, dy = (0, dy) if direction(wire) == "h" else (dx, 0)
    if not (dx or dy) or len(places) == len(components):
        return moved_alone(diagram, places, dx, dy)
    if mover is None:
        mover = taken_along(diagram, places)
    else:
        mover._find_parts()  # what they touched at another distance is of no use here
    tries = []
    for order in range(3):  # a wire may be in the way of the next one
        tries.append(_wired(mover, dx, dy, order))
        if not tries[-1][2] or tries[-1][3] < 2:
            break
    result, replaced, left, _ = min(tries, key=lambda entry: entry[2])
    number = len(components)
    replaced = {place for place in replaced | mover.split if place < number}
    fresh = [component for component in result[number:] if component is not None]
    named = zip(fresh, _identifiers(diagram, len(fresh)))
    fresh = [replace(wire, identifier=identifier, label="") for wire, identifier in named]
    kept = [place for place in range(number) if result[place] is not None]
    new = {place: index for index, place in enumerate(kept)}
    return Followed(
        replace(diagram, components=(*(result[place] for place in kept), *fresh)),
        tuple(new[place] for place in places),
        frozenset(place for place in mover.moving if place < number) - replaced,
        frozenset(replaced),
        (*(result[place] for place in kept if place in replaced), *fresh),
        left,
        (dx, dy),
    )


def moved_alone(
    diagram: SldDiagram, places: Collection[int], dx: int, dy: int
) -> Followed:
    """Move components and leave everything else where it is, as Elplek does."""
    dx, dy = nearest(dx), nearest(dy)
    moved = move(diagram, places, dx, dy)
    return Followed(moved, tuple(places), frozenset(places), shift=(dx, dy))


def _wired(
    mover: _Mover, dx: int, dy: int, order: int
) -> tuple[list[SldComponent | None], set[int], int, int]:
    """The components after the move, which wires are changed, and two numbers.

    They are those of the connections for which there is no way, and of all connections.
    """
    router = _Router(mover, dx, dy)
    components = mover.components
    result: list[SldComponent | None] = list(components)
    for place in mover.moving:
        result[place] = _moved(components[place], dx, dy)
    replaced: set[int] = set()
    left = router.loose
    connections = sorted(router.connections, key=lambda c: len(c.way), reverse=order == 1)
    if order == 2:
        connections = router.connections[::-1]
    for connection in connections:
        way = router.route(connection)
        left += way is None
        if way is None or way == joined(connection.way):
            router.restore(connection)
            continue
        router.fixed += [
            (_Part(-1, _box(a, b), True, connection.net), _box(a, b))
            for a, b in zip(way, way[1:])
        ]
        shapes = [part for a, b in zip(way, way[1:]) for part in _straight("wire", a, b)]
        olds = [part.place for part, _ in connection.wires[::-1]]
        for place, shape in zip(olds, shapes):
            result[place] = _reshaped(components[place], shape)
        for place in olds[len(shapes) :]:
            result[place] = None
        like = connection.like
        symbol = like.extra_parameter if like.kind == "wire" else 0
        result += [
            replace(shape, color=like.color, extra_parameter=symbol)
            for shape in shapes[len(olds) :]
        ]
        replaced.update(olds)
    for part, box in router.fixed:  # the wires of which only a part is left
        if part.place >= 0 and part.place not in mover.moving and box != part.box:
            shape = _straight("wire", box[:2], box[2:])[0]
            result[part.place] = _reshaped(components[part.place], shape)
            replaced.add(part.place)
    return result, replaced, left, len(connections)


def _reshaped(old: SldComponent, shape: SldComponent) -> SldComponent:
    """An old wire at the place of a new one."""
    x, y = old.label_position
    if (x, y) != (0, 0):
        x, y = x + shape.left - old.left, y + shape.top - old.top
    symbol = old.symbol if direction(old) == direction(shape) else shape.symbol
    return replace(
        old, symbol=symbol, left=shape.left, top=shape.top, width=shape.width,
        height=shape.height, label_position=(x, y),
    )  # fmt: skip
