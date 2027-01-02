"""Elplek's relative phase of every bus, which the shifts of the transformers cause."""

from __future__ import annotations


def relative_clocks(
    buses: dict[int, tuple[int, ...]], lags: dict[int, tuple[int, ...]]
) -> dict[int, int]:
    """``DetermineRelativePhase`` (``nodes.pas``): the lag of the buses, in 30 degrees.

    ``lags`` has the transformers, in the order of the file; everything else in ``buses``
    connects without a shift. A bus keeps the first lag it gets, which matters where
    transformers of different shifts are in one loop, as over an open breaker.
    """
    clocks: dict[int, int] = {}

    def pass_on(new: list[int]) -> None:
        while new:
            bus = new.pop()
            for place, ends in buses.items():
                if place not in lags and bus in ends:
                    found = [end for end in ends if end and end not in clocks]
                    clocks.update(dict.fromkeys(found, clocks[bus]))
                    new += found

    start, waiting = True, list(lags)
    while waiting:
        left = []
        for place in waiting:
            ends = [(bus, lag) for bus, lag in zip(buses[place], lags[place], strict=True) if bus]
            known = next(((bus, lag) for bus, lag in ends if bus in clocks), None)
            if known is None and not start:
                left.append(place)
                continue
            if known is None:
                start, origin = False, 0
            else:
                origin = clocks[known[0]] - known[1]
            new = [bus for bus, _ in ends if bus not in clocks]
            for bus, lag in ends:
                clocks.setdefault(bus, origin + lag)
            pass_on(new)
        start = len(left) == len(waiting)  # another network, with its own reference
        waiting = left
    return clocks
