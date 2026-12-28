"""Finding what is near a place without going through a whole diagram. This does not use Qt."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Generic, TypeVar

Thing = TypeVar("Thing")
_CELL = 128  # of the drawing, some symbols wide


class Near(Generic[Thing]):
    """Things with their boxes, which are a left, top, right and bottom."""

    def __init__(self, entries: Iterable[tuple[tuple, Thing]] = ()) -> None:
        self._things: list[Thing] = []
        self._cells: dict[tuple[int, int], list[int]] = {}
        for box, thing in entries:
            self.add(box, thing)

    def add(self, box: tuple, thing: Thing) -> None:
        for cell in _cells(box):
            self._cells.setdefault(cell, []).append(len(self._things))
        self._things.append(thing)

    def around(self, box: tuple) -> list[Thing]:
        """All that touch the box and some others near it, in the order they were added."""
        found = {number for cell in _cells(box) for number in self._cells.get(cell, ())}
        return [self._things[number] for number in sorted(found)]


def _cells(box: tuple) -> Iterator[tuple[int, int]]:
    left, top, right, bottom = (int(side // _CELL) for side in box)
    return ((x, y) for x in range(left, right + 1) for y in range(top, bottom + 1))
