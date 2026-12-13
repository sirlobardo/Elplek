"""Compare Elplek's IEC 60909 short-circuit currents.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_iec60909_fault.py

The network is the one of `compare_load_flow_yd_earthed_fault.py`: a 20 kV
feeder F1 on B3, an earthed-wye/delta transformer T1, and on the 6 kV bus B1
the generator G1, earthed through 0.4 + j0.2 ohm, and an induction motor.
Elplek 0.995 ran its three-phase, line-to-earth (a), line-to-line (a-b) and
line-to-line-to-earth (a-b) faults in "IEC 60909" mode. No load flow enters.

The diagram was the one open on screen in Elplek, edited there. Three settings
were read:

* T1's nominal power 1 VA, the diagram's value, which Elplek takes as "not
  given" (KT = 1.0450), with the short on B1;
* T1's nominal power 25 MVA (KT = 0.9721), with the short on B1 and on B3;
* the same with "IEC impedance correction" switched off (short on B3).

With the motor and the load on B1 set to "not in use", G1 and T1 (25 MVA) form a
power station with a correction of its own, KS = 1.0321. Its faults were read on
B3 and, with T1's system voltage Vs1 set to 21 kV, on B3 (KS = 1.1378) and on
B1. Elplek then also takes 21 kV as the voltage of B3 at the fault. On B1, the
station's own bus, T1 has no correction and G1 its ordinary one.

In this mode Elplek shows current magnitudes only, without angles or voltages,
so this compares magnitudes and cannot see an angle error. "Ip" and "Ib" are
the peak current and the breaking current at 0.1 s.

The fault currents differ by at most 1.9 A in 50 kA and the component currents by
at most 0.012 %. The cause is not established. They are of the size that Elplek's single-precision transformer
inductances can give, because the leakage reactance is the small difference of
two nearly equal numbers; an emulation of that rounding moved the currents by
0.2 to 3 A but did not reproduce the values read.
"""
from __future__ import annotations

from elplek.elplek_iec60909 import (
    ElplekIecFault,
    IecFeeder,
    IecGenerator,
    IecInductionMotor,
    IecTransformer,
    solve_elplek_iec_fault,
)

B3, B1 = 1, 3
SYSTEM_VOLTAGE = {B3: 20000.0, B1: 6000.0}
FEEDER = IecFeeder(B3, 20000, 0.04 + 0.4j, 0.04 + 0.4j, 0.16 + 1.6j)
GENERATOR = IecGenerator(
    B1,
    nominal_voltage=6000,
    nominal_power=5e6,
    power_factor=0.8,
    resistance=0.002,
    subtransient_reactance=0.11,
    negative_reactance=0.11,
    zero_reactance=0.05,
    neutral=0.4 + 0.2j,
)
MOTOR = IecInductionMotor(
    B1,
    nominal_voltage=6300,
    nominal_power=2e6,
    power_factor=0.88,
    efficiency=0.95,
    starting_current_ratio=5.5,
)

# (nominal power of T1, impedance correction, faulted bus, fault type) -> phase
# -> values read. The phase buttons were not cycled for every fault.
_3PH, _LG = "three_phase", "single_line_to_ground"
_LL, _LLG = "line_to_line_ab", "double_line_to_ground_ab"
READINGS = {
    (1.0, True, B1, _3PH): {
        "b": {"fault": 49654.8, "Ip": 1.2581e5, "Ib": 36936.1, "F1": 4995.7,
              "CT7": 4995.7, "CT1": 16654.4, "G1": 31775.3, "motor": 1263.2},
    },
    (1.0, True, B1, _LG): {
        "a": {"fault": 7859.4, "Ip": 19913.1, "Ib": 7859.4, "F1": 456.4, "CT7": 456.4,
              "CT1": 1757.4, "G1": 5972.1, "motor": 133.3, "neutral": 7859.4},
        "b": {"fault": 0, "F1": 0.2760, "CT7": 0.2760, "CT1": 877.9, "G1": 944.5,
              "motor": 66.59},
        "c": {"fault": 0, "F1": 456.7, "CT7": 456.7, "CT1": 879.5, "G1": 946.2,
              "motor": 66.71},
    },
    (1.0, True, B1, _LL): {
        "a": {"fault": 43002.6, "Ip": 1.0895e5, "Ib": 43002.6, "F1": 4995.7,
              "CT7": 4995.7, "CT1": 14427.5, "G1": 27513.1, "motor": 1094.3,
              "neutral": 0},
        "b": {"fault": 43002.6, "F1": 2495.6, "CT7": 2495.6, "CT1": 14418.7,
              "G1": 27522.4, "motor": 1093.7},
        "c": {"fault": 0, "F1": 2500.1, "CT7": 2500.1, "CT1": 8.720, "G1": 9.378,
              "motor": 0.6622},
    },
    (1.0, True, B1, _LLG): {
        "a": {"fault": 44748.1, "Ip": 1.1338e5, "Ib": 44748.1, "F1": 4995.7,
              "CT7": 4995.7, "CT1": 14621.5, "G1": 29073.4, "motor": 1109.1,
              "neutral": 4114.6},
        "b": {"fault": 41286.8, "F1": 2395.9, "CT7": 2395.9, "CT1": 14225.7,
              "G1": 25995.6, "motor": 1079.0},
        "c": {"fault": 0, "F1": 2601.5, "CT7": 2601.5, "CT1": 467.4, "G1": 502.9,
              "motor": 35.45},
    },
    (25e6, True, B1, _3PH): {
        "a": {"fault": 50671.1, "Ip": 1.2832e5, "Ib": 37952.5, "F1": 5299.7,
              "CT7": 5299.7, "CT1": 17672.0, "G1": 31775.3, "motor": 1263.2},
    },
    (25e6, True, B1, _LG): {
        "a": {"fault": 7868.7, "Ip": 19926.5, "Ib": 7868.7, "F1": 475.0, "CT7": 475.0,
              "CT1": 1829.5, "G1": 5911.7, "motor": 130.8, "neutral": 7868.7},
    },
    (25e6, True, B1, _LL): {
        "a": {"fault": 43882.8, "Ip": 1.1113e5, "Ib": 43882.8, "F1": 5299.7,
              "CT7": 5299.7, "CT1": 15308.9, "G1": 27512.9, "motor": 1094.3},
    },
    (25e6, True, B1, _LLG): {
        "a": {"fault": 45627.9, "Ip": 1.1555e5, "Ib": 45627.9, "F1": 5299.7,
              "CT7": 5299.7, "CT1": 15510.7, "G1": 29066.3, "motor": 1108.8,
              "neutral": 4115.8},
    },
    (25e6, True, B3, _3PH): {
        "a": {"fault": 32652.4, "Ip": 80775.1, "Ib": 32062.7, "F1": 28724.2,
              "CT7": 3929.8, "CT1": 13092.0, "G1": 12592.9, "motor": 500.6},
    },
    (25e6, True, B3, _LG): {
        "a": {"fault": 19271.2, "Ip": 47673.0, "Ib": 19271.2, "F1": 15642.2,
              "CT7": 3685.6, "CT1": 4460.3, "G1": 4290.2, "motor": 170.6, "neutral": 0},
        "b": {"fault": 0, "F1": 1468.6, "CT7": 1468.6, "CT1": 4461.7, "G1": 4291.7,
              "motor": 170.5},
        "c": {"fault": 0, "F1": 1469.3, "CT7": 1469.3, "CT1": 1.414, "G1": 1.515,
              "motor": 0.1010},
    },
    (25e6, True, B3, _LL): {
        "a": {"fault": 28277.8, "Ip": 69953.2, "Ib": 28277.8, "F1": 24876.5,
              "CT7": 3402.7, "CT1": 6542.7, "G1": 6293.0, "motor": 250.5},
    },
    (25e6, True, B3, _LLG): {
        "a": {"fault": 29908.6, "Ip": 73987.6, "Ib": 29908.6, "F1": 25573.8,
              "CT7": 4424.0, "CT1": 6920.5, "G1": 6656.4, "motor": 265.0, "neutral": 0},
        "b": {"fault": 28244.1, "F1": 25204.2, "CT7": 3182.4, "CT1": 13091.8,
              "G1": 12592.7, "motor": 500.6},
        "c": {"fault": 0, "F1": 1040.1, "CT7": 1040.1, "CT1": 6541.1, "G1": 6292.1,
              "motor": 249.8},
    },
    (25e6, False, B3, _3PH): {
        "b": {"fault": 32709.7, "Ip": 80908.4, "Ib": 32151.7, "F1": 28724.3,
              "CT7": 3986.9, "CT1": 13282.6, "G1": 12816.6, "motor": 467.5},
    },
    (25e6, False, B3, _LG): {
        "b": {"fault": 0, "F1": 1438.7, "CT7": 1438.7, "CT1": 4511.3, "G1": 4353.0,
              "motor": 158.8},
    },
}  # fmt: skip

# Power station: (Vs1 of T1, faulted bus, fault type) -> phase -> values read.
STATION_READINGS = {
    (None, B3, _3PH): {
        "b": {"fault": 32534.3, "Ip": 80469.4, "Ib": 31987.3, "F1": 28724.3,
              "CT7": 3811.6, "CT1": 12698.2, "G1": 12698.2},
    },
    (None, B3, _LL): {
        "b": {"fault": 28175.5, "Ip": 69688.5, "Ib": 28175.5, "F1": 24875.8,
              "CT7": 3301.1, "CT1": 12698.1, "G1": 12698.1},
    },
    (None, B3, _LLG): {
        "a": {"fault": 29763.1, "Ip": 73615.1, "Ib": 29763.1, "F1": 25565.4,
              "CT7": 4287.2, "CT1": 6705.8, "G1": 6705.8},
        "b": {"fault": 28170.5, "F1": 25211.0, "CT7": 3100.5, "CT1": 12698.1,
              "G1": 12698.1},
    },
    (None, B3, _LG): {
        "a": {"fault": 19153.6, "Ip": 47374.0, "Ib": 19153.6, "F1": 15622.1,
              "CT7": 3585.1, "CT1": 4315.8, "G1": 4315.8},
        "b": {"fault": 0, "F1": 1438.1, "CT7": 1438.1, "CT1": 4316.3, "G1": 4316.3},
    },
    (21000.0, B3, _3PH): {
        "a": {"fault": 33789.5, "Ip": 83562.2, "Ib": 33268.6, "F1": 30160.5,
              "CT7": 3630.5, "CT1": 12094.1, "G1": 12094.1},
    },
    (21000.0, B3, _LG): {
        "a": {"fault": 19868.0, "Ip": 49134.1, "Ib": 19868.0, "F1": 16394.2,
              "CT7": 3526.3, "CT1": 4104.6, "G1": 4104.6},
    },
    (21000.0, B3, _LLG): {
        "a": {"fault": 30856.1, "Ip": 76308.0, "Ib": 30856.1, "F1": 26831.7,
              "CT7": 4125.2, "CT1": 6372.1, "G1": 6372.1},
    },
    (21000.0, B1, _3PH): {
        "a": {"fault": 49009.2, "Ip": 1.2407e5, "Ib": 36937.5, "F1": 5179.5,
              "CT7": 5179.5, "CT1": 17271.1, "G1": 31775.3},
    },
    (21000.0, B1, _LG): {
        "a": {"fault": 7853.4, "Ip": 19880.8, "Ib": 7853.4, "F1": 479.0, "CT7": 479.0,
              "CT1": 1845.0, "G1": 6011.7, "neutral": 7853.4},
    },
    (21000.0, B1, _LL): {
        "a": {"fault": 42443.5, "Ip": 1.0745e5, "Ib": 42443.5, "F1": 5179.5,
              "CT7": 5179.5, "CT1": 14961.8, "G1": 27513.2},
    },
    (21000.0, B1, _LLG): {
        "a": {"fault": 44189.3, "Ip": 1.1186e5, "Ib": 44189.3, "F1": 5179.5,
              "CT7": 5179.5, "CT1": 15165.7, "G1": 29078.1, "neutral": 4113.9},
    },
}  # fmt: skip


def solve(
    nominal_power: float,
    correction: bool,
    bus: int,
    fault_type: str,
    *,
    power_station: bool = False,
    from_system_voltage: float | None = None,
) -> ElplekIecFault:
    transformer = IecTransformer(
        B3,
        B1,
        20000,
        6000,
        impedance=0.2 + 2j,
        zero=0.3 + 1.6j,
        nominal_power=nominal_power,
        no_load_current=1.0,
        neutral=0.5 + 0.5j,
        from_system_voltage=from_system_voltage,
    )
    voltage = SYSTEM_VOLTAGE[bus]
    if bus == B3 and from_system_voltage is not None:
        voltage = from_system_voltage
    return solve_elplek_iec_fault(
        fault_bus_id=bus,
        system_voltage=voltage,
        fault_type=fault_type,
        feeders=[FEEDER],
        generators=[GENERATOR],
        transformers=[transformer],
        motors=[] if power_station else [MOTOR],
        load_buses=[B3] if power_station else [B3, B1],
        impedance_correction=correction,
    )


def box_values(result: ElplekIecFault, bus: int, phase: str) -> dict[str, float]:
    """Return the port's magnitudes for the boxes of one phase."""
    index = "abc".index(phase)
    fault = result.fault.phase_currents[index]
    feeder = result.feeder_currents[0][index]
    generator = result.generator_currents[0][index]
    motor = result.motor_currents[0][index] if result.motor_currents else 0j
    # CT7 and CT1 carry T1's current on its wye and delta side.
    on_b3 = bus == B3
    return {
        "fault": abs(fault),
        "Ip": result.peak_current,
        "Ib": result.breaking_current,
        "F1": abs(feeder),
        "CT7": abs(fault - feeder) if on_b3 else abs(feeder),
        "CT1": abs(generator + motor) if on_b3 else abs(fault - generator - motor),
        "G1": abs(generator),
        "motor": abs(motor),
        "neutral": abs(sum(result.generator_currents[0])),
    }


def compare() -> dict[str, dict[str, tuple[float, float]]]:
    """Return the error and its limit in amperes for every value read."""
    cases = []
    for (nominal_power, correction, bus, fault_type), phases in READINGS.items():
        option = "" if correction else ", no correction"
        case = f"{fault_type} on {'B3' if bus == B3 else 'B1'}, {nominal_power:g} VA{option}"
        cases.append((case, bus, phases, solve(nominal_power, correction, bus, fault_type)))
    for (voltage, bus, fault_type), phases in STATION_READINGS.items():
        case = f"power station, {fault_type} on {'B3' if bus == B3 else 'B1'}, Vs1 {voltage}"
        result = solve(
            25e6, True, bus, fault_type, power_station=True, from_system_voltage=voltage
        )
        cases.append((case, bus, phases, result))
    errors: dict[str, dict[str, tuple[float, float]]] = {}
    for case, bus, phases, result in cases:
        errors[case] = {}
        for phase, boxes in phases.items():
            values = box_values(result, bus, phase)
            for name, expected in boxes.items():
                # Half a displayed digit, then the unexplained remainder.
                display = 5.0 if expected >= 1e5 else 0.05
                remainder = {"CT7": 1.2e-4, "CT1": 1.2e-4, "G1": 1.2e-4, "F1": 1.2e-4,
                             "motor": 1.2e-4}.get(name, 6e-5)  # fmt: skip
                errors[case][f"{name} {phase}"] = (
                    abs(values[name] - expected),
                    display + remainder * expected,
                )
    return errors


def main() -> None:
    for case, errors in compare().items():
        print(f"{case}:")
        for name, (error, limit) in errors.items():
            print(f"  {name}: error {error:.4g} A (limit {limit:.4g})")
            assert error <= limit, (case, name)


if __name__ == "__main__":
    main()
