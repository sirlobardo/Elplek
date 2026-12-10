"""Compare two parallel generators, a feeder and a load with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_parallel_generators.py

`sld/lf_parallel_generators.sld` is `lf_generator_load.sld` with a second
generator G2 on G1's 6 kV bus: the same machine data and Vn = 6 kV, but
W = 1.5 MW instead of 3 MW. Elplek 0.995 ran "Load Flow calculation".

Elplek's `TLoadFlow.SolveLoadFlow` (`loadflow.pas`) iterates on the
generators' internal voltages E behind Rs + jXd, starting from the nominal
sources Vn/sqrt(3) at the generators' angles (`FindNominalSolution`). Its
`FindParallelGenerator` (`genvolt.pas`) marks G2 as parallel to G1 because
their terminal voltages respond equally to both internal voltages. G2 keeps
its power equation, but its voltage equation is replaced by

    dP2/dEi2 * (dEr2 - dEr1) - dP2/dEr2 * (dEi2 - dEi1) = 0

for the corrections dE of each Newton step: the difference between the two
corrections is kept along G2's power gradient. The equation has no
right-hand side, so the reactive split between the generators is the end of
that path, not a solution of a set of bus equations. `elplek_iteration`
reproduces the scheme on the Thevenin equivalent of this network.

Elplek's result boxes show the common terminal at 6000.3 V, not Vn. Its
complex type (`Complex` in `Compdef.pas`) holds single-precision parts, which
is a possible, unconfirmed source of that offset and of the residual
differences in G2's split. The comparison uses the displayed 6000.3 V as the
set point; G2's internal voltage is then 0.5 V and its current angle 0.1 deg
from the boxes, against 1.6 V and 0.3 deg with 6000 V.
"""
from __future__ import annotations

import sys
from cmath import rect
from math import radians, sqrt
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_load_flow_generator as base  # noqa: E402

GENERATOR_POWERS = (3e6, 1.5e6)
TERMINAL_LL = 6000.3  # Elplek's result boxes; Vn is 6000 V
NOMINAL_LL = 6000.0
DISPLAYED = {
    "F1 internal voltage": (20053.7, 30.0),
    "F1 current": (77.54, -89.8),
    "F1 power": (2.686e6, 89.8),
    "Ld1 current": (144.3, -25.8),
    "G1 internal voltage": (5995.3, 36.1),
    "G1 terminal voltage": (6000.3, 31.3),
    "G1 current": (289.1, 4.4),
    "G1 power": (3.0042e6, -3.1),
    "G2 internal voltage": (5971.4, 33.7),
    "G2 current": (145.7, 9.2),
    "G2 power": (1.5143e6, -7.9),
}
TOLERANCES = {  # magnitude (in the displayed unit), angle in degrees
    "F1 internal voltage": (0.1, 0.05),
    "F1 current": (0.06, 0.05),
    "F1 power": (2e3, 0.05),  # 0.05 A at 20 kV is 1.7 kVA
    "Ld1 current": (0.05, 0.05),
    "G1 internal voltage": (0.2, 0.05),
    "G1 terminal voltage": (0.05, 0.05),
    "G1 current": (0.05, 0.05),
    "G1 power": (1e3, 0.05),
    "G2 internal voltage": (0.6, 0.05),  # see the module notes
    "G2 current": (0.1, 0.15),
    "G2 power": (500.0, 0.15),
}
_LEAD = rect(sqrt(3), radians(30))
_SLACK_PHASE = base.BASE_VOLTAGE / sqrt(3)


def thevenin() -> tuple[complex, complex]:
    """Return (a, b): the generator bus voltage is U = a*Vs + b*sum(E).

    Phase quantities referred to the 6 kV side; Vs is the slack voltage and
    E the generators' internal voltages behind Rs + jXd.
    """
    referred = base.RATIO**2
    half = base.T1_IMPEDANCE / 2 / referred
    magnetizing = 1j * base.T1_MAGNETIZING_REACTANCE / referred
    generator = 1 / base.GENERATOR_IMPEDANCE
    n = len(GENERATOR_POWERS)
    matrix = np.array(
        [
            [2 / half + 1 / magnetizing, -1 / half],
            [-1 / half, 1 / half + n * generator],
        ]
    )
    inverse = np.linalg.inv(matrix)
    return complex(inverse[1, 0] / half), complex(inverse[1, 1] * generator)


def elplek_iteration(
    terminal_ll: float = TERMINAL_LL,
) -> tuple[list[complex], complex]:
    """Return the generators' internal phase voltages and their bus voltage.

    Phase quantities on the 6 kV side, slack angle zero. The first generator
    holds its power and the terminal magnitude; the second holds its power
    and the parallel-correction condition of the module notes. Iteration
    stops at Elplek's criterion: the mean absolute correction (over the
    generator and load unknowns) at most 1e-5 times the largest source.
    """
    a, b = thevenin()
    slack = _SLACK_PHASE / base.RATIO
    impedance = base.GENERATOR_IMPEDANCE
    goals = [power / 3 for power in GENERATOR_POWERS]
    goal_square = terminal_ll**2 / 3
    voltages = [complex(NOMINAL_LL / sqrt(3))] * 2
    criterion = 1e-5 * _SLACK_PHASE
    unknowns = 2 * (len(voltages) + 1)  # the load Ld1 is the last unknown
    for _ in range(25):
        bus = a * slack + b * sum(voltages)
        currents = [(voltage - bus) / impedance for voltage in voltages]
        matrix = np.zeros((4, 4))
        rhs = np.zeros(4)
        for i in range(2):
            for j in range(2):
                d_bus = b  # dU/dE_j
                d_current = ((1 if i == j else 0) - b) / impedance  # dI_i/dE_j
                for k, unit in enumerate((1, 1j)):
                    du = d_bus * unit
                    di = d_current * unit
                    matrix[2 * i, 2 * j + k] = (
                        bus.real * di.real + currents[i].real * du.real
                        + bus.imag * di.imag + currents[i].imag * du.imag
                    )
                    if i == 0:
                        matrix[1, 2 * j + k] = bus.real * du.real + bus.imag * du.imag
            rhs[2 * i] = goals[i] - (bus * currents[i].conjugate()).real
        rhs[1] = 0.5 * (goal_square - abs(bus) ** 2)
        dpu, dpv = matrix[2, 2], matrix[2, 3]
        matrix[3] = (-dpv, dpu, dpv, -dpu)
        correction = np.linalg.solve(matrix, rhs)
        voltages = [
            voltages[0] + complex(correction[0], correction[1]),
            voltages[1] + complex(correction[2], correction[3]),
        ]
        if np.abs(correction).sum() / unknowns <= criterion:
            break
    return voltages, a * slack + b * sum(voltages)


def solve(terminal_ll: float = TERMINAL_LL) -> dict[str, complex]:
    """Return the displayed quantities (line voltages with the 30 degree lead)."""
    voltages, bus = elplek_iteration(terminal_ll)
    impedance = base.GENERATOR_IMPEDANCE
    currents = [(voltage - bus) / impedance for voltage in voltages]
    powers = [3 * bus * current.conjugate() for current in currents]
    # the feeder supplies Ld1 and whatever the generators do not
    referred = base.RATIO**2
    half = base.T1_IMPEDANCE / 2 / referred
    magnetizing = 1j * base.T1_MAGNETIZING_REACTANCE / referred
    slack = _SLACK_PHASE / base.RATIO
    middle = (slack / half + bus / half) / (2 / half + 1 / magnetizing)
    network_current = (slack - middle) / half / base.RATIO  # 20 kV side
    feeder_power = 3 * _SLACK_PHASE * network_current.conjugate() + base.LOAD_POWER
    feeder_current = (feeder_power / (3 * _SLACK_PHASE)).conjugate()
    values = {
        "F1 internal voltage": (_SLACK_PHASE + base.FEEDER_IMPEDANCE * feeder_current)
        * _LEAD,
        "F1 current": feeder_current,
        "F1 power": feeder_power,
        "Ld1 current": (base.LOAD_POWER / (3 * _SLACK_PHASE)).conjugate(),
        "G1 terminal voltage": bus * _LEAD,
    }
    for index, (voltage, current, power) in enumerate(
        zip(voltages, currents, powers), start=1
    ):
        values[f"G{index} internal voltage"] = voltage * _LEAD
        values[f"G{index} current"] = current
        values[f"G{index} power"] = power
    return values


def compare(terminal_ll: float = TERMINAL_LL) -> dict[str, tuple[float, float]]:
    """Return magnitude and angle errors against Elplek's result boxes."""
    return base.errors_against(solve(terminal_ll), DISPLAYED)


def main() -> None:
    for name, (magnitude_error, angle_error) in compare().items():
        print(f"{name}: errors {magnitude_error:.4g}, {angle_error:.3f} deg")
        magnitude_limit, angle_limit = TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


if __name__ == "__main__":
    main()
