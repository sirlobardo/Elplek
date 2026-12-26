"""Timing of the port's calculations on Elplek diagrams, for ``pyplek bench``.

`benchmark` reads each diagram and runs each calculation several times in the same
process, so that the time is the calculation's and not the start of Python. A diagram
that the port refuses for a calculation, or one without what the calculation needs (a
short circuit, relays), gives the reason instead of times; the others go on. Warnings of
the calculations are not shown.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from time import perf_counter

from .sld import SldDiagram, SldError, read_sld
from .sld_distance_relays import sld_distance_relays
from .sld_dynamic_fault import solve_sld_dynamic_fault
from .sld_iec60909 import solve_sld_iec_fault
from .sld_iec_all_buses import solve_sld_iec_all_buses
from .sld_initial_state import solve_sld_initial_state
from .sld_load_flow import solve_sld_load_flow
from .sld_relays import sld_relay_activations
from .sld_sequence_impedances import solve_sld_sequence_impedances

Calculation = Callable[[SldDiagram, str], object]


def _relays(diagram: SldDiagram, fault_type: str) -> object:
    return sld_relay_activations(solve_sld_dynamic_fault(diagram, fault_type))


def _distance(diagram: SldDiagram, fault_type: str) -> object:
    return sld_distance_relays(solve_sld_dynamic_fault(diagram, fault_type))


# by name, what is timed; the read of the file is timed apart as "read"
CALCULATIONS: dict[str, Calculation] = {
    "load-flow": lambda diagram, _: solve_sld_load_flow(diagram),
    "initial-state": lambda diagram, _: solve_sld_initial_state(diagram),
    "fault": lambda diagram, kind: solve_sld_dynamic_fault(diagram, kind),
    "iec": lambda diagram, kind: solve_sld_iec_fault(diagram, kind),
    "z012": lambda diagram, _: solve_sld_sequence_impedances(diagram),
    "all-buses": lambda diagram, kind: solve_sld_iec_all_buses(diagram, kind),
    "relays": _relays,
    "distance": _distance,
}
_REFUSED = (SldError, ValueError, KeyError, NotImplementedError, StopIteration, OverflowError)


@dataclass(frozen=True)
class BenchResult:
    """The times of one calculation on one diagram, in seconds, or why there are none."""

    path: Path
    calculation: str
    times: tuple[float, ...]
    error: str = ""

    @property
    def median(self) -> float | None:
        return median(self.times) if self.times else None

    @property
    def fastest(self) -> float | None:
        return min(self.times) if self.times else None

    @property
    def slowest(self) -> float | None:
        return max(self.times) if self.times else None


def diagram_paths(paths: Iterable[str | Path]) -> list[Path]:
    """The files given, and the ``.sld`` files of the folders given, in order."""
    found: list[Path] = []
    for path in map(Path, paths):
        if path.is_dir():
            found += sorted(p for p in path.iterdir() if p.suffix.lower() == ".sld")
        else:
            found.append(path)
    return found


def _timed(function: Callable[[], object], repeat: int, warmup: int) -> tuple[float, ...]:
    for _ in range(warmup):
        function()
    times = []
    for _ in range(repeat):
        start = perf_counter()
        function()
        times.append(perf_counter() - start)
    return tuple(times)


def benchmark(
    paths: Iterable[str | Path],
    calculations: Sequence[str] = tuple(CALCULATIONS),
    *,
    fault_type: str = "three_phase",
    repeat: int = 5,
    warmup: int = 1,
) -> list[BenchResult]:
    """Time the reading of each diagram and each calculation on it.

    Each is run ``warmup`` times untimed, then ``repeat`` times timed.
    """
    unknown = [name for name in calculations if name not in CALCULATIONS]
    if unknown:
        raise ValueError(f"unknown calculation {unknown[0]!r}; one of {', '.join(CALCULATIONS)}")
    if repeat < 1 or warmup < 0:
        raise ValueError("repeat must be at least 1 and warmup not negative")
    results = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for path in diagram_paths(paths):
            try:
                diagram = read_sld(path)
                results.append(BenchResult(path, "read", _timed(lambda: read_sld(path),
                                                                repeat, warmup)))  # fmt: skip
            except (*_REFUSED, OSError) as error:
                results.append(BenchResult(path, "read", (), _message(error)))
                continue
            for name in calculations:
                calculation = CALCULATIONS[name]
                try:
                    times = _timed(lambda: calculation(diagram, fault_type), repeat, warmup)
                except _REFUSED as error:
                    results.append(BenchResult(path, name, (), _message(error)))
                else:
                    results.append(BenchResult(path, name, times))
    return results


def _message(error: BaseException) -> str:
    text = error.args[0] if isinstance(error, KeyError) and error.args else str(error)
    return f"{type(error).__name__}: {text}" if text else type(error).__name__


__all__ = ["CALCULATIONS", "BenchResult", "benchmark", "diagram_paths"]
