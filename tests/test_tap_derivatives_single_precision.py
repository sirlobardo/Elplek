"""What is left of the differences with tap changers, with Elplek's derivatives in 32 bits.

`TapChanger.pas` finds dV2/dt by moving each tap by 0.01 and dividing the change of the voltage
by 0.01, so the error of a voltage stored in 32 bits is made 100 times larger. The follower of a
transformer at its limit keeps the tap of the first step, and with it this error. Here the port
gets the voltages of that network as Elplek calculates them: the equations of its admittance
matrix in the order of the file, and the steps of `CLUdecomp` and `CLUbacksub`, with every stored
number rounded. Nothing else is changed. Without the rounding the port's own voltages come out.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from math import pi, sqrt
from pathlib import Path

import numpy as np
import pytest

import elplek.elplek_tap_changer as tap_changer
from elplek.sld_symbols import SLD_PARAMETERS

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "python-port" / "reference-cases")]
import rounding_sld_beispiel as beispiel  # noqa: E402
import test_sld_load_flow_tap_limits as reference  # noqa: E402
from test_iec_delta_single_precision import exact, single, solve  # noqa: E402

VOLTAGES_OF_THE_PORT = tap_changer._derivative_network_voltages
STEP = 0.01
OUTPUT = "output voltages with tap changers"


def _with_tap(component, tap: float, store):
    """`Trafoimp`: the tap divides V1, X, R1 and the magnetizing current."""
    names = SLD_PARAMETERS[component.kind][0]
    values = list(component.parameters)
    for name in ("V1", "X", "R", "Io1"):
        values[names.index(name)] = store(component[name] / (1 + store(tap)))
    return replace(component, parameters=tuple(values))


def elplek_equations(data, taps, store) -> tuple[np.ndarray, np.ndarray]:
    """`ConstrMatr` for the problem `TapDeriv`."""
    size = max(node for nodes in data.nodes for node in nodes if node)
    matrix = np.zeros((size + 1, size + 1), dtype=complex)  # row 0 is not used
    right = np.zeros(size + 1, dtype=complex)

    def put(row: int, column: int, value) -> None:
        matrix[row, column] = store(complex(value))

    for place, component in enumerate(data.diagram.components):
        nodes = data.nodes[place]
        if component.kind in ("Feeder", "Generator"):
            bus, current, neutral = nodes[:3]
            put(current, current, 0.001j)
            put(current, neutral, -1)
            put(current, bus, 1)
            put(bus, current, -1)
            put(neutral, neutral, 1)
            right[current] = store(component.parameters[0] / sqrt(3))
        elif component.kind == "Load":
            bus, current, neutral = nodes[:3]
            power, voltage, factor, multiplier = (store(p) for p in component.parameters)
            power = store(power * multiplier)
            resistance = store(voltage**2 * factor / power)
            reactance = store(voltage**2 * sqrt(1 - factor**2) / power)
            admittance = store(1 / complex(resistance, reactance))
            put(bus, bus, matrix[bus, bus] + admittance)
            put(neutral, neutral, 1)
            put(bus, neutral, -admittance)
            put(current, bus, admittance)
            put(current, neutral, -admittance)
            put(current, current, -1)
        elif place in data.transformer_indices:
            tap = taps[data.transformer_indices.index(place)]
            omega = store(2 * pi * data.diagram.frequency)
            tapped = _with_tap(component, tap, store)
            beispiel._put_transformer(put, tapped, nodes, omega, store, store)
    return matrix[1:, 1:], right[1:]


def _solve(name: str, monkeypatch, store, last_bit: str | None = None):
    """The port with the voltages from Elplek's equations, and their largest relative change.

    ``last_bit``: a transformer whose secondary voltage, with its own tap moved, is taken one
    32-bit number higher.
    """
    data = reference._solve(name).data
    count = len(data.transformer_indices)
    labels = [data.diagram.components[i].label for i in data.transformer_indices]
    buses = {node for i in data.transformer_indices for node in data.nodes[i][:2]}
    calls, changes = [], []

    def voltages(*arguments):
        port = VOLTAGES_OF_THE_PORT(*arguments)
        moved = len(calls) - 1  # the first network has every tap at zero
        calls.append(moved)
        taps = [STEP if i == moved else 0.0 for i in range(count)]
        solution = solve(*elplek_equations(data, taps, store), store)
        result = dict(port)
        for bus in buses:
            result[bus] = store(abs(solution[bus - 1]))
            changes.append(abs(result[bus] / abs(port[bus]) - 1))
        if last_bit is not None and moved >= 0 and labels[moved] == last_bit:
            bus = data.nodes[data.transformer_indices[moved]][1]
            result[bus] = float(np.nextafter(np.float32(result[bus]), np.float32(np.inf)))
        return result

    with monkeypatch.context() as patch:
        patch.setattr(tap_changer, "_derivative_network_voltages", voltages)
        result = reference._solve(name)
    assert len(calls) == count + 1
    return result, max(changes)


@pytest.mark.parametrize("name", reference.WITH_TAPS)
def test_the_equations_are_those_of_the_port(name, monkeypatch):
    result, change = _solve(name, monkeypatch, exact)
    assert change < 1e-9
    assert result.taps == pytest.approx(reference._solve(name).taps, abs=1e-9)


def _beyond(result, name: str) -> float:
    """The most that a current is beyond half a unit of the last digit, in ampere."""
    largest = 0.0
    for label, shown in reference._rows(reference.REPORTED[name], reference.CURRENTS).items():
        component, terminal = reference.CURRENTS[label]
        phases = [
            result[component].currents[terminal] * np.exp(-2j * pi / 3 * phase)
            for phase in range(3)
        ]
        parts = [part for value in phases for part in (value.real, value.imag)]
        for part, digits in zip(parts, shown, strict=True):
            if digits != "0":
                largest = max(largest, abs(part - float(digits)) - reference._half_unit(digits))
    return largest


@pytest.mark.parametrize("name", reference.WITH_TAPS)
def test_32_bits_leave_little_of_the_differences(name, monkeypatch):
    assert _beyond(reference._solve(name), name) > 0.009
    result, change = _solve(name, monkeypatch, single)
    assert change < 1e-6
    assert _beyond(result, name) < 0.0015


def test_one_last_bit_moves_more_than_what_is_left(monkeypatch):
    before = _solve(OUTPUT, monkeypatch, single)[0]["TB1"].currents[1]
    after = _solve(OUTPUT, monkeypatch, single, "TB1")[0]["TB1"].currents[1]
    assert 0.0015 < abs(after - before) < 0.02
