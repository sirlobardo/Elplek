"""Time-current curves of fuses, for user defined relays.

Elplek has 128 of them (``Fusedata.pas`` and ``userdef.pas``), and takes others from tables of
manufacturers in CSV files (``morefuses.pas``). A fuse is a user defined relay whose set current
is 1 A on the primary side.

Eight of Elplek's curves have two neighboring points in the wrong order, at currents that differ
by 0.2 % at most, where the curve is nearly vertical. Here their values are sorted.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

GROUPS = {1: "A. B. Chance K", 2: "Slow-fast", 3: "K", 4: "Standard"}
Points = tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class FuseCurve:
    """A curve of Elplek's lists.

    ``number`` is what Elplek writes in a relay for the curve, and its thousands are the group.
    ``rating`` is the nominal current in A. ``limit`` is "min" for the minimum melting time,
    "max" for the total clearing time and ``None`` where Elplek has only one curve. ``points``
    are (current in A, time in s) with rising currents and falling times.
    """

    number: int
    group: str
    rating: float
    limit: str | None
    points: Points


@lru_cache(maxsize=1)
def fuse_curves() -> tuple[FuseCurve, ...]:
    """All curves of Elplek, in the order of its lists."""
    path = Path(__file__).with_name("fuse_curves.json")
    found = []
    for entry in json.loads(path.read_text(encoding="utf-8")):
        currents = sorted(map(float, entry["currents"]))
        times = sorted(map(float, entry["times"]), reverse=True)
        number = entry["number"]
        found.append(FuseCurve(
            number, GROUPS[number // 1000], float(entry["rating"]), entry["limit"],
            tuple(zip(currents, times)),
        ))  # fmt: skip
    return tuple(found)


def fuse_curve(number: float) -> FuseCurve | None:
    """The curve with a number that Elplek writes in a relay."""
    return next((curve for curve in fuse_curves() if curve.number == number), None)


def _number(text: str) -> float | None:
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        return None


def _separator(lines: Sequence[str]) -> str:
    """A semicolon, as with a decimal comma, or else a comma or a tabulator."""
    return next((mark for mark in ";\t" if any(mark in line for line in lines)), ",")


def read_curve_table(text: str) -> tuple[tuple[str, Points], ...]:
    """The names and points of the curves in a CSV table as those of fuse manufacturers.

    A line has the captions "Current" and "Time" for each curve, and the line before it their
    names. The points can be in either order. Unlike in Elplek, the separator is recognized.
    """
    lines = text.lstrip("\ufeff").splitlines()
    separator = _separator(lines)
    rows = [[cell.strip().strip('"').strip() for cell in line.split(separator)] for line in lines]
    for number, row in enumerate(rows):
        captions = [cell.lower() for cell in row]
        columns = [
            i for i, (one, other) in enumerate(zip(captions, captions[1:]))
            if one.startswith("current") and other.startswith("time")
        ]  # fmt: skip
        if columns:
            break
    else:
        raise ValueError("The file has no line with the captions Current and Time")
    names = rows[number - 1] if number else []
    found = []
    for position, column in enumerate(columns, 1):
        points = []
        for row in rows[number + 1 :]:
            pair = [_number(cell) for cell in row[column : column + 2]]
            if len(pair) == 2 and None not in pair and min(pair) > 0:
                points.append(tuple(pair))
        points.sort(key=lambda point: (point[0], -point[1]))
        times = [time for _, time in points]
        name = names[column] if column < len(names) and names[column] else f"{position}"
        if any(after > before for before, after in zip(times, times[1:])):
            raise ValueError(f"The times of the curve {name} do not fall as its currents rise")
        if len(points) > 1:
            found.append((name, tuple(points)))
    if not found:
        raise ValueError("The file has no curve with two points or more")
    return tuple(found)
