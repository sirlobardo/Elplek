"""Elplek's impedance sum of lines and transformers.

This is the window "Sum impedance of transmission lines or transformers" of the menu
"Advanced", item "Impedance sum" (``TImpedCalcForm``, ``impedcalc.pas``). With the button
"Σ+" down, each line or transformer clicked in the diagram is added once
(``PutComp``, ``UpdateSums``); "Σ-" takes one out again.

A line adds its length times R + jX, R0 + jX0 and the susceptance S per km; parallel lines
divide the impedances and multiply S. With "Lines and Transformers" a transformer adds
R + jX and, for its zero sequence, R0 + jX0 of a Y-Y transformer, or of a Y-D transformer
when its given Z0 is chosen; else 1e6 + j1e6 ohm. A three-winding transformer adds the
pair of windings chosen, 1-2, 1-3 or 2-3: R of the first winding, R of the other referred
to it by the squared ratio of their voltages, X of the pair and Z0 as its factor
``Z0_..`` times Z1 (1e6 + j1e6 ohm for the pairs with the delta of a Y-Y-D transformer).

In that mode each impedance is referred to the voltage of the first component by the
square of the ratio of voltages, which Elplek takes from a calculation of the network when
the first component is added (``SolveNet`` with ``Imped_Sum``, ``elplex.pas``): only the
lines and transformers are in it (``NotInImpedSum``, ``skemadef.pas``), the lines without
their capacitance (``AdmTrl``), the transformers ideal with their nominal ratios and phase
shifts (``IdealTrafo``), and a voltage source at the first end of the first component. The
voltage of a line is that of its first end, of a transformer that of its primary, and of
the pair 2-3 that of its secondary.

The tab "Analyze" (``UpdateFraction``, ``DisplayFractions``) finds the line at which a
fraction of the sum of R, X, |Z|, R0, X0, |Z0|, S or the length is reached, and how much
of that line is needed.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from math import sqrt

import numpy as np

from .sld import SldComponent, SldDiagram, SldError
from .sld_dynamic_fault import _passive_part, _phase_lags
from .sld_load_flow import SldLoadFlowNetwork, sld_load_flow_network
from .sld_symbols import SLD_PARAMETERS

_LINE = "Transmission line/km"
_THREE_WINDING = "Three-winding transformer"
_TWO_WINDING = ("Transformator", "Transformator Y D", "Transformator D Y", "Transformator D D")
_LARGE = 1e6  # ohm, the zero sequence impedance that Elplek takes as infinite
QUANTITIES = ("R", "X", "Z", "R0", "X0", "Z0", "S", "length")


@dataclass(frozen=True)
class ImpedanceSum:
    """What the window shows: R + jX, R0 + jX0 in ohm, B in siemens and the length in km.

    In the mode with transformers Elplek shows only the impedances: ``susceptance`` and
    ``length`` are None there.
    """

    positive: complex
    zero: complex
    susceptance: float | None
    length: float | None

    @property
    def k0(self) -> complex:
        """(Z0 - Z1) / 3 Z1, and 0 when R or X is 0, as Elplek shows it."""
        if self.positive.real == 0 or self.positive.imag == 0:
            return 0j
        return (self.zero - self.positive) / (3 * self.positive)

    def line_parameters(self) -> dict[str, float]:
        """What the button "Σ=>" writes into a line clicked next (``GetParam``): the sums
        per km and the length."""
        if self.length is None:
            raise ValueError("Elplek copies the sum of lines only")
        if self.length <= 0:
            return dict.fromkeys(("R", "X", "R0", "X0", "S", "len"), 0.0)
        assert self.susceptance is not None
        return {
            "R": self.positive.real / self.length,
            "X": self.positive.imag / self.length,
            "R0": self.zero.real / self.length,
            "X0": self.zero.imag / self.length,
            "S": self.susceptance / self.length,
            "len": self.length,
        }


@dataclass(frozen=True)
class ImpedanceFraction:
    """The line at the fraction, the part of it that is needed, and the sum up to there."""

    label: str
    line_fraction: float
    partial: ImpedanceSum


def _parallel(component: SldComponent) -> float:
    value = float(component["parall"])
    return value if value > 0 else 1.0


def _line(component: SldComponent) -> tuple[complex, complex, float, float]:
    """Per km, with the parallel lines, and the length."""
    parallel = _parallel(component)
    return (
        complex(component["R"], component["X"]) / parallel,
        complex(component["R0"], component["X0"]) / parallel,
        float(component["S"]) * parallel,
        float(component["len"]),
    )


def _transformer(
    component: SldComponent, pair: int, finite_zero: bool
) -> tuple[complex, complex]:
    if component.kind == _THREE_WINDING:
        first, second = (int(digit) for digit in str(pair))
        own = float(component[f"R{first}"])
        other = float(component[f"R{second}"])
        high = float(component[f"V{first}"])
        low = float(component[f"V{second}"])
        resistance = own + other * high**2 / low**2 if high > 0 and low > 0 else own
        # X1 is the reactance 1-2, X3 that of 1-3 and X2 that of 2-3
        positive = complex(resistance, component[{12: "X1", 13: "X3", 23: "X2"}[pair]])
        if pair != 12 and component["type"] == 2:
            return positive, complex(_LARGE, _LARGE)
        return positive, float(component[f"Z0_{pair}"]) * positive
    parallel = _parallel(component)
    positive = complex(component["R"], component["X"]) / parallel
    if component.kind == "Transformator" or (component.kind == "Transformator Y D" and finite_zero):
        return positive, complex(component["R0"], component["X0"]) / parallel
    return positive, complex(_LARGE, _LARGE)


def _check(
    diagram: SldDiagram,
    labels: Sequence[str],
    transformers: bool,
    pairs: Mapping[str, int],
    finite_zero: Collection[str],
) -> list[SldComponent]:
    if len(set(labels)) != len(labels):
        raise ValueError("Elplek adds a component only once")
    components = [diagram.find(label) for label in labels]
    allowed = (_LINE, *_TWO_WINDING, _THREE_WINDING) if transformers else (_LINE,)
    for component in components:
        if component.kind not in allowed:
            mode = "" if transformers else " without transformers"
            raise ValueError(f"{component.kind} {component.label} cannot be added{mode}")
    kinds = {component.label: component.kind for component in components}
    for label, pair in pairs.items():
        if kinds.get(label) != _THREE_WINDING or pair not in (12, 13, 23):
            raise ValueError(f"a pair 12, 13 or 23 is for a three-winding transformer: {label}")
    for label in finite_zero:
        if kinds.get(label) != "Transformator Y D":
            raise ValueError(f"the given Z0 is a choice of a Y-D transformer: {label}")
    return components


def _without_capacitance(diagram: SldDiagram) -> SldDiagram:
    """The lines without their susceptance, as ``AdmTrl`` takes them with ``Imped_sum``."""
    position = SLD_PARAMETERS[_LINE][0].index("S")
    components = tuple(
        replace(c, parameters=(*c.parameters[:position], 0.0, *c.parameters[position + 1 :]))
        if c.kind == _LINE
        else c
        for c in diagram.components
    )
    return replace(diagram, components=components)


def _voltages(data: SldLoadFlowNetwork, first: int) -> dict[int, complex]:
    """The voltages of the buses with the lines, the ideal transformers and a source of
    1 V at the first end of the first component; buses that it does not reach have none."""
    components = data.diagram.components
    lines = [p for p in data.passive_indices if components[p].kind == _LINE]
    windings = [
        p
        for p in (*data.transformer_indices, *data.passive_indices)
        if components[p].kind in (*_TWO_WINDING, _THREE_WINDING)
    ]
    rows = {bus: row for row, bus in enumerate(data.buses)}
    parts = {place: _passive_part(data, place, 0.0, rows, False) for place in lines}
    neighbours: dict[int, set[int]] = {row: set() for row in rows.values()}
    groups = [part.rows for part in parts.values()]
    groups += [[rows[n] for n in data._terminals(p) if n] for p in windings]
    for group in groups:
        for row in group:
            neighbours[row].update(group)
    source = rows[data._terminals(first)[0]]
    reached = {source}
    waiting = [source]
    while waiting:
        for other in neighbours[waiting.pop()] - reached:
            reached.add(other)
            waiting.append(other)
    order = {row: i for i, row in enumerate(sorted(reached))}
    size = len(order)
    equations: list[np.ndarray] = []
    admittance = np.zeros((size, size), dtype=complex)
    for part in parts.values():
        if part.rows[0] in order:
            at = [order[row] for row in part.rows]
            admittance[np.ix_(at, at)] += part.positive
    currents: list[np.ndarray] = []  # columns of the currents into the ideal windings
    for place in windings:
        component = components[place]
        terminals = data._terminals(place)
        if not terminals[0] or rows[terminals[0]] not in order:
            continue
        nominal = [float(component[f"V{k + 1}"]) for k in range(len(terminals))]
        nominal = [value if value > 0 else 1.0 for value in nominal]
        lags = _phase_lags(component, terminals)
        primary = order[rows[terminals[0]]]
        for k in range(1, len(terminals)):
            if not terminals[k]:
                continue
            ratio = nominal[k] / nominal[0] * np.exp(-1j * np.pi / 6 * lags[k])
            row = np.zeros(size, dtype=complex)
            row[order[rows[terminals[k]]]] = 1
            row[primary] -= ratio
            equations.append(row)
            column = np.zeros(size, dtype=complex)
            column[order[rows[terminals[k]]]] = 1
            column[primary] = -np.conj(ratio)
            currents.append(column)
    held = np.zeros(size, dtype=complex)
    held[order[source]] = 1
    equations.append(held)
    currents.append(-held)
    extra = len(currents)
    matrix = np.zeros((size + extra, size + extra), dtype=complex)
    matrix[:size, :size] = admittance
    matrix[:size, size:] = np.array(currents).T
    matrix[size:, :size] = np.array(equations)
    right = np.zeros(size + extra, dtype=complex)
    right[-1] = 1
    # ideal transformers in parallel share their current in any way, but the voltages are unique
    solved = np.linalg.lstsq(matrix, right, rcond=1e-12)[0]
    if np.abs(matrix @ solved - right).max() > 1e-9:
        raise SldError("ideal transformers in parallel have different ratios or phase shifts")
    buses = {row: bus for bus, row in rows.items()}
    return {buses[row]: complex(solved[i]) for row, i in order.items()}


def impedance_sum(
    diagram: SldDiagram,
    labels: Sequence[str],
    *,
    transformers: bool = False,
    pairs: Mapping[str, int] | None = None,
    finite_zero: Collection[str] = (),
) -> ImpedanceSum:
    """Add the lines, or the lines and transformers, in the order they are clicked.

    ``pairs`` has the pair of windings, 12, 13 or 23, of the three-winding transformers
    (12 by default), and ``finite_zero`` the Y-D transformers whose given Z0 is chosen.
    A component taken out with "Σ-" counts as never added, except that the first one
    added keeps the reference voltage.
    """
    pairs = dict(pairs or {})
    # ``UpdateSums`` adds nothing of a line without length, which also gives no reference voltage
    components = [
        component
        for component in _check(diagram, labels, transformers, pairs, finite_zero)
        if component.kind != _LINE or float(component["len"]) > 0
    ]
    if not components:
        return ImpedanceSum(0j, 0j, None if transformers else 0.0, None if transformers else 0.0)
    positive = zero = 0j
    susceptance = length = 0.0
    if not transformers:
        for component in components:
            one, nought, per_km, km = _line(component)
            positive += km * one
            zero += km * nought
            susceptance += km * per_km
            length += km
        return ImpedanceSum(positive, zero, susceptance, length)

    places = {component.label: diagram.components.index(component) for component in components}
    data = sld_load_flow_network(
        _without_capacitance(diagram), generator_powers=False, also=("Unsymmetrical load",)
    )
    first = components[0].label
    voltages = _voltages(data, places[first])

    def level(component: SldComponent) -> float:
        terminals = data._terminals(places[component.label])
        end = terminals[1] if pairs.get(component.label) == 23 else terminals[0]
        if end not in voltages:
            raise SldError(f"{component.label} has no connection to {first}")
        return abs(voltages[end])

    reference = level(components[0])
    for component in components:
        if component.kind == _LINE:
            one, nought, _, km = _line(component)
        else:
            one, nought = _transformer(
                component, pairs.get(component.label, 12), component.label in finite_zero
            )
            km = 1.0
        own = level(component)
        factor = reference**2 / own**2 if reference > 0 and own > 0 else 1.0
        positive += km * one * factor
        zero += km * nought * factor
    return ImpedanceSum(positive, zero, None, None)


def impedance_fraction(
    diagram: SldDiagram, labels: Sequence[str], quantity: str, fraction: float
) -> ImpedanceFraction:
    """The tab "Analyze" for lines added in this order: the line at which ``fraction`` of
    the sum of ``quantity``, one of `QUANTITIES`, is reached.

    Like Elplek, the partial sum takes the lines without their parallel ones.
    """
    if quantity not in QUANTITIES:
        raise ValueError(f"quantity must be one of {', '.join(QUANTITIES)}")
    if not 0 <= fraction <= 1:
        raise ValueError("Elplek marks a fraction outside 0 ... 1 in yellow")
    components = _check(diagram, labels, False, {}, ())
    total = impedance_sum(diagram, labels)
    assert total.susceptance is not None and total.length is not None
    sums = {
        "R": total.positive.real, "X": total.positive.imag, "R0": total.zero.real,
        "X0": total.zero.imag, "S": total.susceptance, "length": total.length,
    }  # fmt: skip
    if quantity in ("Z", "Z0"):
        both = total.positive if quantity == "Z" else total.zero
        # Elplek takes |Z| only when both sums are at least 0, else the resistance
        wanted = fraction * (abs(both) if both.real >= 0 and both.imag >= 0 else both.real)
    else:
        wanted = fraction * sums[quantity]
    reached = 0j
    for index, component in enumerate(components):
        one, nought, per_km, km = _line(component)
        values = {
            "R": one.real, "X": one.imag, "Z": one, "R0": nought.real, "X0": nought.imag,
            "Z0": nought, "S": per_km, "length": 1.0,
        }  # fmt: skip
        step = km * complex(values[quantity])
        reached += step
        if abs(reached) < wanted:
            continue
        if quantity not in ("Z", "Z0"):
            share = 1 - (abs(reached) - wanted) / step.real if step.real > 0 else 0.0
        else:
            a = abs(step) ** 2
            b = 2 * (reached * step.conjugate()).real
            c = abs(reached) ** 2 - wanted**2
            if a != 0:
                discriminant = b * b - 4 * a * c
                share = 1 + (-b + sqrt(discriminant)) / (2 * a) if discriminant > 0 else 0.0
            else:
                share = 1 + c / b if b != 0 else 0.0
        return ImpedanceFraction(component.label, share, _partial(components[: index + 1], share))
    raise ValueError("the fraction is not reached")


def _partial(components: Sequence[SldComponent], share: float) -> ImpedanceSum:
    """``DisplayFractions``: the lines up to the last, of which ``share`` counts."""
    positive = zero = 0j
    susceptance = length = 0.0
    for index, component in enumerate(components):
        km = float(component["len"]) * (share if index == len(components) - 1 else 1.0)
        positive += km * complex(component["R"], component["X"])
        zero += km * complex(component["R0"], component["X0"])
        susceptance += km * float(component["S"])
        length += km
    return ImpedanceSum(positive, zero, susceptance, length)
