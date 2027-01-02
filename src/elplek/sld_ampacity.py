"""Which ampacity limit the current of a component exceeds (``AmpageLimits``, ``elplex.pas``).

Lines, transformers, generators and capacitors have four limits, A1 to A4, in rising order. A
limit that is zero does not count. The largest phase current at the first terminal, divided by the
number of parallel ones, is compared with them. Elplek does this for networks without a fault and
with open lines, but not for short circuits.
"""

from __future__ import annotations

from collections.abc import Sequence

from .sld import SldComponent

# the kinds with limits, and their parameter for the number of parallel ones
_PARALLEL = {
    "Transmission line/km": "parall",
    "Transformator": "parall",
    "Transformator Y D": "parall",
    "Transformator D Y": "parall",
    "Transformator D D": "parall",
    "Three-winding transformer": None,
    "Generator": "paral",
    "Capacitor": "Np",
}
LIMITED = tuple(_PARALLEL)


def exceeded_ampacity(component: SldComponent, currents: Sequence[complex]) -> int:
    """The number of the largest limit that these phase currents in A reach, or 0."""
    if component.kind not in _PARALLEL or not currents:
        return 0
    name = _PARALLEL[component.kind]
    parallel = float(component[name]) if name else 1.0
    current = max(map(abs, currents)) / (parallel if parallel > 0 else 1.0)
    for number in (4, 3, 2, 1):
        limit = float(component[f"A{number}"])
        if 0 < limit <= current:
            return number
    return 0
