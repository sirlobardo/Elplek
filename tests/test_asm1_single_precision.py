"""The currents of Asm1 with replaced data, repeated with Elplek's 32 bits.

`asm_motor_fault.sld` with IsIn = 30: the equivalent circuit has no solution, and `SolveAll`
takes X2 + X3 at its minimum, where X3 is the whole sum and X1 = X2 = 0. `RotorDQEquations`
then takes X/omega from the equal 2.25 Msr/LpRpM, and what is left is the small resistance.
The fault is at the motor's terminals, so no other machine is in its equations.

Here the steps of `SolveAll`, `AsMotLoad`, `CalcAsmotPar`, `ConstrCurrEq`, `RotorDQEquations`,
`LUdecomp`, `LUbacksub` and `VoltAtTt` are made with each stored number in 32 bits. They do not
give Elplek's digits, but errors of the size of its difference from the port.
"""

from __future__ import annotations

import sys
from math import atan, atan2, cos, pi, sin, sqrt, tan
from pathlib import Path

import numpy as np
import pytest

from elplek import mixed_machine_fault, read_sld, sld_dynamic_fault

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "python-port" / "reference-cases")]
import compare_sld_replaced_machine_data as reference  # noqa: E402
from test_iec_delta_single_precision import exact, single  # noqa: E402

CASE = "asynchronous"
SHOWN = {time: row["CTM"] for time, row in reference.READINGS[CASE].items()}


def _divide(a: complex, b: complex, s) -> complex:
    size, product = b.real**2 + b.imag**2, s(a * b.conjugate())
    return s(complex(product.real / size, product.imag / size))


def _circuit(sum_x, phase_voltage, r1, resistance, reactance, slip, s):
    """`IstartAndParam`: R2, X1 = X2, X3 and the starting current."""
    above = sum_x - reactance
    x3 = s(sqrt(sum_x * above + sum_x * resistance * resistance / above))
    x2 = s(sum_x - x3)
    r2 = s(resistance * sum_x * slip / above)
    rotor, magnetizing = complex(r2, x2), complex(0, x3)
    parallel = _divide(s(rotor * magnetizing), s(rotor + magnetizing), s)
    start = _divide(complex(phase_voltage), s(complex(r1, x2) + parallel), s)
    return r2, x2, x3, s(abs(start))


def _motor(parameters, s):
    """`AsMotPar`, `SolveAll` and `AsMotLoad`: R1, R2, X1 = X2, X3 and the slip."""
    nominal, power, slip, factor, efficiency, starting, load = (s(p) for p in parameters[:7])
    voltage = s(nominal / sqrt(3))
    current = s(s(power / 3) / (voltage * factor * efficiency))
    locked = s(current * starting)
    r1 = s(voltage * factor * (1 - efficiency / (1 - slip)) / current)
    lagging = complex(s(current * factor), s(-current * sqrt(1 - factor * factor)))
    apparent = _divide(complex(voltage), lagging, s)
    resistance, reactance = s(apparent.real - r1), apparent.imag
    given = (voltage, r1, resistance, reactance, slip, s)
    low = s(resistance * resistance / reactance + reactance)
    sum_x = max(s(voltage / (current * 0.1)), s(10 * low))
    value = s(_circuit(sum_x, *given)[3] - locked)
    ends = {value < 0: (sum_x, value)}
    factor_of_step = 0.5 if value < 0 else 1.5
    for _ in range(20):
        sum_x = s(low + factor_of_step * (sum_x - low))
        value = s(_circuit(sum_x, *given)[3] - locked)
        ends[value < 0] = (sum_x, value)
        if len(ends) == 2:
            break
    if len(ends) < 2:
        sum_x = low
    else:
        for _ in range(10):
            (above, f_above), (below, f_below) = ends[False], ends[True]
            change = s(f_below - f_above)
            sum_x = s((f_below * above - f_above * below) / change)
            value = s(_circuit(sum_x, *given)[3] - locked)
            ends[value <= 0] = (sum_x, value)
    r2, x2, x3, _ = _circuit(sum_x, *given)
    z1, z2, z3 = complex(r1, x2), complex(r2, x2), complex(0, x3)
    z13, products = s(z1 + z3), s(s(s(z1 * z2) + s(z1 * z3)) + s(z2 * z3))
    a = s(z13 * z13.conjugate()).real
    b = s(
        2 * s(products * z13.conjugate()).real
        - voltage * voltage * s(z3 * z3.conjugate()).real * 3 / load
    )
    c = s(products * products.conjugate()).real
    root = s(sqrt(b * b - 4 * a * c))
    slips = [s(r2 / s(r2 + s((-b + sign * root) / (2 * a)))) for sign in (1, -1)]
    return r1, r2, x2, x3, min(slips, key=lambda x: abs(slip - x))


def _solve(rows, right, s) -> tuple[float, float]:
    """`LUdecomp` and `LUbacksub` for two equations."""
    (a, b), scale = (list(rows), list(right)), [s(1 / max(map(abs, row))) for row in rows]
    if s(scale[1] * abs(a[1][0])) > s(scale[0] * abs(a[0][0])):
        a.reverse()
        b.reverse()
    factor = s(a[1][0] * s(1 / a[0][0]))
    second = s(s(b[1] - factor * b[0]) / s(a[1][1] - factor * a[0][1]))
    return s(s(b[0] - a[0][1] * second) / a[0][0]), second


def _first_current(r2, inductance, mutual, slip, voltage, current, admittance, omega, s):
    """`GetAsMotSteadyCurrents`, `RotorToRhs`, `CompleteMotMotMatrix` and `ConstrCurrEq`."""
    size = s(sqrt(r2 * r2 + slip * slip * omega * omega * inductance * inductance))
    rotor = s(1.5 * slip * omega * mutual * abs(current) / size)
    angle_v, angle_i = (s(180 * s(atan2(z.imag, z.real)) / pi) for z in (voltage, current))
    tangent = s(tan(s(angle_i - angle_v) * pi / 180))
    divisor = s(r2 * tangent - omega * slip * inductance)
    beta = s(
        atan(s((-r2 - omega * slip * inductance * tangent) / divisor)) + pi + angle_v * pi / 180
    )
    in_a = s(rotor * sin(beta))
    in_ab = s(s(in_a + 2 * rotor * sin(beta - 2 * pi / 3)) / 1.7320508)
    voltages = [s(s(-1.5 * omega * mutual) * j) for j in (in_a, in_ab)]
    coupling = s(2.25 * omega * mutual * mutual / inductance)
    y = ((admittance.real, -admittance.imag), (admittance.imag, admittance.real))
    d = [(s(coupling * row[1]), s(-coupling * row[0])) for row in y]
    stator = (current.real, current.imag)

    def times(row, values) -> float:
        return s(s(row[0] * values[0]) + row[1] * values[1])

    right = [s(times(d[i], stator) + times(y[i], voltages)) for i in (0, 1)]
    return _solve([(s(d[0][0] + 1), d[0][1]), (d[1][0], s(d[1][1] + 1))], right, s)


def currents(parameters, voltage, current, count: int, s) -> list[complex]:
    """The motor's current of phase a at Elplek's first ``count`` instants, at 50 Hz."""
    r1, r2, x1, x3, slip = _motor(parameters, s)
    motor_omega, omega = s(2 * 3.141593 * 50), s(2 * pi * 50)
    mutual, inductance = s(2 * x3 / (3 * motor_omega)), s((x1 + x3) / motor_omega)
    internal = s(complex(r1, x1) + complex(0, x3))
    admittance = _divide(1 + 0j, -internal, s)
    slope = _divide(1 + 0j, admittance, s)
    resistance, reactance = -slope.real / omega, -slope.imag / omega
    offset = s(s(motor_omega * (1 - slip)) - omega)
    x, y = _first_current(
        r2, inductance, mutual, slip, s(voltage), s(current), admittance, omega, s
    )
    found, time = [complex(x, y)], 0.0
    longest = min(max(s(1 / (slip * 800)), 0.01), 0.1)
    instants = [0.0, *(s(n * 0.001) for n in (1, 2, 5, 7, 10))]
    while len(instants) < count:
        instants.append(s(instants[-1] * 1.375))
    for before, after in zip(instants, instants[1:]):
        whole = s(after - before)
        parts = int(whole / longest) + 1 if whole > longest else 1
        dt = s(whole / parts)
        for _ in range(parts):  # RotorDQEquations
            time = s(time + dt)
            per_mutual = s((inductance + r2 * dt * 0.5) / mutual)
            decay = s((inductance - r2 * dt * 0.5) / (inductance + r2 * dt * 0.5))
            right = (
                s(s(2.25 * mutual * y / per_mutual) + decay * (resistance * x - reactance * y)),
                s(s(-2.25 * mutual * x / per_mutual) + decay * (reactance * x + resistance * y)),
            )
            own = s(2.25 * mutual / per_mutual)
            across = s(own + s(-reactance))
            x, y = _solve([(s(resistance), across), (-across, s(resistance))], right, s)
        c, sn = s(cos(offset * time)), s(sin(offset * time))
        found.append(complex(s(x * c - y * sn), s(x * sn + y * c)))
    return found


def _of_the_port(monkeypatch, drawing):
    """The motor's data and state before the fault, and the port's times and currents."""
    seen, original = [], mixed_machine_fault.mixed_machine_fault_at

    def spy(fault, times):
        seen.append(fault.network.machines[0])
        return original(fault, times)

    with monkeypatch.context() as patch:
        patch.setattr(sld_dynamic_fault, "mixed_machine_fault_at", spy)
        result = sld_dynamic_fault.solve_sld_dynamic_fault(drawing, "three_phase")
    motor = next(c for c in drawing.components if c.label == "Asm1")
    state = seen[0].terminal_voltage, seen[0].terminal_current
    phase_a = np.array([sample[0] for sample in result.currents("CTM")])
    count = next(i for i, time in enumerate(result.times) if time > 0.5) + 1
    return motor.parameters, state, result.times[:count], phase_a[:count]


def _shown_at(times, phase_a) -> np.ndarray:
    turn = np.exp(2j * pi / 3)
    samples = [(z, z / turn, z * turn) for z in phase_a]
    return np.array([reference._at(times, samples, time) for time in SHOWN])


def _beyond_the_digits(times, phase_a) -> float:
    """The largest difference from Elplek's report past its half digit, in parts."""
    worst = -np.inf
    for values, row in zip(_shown_at(times, phase_a), SHOWN.values(), strict=True):
        parts = [part for value in values for part in (value.real, value.imag)]
        for value, shown in zip(parts, row, strict=True):
            rest = abs(value - shown) - reference._half_digit(shown)
            worst = max(worst, rest / abs(values[0]))
    return worst


@pytest.mark.parametrize("replaced", [True, False])
def test_the_equations_are_those_of_the_port(monkeypatch, replaced: bool) -> None:
    drawing = reference.diagram(CASE) if replaced else read_sld(reference.BASES[CASE])
    parameters, state, times, expected = _of_the_port(monkeypatch, drawing)
    found = np.array(currents(parameters, *state, len(times), exact))
    np.testing.assert_allclose(found[:14], expected[:14], rtol=1e-7)


def _rounding(parameters, state, count: int, number: int) -> np.ndarray:
    """The currents in 32 bits over those in 64, for data changed by some last places."""
    rng = np.random.default_rng(1)
    rows = []
    for _ in range(number):
        data = np.array(parameters[:7])
        data[:5] *= 1 + rng.uniform(-3e-7, 3e-7, 5)
        in_64, in_32 = (np.array(currents(data, *state, count, s)) for s in (exact, single))
        rows.append(in_32 / in_64)
    return np.array(rows)


def test_elpleks_difference_has_the_size_of_the_rounding(monkeypatch) -> None:
    """The port is up to 2.2e-5 from Elplek's digits. 32 bits change the current with the same
    data by 1.8e-5 at 0.09 s and 2.6e-5 at 0.46 s. This error takes any value up to 6e-5 when
    the data change by some last places, and with a few of them the port's currents have every
    digit that Elplek showed."""
    parameters, state, times, port = _of_the_port(monkeypatch, reference.diagram(CASE))
    assert 2e-5 < _beyond_the_digits(times, port) < 2.3e-5
    in_32 = np.array(currents(parameters, *state, len(times), single))
    assert np.abs(in_32 / port - 1)[[12, 17]] == pytest.approx([1.8e-5, 2.6e-5], abs=1e-6)
    rounding = _rounding(parameters, state, len(times), 400)
    errors = np.abs(rounding - 1)[:, 12]
    assert np.median(errors) > 1.5e-5 and 4e-5 < errors.max() < 8e-5
    with_all_digits = sum(_beyond_the_digits(times, port * row) <= 0 for row in rounding)
    assert 1 <= with_all_digits < 40


def test_the_data_of_the_file_are_less_sensitive(monkeypatch) -> None:
    """With leakage reactance the rounding does less at 0.09 s."""
    largest = []
    for drawing in (reference.diagram(CASE), read_sld(reference.BASES[CASE])):
        parameters, state, _, _ = _of_the_port(monkeypatch, drawing)
        largest.append(np.abs(_rounding(parameters, state, 13, 60) - 1)[:, 12].max())
    assert largest[0] > 3 * largest[1]


def test_the_error_is_made_in_the_steps(monkeypatch) -> None:
    """X3 is one last place too large in 32 bits, but Msr and Lr follow it."""
    parameters, state, _, _ = _of_the_port(monkeypatch, reference.diagram(CASE))
    in_64, in_32 = _motor(parameters, exact), _motor(parameters, single)
    nearest = np.float32(in_64[3])
    assert in_32[3] == float(np.nextafter(nearest, np.float32(100)))
    expected = currents(parameters, *state, 13, exact)[12]

    def error(circuit, store) -> float:
        monkeypatch.setitem(globals(), "_motor", lambda *_: circuit)
        return abs(currents(parameters, *state, 13, store)[12] / expected - 1)

    assert error(in_32, exact) < 2e-6
    assert error(tuple(map(single, in_64)), single) > 1.5e-5
