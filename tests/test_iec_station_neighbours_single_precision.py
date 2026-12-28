"""Earth faults behind W7 of iec_station_neighbours.sld, repeated with Elplek's 32 bits.

Elplek 0.9945 lost Z0/Z1(2-3) of this Y-Y-D transformer when it opened the file: it had 0 in
place of 0.9, and it takes 0 as 1 (`W3eq1and2` in `elplex.pas`). With 1 the port gives Elplek's currents
at L7; at E7 up to 0.08 % are left. They are Elplek's rounding: its zero-sequence equations, with the
components in the order of the file, give its currents there too when every stored number has
32 bits. See "Neighbours of a power station" in `SOURCE_MAP.md`.
"""

from __future__ import annotations

import dataclasses
import warnings
from math import pi, sqrt
from types import SimpleNamespace

import numpy as np
import pytest
from test_iec_delta_single_precision import exact, single, solve, source, transformer
from test_sld_iec_station_neighbours import (
    EARTH_FAULTS,
    REPORTED,
    _half_unit,
    elplek_diagram,
)

import elplek.sld_iec_all_buses as all_buses
from elplek.elplek_iec60909 import _checked_leakages
from elplek.sld_iec60909 import sld_iec_network

NODES = {
    "feeder": ["H7", "cF", "nF"],
    "unit transformer": ["H7", "L7", "p", "s", "tn", "cc"],
    "generator": ["L7", "cG", "nG"],
    "W7": ["L7", "E7", "D7", "c1", "c2", "c3", "n1", "n2", "n3"],
    "motor M7": ["E7", "cM", "nM"],
    "motor N7": ["D7", "cN", "nN"],
}
OMEGA = 2 * pi * 50
STATION_FACTOR = 1.093869378915153  # the port's KS of G7 and T7; checked by the exact values


def unit_transformer(factor: float, s) -> dict[tuple[str, str], complex]:
    """The Y-D transformer of 115/10.5 kV and 40 MVA between H7 and L7, star not earthed."""
    v1, v2 = 115000.0, 10500.0
    no_load = 0.004 * 40e6 / (v1 * sqrt(3))
    resistance, leakage = s(factor * 1.1), s(factor * 50)
    l1 = s(sqrt((0.57735 * v1 / no_load) ** 2 - resistance**2) / OMEGA)
    l2 = s(3 * s(v2**2 * l1 / v1**2))
    mutual = s((l1 - s(leakage / (2 * OMEGA))) * sqrt(l2 / l1))
    determinant = s((l1 * l2 - mutual**2) * OMEGA)
    return {
        ("H7", "p"): 1, ("p", "p"): complex(resistance, OMEGA * l1), ("p", "H7"): -1,
        ("p", "tn"): 1, ("p", "cc"): 1j * OMEGA * mutual,
        ("L7", "s"): 1, ("s", "s"): -1e6, ("s", "L7"): 1,
        ("cc", "H7"): l2, ("cc", "tn"): -l2,
        ("cc", "p"): complex(-l2 * resistance / 1.1, -determinant * 0.6),
        ("tn", "tn"): 1, ("tn", "p"): -3e6 * (1 + 1j),
    }  # fmt: skip


def zero_impedance(network, bus: str, s) -> complex:
    """The zero-sequence impedance at a bus, from a third of -1000 A as in `AsymmFaults`."""
    unit = network["three_winding_transformers"][1]
    given12, given13, given23 = unit.reactances
    k12, k13, k23 = unit.correction_factors
    if unit.checked:
        # Only the reactance 1-3 is reduced here.
        v1, v2, v3 = unit.voltages
        x13, back = k13 * given13, (v3 / v1) ** 2
        x12, x23, x31 = _checked_leakages(k12 * given12, x13, k23 * given23, x13 * back, v1 / v2)
        assert (x12, x23) == (k12 * given12, k23 * given23)
        given13 = x31 / back / k13
    values = SimpleNamespace(
        voltages=unit.voltages, correction_factors=unit.correction_factors,
        reactances=(given12, given13, given23), zero_ratios=unit.zero_ratios,
        resistances=unit.resistances, neutrals=unit.neutrals, clock=unit.clock,
    )  # fmt: skip
    names = {"B3": "L7", "B1": "E7", "B9": "D7"}
    cells = {
        tuple(names.get(node, node) for node in key): value
        for key, value in transformer(values, "zero", s).items()
    }
    [generator] = [g for g in network["generators"] if g.bus_id == unit.buses[0]]
    factor = s(STATION_FACTOR)
    cells |= source("F", "H7", s(1.1) * complex(2, 23))
    cells |= unit_transformer(STATION_FACTOR, s)
    cells |= source(
        "G", "L7", factor * complex(s(generator.resistance), s(generator.zero_reactance)),
        complex(1e6, 1e6),
    )  # fmt: skip
    for name, place, motor in zip("MN", ("E7", "D7"), network["motors"][-2:], strict=True):
        cells |= source(name, place, s(complex(motor.impedance)), isolated=True)
    nodes = list(dict.fromkeys(node for component in NODES.values() for node in component))
    matrix = np.zeros((len(nodes), len(nodes)), dtype=complex)
    for (row, column), value in cells.items():
        matrix[nodes.index(row), nodes.index(column)] = value
    right = np.zeros(len(nodes), dtype=complex)
    right[nodes.index(bus)] = current = s(0.333333333 * -1000)
    return complex(solve(matrix, right, s)[nodes.index(bus)]) / current


@pytest.fixture(scope="module", params=["off", "on"])
def case(request):
    """The option, the network with Z0/Z1(2-3) = 0 in W7, and the port's impedances."""
    diagram = elplek_diagram(request.param)
    kept: dict[str, dict[str, tuple]] = {}
    original = all_buses._fault
    with pytest.MonkeyPatch.context() as patch, warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for fault_type in EARTH_FAULTS:
            rows = []

            def keep(*arguments, rows=rows):
                rows.append(arguments)
                return original(*arguments)

            patch.setattr(all_buses, "_fault", keep)
            places = all_buses.solve_sld_iec_all_buses(diagram, fault_type).currents
            labels = [diagram.components[place].label for place in places]
            kept[fault_type] = dict(zip(labels, rows, strict=True))
        place = next(i for i, c in enumerate(diagram.components) if c.label == "L7")
        network = sld_iec_network(diagram, fault_at=place)._arguments()
    return request.param, network, kept


def _currents(arguments, zero: complex) -> list[float]:
    fault_type, voltage, z1, z2, _, zf = arguments
    return list(all_buses._fault(fault_type, voltage, z1, z2, zero, zf))


@pytest.mark.parametrize("bus", ["L7", "E7"])
def test_the_equations_without_rounding_give_the_impedance_of_the_port(case, bus) -> None:
    _, network, kept = case
    port = kept["single_line_to_ground"][bus][4]
    assert abs(zero_impedance(network, bus, exact) / port - 1) < 1e-6


@pytest.mark.parametrize("fault_type", EARTH_FAULTS)
@pytest.mark.parametrize("bus", ["L7", "E7"])
def test_32_bits_give_the_currents_of_elplek(case, bus, fault_type) -> None:
    option, network, kept = case
    mine = _currents(kept[fault_type][bus], zero_impedance(network, bus, single))
    for value, shown in zip(mine, REPORTED[option, fault_type][bus], strict=True):
        assert abs(value - float(shown)) <= _half_unit(shown) + 1.5e-5 * value


def test_the_rounding_matters_at_e7(case) -> None:
    option, network, kept = case
    arguments = kept["single_line_to_ground"]["E7"]
    without = _currents(arguments, zero_impedance(network, "E7", exact))[0]
    shown = float(REPORTED[option, "single_line_to_ground"]["E7"][0])
    assert 6e-4 < without / shown - 1 < 9e-4
