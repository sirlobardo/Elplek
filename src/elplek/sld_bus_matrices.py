"""The bus admittance and impedance matrices of a single-line diagram, Ybus and Zbus.

Elplek builds such matrices for each calculation and never shows them. These are those of its
sequence impedances, the button "Z012" (`elplek.sld_sequence_impedances`), with the subtransient
reactances of the machines: the voltage factor is 1, no impedance is corrected, transformers are at
their tap, loads have their nominal impedance and lines their capacitance. The impedance that a
fault sees is on the diagonal of Zbus.

A transformer has a point inside, where its no-load current flows. It is eliminated here (Kron
reduction), which does not change the voltages and currents of the other nodes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from .elplek_load_flow import elplek_nominal_load_admittance
from .sld import SldDiagram, SldError
from .sld_load_flow import SldLoadFlowNetwork, sld_load_flow_network, warn_of_negative_loads
from .sld_sequence_impedances import _SubtransientNetworks, _without_stars
from .sld_voltage_levels import sld_node_voltages
from .ybus import rows_apart

SEQUENCES = ("positive", "negative", "zero")
_NO_EARTH = 1e-13  # the least singular value of a scaled matrix that has an inverse


@dataclass(frozen=True)
class SldBusMatrices:
    """Ybus in siemens and Zbus in ohm of the three sequences, by `SEQUENCES`.

    Row and column ``i`` belong to the node ``nodes[i]`` of `connect_sld`. ``names[i]`` has the
    labels of its buses or else of what is connected there, ``places[i]`` the places of these in
    ``diagram.components``, and ``voltages[i]`` its nominal voltage between phases in V, if the
    network gives one. The nodes with a bus are first, in the order of their labels.

    ``infinite`` has the rows of the feeders without impedance. Their admittance has no limit and is
    not in Ybus, and Zbus has zeros there. In a part of the network without a way to earth, as is
    usual in the zero sequence, the elements of Zbus are infinite.
    """

    diagram: SldDiagram
    nodes: tuple[int, ...]
    names: tuple[str, ...]
    places: tuple[tuple[int, ...], ...]
    voltages: tuple[float | None, ...]
    admittance: dict[str, np.ndarray]
    impedance: dict[str, np.ndarray]
    infinite: dict[str, tuple[int, ...]]

    def per_unit(self, power: float) -> SldBusMatrices:
        """The matrices for a base power in VA, with the nominal voltages as base voltages."""
        if not power > 0:
            raise ValueError("the base power must be above 0")
        if None in self.voltages:
            name = self.names[self.voltages.index(None)]
            raise SldError(f"no transformer, generator or feeder gives {name} a base voltage")
        both = np.outer(self.voltages, self.voltages) / power
        return SldBusMatrices(
            self.diagram, self.nodes, self.names, self.places, self.voltages,
            {name: matrix * both for name, matrix in self.admittance.items()},
            {name: _divided(matrix, both) for name, matrix in self.impedance.items()},
            self.infinite,
        )  # fmt: skip


def _divided(matrix: np.ndarray, by: np.ndarray) -> np.ndarray:
    finite = np.isfinite(matrix)
    return np.where(finite, np.where(finite, matrix, 0) / by, matrix)


def _reduced(matrix: np.ndarray, kept: int) -> np.ndarray:
    """The matrix of the first rows, without current into the others."""
    if kept == len(matrix):
        return matrix.copy()
    inner = np.linalg.solve(matrix[kept:, kept:], matrix[kept:, :kept])
    return matrix[:kept, :kept] - matrix[:kept, kept:] @ inner


def _inverse(matrix: np.ndarray, infinite: list[int]) -> np.ndarray:
    """Zbus: part by part, because one without a way to earth has no inverse."""
    size = len(matrix)
    found = np.zeros((size, size), dtype=complex)
    free = [row for row in range(size) if row not in infinite]
    matrix = matrix[np.ix_(free, free)]
    left = set(range(len(free)))
    while left:
        apart = set(rows_apart(matrix, min(left)))
        part = [row for row in range(len(free)) if row not in apart]
        left -= set(part)
        block = matrix[np.ix_(part, part)]
        at = np.ix_([free[row] for row in part], [free[row] for row in part])
        scale = np.sqrt(np.abs(np.diag(block)))
        if not scale.all():
            found[at] = np.inf
            continue
        scaled = block / np.outer(scale, scale)
        if np.linalg.svd(scaled, compute_uv=False)[-1] < _NO_EARTH:
            found[at] = np.inf
        else:
            found[at] = np.linalg.inv(scaled) / np.outer(scale, scale)
    return found


def _order(diagram: SldDiagram, names: tuple[str, ...], places) -> list[int]:
    """The buses before the other nodes, and B2 before B10."""
    def key(row: int):
        at = places[row]
        parts = re.split(r"(\d+)", names[row].lower())
        return (
            not (at and diagram.components[at[0]].kind == "bus"),
            [(part.isdecimal(), int(part) if part.isdecimal() else 0, part) for part in parts],
        )

    return sorted(range(len(names)), key=key)


def _names(data: SldLoadFlowNetwork, nodes: tuple[int, ...]):
    """The labels at each node, of its buses if there are any, and the places they are from."""
    names, places = [], []
    for node in nodes:
        at = [
            place for place, (component, own) in enumerate(zip(data.diagram.components, data.nodes))
            if component.in_use and component.label and component.kind != "wire" and node in own
        ]  # fmt: skip
        buses = [place for place in at if data.diagram.components[place].kind == "bus"]
        labels = list(dict.fromkeys(data.diagram.components[p].label for p in buses or at))
        name = "/".join(labels[:2]) + ("/…" if len(labels) > 2 else "") or f"#{node}"
        names.append(f"{name} #{node}" if name in names else name)
        places.append(tuple(buses or at))
    return tuple(names), tuple(places)


def sld_bus_matrices(
    diagram: SldDiagram, *, scenario: str | None = None, stars: bool = False
) -> SldBusMatrices:
    """Ybus and Zbus of the diagram; ``scenario`` is the load scenario "A", "B" or "C".

    Terminating stars are left out, as in Elplek's "Z012", unless ``stars`` is true.
    """
    if not stars:
        diagram = _without_stars(diagram)
    data = sld_load_flow_network(diagram, scenario=scenario, generator_powers=False)
    warn_of_negative_loads(data)
    loads = [elplek_nominal_load_admittance(load) for load in data.loads]
    networks = _SubtransientNetworks.build(data, data.taps, loads)
    count = len(data.buses) - len(data.transformer_indices)  # the others are inside of them
    names, places = _names(data, data.buses[:count])
    order = _order(diagram, names, places)
    nodes = tuple(data.buses[row] for row in order)
    held = [
        [order.index(row) for row in rows]
        for rows in (networks.held_positive, networks.held_negative, networks.held_zero)
    ]
    admittance = {
        name: _reduced(matrix, count)[np.ix_(order, order)]
        for name, matrix in zip(
            SEQUENCES, (networks.positive, networks.negative, networks.zero), strict=True
        )
    }
    levels = sld_node_voltages(diagram)
    return SldBusMatrices(
        diagram, nodes, tuple(names[row] for row in order), tuple(places[row] for row in order),
        tuple(levels.get(node) for node in nodes), admittance,
        {name: _inverse(admittance[name], rows) for name, rows in zip(SEQUENCES, held)},
        {name: tuple(sorted(set(rows))) for name, rows in zip(SEQUENCES, held)},
    )  # fmt: skip


def rectangular(value: complex, digits: int = 5) -> str:
    """A complex number as in ``0.24-j0.32``; a part that is only rounding is left out."""
    if not np.isfinite(value):
        return "inf"
    real, imaginary = value.real, value.imag
    least = 1e-9 * abs(value)
    real, imaginary = (0.0 if abs(part) <= least else part for part in (real, imaginary))
    if not imaginary:
        return f"{real:.{digits}g}"
    text = f"j{abs(imaginary):.{digits}g}"
    sign = "-" if imaginary < 0 else "+" if real else ""
    return (f"{real:.{digits}g}" if real else "") + sign + text
