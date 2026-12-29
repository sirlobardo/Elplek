"""The "multi Z" of a line-to-earth fault in `beispiel.sld`, repeated with Elplek's 32 bits.

The fault is at 0.001 of TL1. There the first section of the line is an admittance of about
4000 S in the positive sequence, beside an earthing of about 0.009 S. `Trlinzero` makes the zero
sequence from it by adding (Y0 - Y1)/s, so its rounding to 32 bits stays. Here Elplek's extended
matrix is made as `ConstrMatr` and `PosToZeroMat` make it, in the order of the file, and solved
with the steps of `CLUdecomp` and `CLUbacksub`. In 64 bits it gives the port's values.

Elplek 0.995 showed for CT7 with the setting and CT8 measuring, 3 x zero sequence, the values in
`ELPLEK`. The last bits of the voltages are some tenths of a per cent of these currents, so
Elplek's digits are not reached with the data of the file alone.
"""

from __future__ import annotations

import sys
from math import pi, sqrt
from pathlib import Path

import numpy as np
import pytest

import elplek.sld_relay_coordination as coordination
from elplek.sld_load_flow import sld_load_flow_network
from elplek.sld_sequence_impedances import solve_sld_sequence_impedances

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "python-port" / "reference-cases")]
import rounding_sld_beispiel as beispiel  # noqa: E402
from test_iec_delta_single_precision import exact, single, solve  # noqa: E402
from test_sld_relay_coordination import on_tl1  # noqa: E402, F401

NEAR = 0.001
# the setting: the fault impedance and the current at CT8
ELPLEK = {
    3.0: (2.24 + 8.78j, 1.04652),
    2.0: (7.86 + 30.78j, 0.6976815),
    1.0: (24.60 + 96.27j, 0.3488427),
}
SHARE = 0.34884  # the current at CT8 for one ampere at CT7, in each of them


def _place(diagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def _line(component, store):
    """`AdmTrl` and `LineZeroImped`: Y1, Y0, half the susceptance and the middle point."""
    resistance, susceptance, reactance, length, r0, x0, middle = (
        store(p) for p in component.parameters[:7]
    )

    def admittance(r: float, x: float) -> complex:
        return store(1 / complex(store(r * length), store(x * length)))

    half = 1j * store(0.5 * susceptance * length)
    return admittance(resistance, reactance), admittance(r0, x0), half, middle


def elplek_zero_sequence(diagram, nodes, store) -> np.ndarray:
    size = max(node for own in nodes for node in own if node)
    matrix = np.zeros((size + 1, size + 1), dtype=complex)  # row 0 is not used
    omega = store(2 * pi * diagram.frequency)
    used = [(c, nodes[i]) for i, c in enumerate(diagram.components) if c.in_use]

    def put(row: int, column: int, value) -> None:
        matrix[row, column] = store(complex(value))

    def between(a: int, b: int, admittance, to_earth) -> None:  # Twonode
        for own, other in ((a, b), (b, a)):
            put(own, own, matrix[own, own] + store(complex(to_earth + admittance)))
            put(own, other, matrix[own, other] - admittance)

    def add_line(own, admittance, to_earth, middle: float) -> None:
        if len(own) == 2 or own[2] is None:
            between(*own[:2], admittance, to_earth)
            return
        for ends, part in (((own[0], own[2]), middle), ((own[2], own[1]), 1 - middle)):
            section = store(store(1 / part) * admittance)
            between(*ends, section, store(store(part) * to_earth))

    for component, own in used:  # ConstrMatr, the positive sequence
        kind = component.kind
        if kind in ("Feeder", "Generator", beispiel.dynamic._INDUCTION_MACHINE):
            bus, current, neutral = own[:3]
            motor = kind == beispiel.dynamic._INDUCTION_MACHINE
            put(current, current, -1j if motor else 1j)  # does not reach the result
            put(current, neutral, -1)
            put(current, bus, 1)
            put(bus, current, 1 if motor else -1)
            put(neutral, neutral, 1)
        elif kind == "Load":
            bus, current, neutral = own[:3]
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
        elif kind == beispiel.dynamic._LINE:
            positive, _, half, middle = _line(component, store)
            add_line(own, positive, half, middle)
        elif kind in beispiel.dynamic._TRANSFORMERS:
            beispiel._put_transformer(put, component, own, omega, store, store)
        elif kind == "Short Circuit":
            put(own[0], own[1], 1)
            put(own[1], own[1], 1)

    for component, own in used:  # PosToZeroMat
        kind = component.kind
        if kind == "Feeder":
            _, current, neutral = own[:3]
            earth_r, earth_x, r0, x0 = component.parameters[4:8]
            put(neutral, current, 3 * complex(earth_r, earth_x))
            put(current, current, complex(r0, x0))
        elif kind == "Generator":  # with nothing at its neutral, BigRes
            _, current, neutral = own[:3]
            put(neutral, current, 3 * complex(1e6, 1e6))
            put(current, current, complex(component["Rs"], component["X0"]))
        elif kind in ("Load", beispiel.dynamic._INDUCTION_MACHINE):
            put(own[2], own[0], -1)
        elif kind == beispiel.dynamic._LINE:
            positive, zero, _, middle = _line(component, store)
            add_line(own, store(zero - positive), 0, middle)
        elif kind in beispiel.dynamic._TRANSFORMERS:
            _, secondary, primary, output, neutral, last = own[:6]
            r1, r0, x1, x0 = (store(component[name]) for name in ("R", "R0", "X", "X0"))
            by_r, by_x = store(r0 / r1) if r1 > 0 else 1.0, store(x0 / x1)
            put(neutral, primary, -3 * complex(component["Rg1"], component["Xg1"]))
            if kind == "Transformator":  # Trafozero
                put(last, output, -3 * complex(component["Rg2"], component["Xg2"]))
                value = matrix[output, output]
                put(output, output, complex(value.real * by_r, value.imag * by_x))
                put(output, primary, matrix[output, primary] * by_r)
            else:  # TrfYDzero
                put(last, secondary, 0)
                matrix[output] = 0
                put(output, output, -1e6)
                put(output, secondary, 1)
                value = matrix[last, primary]
                put(last, primary, complex(value.real * by_r, value.imag * by_x))
    return matrix[1:, 1:]


def elplek_values(diagram, store) -> tuple[complex, complex, complex]:
    """Z0 at the fault and, for one ampere there, the currents at CT7 and CT8 (`lineres`)."""
    data = sld_load_flow_network(diagram, generator_powers=False)
    matrix = elplek_zero_sequence(diagram, data.nodes, store)
    first, second, fault = data.nodes[_place(diagram, "TL1")]
    injected = store(-1000 / 3)
    right = np.zeros(len(matrix), dtype=complex)
    right[fault - 1] = injected
    voltage = np.concatenate([[0], solve(matrix, right, store)])

    def out(label: str, start: int, end: int, part: float) -> complex:
        _, zero, half, _ = _line(diagram.components[_place(diagram, label)], store)
        between = store(complex(voltage[start] - voltage[end]))
        through = store(store(store(1 / part) * zero) * between)
        return store(through - store(complex(voltage[end] * store(part * half))))

    middle = store(diagram.components[_place(diagram, "TL1")]["s1"])
    at_ct7 = out("TL1", fault, second, 1 - middle)
    at_ct8 = out("TL2", *data.nodes[_place(diagram, "TL2")][:2], 1.0)
    assert first == data.nodes[_place(diagram, "TL2")][0]
    return tuple(complex(v) / injected for v in (voltage[fault], at_ct7, at_ct8))


@pytest.fixture(scope="module")
def near(on_tl1):  # noqa: F811
    return coordination._at(on_tl1, _place(on_tl1, "TL1"), NEAR)


def test_the_equations_are_those_of_the_port(near) -> None:
    zero, *currents = elplek_values(near, exact)
    assert zero == pytest.approx(solve_sld_sequence_impedances(near).zero, rel=1e-8)
    shares = coordination._shares(near, ("CT7", "CT8"), "single_line_to_ground")
    assert [abs(i) for i in currents] == pytest.approx([abs(s[2]) for s in shares], rel=1e-8)


def test_multi_z_with_32_bits(on_tl1, near, monkeypatch) -> None:  # noqa: F811
    """With Z0 and the two currents in 32 bits, and nothing else, the impedances differ from
    Elplek's by 2.7, 1.2 and 0.8 % instead of 8.2, 6.3 and 5.8 %."""

    def search(setting: float):
        return coordination.sld_relay_coordination_fault_impedance(
            on_tl1, "CT7", "CT8", setting, "single_line_to_ground", current="zero"
        )

    before = {setting: search(setting).fault_impedance for setting in ELPLEK}
    in_64, in_32 = elplek_values(near, exact), elplek_values(near, single)
    shares, impedances = coordination._shares, coordination._SubtransientNetworks.impedances
    at_the_end = coordination._Calculator.fault

    def rounded_shares(*arguments, **options):
        result = shares(*arguments, **options)
        for share, value, port in zip(result, in_32[1:], in_64[1:], strict=True):
            share[2] *= value / port
        return result

    def rounded_impedances(self, bus):
        positive, negative, zero = impedances(self, bus)
        assert zero == pytest.approx(in_64[0], rel=1e-8)
        return positive, negative, in_32[0]

    def fault(self, position):
        with monkeypatch.context() as patch:
            if position == coordination._NEAR:
                patch.setattr(coordination, "_shares", rounded_shares)
                patch.setattr(
                    coordination._SubtransientNetworks, "impedances", rounded_impedances
                )
            return at_the_end(self, position)

    monkeypatch.setattr(coordination._Calculator, "fault", fault)
    for setting, (impedance, measured) in ELPLEK.items():
        result = search(setting)
        assert abs(before[setting] / impedance - 1) > 0.055
        assert abs(result.fault_impedance / impedance - 1) < 0.03
        assert abs(result.fault_impedance - impedance) < 0.35 * abs(before[setting] - impedance)
        assert result.measured_current == pytest.approx(measured, rel=0.015)


def test_elpleks_values_are_within_those_of_the_last_bits(near) -> None:
    """The data changed by some last places: (Z1 + Z2 + Z0)/3 stays far below the port's 37.83
    ohm, as Elplek's 36.03, and the share of CT8 lies on both sides of Elplek's."""
    sequences = solve_sld_sequence_impedances(near)
    others = sequences.positive + sequences.negative
    assert abs(others + sequences.zero) / 3 == pytest.approx(37.83, abs=0.01)
    rng = np.random.default_rng(1)
    line = _place(near, "TL1")
    sizes, shares = [], []
    for _ in range(30):
        changed = coordination._at(beispiel.varied(near, rng), line, NEAR)
        zero, at_ct7, at_ct8 = elplek_values(changed, single)
        sizes.append(abs(others + zero) / 3)
        shares.append(abs(at_ct8 / at_ct7))
    assert 36.0 < min(sizes) < 36.05 and max(sizes) < 37.0
    assert min(shares) < SHARE < max(shares)


def test_the_steps_of_z0_near_the_end_of_the_line(on_tl1) -> None:  # noqa: F811
    """Elplek's button "Z012" showed 2.6726 + j106.89 ohm with s1 = 0.001 and 3.2972 + j109.42
    ohm with 0.033. The first is a step that the rounding takes for s1 a little above 0.001,
    which has the same three decimals; the port has 109.50 ohm."""
    line = _place(on_tl1, "TL1")

    def reactance(position: float) -> float:
        return elplek_values(coordination._at(on_tl1, line, position), single)[0].imag

    near = [reactance(NEAR * (1 + 0.001 * i)) for i in range(16)]
    assert min(near) == pytest.approx(104.1, abs=0.1)
    assert max(near) == pytest.approx(106.89, abs=0.2)
    assert reactance(0.033) == pytest.approx(109.42, abs=0.05)
