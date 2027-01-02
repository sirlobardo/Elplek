"""Compare a generator, feeder and load flow with Elplek's result boxes.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_generator.py

`sld/lf_generator_load.sld` is `asm_coupled_fault.sld` with Asm1 replaced by
load Ld1 (5 MVA, PF 0.9 at 20 kV) on bus B3 and the short circuit replaced by
a 6 kV generator G1 (desired power W = 3 MW, Vn = 6 kV) hanging from the 6 kV
side of T1 (20/6 kV, 0.2 + j2.0 ohm on the 20 kV side, open-circuit current
1 A). Feeder F1 (20 kV, 0.04 + j0.4 ohm) feeds B3. Elplek 0.995 ran its
"Load Flow calculation" (`TLoadFlow.SolveLoadFlow`).

In that problem Elplek sets the feeder's internal impedance to zero
(`Feedmat` in `elplex.pas` for `SolvingLoadFlow`), so F1's terminal is the
slack bus at its nominal voltage, and holds each generator's real power at W and its terminal
voltage magnitude at Vn. Loads draw constant power. This is a conventional
slack/PV/PQ load flow, solved here with `elplek.load_flow` on a 20 kV base, T1
being Elplek's T model (`Trafoimp` in `elplex.pas`): half the leakage reactance
on each side of the magnetizing branch `0.57735*V1/Io - X/2`, and the whole
resistance on the primary side.

Elplek's result box shows G1's terminal at 6000.5 V rather than 6000 V,
because Elplek flags G1 as "unconnected" (`compare_load_flow_unconnected.py`).
This conventional load flow uses the displayed 6000.5 V as the PV set point.
"""
from __future__ import annotations

from cmath import phase, rect
from math import degrees, radians, sqrt

from elplek.load_flow import solve_load_flow
from elplek.model import Branch, Bus, Network, Shunt

BASE_POWER = 1e6
BASE_VOLTAGE = 20_000.0
BASE_IMPEDANCE = BASE_VOLTAGE**2 / BASE_POWER
RATIO = 20 / 6
FEEDER_IMPEDANCE = complex(0.04, 0.4)
T1_IMPEDANCE = complex(0.2, 2.0)  # 20 kV side
T1_PRIMARY_IMPEDANCE = complex(T1_IMPEDANCE.real, T1_IMPEDANCE.imag / 2)
T1_SECONDARY_IMPEDANCE = T1_IMPEDANCE - T1_PRIMARY_IMPEDANCE  # also at 20 kV
T1_MAGNETIZING_REACTANCE = 0.57735 * 20_000 / 1.0 - 2.0 / 2
LOAD_POWER = 5e6 * complex(0.9, sqrt(1 - 0.9**2))
GENERATOR_POWER = 3e6
GENERATOR_IMPEDANCE = complex(0.002, 1.0)  # Rs + j*Xd at 6 kV
GENERATOR_TERMINAL_LL = 6000.5  # Elplek's result box; Vn is 6000 V
SLACK, MAGNETIZING, GENERATOR = 1, 2, 3
# Elplek's result boxes: line-voltage magnitude and angle (leading phase a by
# 30 degrees), phase current, apparent power and its angle
DISPLAYED = {
    "F1 internal voltage": (20053.1, 30.1),
    "F1 current": (84.31, -59.0),
    "F1 power": (2.9207e6, 59.0),
    "Ld1 current": (144.3, -25.8),
    "G1 internal voltage": (5981.8, 35.7),
    "G1 terminal voltage": (6000.5, 30.9),
    "G1 current": (289.6, 5.5),
    "G1 power": (3.0098e6, -4.6),
}
TOLERANCES = {  # magnitude (in the displayed unit), angle in degrees
    "F1 internal voltage": (0.1, 0.05),
    "F1 current": (0.03, 0.05),  # see the module notes
    "F1 power": (1e3, 0.05),
    "Ld1 current": (0.05, 0.05),
    "G1 internal voltage": (0.2, 0.05),
    "G1 terminal voltage": (0.05, 0.05),
    "G1 current": (0.05, 0.05),
    "G1 power": (100.0, 0.05),
}


def network() -> Network:
    result = Network()
    for bus_id in (SLACK, MAGNETIZING, GENERATOR):
        result.add_bus(Bus(bus_id))
    primary = T1_PRIMARY_IMPEDANCE / BASE_IMPEDANCE
    secondary = T1_SECONDARY_IMPEDANCE / BASE_IMPEDANCE
    result.add_branch(Branch(SLACK, MAGNETIZING, primary.real, primary.imag))
    result.add_branch(Branch(MAGNETIZING, GENERATOR, secondary.real, secondary.imag))
    result.shunts.append(
        Shunt(MAGNETIZING, 1 / (1j * T1_MAGNETIZING_REACTANCE / BASE_IMPEDANCE))
    )
    return result


def solve(
    generator_terminal_ll: float = GENERATOR_TERMINAL_LL,
    generator_bus_load: complex = 0j,
) -> dict[str, complex]:
    """Return the displayed quantities (line voltages with the 30 degree lead).

    ``generator_bus_load`` is a constant-power load (VA, three-phase) on G1's
    6 kV bus, displayed as Ld2 when it is nonzero.
    """
    flow = solve_load_flow(
        network(),
        slack_bus_id=SLACK,
        specified_power_injections={
            GENERATOR: (GENERATOR_POWER - generator_bus_load.real) / BASE_POWER
        },
        pv_bus_voltage_magnitudes={GENERATOR: generator_terminal_ll / 6000},
    )
    lead = rect(sqrt(3), radians(30))
    slack_phase = BASE_VOLTAGE / sqrt(3)
    feeder_power = flow.bus_power_injections[SLACK] * BASE_POWER + LOAD_POWER
    feeder_current = (feeder_power / (3 * slack_phase)).conjugate()
    load_current = (LOAD_POWER / (3 * slack_phase)).conjugate()
    generator_voltage = flow.bus_voltages[GENERATOR] * slack_phase / RATIO
    generator_power = (
        flow.bus_power_injections[GENERATOR] * BASE_POWER + generator_bus_load
    )
    generator_current = (generator_power / (3 * generator_voltage)).conjugate()
    values = {
        "F1 internal voltage": (slack_phase + FEEDER_IMPEDANCE * feeder_current) * lead,
        "F1 current": feeder_current,
        "F1 power": feeder_power,
        "Ld1 current": load_current,
        "G1 internal voltage": (generator_voltage + GENERATOR_IMPEDANCE * generator_current)
        * lead,
        "G1 terminal voltage": generator_voltage * lead,
        "G1 current": generator_current,
        "G1 power": generator_power,
    }
    if generator_bus_load:
        values["Ld2 current"] = (generator_bus_load / (3 * generator_voltage)).conjugate()
    return values


def errors_against(
    values: dict[str, complex], displayed: dict[str, tuple[float, float]]
) -> dict[str, tuple[float, float]]:
    """Return magnitude and angle errors of ``values`` against result boxes."""
    errors = {}
    for name, value in values.items():
        magnitude, angle = displayed[name]
        errors[name] = (
            abs(abs(value) - magnitude),
            abs((degrees(phase(value)) - angle + 180) % 360 - 180),
        )
    return errors


def compare() -> dict[str, tuple[float, float]]:
    """Return magnitude and angle errors against Elplek's result boxes."""
    return errors_against(solve(), DISPLAYED)


def main() -> None:
    for name, (magnitude_error, angle_error) in compare().items():
        print(f"{name}: errors {magnitude_error:.4g}, {angle_error:.3f} deg")
        magnitude_limit, angle_limit = TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


if __name__ == "__main__":
    main()
