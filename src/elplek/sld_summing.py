"""The "Summing Current Transformer", with a coefficient for each current it adds.

It gives its relays the sum of its own current and of those of up to ten plain current
transformers, each multiplied by a complex coefficient (``WeighedSumCurrent``,
``elplex.pas``). It adds primary currents, or secondary ones; then the sum is multiplied
by its own ratio, so that it is again like a primary current. For its relays it is after
that an ordinary current transformer with settings of its own.

The file has the identifiers of the added current transformers in the sixth description
of the component, with a ``$`` after each, and the coefficients in pairs in its first 22
parameters, its own one first. Two rules of Elplek are easily overlooked:

* On reading a file (``LinkSpecialCurrentTrafos``) the current transformers get the
  coefficients in the order in which the file has them as components, not in that of their
  identifiers. One that is missing or not in use leaves its coefficients to the next.
* Elplek assumes that an identifier has more than 15 characters, as those it makes have,
  and looks only at as many identifiers as the length of the list divided by 15. Shorter
  identifiers written by another program leave out the last ones.
* The secondary current of a delta is calculated with the phases b and c of a positive
  sequence, also in the negative and the zero sequence network. So a delta multiplies all
  three sequences by the same number; its zero sequence is not removed. After a change in
  the window of a current transformer, or "apply" in the list, Elplek adds again what it
  has saved, now with the real phases, until the next fault is calculated. The port gives
  the result of the fault itself.
"""

from __future__ import annotations

from cmath import exp, rect
from math import pi, radians, sqrt

from .sld import SldComponent, SldDiagram, SldError

SUMMING_TRANSFORMER = "Summing Current Transformer"
_PLAIN = "Current Transformer"
_IDENTIFIERS = 5  # ``descrQ2``, of the descriptions
_SEPARATOR = "$"  # ``CTIdent_g``
_MOST_ADDED = 10  # rows of the list in Elplek
_SHORTEST = 15  # characters of an identifier, as ``LinkSpecialCurrentTrafos`` assumes
_MODE = "p24"  # ``gSCT_summode``
_TURN = exp(2j * pi / 3)


def current_transformer_settings(
    transformer: SldComponent,
) -> tuple[float, float, float, float]:
    """Secondary current, connection, ratio and mode (``GetCTmainPar``)."""
    first = 26 if transformer.kind == SUMMING_TRANSFORMER else 2
    secondary, connection, ratio, mode = (
        _setting(transformer, f"p{number}") for number in range(first, first + 4)
    )
    # Elplek replaces what makes no sense
    return (
        secondary if secondary > 0 else 1.0,
        connection if 0 <= connection <= 2 else 0.0,
        ratio if ratio > 0 else 1.0,
        mode if 0 <= mode <= 2 else 0.0,
    )


def summed_currents(diagram: SldDiagram, place: int) -> tuple[tuple[int, complex], ...]:
    """The places of the added current transformers and the factors of their currents.

    The first one is the summing current transformer at ``place`` itself.
    """
    components = diagram.components
    summing = components[place]
    identifiers = [""] * (_IDENTIFIERS + 1)
    identifiers[: len(summing.descriptions)] = summing.descriptions
    listed = identifiers[_IDENTIFIERS]
    # Elplek takes an identifier to be longer than 15 characters, so it looks only at
    # as many as that length allows, and stops at the first empty one
    wanted = []
    for name in listed.split(_SEPARATOR)[: len(listed) // _SHORTEST]:
        if not name:
            break
        wanted.append(name)
    wanted = wanted[:_MOST_ADDED]
    places = [place] + [
        index
        for index, component in enumerate(components)
        if component.kind == _PLAIN and component.in_use and component.identifier in wanted
    ]
    if len(places) > _MOST_ADDED + 1:
        raise SldError(f"{summing.label} adds too many current transformers")
    secondary = _setting(summing, _MODE) != 0
    own_ratio = current_transformer_settings(summing)[2]
    result = []
    for number, index in enumerate(places):
        size, angle = (_setting(summing, f"p{2 * number + part}") for part in (1, 2))
        factor = rect(size, radians(angle))
        if secondary:
            factor *= own_ratio * _to_secondary(components[index])
        result.append((index, factor))
    return tuple(result)


def _to_secondary(transformer: SldComponent) -> complex:
    """The secondary current of 1 A of phase a (``ProcessCTcurr``, with mode 1)."""
    _, connection, ratio, _ = current_transformer_settings(transformer)
    if connection == 0:
        return complex(1 / ratio)
    other = _TURN**2 if connection == 1 else _TURN  # a - b or a - c
    return (1 - other) / (sqrt(3) * ratio)


def _setting(component: SldComponent, name: str) -> float:
    value = component[name]
    if not isinstance(value, (int, float)):
        raise SldError(f"{component.label}: {name} is not a number")
    return float(value)
