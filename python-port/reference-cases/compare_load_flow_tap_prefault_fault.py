"""Compare a fault that starts from a load flow with tap changers with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_tap_prefault_fault.py

In `sld/lf_tap_prefault_fault.sld` T1 (20/6 kV, secondary system voltage
6300 V) feeds Ld2 and the three-phase short on B1. Generator G2 is on the
20 kV bus B3 and G1, with other dynamic data, on a 6 kV bus B2 behind T2.
Elplek 0.995 ran "Load flow with tap changers" and then the short circuit in
dynamic (DYN) mode, first with "use old initial state" and then with
"calculate initial st.". The currents were read at several times through the
toolbar's time box, at points of Elplek's time grid.

With the old initial state `Trafoimp` keeps T1 at the saved tap; otherwise it
uses the tap parameter, here zero. The load-flow state with T1 at tap zero
would give 5228.7 A through CT7 instead of 5498.2 A.

Elplek flags G1 "unconnected" in the tap-derivative network, so its terminal
ends at 6000.9 V (see `compare_load_flow_unconnected.py`). T2's tap has no
effect on G1's bus and stays at zero.

The network is per phase in volts, amperes and ohms.
"""
from __future__ import annotations

import sys
from cmath import rect
from dataclasses import replace
from math import radians, sqrt
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_load_flow_generator import errors_against  # noqa: E402
from compare_sync_yd_generator_fault import GENERATOR as G1_MACHINE  # noqa: E402
from elplek.asynchronous_fault import NodalFeeder, elplek_fault_time_grid  # noqa: E402
from elplek.elplek_load_flow import (  # noqa: E402
    ElplekGenerator,
    ElplekLoad,
    elplek_unconnected,
)
from elplek.elplek_output_voltages import elplek_nominal_load_admittance  # noqa: E402
from elplek.elplek_prefault import (  # noqa: E402
    LoadFlowPrefaultState,
    load_flow_prefault_state,
    load_flow_three_phase_fault,
)
from elplek.elplek_tap_changer import (  # noqa: E402
    ElplekTapChanger,
    ElplekTapLoadFlowResult,
    solve_elplek_tap_load_flow,
)
from elplek.mixed_machine_fault import simulate_mixed_machine_fault  # noqa: E402
from elplek.model import Branch, Bus, Network, Shunt, Transformer  # noqa: E402
from elplek.synchronous_machine import (  # noqa: E402
    AxisReactanceData,
    SynchronousMachineParameters,
)
from elplek.ybus import build_ybus  # noqa: E402

B3, B1, B2, T1_MIDDLE, T2_MIDDLE = 1, 2, 3, 4, 5
PHASE_20KV, PHASE_6KV = 20_000 / sqrt(3), 6_000 / sqrt(3)
FEEDER_IMPEDANCE = complex(0.04, 0.4)
# internal bus, secondary bus, resistance and leakage reactance (20 kV side)
TRANSFORMERS = {"T1": (T1_MIDDLE, B1, 0.2, 2.0), "T2": (T2_MIDDLE, B2, 0.3, 3.0)}
G2_MACHINE = SynchronousMachineParameters(
    stator_resistance=0.02,
    d_axis=AxisReactanceData(4.0, 0.6, 0.44, 0.8, 0.04),
    q_axis=AxisReactanceData(4.0, 0.9, 0.44, 0.2, 0.03),
    frequency_hz=50.0,
)
MACHINES = [G1_MACHINE, G2_MACHINE]
GENERATORS = [
    ElplekGenerator(B2, 1e6 / 3, PHASE_6KV, complex(0.002, 1.0)),
    ElplekGenerator(B3, 2e6 / 3, PHASE_20KV, complex(0.02, 4.0)),
]
LOADS = [
    ElplekLoad(B3, 5e6 * complex(0.9, sqrt(0.19)) / 3, PHASE_20KV, name="Ld1"),
    ElplekLoad(B1, 2e6 * complex(0.8, 0.6) / 3, PHASE_6KV, name="Ld2"),
]
TAP_CHANGERS = [
    ElplekTapChanger(B1, 6_300 / sqrt(3), 0.85, 1.15, "T1", B3, 0.3),
    ElplekTapChanger(B2, PHASE_6KV, 0.85, 1.15, "T2", B3, 0.3),
]
_LEAD = rect(sqrt(3), radians(30))  # line voltages, as displayed

# Elplek's result boxes
TAP_RATIOS = (0.946, 1.000)  # 1/(1+t), three decimals
LOAD_FLOW = {
    "G1 internal voltage": (5993.6, 32.0),
    "G1 terminal voltage": (6000.9, 30.4),
    "G1 current": (96.38, 3.8),
    "G1 power": (1.0017e6, -3.4),
    "G2 internal voltage": (20006.0, 31.1),
    "G2 terminal voltage": (20000.0, 30.0),
    "G2 current": (57.74, 0.0),
    "G2 power": (2e6, 0.0),
    "F1 current": (135.8, -48.7),
    "F1 power": (4.705e6, 48.7),
}
FROM_LOAD_FLOW = {
    "F1 internal voltage": (20077.0, 30.2),
    "F1 terminal voltage": (18109.2, 29.9),
    "F1 current": (2828.6, -81.9),
    "G1 internal voltage": (7316.7, 32.6),
    "G1 terminal voltage": (5837.5, 30.3),
    "G1 current": (867.0, -78.4),
    "G2 internal voltage": (35283.6, 32.1),
    "G2 terminal voltage": (18109.2, 29.9),
    "G2 current": (2482.9, -85.2),
    "CT1 at 0 s": (17337.6, -84.4),
    "CT7 at 0 s": (5498.0, -84.4),
    "CT7 at 0.01 s": (5481.4, -84.4),
    "CT7 at 0.049149 s": (5439.0, -84.4),
    "CT7 at 0.241561 s": (5373.8, -84.4),
    "CT7 at 1.187245 s": (5243.3, -84.4),
    "CT7 at 8.023367 s": (5124.5, -84.3),
    "CT8 at 0 s": (867.0, 101.6),
    "CT8 at 0.01 s": (870.5, 101.4),
    "CT8 at 0.049149 s": (880.9, 101.0),
    "CT8 at 0.241561 s": (894.9, 99.9),
    "CT8 at 1.187245 s": (845.9, 99.0),
    "CT8 at 8.023367 s": (464.5, 103.3),
}
FROM_NOMINAL_STATE = {
    "F1 internal voltage": (20000.0, 30.0),
    "F1 terminal voltage": (18137.9, 29.6),
    "F1 current": (2680.3, -80.7),
    "CT7 at 0 s": (5210.0, -84.7),
    "CT8 at 0 s": (825.1, 95.8),
}


def _transformer(name: str, tap: float) -> tuple[complex, complex, complex, float]:
    """Primary impedance, magnetizing admittance, secondary impedance, ratio."""
    _, _, resistance, reactance = TRANSFORMERS[name]
    scale = 1 + tap
    current = max(1 / scale, 1.0)  # CheckMagnetizingCurrent
    open_circuit = 0.57735 * 20_000 / scale / current
    magnetizing = sqrt(open_circuit**2 - (resistance / scale) ** 2) - reactance / 2 / scale
    secondary = 1j * reactance / 2 * scale * 0.3**2
    return (
        complex(resistance, reactance / 2) / scale,
        1 / (1j * magnetizing),
        secondary,
        1 / (0.3 * scale),
    )


def network_for_taps(taps: tuple[float, ...]) -> Network:
    """Per-phase network in ohms, each bus at its own voltage."""
    result = Network()
    for bus_id in (B3, B1, B2, T1_MIDDLE, T2_MIDDLE):
        result.add_bus(Bus(bus_id))
    for (name, (middle, bus_id, _, _)), tap in zip(TRANSFORMERS.items(), taps, strict=True):
        primary, magnetizing, secondary, ratio = _transformer(name, tap)
        result.add_branch(Branch(B3, middle, primary.real, primary.imag))
        result.shunts.append(Shunt(middle, magnetizing))
        result.transformers.append(
            Transformer(middle, bus_id, secondary, secondary, tap_ratio=ratio)
        )
    return result


def solve_taps() -> ElplekTapLoadFlowResult:
    stiff = [replace(g, impedance=0.001j) for g in GENERATORS]
    flags = elplek_unconnected(
        network_for_taps((0.0, 0.0)),
        feeders={B3: (PHASE_20KV, 0.001j)},
        generators=stiff,
        loads=LOADS,
    )
    return solve_elplek_tap_load_flow(
        network_for_taps,
        TAP_CHANGERS,
        slack_voltages={B3: PHASE_20KV},
        generators=GENERATORS,
        loads=LOADS,
        unconnected=flags,
        elplek_stop=True,
    )


def prefault_state(result: ElplekTapLoadFlowResult) -> LoadFlowPrefaultState:
    return load_flow_prefault_state(
        network_for_taps(result.taps),
        result.load_flow,
        feeder_impedances={B3: FEEDER_IMPEDANCE},
        generators=GENERATORS,
        loads=LOADS,
    )


def nominal_state() -> LoadFlowPrefaultState:
    """Elplek's own initial state: nominal sources and loads, taps at zero."""
    network = network_for_taps((0.0, 0.0))
    index = network.bus_index
    admittance = build_ybus(network).astype(complex)
    for load in LOADS:
        admittance[index[load.bus_id], index[load.bus_id]] += elplek_nominal_load_admittance(load)
    buses = (B3, *(generator.bus_id for generator in GENERATORS))
    sources = (
        NodalFeeder(index[B3], FEEDER_IMPEDANCE, PHASE_20KV),
        *(NodalFeeder(index[g.bus_id], g.impedance, g.voltage_magnitude) for g in GENERATORS),
    )
    state = LoadFlowPrefaultState(dict(index), admittance, sources, (), 1)
    voltages = state.bus_voltages()
    return replace(
        state,
        source_currents=tuple(
            (source.voltage - voltages[bus_id]) / source.impedance
            for source, bus_id in zip(sources, buses, strict=True)
        ),
    )


def simulate(state: LoadFlowPrefaultState, taps: tuple[float, ...]) -> dict[str, complex]:
    """Return the displayed quantities for a fault on B1 from ``state``."""
    fault = load_flow_three_phase_fault(state, B1, MACHINES)
    kept = [state.bus_index[b] for b in state.bus_index if b != B1]
    impedance = np.linalg.inv(state.node_admittance[np.ix_(kept, kept)])
    values: dict[str, complex] = {}
    for sample in simulate_mixed_machine_fault(fault, elplek_fault_time_grid()):
        currents = (sample.feeder_currents[0], *sample.synchronous_currents)
        injection = np.zeros(len(state.bus_index), dtype=complex)
        for source, current in zip(state.sources, currents, strict=True):
            injection[source.node] += current
        solved = np.zeros_like(injection)
        solved[kept] = impedance @ injection[kept]
        voltage = {bus_id: complex(solved[i]) for bus_id, i in state.bus_index.items()}
        if sample.time_s == 0:
            values["F1 internal voltage"] = state.sources[0].voltage * _LEAD
            for label, current, bus_id in zip(("F1", "G1", "G2"), currents, (B3, B2, B3)):
                values[f"{label} current"] = complex(current)
                values[f"{label} terminal voltage"] = voltage[bus_id] * _LEAD
            for label, internal in zip(("G1", "G2"), sample.synchronous_internal_voltages):
                values[f"{label} internal voltage"] = complex(internal) * _LEAD
        at = f"at {round(sample.time_s, 6):.8g} s"
        for label, name, tap in (("CT1", "T1", taps[0]), ("CT8", "T2", taps[1])):
            middle, bus_id, _, _ = TRANSFORMERS[name]
            _, _, secondary, ratio = _transformer(name, tap)
            values[f"{label} {at}"] = (voltage[middle] / ratio - voltage[bus_id]) / secondary
        primary = _transformer("T1", taps[0])[0]
        values[f"CT7 {at}"] = (voltage[B3] - voltage[T1_MIDDLE]) / primary
    return values


def load_flow_values(result: ElplekTapLoadFlowResult) -> dict[str, complex]:
    """Return the load flow's displayed quantities."""
    flow = result.load_flow
    values = {}
    for k, (label, generator) in enumerate(zip(("G1", "G2"), GENERATORS, strict=True)):
        values[f"{label} internal voltage"] = flow.generator_internal_voltages[k] * _LEAD
        values[f"{label} terminal voltage"] = flow.bus_voltages[generator.bus_id] * _LEAD
        values[f"{label} current"] = flow.generator_currents[k]
        values[f"{label} power"] = 3 * flow.generator_powers[k]
    values["F1 power"] = 3 * flow.slack_powers[B3]
    values["F1 current"] = (flow.slack_powers[B3] / PHASE_20KV).conjugate()
    return values


def compare() -> dict[str, dict[str, tuple[float, float]]]:
    """Return magnitude and angle errors against Elplek's result boxes."""
    result = solve_taps()
    cases = {
        "load flow": (load_flow_values(result), LOAD_FLOW),
        "fault from the load flow": (
            simulate(prefault_state(result), result.taps),
            FROM_LOAD_FLOW,
        ),
        "fault from the nominal state": (
            simulate(nominal_state(), (0.0, 0.0)),
            FROM_NOMINAL_STATE,
        ),
    }
    return {
        case: errors_against({name: values[name] for name in displayed}, displayed)
        for case, (values, displayed) in cases.items()
    }


def tolerance(case: str, name: str) -> tuple[float, float]:
    if name == "F1 power":
        return 150.0, 0.06  # 0.002 %; one displayed digit is 100 VA
    if name.endswith("power"):
        return 100.0, 0.06
    if case == "load flow":
        return 0.06, 0.06
    return 0.8, 0.06


def main() -> None:
    for name, tap, displayed in zip(TRANSFORMERS, solve_taps().taps, TAP_RATIOS, strict=True):
        print(f"{name} tap ratio {1 / (1 + tap):.4f} (Elplek {displayed})")
        assert round(1 / (1 + tap), 3) == displayed, name
    for case, errors in compare().items():
        print(f"{case}:")
        for name, (magnitude_error, angle_error) in errors.items():
            print(f"  {name}: errors {magnitude_error:.4g}, {angle_error:.3f} deg")
            magnitude_limit, angle_limit = tolerance(case, name)
            assert magnitude_error <= magnitude_limit, name
            assert angle_error <= angle_limit, name


if __name__ == "__main__":
    main()
