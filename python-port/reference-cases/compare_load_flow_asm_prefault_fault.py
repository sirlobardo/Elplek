"""Compare a fault from a load flow with an induction motor with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_asm_prefault_fault.py

`sld/lf_asm_prefault_fault.sld` is `lf_prefault_fault.sld` with T1 at 2 ohm and
a 2 MW induction motor on B1, its nominal voltage 6300 V. Elplek 0.995 ran
"Load Flow calculation" and then the three-phase short on B3 in dynamic (DYN)
mode, first with "use old initial state" and then with "calculate initial st.".
The currents through CT1 and the motor's CTA were read through the toolbar's
time box, at points of Elplek's time grid.

The motor is a constant impedance in the load flow and starts the fault from
the load flow's voltage and current. Starting it from the nominal state instead
would give 315.4 A at 80.7 degrees.

The load flow matches within display resolution. During the first 0.3 s of the
fault G1 and CT1 differ by up to 0.14 % and the motor by up to 0.4 %. The
difference at t = 0 is the same with both initial states, so it does not come
from the load flow; its cause was not identified.
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_load_flow_generator import errors_against  # noqa: E402
from compare_load_flow_prefault_fault import (  # noqa: E402
    _LEAD,
    B1,
    B3,
    FEEDER_IMPEDANCE,
    FEEDER_PHASE,
    GENERATOR_IMPEDANCE,
    GENERATOR_PHASE,
    GENERATORS,
    LOADS,
)
from compare_load_flow_prefault_fault import network as network_without_motor  # noqa: E402
from compare_sync_yd_generator_fault import GENERATOR  # noqa: E402
from elplek.asynchronous_fault import NodalFeeder, elplek_fault_time_grid  # noqa: E402
from elplek.asynchronous_motor import solve_asynchronous_motor_equivalent  # noqa: E402
from elplek.elplek_load_flow import (  # noqa: E402
    ElplekLoadFlowResult,
    solve_elplek_load_flow,
)
from elplek.elplek_output_voltages import elplek_nominal_load_admittance  # noqa: E402
from elplek.elplek_prefault import (  # noqa: E402
    LoadFlowPrefaultState,
    PrefaultAsynchronousMachine,
    load_flow_prefault_state,
    load_flow_three_phase_fault,
)
from elplek.mixed_machine_fault import simulate_mixed_machine_fault  # noqa: E402
from elplek.model import Network, Shunt  # noqa: E402
from elplek.ybus import build_ybus  # noqa: E402

T1_RESISTANCE, T1_REACTANCE = 0.2, 2.0  # 20 kV side
MOTOR = PrefaultAsynchronousMachine(
    B1,
    solve_asynchronous_motor_equivalent(
        nominal_voltage_ll=6_300,
        nominal_power=2e6,
        nominal_slip=0.01,
        nominal_power_factor=0.88,
        efficiency=0.95,
        locked_rotor_current_ratio=5.5,
        output_power=1.6e6,
    ),
)

# Elplek's result boxes
LOAD_FLOW = {
    "G1 internal voltage": (6395.8, 30.9),
    "G1 terminal voltage": (6000.0, 29.4),
    "G1 current": (246.6, -67.6),
    "G1 power": (2.5628e6, 67.0),
    "motor current": (170.5, -31.9),
    "motor power": (1.7714e6, 31.3),
}
FROM_LOAD_FLOW = {
    "G1 internal voltage": (24341.0, 32.9),
    "G1 terminal voltage": (3795.1, 27.5),
    "G1 current": (11873.4, -86.0),
    "F1 internal voltage": (20053.6, 30.4),
    "F1 current": (28801.2, -83.9),
    "motor at 0 s": (327.7, 82.8),
    "motor at 0.01 s": (292.7, 77.9),
    "motor at 0.049149 s": (183.8, 55.7),
    "motor at 0.127768 s": (103.8, 5.1),
    "motor at 0.241561 s": (87.35, -24.8),
    "motor at 1.187245 s": (61.45, -30.1),
    "motor at 8.023367 s": (28.53, -35.5),
    "CT1 at 0 s": (12112.3, 93.2),
    "CT1 at 0.01 s": (11728.9, 93.0),
    "CT1 at 0.049149 s": (10838.8, 92.2),
    "CT1 at 0.127768 s": (10166.4, 91.7),
    "CT1 at 0.241561 s": (9695.8, 91.4),
    "CT1 at 1.187245 s": (7069.1, 90.9),
    "CT1 at 8.023367 s": (3198.2, 91.1),
}
FROM_NOMINAL_STATE = {
    "G1 internal voltage": (23850.3, 32.4),
    "G1 terminal voltage": (3716.1, 27.0),
    "G1 current": (11635.7, -86.5),
    "motor at 0 s": (326.5, 82.6),
    "CT1 at 0 s": (11860.1, 92.7),
}


def network() -> Network:
    """The network with the motor's steady impedance, as the load flow needs it."""
    result = network_without_motor(T1_RESISTANCE, T1_REACTANCE)
    result.shunts.append(Shunt(B1, 1 / MOTOR.equivalent.impedance))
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
        asynchronous=[MOTOR],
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
    return replace(state, source_currents=currents, asynchronous_voltages=(voltages[B1],))


def simulate(state: LoadFlowPrefaultState, load_admittance: complex) -> dict[str, complex]:
    """Return the displayed quantities for a fault from ``state``."""
    samples = simulate_mixed_machine_fault(
        load_flow_three_phase_fault(state, B3, [GENERATOR]), elplek_fault_time_grid()
    )
    values = {"F1 internal voltage": state.sources[0].voltage * _LEAD}
    for sample in samples:
        internal = complex(sample.synchronous_internal_voltages[0])
        generator = complex(sample.synchronous_currents[0])
        motor = complex(sample.asynchronous_currents[0])
        terminal = internal - GENERATOR_IMPEDANCE * generator
        if sample.time_s == 0:
            values["G1 internal voltage"] = internal * _LEAD
            values["G1 terminal voltage"] = terminal * _LEAD
            values["G1 current"] = generator
            values["F1 current"] = complex(sample.feeder_currents[0])
        time = f"{round(sample.time_s, 6):.8g} s"
        values[f"motor at {time}"] = motor
        # CT1 counts from T1 towards B1
        values[f"CT1 at {time}"] = terminal * load_admittance + motor - generator
    return values


def compare() -> dict[str, dict[str, tuple[float, float]]]:
    """Return magnitude and angle errors against Elplek's result boxes."""
    flow = solve_load_flow()
    terminal = flow.bus_voltages[B1]
    motor = terminal / MOTOR.equivalent.impedance
    steady = {
        "G1 internal voltage": flow.generator_internal_voltages[0] * _LEAD,
        "G1 terminal voltage": terminal * _LEAD,
        "G1 current": flow.generator_currents[0],
        "G1 power": 3 * flow.generator_powers[0],
        "motor current": motor,
        "motor power": 3 * terminal * motor.conjugate(),
    }
    from_flow = simulate(prefault_state(flow), flow.load_currents[1] / terminal)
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
    if name.endswith("power"):
        return 100.0, 0.06
    if case != "load flow":
        if name == "G1 internal voltage":
            return 33.0, 0.1  # 0.14 %
        if name == "G1 terminal voltage":
            return 5.0, 0.1
        if name.startswith(("G1", "CT1")):
            return 17.0, 0.1  # 0.14 % of the initial current
        if name.startswith("motor"):
            return 1.3, 0.1  # 0.4 % of the initial current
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
