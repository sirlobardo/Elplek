"""Compare a fault that starts from a load flow with Elplek's result boxes.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_prefault_fault.py

`sld/lf_prefault_fault.sld` is `lf_generator_two_loads.sld` with T1 at 8 ohm,
Ld2's nominal voltage at 5500 V, G1 at 1 MW and a three-phase short on B3.
Elplek 0.995 ran "Load Flow calculation" and then the short circuit in dynamic
(DYN) mode, first with "use old initial state" and then with "calculate
initial st.". CT1's current was read at several times through the toolbar's
time box, at points of Elplek's time grid.

Ld2 runs at 6000 V, so its load-flow impedance differs from the one at its
nominal 5500 V: the initial G1 current would be 4294.9 A with the latter.

The network is per phase in volts, amperes and ohms.
"""
from __future__ import annotations

import sys
from cmath import rect
from dataclasses import replace
from math import radians, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_load_flow_generator import errors_against  # noqa: E402
from compare_sync_yd_generator_fault import GENERATOR  # noqa: E402
from elplek.asynchronous_fault import NodalFeeder, elplek_fault_time_grid  # noqa: E402
from elplek.elplek_load_flow import (  # noqa: E402
    ElplekGenerator,
    ElplekLoad,
    ElplekLoadFlowResult,
    solve_elplek_load_flow,
)
from elplek.elplek_output_voltages import elplek_nominal_load_admittance  # noqa: E402
from elplek.elplek_prefault import (  # noqa: E402
    LoadFlowPrefaultState,
    load_flow_prefault_state,
    load_flow_three_phase_fault,
)
from elplek.mixed_machine_fault import (  # noqa: E402
    MixedFaultSample,
    simulate_mixed_machine_fault,
)
from elplek.model import Branch, Bus, Network, Shunt, Transformer  # noqa: E402
from elplek.ybus import build_ybus  # noqa: E402

B3, MAGNETIZING, B1 = 1, 2, 3
RATIO = 20_000 / 6_000
FEEDER_PHASE = 20_000 / sqrt(3)
GENERATOR_PHASE = 6_000 / sqrt(3)
FEEDER_IMPEDANCE = complex(0.04, 0.4)
GENERATOR_IMPEDANCE = complex(0.002, 1.0)
T1_RESISTANCE, T1_REACTANCE = 0.8, 8.0  # 20 kV side
T1_NO_LOAD_REACTANCE = 11_547
GENERATORS = [ElplekGenerator(B1, 1e6 / 3, GENERATOR_PHASE, GENERATOR_IMPEDANCE)]
LOADS = [
    ElplekLoad(B3, 5e6 * complex(0.9, sqrt(0.19)) / 3, FEEDER_PHASE, name="Ld1"),
    ElplekLoad(B1, 2e6 * complex(0.8, 0.6) / 3, 5_500 / sqrt(3), name="Ld2"),
]
_LEAD = rect(sqrt(3), radians(30))  # line voltages, as displayed

# Elplek's result boxes
LOAD_FLOW = {
    "G1 internal voltage": (6216.1, 30.8),
    "G1 terminal voltage": (6000.0, 29.3),
    "G1 current": (156.4, -52.7),
    "G1 power": (1.6251e6, 52.0),
}
FROM_LOAD_FLOW = {
    "G1 internal voltage": (12593.2, 32.9),
    "G1 terminal voltage": (5213.5, 28.6),
    "G1 current": (4274.8, -84.0),
    "F1 internal voltage": (20053.2, 30.3),
    "F1 current": (28800.7, -84.0),
    "CT1 at 0 s": (4159.9, 94.3),
    "CT1 at 0.01 s": (4113.8, 94.2),
    "CT1 at 0.049149 s": (4004.4, 93.9),
    "CT1 at 0.241561 s": (3850.4, 93.2),
    "CT1 at 1.187245 s": (3412.0, 92.2),
    "CT1 at 8.023367 s": (2231.0, 92.3),
}
FROM_NOMINAL_STATE = {"CT1 at 0 s": (4067.5, 93.6)}


def network(resistance: float = T1_RESISTANCE, reactance: float = T1_REACTANCE) -> Network:
    """T1 as Elplek models it: all of its resistance on the primary side."""
    result = Network()
    for bus_id in (B3, MAGNETIZING, B1):
        result.add_bus(Bus(bus_id))
    result.add_branch(Branch(B3, MAGNETIZING, resistance, reactance / 2))
    result.shunts.append(Shunt(MAGNETIZING, 1 / (1j * (T1_NO_LOAD_REACTANCE - reactance / 2))))
    secondary = 1j * reactance / 2 / RATIO**2
    result.transformers.append(
        Transformer(MAGNETIZING, B1, secondary, secondary, tap_ratio=RATIO)
    )
    return result


def solve_load_flow() -> ElplekLoadFlowResult:
    return solve_elplek_load_flow(
        network(), slack_voltages={B3: FEEDER_PHASE}, generators=GENERATORS, loads=LOADS
    )


def prefault_state(flow: ElplekLoadFlowResult) -> LoadFlowPrefaultState:
    return load_flow_prefault_state(
        network(),
        flow,
        feeder_impedances={B3: FEEDER_IMPEDANCE},
        generators=GENERATORS,
        loads=LOADS,
    )


def nominal_state(flow: ElplekLoadFlowResult) -> LoadFlowPrefaultState:
    """Elplek's own initial state: nominal sources and load impedances."""
    state = prefault_state(flow)
    admittance = build_ybus(network()).astype(complex)
    for load in LOADS:
        node = state.bus_index[load.bus_id]
        admittance[node, node] += elplek_nominal_load_admittance(load)
    sources = (
        NodalFeeder(state.bus_index[B3], FEEDER_IMPEDANCE, FEEDER_PHASE),
        NodalFeeder(state.bus_index[B1], GENERATOR_IMPEDANCE, GENERATOR_PHASE),
    )
    state = replace(state, node_admittance=admittance, sources=sources)
    voltages = state.bus_voltages()
    currents = tuple(
        (source.voltage - voltages[bus_id]) / source.impedance
        for source, bus_id in zip(sources, (B3, B1), strict=True)
    )
    return replace(state, source_currents=currents)


def _ct1(sample: MixedFaultSample, load_admittance: complex) -> complex:
    """Current through CT1, which Elplek counts from T1 towards B1."""
    current = sample.synchronous_currents[0]
    terminal = sample.synchronous_internal_voltages[0] - GENERATOR_IMPEDANCE * current
    return complex(terminal * load_admittance - current)


def simulate(state: LoadFlowPrefaultState, load_admittance: complex) -> dict[str, complex]:
    """Return the displayed quantities for a fault from ``state``."""
    samples = simulate_mixed_machine_fault(
        load_flow_three_phase_fault(state, B3, [GENERATOR]), elplek_fault_time_grid()
    )
    first = samples[0]
    current = complex(first.synchronous_currents[0])
    internal = complex(first.synchronous_internal_voltages[0])
    values = {
        "G1 internal voltage": internal * _LEAD,
        "G1 terminal voltage": (internal - GENERATOR_IMPEDANCE * current) * _LEAD,
        "G1 current": current,
        "F1 internal voltage": state.sources[0].voltage * _LEAD,
        "F1 current": complex(first.feeder_currents[0]),
    }
    for sample in samples:
        values[f"CT1 at {round(sample.time_s, 6):.8g} s"] = _ct1(sample, load_admittance)
    return values


def compare() -> dict[str, dict[str, tuple[float, float]]]:
    """Return magnitude and angle errors against Elplek's result boxes."""
    flow = solve_load_flow()
    steady = {
        "G1 internal voltage": flow.generator_internal_voltages[0] * _LEAD,
        "G1 terminal voltage": flow.bus_voltages[B1] * _LEAD,
        "G1 current": flow.generator_currents[0],
        "G1 power": 3 * flow.generator_powers[0],
    }
    from_flow = simulate(prefault_state(flow), flow.load_currents[1] / flow.bus_voltages[B1])
    nominal = simulate(nominal_state(flow), elplek_nominal_load_admittance(LOADS[1]))
    return {
        "load flow": errors_against(steady, LOAD_FLOW),
        "fault from the load flow": errors_against(
            {name: from_flow[name] for name in FROM_LOAD_FLOW}, FROM_LOAD_FLOW
        ),
        "fault from the nominal state": errors_against(
            {name: nominal[name] for name in FROM_NOMINAL_STATE}, FROM_NOMINAL_STATE
        ),
    }


def tolerance(case: str, name: str) -> tuple[float, float]:
    if name == "G1 power":
        return 100.0, 0.06
    if case != "load flow" and name.startswith(("G1", "CT1")):
        return 2.0, 0.06  # 0.05 %, as in the other synchronous-machine cases
    return 0.06, 0.06


def main() -> None:
    for case, errors in compare().items():
        print(f"{case}:")
        for name, (magnitude_error, angle_error) in errors.items():
            print(f"  {name}: errors {magnitude_error:.4g}, {angle_error:.3f} deg")
            magnitude_limit, angle_limit = tolerance(case, name)
            assert magnitude_error <= magnitude_limit, name
            assert angle_error <= angle_limit, name


if __name__ == "__main__":
    main()
