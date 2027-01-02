"""Compare Elplek's "unconnected" generators with its result boxes.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_unconnected.py

The cases are `sld/lf_generator_load.sld` (one generator),
`sld/lf_generator_two_loads.sld` (the same with a load on G1's bus) and
`sld/lf_parallel_generators.sld`; the Elplek 0.995 result boxes are those of
the comparisons named after these cases.

Elplek first solves the network with nominal sources and flags components
with a small current (`Unconnected` in `loadflow.pas`). With one or two
generators and no load on their bus, G1 carries 14 or 12 A there, below its
limit of 20.2 A, so it is flagged although it is connected. The load flow
then uses an approximate second equation for G1, converges slowly and stops
with G1's terminal at 6000.5 or 6000.3 V instead of Vn = 6000 V. With Ld2
on the bus G1 carries 48 A, is not flagged, and ends at 6000.0 V.

The flag and the approximate equation depend on the units, so the network is
given per phase in volts, amperes and ohms, and `elplek_stop` applies
Elplek's stopping rule. Unlike the per-unit comparisons of the same cases,
no set point is taken from Elplek's boxes.
"""
from __future__ import annotations

import sys
from cmath import rect
from math import radians, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_load_flow_generator as base  # noqa: E402
import compare_load_flow_parallel_generators as parallel  # noqa: E402
import compare_load_flow_two_loads as two_loads  # noqa: E402
from elplek.elplek_load_flow import (  # noqa: E402
    ElplekGenerator,
    ElplekLoad,
    ElplekLoadFlowResult,
    ElplekUnconnected,
    elplek_unconnected,
    solve_elplek_load_flow,
)
from elplek.model import Branch, Bus, Network, Shunt, Transformer  # noqa: E402

FEEDER_PHASE = base.BASE_VOLTAGE / sqrt(3)
GENERATOR_PHASE = 6000 / sqrt(3)
CASES = {  # generator powers (W), load on the generator bus (VA), result boxes
    "one generator": ((3e6,), 0j, base.DISPLAYED),
    "two loads": ((3e6,), two_loads.GENERATOR_BUS_LOAD, two_loads.DISPLAYED),
    "parallel": (parallel.GENERATOR_POWERS, 0j, parallel.DISPLAYED),
}
_LEAD = rect(sqrt(3), radians(30))


def network() -> Network:
    """Per-phase network in ohms, with the 6 kV bus at its own voltage."""
    result = Network()
    for bus_id in (base.SLACK, base.MAGNETIZING, base.GENERATOR):
        result.add_bus(Bus(bus_id))
    primary = base.T1_PRIMARY_IMPEDANCE
    result.add_branch(
        Branch(base.SLACK, base.MAGNETIZING, primary.real, primary.imag)
    )
    result.shunts.append(
        Shunt(base.MAGNETIZING, 1 / (1j * base.T1_MAGNETIZING_REACTANCE))
    )
    secondary = base.T1_SECONDARY_IMPEDANCE / base.RATIO**2
    result.transformers.append(
        Transformer(
            base.MAGNETIZING, base.GENERATOR, secondary, secondary, tap_ratio=base.RATIO
        )
    )
    return result


def solve_case(
    case: str, *, flagged: bool = True
) -> tuple[ElplekUnconnected, ElplekLoadFlowResult]:
    """Return Elplek's flags and its load flow, per phase in SI units."""
    powers, bus_load, _ = CASES[case]
    generators = [
        ElplekGenerator(base.GENERATOR, w / 3, GENERATOR_PHASE, base.GENERATOR_IMPEDANCE)
        for w in powers
    ]
    loads = [ElplekLoad(base.SLACK, base.LOAD_POWER / 3, FEEDER_PHASE, name="Ld1")]
    if bus_load:
        loads.append(ElplekLoad(base.GENERATOR, bus_load / 3, GENERATOR_PHASE, name="Ld2"))
    flags = elplek_unconnected(
        network(),
        feeders={base.SLACK: (FEEDER_PHASE, base.FEEDER_IMPEDANCE)},
        generators=generators,
        loads=loads,
    )
    flow = solve_elplek_load_flow(
        network(),
        slack_voltages={base.SLACK: FEEDER_PHASE},
        generators=generators,
        loads=loads,
        unconnected=flags if flagged else None,
        elplek_stop=True,
    )
    return flags, flow


def solve(case: str) -> dict[str, complex]:
    """Return the displayed quantities (line voltages with the 30 degree lead)."""
    _, flow = solve_case(case)
    feeder_power = 3 * flow.slack_powers[base.SLACK]
    feeder_current = (feeder_power / (3 * FEEDER_PHASE)).conjugate()
    values = {
        "F1 internal voltage": (FEEDER_PHASE + base.FEEDER_IMPEDANCE * feeder_current)
        * _LEAD,
        "F1 current": feeder_current,
        "F1 power": feeder_power,
        "G1 terminal voltage": flow.bus_voltages[base.GENERATOR] * _LEAD,
    }
    for k, current in enumerate(flow.load_currents, start=1):
        values[f"Ld{k} current"] = current
    for k, (internal, current, power) in enumerate(
        zip(
            flow.generator_internal_voltages,
            flow.generator_currents,
            flow.generator_powers,
        ),
        start=1,
    ):
        values[f"G{k} internal voltage"] = internal * _LEAD
        values[f"G{k} current"] = current
        values[f"G{k} power"] = 3 * power
    return values


def tolerance(name: str) -> tuple[float, float]:
    """One unit of the last displayed digit, or less; 0.05 degrees."""
    if name.endswith("power"):
        return 100.0, 0.05
    return 0.05, 0.05


def compare(case: str) -> dict[str, tuple[float, float]]:
    """Return magnitude and angle errors against Elplek's result boxes."""
    return base.errors_against(solve(case), CASES[case][2])


def main() -> None:
    for case in CASES:
        flags, flow = solve_case(case)
        print(f"{case}: flagged generators {flags.generators}, "
              f"{flow.iterations} iterations")
        for name, (magnitude_error, angle_error) in compare(case).items():
            print(f"  {name}: errors {magnitude_error:.4g}, {angle_error:.3f} deg")
            magnitude_limit, angle_limit = tolerance(name)
            assert magnitude_error <= magnitude_limit, name
            assert angle_error <= angle_limit, name


if __name__ == "__main__":
    main()
