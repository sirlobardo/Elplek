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

Finally a line TL1 was connected to B3 of the power-station network (Vs1 not
given), open at its far end: 5 km, 0.1 + j0.35 ohm/km, zero sequence
0.25 + j1.2 ohm/km, B 1e-3 S/km. B is unrealistically large so that its effect
shows. The short was at the far end, with one and with two parallel lines, and
then at 30 % of two parallel lines.

The last readings replace T1 by a D-Y, a Y-Y and a D-D transformer with the same
data, 25 MVA, the motor in use and the load on B1 not in use. The neutrals on
B1's side are earthed through 0.05 + j0.05 ohm; the D-Y transformer was also read
with "+30?" = 1.

With the D-D transformer, the induction motor was also replaced by a synchronous
motor MS1, its reactances and "VAn" different from the generator's.

Last, a three-winding transformer T14 took the place of T1: Y-Y-Y and Y-Y-D, with a
second synchronous motor on its 10 kV tertiary bus and shorts on all three buses.

This network was then read at low voltage, with 400 V or 1000 V on B1 and 100 V on
the tertiary, so that c is 1.05 and 1.0. At 1000 V an induction motor rated 1000 V
and then 1001 V replaced MS1, and G1 was also read with 100 MVA.

Back at 6 kV, with the induction motor and two-winding transformers, G1 was set to
two parallel units ("paral") and T1 to one and then three ("parall"), in each
connection and, for Y-D, also as a power station.

Last, an autotransformer AT1 took the place of T1, with the synchronous motor on its
tertiary, connected in delta and then in wye, and shorts on all three buses. The
meter CTA beside the induction motor then showed more than that motor's own box
and is not used; the cause was not looked for.

A network of its own then tested "Mutual impedance", lines with zero-sequence
coupling: two 20 kV feeders F8 and F9 joined by two and then three parallel lines of
different length, with middle nodes at 30 %. The shorts were at the middle of line 1,
at the middle of line 2 and on F9's bus, also with the far end of line 3 open. The
meters were at the ends toward F9; the currents at F8's end were not read per line.

Last, Elplek's two ideal transformers were read on the first network with G1 at two
units: the button "ideal transformer", for each connection, and the component "Ideal
1:1 YD transformer" between B3 and B1, with its "+30?" and "grnd" at 0 and 1.

In this mode Elplek shows current magnitudes only, without angles or voltages,
so this compares magnitudes and cannot see an angle error. "Ip" and "Ib" are
the peak current and the breaking current at 0.1 s.

The fault currents differ by at most 1.9 A in 50 kA and the component currents by
at most 0.012 %. The cause is not proven. They are of the size that Elplek's
single-precision transformer inductances can give, because the leakage reactance
is the small difference of two nearly equal numbers; an emulation of that
rounding moved the currents by 0.2 to 3 A but did not reproduce the values read.
The Y-Y transformer, whose equations use the leakage reactance directly, agrees
to the last digit shown. Three parallel transformers have a third of the leakage
reactance and differ by up to 7 A in 68 kA; with a no-load current of 50 A instead
of 1 A, which makes the two numbers less equal, the faults read agree to 0.2 A.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from elplek.elplek_iec60909 import (
    ElplekIecFault,
    IecAutotransformer,
    IecCoupledLines,
    IecFeeder,
    IecGenerator,
    IecIdealTransformer,
    IecInductionMotor,
    IecLine,
    IecSynchronousMotor,
    IecThreeWindingTransformer,
    IecTransformer,
    solve_elplek_iec_fault,
)

B3, B1, LINE, OPEN_END, TERTIARY = 1, 3, 2, 4, 5
SYSTEM_VOLTAGE = {B3: 20000.0, B1: 6000.0, LINE: 20000.0}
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

# Line: (parallel lines, relative position of the short, fault type) -> phase ->
# values read. "TL1 in" and "TL1 out" are the currents into the end on B3 and out
# of the open end.
LINE_READINGS = {
    (1, 1.0, _3PH): {
        "a": {"fault": 5760.1, "Ip": 12060.5, "Ib": 5750.4, "F1": 5085.6, "CT7": 674.8,
              "CT1": 2248.2, "G1": 2248.2},
    },
    (1, 1.0, _LG): {
        "a": {"fault": 3243.0, "Ip": 6790.1, "Ib": 3243.0, "F1": 2645.0, "CT7": 610.0,
              "CT1": 730.7, "G1": 730.7, "TL1 in": 3246.1, "TL1 out": 3223.6},
        "b": {"fault": 0, "F1": 243.5, "CT7": 246.0, "CT1": 730.8, "G1": 730.8,
              "TL1 in": 3.279, "TL1 out": 19.84},
    },
    (1, 1.0, _LL): {
        "a": {"fault": 4988.4, "Ip": 10444.7, "Ib": 4988.4, "F1": 4404.3, "CT7": 584.4,
              "CT1": 1123.9, "G1": 1123.9, "TL1 in": 4988.4, "TL1 out": 4988.4},
    },
    (1, 1.0, _LLG): {
        "a": {"fault": 5080.2, "Ip": 10636.9, "Ib": 5080.2, "F1": 4387.1, "CT7": 712.6,
              "CT1": 1144.6, "G1": 1144.6, "TL1 in": 5080.1, "TL1 out": 5080.5},
        "b": {"fault": 5148.4, "F1": 4580.3, "CT7": 591.4, "CT1": 2248.2, "G1": 2248.2,
              "TL1 in": 5149.5, "TL1 out": 5142.2},
        "c": {"fault": 0, "F1": 169.5, "CT7": 171.2, "CT1": 1160.3, "G1": 1160.3,
              "TL1 in": 2.282, "TL1 out": 13.80},
    },
    (2, 1.0, _3PH): {
        "a": {"fault": 9801.5, "Ip": 20989.3, "Ib": 9759.8, "F1": 8653.7, "CT7": 1148.3,
              "CT1": 3825.5, "G1": 3825.5, "TL1 in": 9801.5, "TL1 out": 9801.5},
    },
    (2, 1.0, _LG): {
        "a": {"fault": 5547.4, "Ip": 11879.4, "Ib": 5547.4, "F1": 4524.6, "CT7": 1048.7,
              "CT1": 1250.0, "G1": 1250.0, "TL1 in": 5558.3, "TL1 out": 5508.7},
    },
    (2, 0.3, _3PH): {
        "a": {"fault": 19223.2, "Ip": 43533.7, "Ib": 19035.8, "F1": 16972.0,
              "CT7": 2252.1, "CT1": 7502.8, "G1": 7502.8, "TL1 in": 19223.2,
              "TL1 out": 0},
    },
    (2, 0.3, _LG): {
        "a": {"fault": 11036.1, "Ip": 24992.8, "Ib": 11036.1, "F1": 9001.3,
              "CT7": 2071.9, "CT1": 2486.7, "G1": 2486.7, "TL1 in": 11042.6,
              "TL1 out": 27.46},
    },
}  # fmt: skip

# T1 replaced by another connection: (connection, faulted bus, fault type).
CONNECTIONS = {
    "D-Y": {"connection": "D-Y", "neutral": 0j, "to_neutral": 0.05 + 0.05j},
    "D-Y +30": {"connection": "D-Y", "neutral": 0j, "to_neutral": 0.05 + 0.05j, "clock": 11},
    "Y-Y": {"connection": "Y-Y", "to_neutral": 0.05 + 0.05j},
    "D-D": {"connection": "D-D", "neutral": 0j, "zero": 0j},
}
CONNECTION_READINGS = {
    ("D-Y", B3, _3PH): {
        "a": {"fault": 32652.6, "Ip": 80775.9, "Ib": 32062.9, "F1": 28724.3, "CT7": 3930.0,
              "CT1": 13092.8, "G1": 12593.7, "motor": 500.7, "neutral": 0},
    },
    ("D-Y", B3, _LG): {
        "a": {"fault": 14962.2, "Ip": 37013.3, "Ib": 14962.2, "F1": 13762.1, "CT7": 1200.5,
              "CT1": 3463.1, "G1": 3331.1, "motor": 132.5, "neutral": 0},
        "b": {"fault": 0, "F1": 600.6, "CT7": 600.6, "CT1": 3464.2, "G1": 3332.2, "motor": 132.4, "neutral": 0},
    },
    ("D-Y", B3, _LLG): {
        "b": {"fault": 28675.5, "Ip": 71015.3, "Ib": 28707.0, "F1": 25304.4, "CT7": 3408.9,
              "CT1": 13092.5, "G1": 12593.4, "motor": 500.7, "neutral": 0},
    },
    ("D-Y", B1, _3PH): {
        "a": {"fault": 50672.6, "Ip": 128320.0, "Ib": 37953.9, "F1": 5300.2, "CT7": 5300.2,
              "CT1": 17673.4, "G1": 31775.3, "motor": 1263.2, "neutral": 0},
    },
    ("D-Y", B1, _LG): {
        "a": {"fault": 27813.1, "Ip": 70431.4, "Ib": 27813.1, "F1": 1679.1, "CT7": 1679.1,
              "CT1": 14020.9, "G1": 13344.4, "motor": 462.2, "neutral": 5648.1},
        "b": {"fault": 0, "F1": 0.9949, "CT7": 0.9949, "CT1": 4428.9, "G1": 4206.4, "motor": 230.9, "neutral": 5648.1},
        "c": {"fault": 0, "F1": 1680.1, "CT7": 1680.1, "CT1": 4423.3, "G1": 4200.5, "motor": 231.3, "neutral": 5648.1},
    },
    ("D-Y", B1, _LL): {
        "a": {"fault": 43884.0, "Ip": 111130.0, "Ib": 43884.0, "F1": 5300.2, "CT7": 5300.2,
              "CT1": 15310.2, "G1": 27512.9, "motor": 1094.3, "neutral": 0},
    },
    ("D-Y", B1, _LLG): {
        "a": {"fault": 49199.5, "Ip": 124590.0, "Ib": 49199.5, "F1": 5300.2, "CT7": 5300.2,
              "CT1": 18576.8, "G1": 29623.8, "motor": 1135.0, "neutral": 3747.4},
    },
    ("D-Y +30", B1, _LG): {
        "a": {"fault": 27813.1, "Ip": 70431.4, "Ib": 27813.1, "F1": 1680.1, "CT7": 1680.1,
              "CT1": 14020.9, "G1": 13344.4, "motor": 462.2, "neutral": 5648.1},
        "c": {"fault": 0, "F1": 0.9949, "CT7": 0.9949, "CT1": 4423.3, "G1": 4200.5, "motor": 231.3, "neutral": 5648.1},
    },
    ("D-Y +30", B1, _LL): {
        "a": {"fault": 43884.0, "Ip": 111130.0, "Ib": 43884.0, "F1": 2652.4, "CT7": 2652.4,
              "CT1": 15310.2, "G1": 27512.9, "motor": 1094.3, "neutral": 0},
    },
    ("Y-Y", B1, _3PH): {
        "a": {"fault": 50671.3, "Ip": 128320.0, "Ib": 37952.6, "F1": 5299.8, "CT7": 5299.8,
              "CT1": 17672.1, "G1": 31775.3, "motor": 1263.2, "neutral": 0},
    },
    ("Y-Y", B1, _LG): {
        "a": {"fault": 19299.0, "Ip": 48872.4, "Ib": 19299.0, "F1": 2669.1, "CT7": 2669.1,
              "CT1": 8903.2, "G1": 10110.5, "motor": 320.8, "neutral": 6557.7},
    },
    ("Y-Y", B1, _LLG): {
        "a": {"fault": 47367.9, "Ip": 119950.0, "Ib": 47367.9, "F1": 5073.8, "CT7": 5073.8,
              "CT1": 16918.6, "G1": 29344.9, "motor": 1122.0, "neutral": 3918.0},
        "b": {"fault": 40918.6, "Ip": 119950.0, "Ib": 47367.9, "F1": 4287.5, "CT7": 4287.5,
              "CT1": 14297.6, "G1": 25797.2, "motor": 1067.5, "neutral": 3918.0},
    },
    ("Y-Y", B3, _LG): {
        "a": {"fault": 15568.3, "Ip": 38512.8, "Ib": 15568.3, "F1": 14025.4, "CT7": 1567.9,
              "CT1": 5218.1, "G1": 5060.1, "motor": 159.1, "neutral": 4195.4},
        "b": {"fault": 0, "F1": 454.5, "CT7": 454.5, "CT1": 1519.5, "G1": 1466.1, "motor": 79.5, "neutral": 4195.4},
    },
    ("Y-Y", B3, _LL): {
        "a": {"fault": 28277.8, "Ip": 69953.3, "Ib": 28277.8, "F1": 24876.5, "CT7": 3402.7,
              "CT1": 11336.0, "G1": 10903.7, "motor": 433.7, "neutral": 0},
    },
    ("Y-Y", B3, _LLG): {
        "a": {"fault": 29024.2, "Ip": 71799.8, "Ib": 29024.2, "F1": 25382.4, "CT7": 3646.0,
              "CT1": 12146.9, "G1": 11714.3, "motor": 436.0, "neutral": 2753.2},
    },
    ("D-D", B3, _3PH): {
        "a": {"fault": 32652.9, "Ip": 80776.6, "Ib": 32063.1, "F1": 28724.3, "CT7": 3930.4,
              "CT1": 13093.8, "G1": 12594.7, "motor": 500.7, "neutral": 0},
    },
    ("D-D", B3, _LG): {
        "a": {"fault": 14962.2, "Ip": 37013.4, "Ib": 14962.2, "F1": 13762.1, "CT7": 1200.6,
              "CT1": 3999.8, "G1": 3847.3, "motor": 153.0, "neutral": 0},
        "b": {"fault": 0, "F1": 600.6, "CT7": 600.6, "CT1": 2000.9, "G1": 1924.7, "motor": 76.41, "neutral": 0},
    },
    ("D-D", B3, _LLG): {
        "a": {"fault": 28707.3, "Ip": 71015.8, "Ib": 28707.3, "F1": 25312.1, "CT7": 3409.4,
              "CT1": 11358.3, "G1": 10925.1, "motor": 434.5, "neutral": 0},
    },
    ("D-D", B1, _LG): {
        "a": {"fault": 7868.7, "Ip": 19926.0, "Ib": 7868.7, "F1": 548.7, "CT7": 548.7,
              "CT1": 1829.7, "G1": 5911.5, "motor": 130.8, "neutral": 7868.7},
    },
    ("D-D", B1, _LL): {
        "a": {"fault": 43885.7, "Ip": 111130.0, "Ib": 43885.7, "F1": 4591.9, "CT7": 4591.9,
              "CT1": 15311.9, "G1": 27512.9, "motor": 1094.3, "neutral": 0},
    },
    ("D-D", B1, _LLG): {
        "a": {"fault": 45630.8, "Ip": 115550.0, "Ib": 45630.8, "F1": 4652.5, "CT7": 4652.5,
              "CT1": 15513.7, "G1": 29066.3, "motor": 1108.8, "neutral": 4115.8},
    },
}  # fmt: skip


# The D-D transformer, with the synchronous motor instead of the induction motor:
# (impedance correction, faulted bus, fault type). "motor" is the synchronous one.
SYNCHRONOUS_MOTOR = IecSynchronousMotor(
    B1,
    nominal_voltage=6300,
    nominal_power=3e6,
    resistance=0.03,
    subtransient_reactance=2.0,
    quadrature_subtransient_reactance=2.6,
    system_voltage=6000,
)
SYNCHRONOUS_READINGS = {
    (True, B1, _3PH): {
        "a": {"fault": 51395.3, "Ip": 1.3015e5, "Ib": 38711.9, "F1": 5300.7, "CT7": 5300.7,
              "CT1": 17675.4, "G1": 31775.3, "motor": 1983.4, "neutral": 0},
    },
    (True, B1, _LL): {
        "a": {"fault": 44397.6, "Ip": 1.1243e5, "Ib": 44397.6, "F1": 4592.0, "CT7": 4592.0,
              "CT1": 15312.2, "G1": 27513.5, "motor": 1608.2, "neutral": 0},
    },
    (True, B1, _LG): {
        "a": {"fault": 7875.9, "Ip": 19943.9, "Ib": 7875.9, "F1": 542.9, "CT7": 542.9,
              "CT1": 1810.3, "G1": 5879.1, "motor": 189.9, "neutral": 7875.9},
    },
    (True, B1, _LLG): {
        "a": {"fault": 46151.9, "Ip": 1.1687e5, "Ib": 46151.9, "F1": 4652.1, "CT7": 4652.1,
              "CT1": 15512.3, "G1": 29066.3, "motor": 1631.2, "neutral": 4127.1},
        "c": {"fault": 0, "F1": 138.1, "CT7": 138.1, "CT1": 460.4, "G1": 573.2,
              "motor": 158.0, "neutral": 4127.1},
    },
    (True, B3, _3PH): {
        "a": {"fault": 32686.7, "Ip": 80856.0, "Ib": 32125.1, "F1": 28724.3, "CT7": 3964.3,
              "CT1": 13206.9, "G1": 12430.9, "motor": 775.9, "neutral": 0},
    },
    (True, B3, _LL): {
        "a": {"fault": 28302.3, "Ip": 70010.5, "Ib": 28302.3, "F1": 24876.4, "CT7": 3427.6,
              "CT1": 11418.9, "G1": 10788.8, "motor": 630.6, "neutral": 0},
    },
    (True, B3, _LG): {
        "a": {"fault": 14966.1, "Ip": 37021.1, "Ib": 14966.1, "F1": 13758.2, "CT7": 1208.4,
              "CT1": 4025.9, "G1": 3804.0, "motor": 221.9, "neutral": 0},
    },
    (True, B3, _LLG): {
        "a": {"fault": 28732.4, "Ip": 71074.4, "Ib": 28732.4, "F1": 25311.6, "CT7": 3434.5,
              "CT1": 11442.0, "G1": 10805.2, "motor": 637.3, "neutral": 0},
        "c": {"fault": 0, "F1": 397.2, "CT7": 397.2, "CT1": 1323.3, "G1": 1202.4,
              "motor": 120.9, "neutral": 0},
    },
    (False, B3, _3PH): {
        "a": {"fault": 32735.9, "Ip": 80969.7, "Ib": 32203.5, "F1": 28724.2, "CT7": 4013.2,
              "CT1": 13370.2, "G1": 12673.2, "motor": 697.1, "neutral": 0},
    },
    (False, B1, _3PH): {
        "a": {"fault": 53771.5, "Ip": 1.3628e5, "Ib": 40038.4, "F1": 5179.2, "CT7": 5179.2,
              "CT1": 17270.3, "G1": 34635.3, "motor": 1905.0, "neutral": 0},
    },
    (False, B1, _LLG): {
        "a": {"fault": 48223.8, "Ip": 1.2222e5, "Ib": 48223.8, "F1": 4541.8, "CT7": 4541.8,
              "CT1": 15144.9, "G1": 31570.6, "motor": 1565.3, "neutral": 4136.2},
    },
}  # fmt: skip


# A three-winding transformer between B3, B1 and a tertiary bus with a motor of its
# own: (connection, impedance correction, faulted bus, fault type). "CT7", "CT1" and
# "I3" are its three currents, "motor" is MS1 on B1.
TERTIARY_MOTOR = IecSynchronousMotor(
    TERTIARY,
    nominal_voltage=10000,
    nominal_power=4e6,
    resistance=0.05,
    subtransient_reactance=5.0,
    quadrature_subtransient_reactance=6.0,
    system_voltage=10000,
)
THREE_WINDING = IecThreeWindingTransformer(
    buses=(B3, B1, TERTIARY),
    voltages=(20000, 6000, 10000),
    reactances=(2.0, 3.0, 0.2),
    resistances=(0.1, 0.012, 0.03),
    nominal_power=25e6,
    zero_ratios=(0.8, 0.9, 0.85),
    neutrals=(0.5 + 0.5j, 0.05 + 0.05j, 0.1 + 0.2j),
)
_DELTA = {"connection": "Y-Y-D", "neutrals": (0.5 + 0.5j, 0.05 + 0.05j, 0j)}
THREE_WINDINGS = {
    "Y-Y-Y": THREE_WINDING,
    "Y-Y-D": replace(THREE_WINDING, **_DELTA),
    "Y-Y-D +30": replace(THREE_WINDING, **_DELTA, clock=11),
}
THREE_WINDING_READINGS = {
    ("Y-Y-Y", True, B1, _3PH): {
        "a": {"fault": 52305.6, "Ip": 1.3142e5, "Ib": 39496.7, "F1": 5172.0,
              "CT7": 5172.0, "CT1": 18597.0, "G1": 31775.3, "motor": 1983.4, "neutral": 0},
    },
    ("Y-Y-Y", True, B1, _LG): {
        "a": {"fault": 19439.8, "Ip": 48841.8, "Ib": 19439.8, "F1": 2624.4, "CT7": 2624.4,
              "CT1": 9071.7, "G1": 9942.2, "motor": 460.8, "neutral": 6585.8},
    },
    ("Y-Y-Y", True, B1, _LLG): {
        "a": {"fault": 48621.6, "Ip": 1.2216e5, "Ib": 48621.6, "F1": 4946.5,
              "CT7": 4946.5, "CT1": 17647.7, "G1": 29323.4, "motor": 1655.9,
              "neutral": 3935.0},
        "c": {"fault": 0, "F1": 470.0, "CT7": 470.0, "CT1": 1426.6, "G1": 1178.2,
              "motor": 250.9, "neutral": 3935.0},
    },
    ("Y-Y-Y", True, B3, _3PH): {
        "a": {"fault": 32901.7, "Ip": 81273.1, "Ib": 32358.4, "F1": 28724.3,
              "CT7": 4178.7, "CT1": 12745.1, "G1": 11996.3, "motor": 748.8, "neutral": 0},
    },
    ("Y-Y-Y", True, B3, _LG): {
        "a": {"fault": 15605.4, "Ip": 38548.1, "Ib": 15605.4, "F1": 13992.7,
              "CT7": 1637.6, "CT1": 5109.6, "G1": 4892.2, "motor": 222.2,
              "neutral": 4225.6},
    },
    ("Y-Y-Y", True, TERTIARY, _3PH): {
        "a": {"fault": 11450.1, "Ip": 28921.0, "Ib": 10737.3, "F1": 2749.0, "CT7": 2749.0,
              "CT1": 7769.2, "G1": 7312.7, "motor": 456.5, "neutral": 0},
    },
    ("Y-Y-Y", True, TERTIARY, _LG): {
        "a": {"fault": 6263.1, "Ip": 15819.5, "Ib": 6263.1, "F1": 1858.5, "CT7": 1858.5,
              "CT1": 3517.4, "G1": 3361.6, "motor": 156.7, "neutral": 2238.8},
    },
    ("Y-Y-Y", True, TERTIARY, _LLG): {
        "a": {"fault": 10705.0, "Ip": 27039.1, "Ib": 10705.0, "F1": 2634.5, "CT7": 2634.5,
              "CT1": 7275.4, "G1": 6892.0, "motor": 383.4, "I3": 9603.2, "neutral": 1533.1},
    },
    ("Y-Y-D", True, TERTIARY, _3PH): {
        "a": {"fault": 11450.1, "Ip": 28894.9, "Ib": 10737.3, "F1": 2749.0, "CT7": 2749.0,
              "CT1": 7769.2, "G1": 7312.7, "motor": 456.5, "I3": 10159.6, "neutral": 0},
    },
    ("Y-Y-D", True, TERTIARY, _LG): {
        "a": {"fault": 0, "Ip": 0.04808, "Ib": 0.019053, "F1": 1997.6, "CT7": 1997.6,
              "CT1": 1747.6, "G1": 1747.6, "motor": 0, "I3": 0, "neutral": 5242.8},
    },
    ("Y-Y-D", True, TERTIARY, _LLG): {
        "a": {"fault": 9861.3, "Ip": 24885.5, "Ib": 9861.3, "F1": 3489.7, "CT7": 3489.7,
              "CT1": 8613.9, "G1": 8186.6, "motor": 427.4, "I3": 8796.1, "neutral": 2635.9},
        "b": {"fault": 9861.3, "F1": 1037.3, "CT7": 1037.3, "CT1": 3026.0, "G1": 2812.1,
              "motor": 214.2, "I3": 8793.6, "neutral": 2635.9},
    },
    ("Y-Y-D", True, TERTIARY, _LL): {
        "a": {"fault": 9861.3, "Ip": 24885.5, "Ib": 9861.3, "F1": 2751.0, "CT7": 2751.0,
              "CT1": 7755.5, "G1": 7328.1, "motor": 427.4, "I3": 8796.1, "neutral": 0},
    },
    ("Y-Y-D", True, B1, _3PH): {
        "a": {"fault": 52305.6, "Ip": 1.3167e5, "Ib": 39496.7, "F1": 5172.0,
              "CT7": 5172.0, "CT1": 18597.0, "G1": 31775.3, "motor": 1983.4, "I3": 815.7,
              "neutral": 0},
    },
    ("Y-Y-D", True, B1, _LG): {
        "a": {"fault": 27896.8, "Ip": 70227.5, "Ib": 27896.8, "F1": 2398.7, "CT7": 2398.7,
              "CT1": 14188.1, "G1": 13061.4, "motor": 661.2, "I3": 241.8,
              "neutral": 5706.2},
    },
    ("Y-Y-D", True, B1, _LLG): {
        "a": {"fault": 50394.1, "Ip": 1.2686e5, "Ib": 50394.1, "F1": 4870.0,
              "CT7": 4870.0, "CT1": 19233.2, "G1": 29582.7, "motor": 1679.3, "I3": 443.6,
              "neutral": 3770.6},
    },
    ("Y-Y-D", True, B3, _3PH): {
        "a": {"fault": 32901.7, "Ip": 81313.7, "Ib": 32358.4, "F1": 28724.3,
              "CT7": 4178.7, "CT1": 12745.1, "G1": 11996.3, "motor": 748.8, "I3": 711.3,
              "neutral": 0},
    },
    ("Y-Y-D", True, B3, _LG): {
        "a": {"fault": 18669.1, "Ip": 46138.9, "Ib": 18669.1, "F1": 15327.0,
              "CT7": 3369.0, "CT1": 5051.1, "G1": 4786.4, "motor": 265.8, "I3": 223.9,
              "neutral": 1434.0},
    },
    ("Y-Y-D", False, B3, _LG): {
        "a": {"fault": 18569.5, "Ip": 45878.4, "Ib": 18569.5, "F1": 15281.8,
              "CT7": 3312.0, "CT1": 5080.3, "G1": 4843.9, "motor": 237.3, "I3": 199.1,
              "neutral": 1418.9},
    },
    ("Y-Y-D +30", True, TERTIARY, _LLG): {
        "a": {"fault": 9861.3, "Ip": 24885.5, "Ib": 9861.3, "F1": 2164.0, "CT7": 2164.0,
              "CT1": 4737.6, "G1": 4522.5, "motor": 215.7, "I3": 8796.1, "neutral": 2635.9},
    },
}  # fmt: skip


def solve_three_winding(
    connection: str, correction: bool, bus: int, fault_type: str
) -> ElplekIecFault:
    return solve_elplek_iec_fault(
        fault_bus_id=bus,
        system_voltage=10000 if bus == TERTIARY else SYSTEM_VOLTAGE[bus],
        fault_type=fault_type,
        feeders=[FEEDER],
        generators=[GENERATOR],
        synchronous_motors=[SYNCHRONOUS_MOTOR, TERTIARY_MOTOR],
        three_winding_transformers=[THREE_WINDINGS[connection]],
        load_buses=[B3],
        impedance_correction=correction,
    )


# The same network at low voltage, T14 with 400 V or 1000 V on B1 and 100 V on the
# tertiary: (connection, voltage of B1, power of G1, rated voltage of an induction
# motor in place of MS1, impedance correction, faulted bus, fault type). "MS2" is
# the motor on the tertiary.
LOW_VOLTAGE_READINGS = {
    ("Y-Y-D +30", 400, 5e5, None, True, B1, _3PH): {
        "a": {"fault": 27978.1, "Ip": 62853.9, "Ib": 27608.5, "F1": 506.2, "CT7": 506.2,
              "CT1": 25320.3, "G1": 2532.0, "motor": 158.8, "I3": 14.09, "MS2": 14.09,
              "neutral": 0},
    },
    ("Y-Y-D +30", 400, 5e5, None, True, B1, _LL): {
        "a": {"fault": 24220.4, "Ip": 54412.0, "Ib": 24220.4, "F1": 438.4, "CT7": 438.4,
              "CT1": 21927.1, "G1": 2194.3, "motor": 128.8, "I3": 13.45, "MS2": 13.45,
              "neutral": 0},
    },
    ("Y-Y-D +30", 400, 5e5, None, True, B1, _LG): {
        "a": {"fault": 3615.1, "Ip": 8121.4, "Ib": 3615.1, "F1": 50.44, "CT7": 50.44,
              "CT1": 3226.6, "G1": 376.0, "motor": 12.79, "I3": 1.003, "MS2": 1.003,
              "neutral": 496.5},
        "c": {"fault": 0, "F1": 15.48, "CT7": 15.48, "CT1": 75.35, "G1": 77.98,
              "motor": 6.467, "I3": 1.005, "MS2": 1.005, "neutral": 496.5},
    },
    ("Y-Y-Y", 400, 5e5, None, True, B1, _LLG): {
        "a": {"fault": 24782.7, "Ip": 55254.1, "Ib": 24782.7, "F1": 447.7, "CT7": 447.7,
              "CT1": 22395.1, "G1": 2287.5, "motor": 130.0, "I3": 11.77, "MS2": 11.77,
              "neutral": 262.1},
        "c": {"fault": 0, "F1": 0.801, "CT7": 0.801, "CT1": 40.06, "G1": 39.71,
              "motor": 13.18, "I3": 0.9004, "MS2": 0.9004, "neutral": 262.1},
    },
    ("Y-Y-D +30", 400, 5e5, None, True, B3, _3PH): {
        "a": {"fault": 28775.5, "Ip": 71045.4, "Ib": 28769.8, "F1": 28724.3, "CT7": 51.39,
              "CT1": 2554.8, "G1": 2404.1, "motor": 150.7, "I3": 15.11, "MS2": 15.11,
              "neutral": 0},
    },
    ("Y-Y-D +30", 400, 5e5, None, True, TERTIARY, _3PH): {
        "a": {"fault": 79876.9, "Ip": 1.5257e5, "Ib": 79756.4, "F1": 364.9, "CT7": 364.9,
              "CT1": 1717.3, "G1": 1616.0, "motor": 101.3, "I3": 79862.7, "MS2": 15.01,
              "neutral": 0},
    },
    ("Y-Y-D +30", 400, 5e5, None, True, TERTIARY, _LL): {
        "a": {"fault": 69160.9, "Ip": 1.3210e5, "Ib": 69160.9, "F1": 182.5, "CT7": 182.5,
              "CT1": 857.3, "G1": 809.7, "motor": 47.9, "I3": 69149.3, "MS2": 12.42,
              "neutral": 0},
    },
    ("Y-Y-D +30", 400, 5e5, None, False, B1, _3PH): {
        "a": {"fault": 26687.9, "Ip": 59880.1, "Ib": 26449.8, "F1": 487.7, "CT7": 487.7,
              "CT1": 24391.8, "G1": 2204.1, "motor": 121.2, "I3": 10.99, "MS2": 10.99,
              "neutral": 0},
    },
    ("Y-Y-D +30", 1000, 5e5, None, True, B1, _3PH): {
        "a": {"fault": 15963.7, "Ip": 39968.7, "Ib": 13806.2, "F1": 512.3, "CT7": 512.3,
              "CT1": 10249.0, "G1": 5420.9, "motor": 306.0, "I3": 14.26, "MS2": 14.26,
              "neutral": 0},
    },
    ("Y-Y-D +30", 1000, 5e5, None, True, B1, _LG): {
        "a": {"fault": 6970.8, "Ip": 17453.0, "Ib": 6970.8, "F1": 181.8, "CT7": 181.8,
              "CT1": 4982.4, "G1": 1905.3, "motor": 83.36, "I3": 3.434, "MS2": 3.434,
              "neutral": 1017.8},
    },
    ("Y-Y-D +30", 1000, 1e8, None, True, B1, _3PH): {
        "a": {"fault": 50411.0, "Ip": 1.3109e5, "Ib": 50302.1, "F1": 512.3, "CT7": 512.3,
              "CT1": 10249.0, "G1": 39883.1, "motor": 306.0, "I3": 14.26, "MS2": 14.26,
              "neutral": 0},
    },
    ("Y-Y-D +30", 1000, 5e5, 1000, True, B1, _3PH): {
        "a": {"fault": 15847.3, "Ip": 39638.7, "Ib": 13681.8, "F1": 512.3, "CT7": 512.3,
              "CT1": 10249.0, "G1": 5420.9, "motor": 199.4, "I3": 14.26, "MS2": 14.26,
              "neutral": 0},
    },
    ("Y-Y-D +30", 1000, 5e5, 1001, True, B1, _3PH): {
        "a": {"fault": 15856.7, "Ip": 39689.4, "Ib": 13645.7, "F1": 512.3, "CT7": 512.3,
              "CT1": 10249.0, "G1": 5420.9, "motor": 199.0, "I3": 14.26, "MS2": 14.26,
              "neutral": 0},
    },
}  # fmt: skip


def solve_low_voltage(
    connection: str,
    voltage: float,
    generator_power: float,
    induction_voltage: float | None,
    correction: bool,
    bus: int,
    fault_type: str,
) -> ElplekIecFault:
    transformer = replace(
        THREE_WINDINGS[connection],
        voltages=(20000, voltage, 100),
        reactances=(24.0, 30.0, 0.004 if voltage == 400 else 0.025),
        resistances=(2.0, 0.001, 0.0002),
        nominal_power=1e6,
    )
    generator = replace(GENERATOR, nominal_voltage=voltage, nominal_power=generator_power)
    tertiary = replace(
        TERTIARY_MOTOR, nominal_voltage=100, nominal_power=1000, system_voltage=100
    )
    synchronous, induction = [tertiary], []
    if induction_voltage is None:
        synchronous.insert(
            0,
            replace(
                SYNCHRONOUS_MOTOR,
                nominal_voltage=voltage,
                nominal_power=5e4,
                system_voltage=voltage,
            ),
        )
    else:
        induction.append(replace(MOTOR, nominal_voltage=induction_voltage, nominal_power=5e4))
    return solve_elplek_iec_fault(
        fault_bus_id=bus,
        system_voltage={B3: 20000, B1: voltage, TERTIARY: 100}[bus],
        fault_type=fault_type,
        feeders=[FEEDER],
        generators=[generator],
        motors=induction,
        synchronous_motors=synchronous,
        three_winding_transformers=[transformer],
        load_buses=[B3],
        impedance_correction=correction,
    )


# (connection, parallel generators, parallel transformers, no-load current of each,
# power station, faulted bus, fault type) -> phase -> values read. VAn 25 MVA.
PARALLEL_READINGS = {
    ("Y-D", 2, 1, 1, False, B1, _3PH): {
        "a": {"fault": 82437.4, "Ip": 209830, "Ib": 57646.5, "F1": 5299.7, "CT7": 5299.7,
              "CT1": 17672.0, "G1": 63550.5, "motor": 1263.2, "neutral": 0},
    },
    ("Y-D", 2, 1, 1, False, B1, _LG): {
        "a": {"fault": 15533.7, "Ip": 39538.9, "Ib": 15533.7, "F1": 576.3, "CT7": 576.3,
              "CT1": 2220.0, "G1": 13160.5, "motor": 158.7, "neutral": 15533.7},
    },
    ("Y-D", 2, 1, 1, False, B3, _3PH): {
        "a": {"fault": 33598.9, "Ip": 83079.0, "Ib": 33140.9, "F1": 28724.3, "CT7": 4875.5,
              "CT1": 16245.2, "G1": 15929.5, "motor": 316.6, "neutral": 0},
    },
    ("Y-D", 2, 3, 1, False, B3, _3PH): {
        "a": {"fault": 38231.5, "Ip": 94844.2, "Ib": 36463.5, "F1": 28724.3, "CT7": 9512.7,
              "CT1": 31700.9, "G1": 31085.0, "motor": 617.9, "neutral": 0},
    },
    ("Y-D", 2, 3, 1, False, B3, _LG): {
        "a": {"fault": 27512.7, "Ip": 68253.0, "Ib": 27512.7, "F1": 17476.5, "CT7": 10088.2,
              "CT1": 13168.6, "G1": 12912.6, "motor": 256.8, "neutral": 0},
        "b": {"fault": 0, "F1": 3367.9, "CT7": 3367.9, "CT1": 13173.1, "G1": 12917.2,
              "motor": 256.6, "neutral": 0},
    },
    ("Y-D", 2, 3, 1, False, B1, _3PH): {
        "a": {"fault": 102360, "Ip": 258990, "Ib": 77568.2, "F1": 11285.0, "CT7": 11285.0,
              "CT1": 37624.4, "G1": 63550.5, "motor": 1263.2, "neutral": 0},
    },
    ("Y-D", 2, 3, 1, False, B1, _LG): {
        "a": {"fault": 15746.3, "Ip": 39842.1, "Ib": 15746.3, "F1": 1002.0, "CT7": 1002.0,
              "CT1": 3858.6, "G1": 11764.8, "motor": 129.6, "neutral": 15746.3},
    },
    ("Y-D", 2, 3, 50, False, B3, _3PH): {
        "a": {"fault": 38322.6, "Ip": 95075.0, "Ib": 36565.5, "F1": 28724.2, "CT7": 9603.7,
              "CT1": 31602.9, "G1": 30988.9, "motor": 616.0, "neutral": 0},
    },
    ("Y-D", 2, 3, 50, False, B3, _LG): {
        "a": {"fault": 27552.1, "Ip": 68354.3, "Ib": 27552.1, "F1": 17466.6, "CT7": 10137.8,
              "CT1": 13115.5, "G1": 12860.5, "motor": 255.8, "neutral": 0},
    },
    ("Y-D", 2, 3, 1, True, B3, _3PH): {
        "a": {"fault": 38093.1, "Ip": 94470.1, "Ib": 36437.0, "F1": 28724.2, "CT7": 9373.9,
              "CT1": 31238.4, "G1": 31238.4, "neutral": 0},
    },
    ("Y-D", 2, 3, 1, True, B3, _LG): {
        "a": {"fault": 27236.6, "Ip": 67546.2, "Ib": 27236.6, "F1": 17412.3, "CT7": 9874.6,
              "CT1": 12894.5, "G1": 12894.5, "neutral": 0},
    },
    ("Y-D", 2, 3, 1, True, B1, _3PH): {
        "a": {"fault": 101550, "Ip": 256840, "Ib": 77403.9, "F1": 11420.3, "CT7": 11420.3,
              "CT1": 38075.2, "G1": 63550.5, "neutral": 0},
    },
    ("Y-Y", 2, 3, 1, False, B1, _3PH): {
        "a": {"fault": 102360, "Ip": 259010, "Ib": 77574.0, "F1": 11286.8, "CT7": 11286.8,
              "CT1": 37630.3, "G1": 63550.5, "motor": 1263.2, "neutral": 0},
    },
    ("Y-Y", 2, 3, 1, False, B1, _LG): {
        "a": {"fault": 38286.1, "Ip": 96872.9, "Ib": 38286.1, "F1": 5500.1, "CT7": 5500.1,
              "CT1": 18341.3, "G1": 19749.8, "motor": 315.0, "neutral": 13005.4},
    },
    ("Y-Y", 2, 3, 1, False, B3, _LG): {
        "a": {"fault": 17112.8, "Ip": 42453.0, "Ib": 17112.8, "F1": 13593.5, "CT7": 3576.1,
              "CT1": 11911.6, "G1": 11728.4, "motor": 184.4, "neutral": 9481.1},
    },
    ("D-Y", 2, 3, 1, False, B3, _3PH): {
        "a": {"fault": 38234.6, "Ip": 94851.5, "Ib": 36465.4, "F1": 28724.3, "CT7": 9515.8,
              "CT1": 31711.3, "G1": 31095.2, "motor": 618.1, "neutral": 0},
    },
    ("D-Y", 2, 3, 1, False, B1, _LG): {
        "a": {"fault": 68014.0, "Ip": 172090, "Ib": 68014.0, "F1": 4329.1, "CT7": 4329.1,
              "CT1": 36345.0, "G1": 31121.7, "motor": 559.5, "neutral": 9976.1},
    },
    ("D-Y", 2, 3, 50, False, B1, _LG): {
        "a": {"fault": 68111.8, "Ip": 172360, "Ib": 68111.8, "F1": 4310.6, "CT7": 4310.6,
              "CT1": 36469.5, "G1": 31095.7, "motor": 558.9, "neutral": 9984.4},
    },
    ("D-D", 2, 3, 1, False, B1, _3PH): {
        "a": {"fault": 102370, "Ip": 259010, "Ib": 77576.9, "F1": 11287.7, "CT7": 11287.7,
              "CT1": 37633.3, "G1": 63550.5, "motor": 1263.3, "neutral": 0},
    },
    ("D-D", 2, 3, 50, False, B1, _3PH): {
        "a": {"fault": 102630, "Ip": 259740, "Ib": 77836.0, "F1": 11252.9, "CT7": 11252.9,
              "CT1": 37891.3, "G1": 63550.5, "neutral": 0},
    },
}  # fmt: skip


# An autotransformer AT1 in place of T1, G1 two units: (tertiary, faulted bus, fault
# type) -> phase -> values read. "CT1" and "I3" are its secondary and tertiary current.
AUTOTRANSFORMER = IecAutotransformer(
    buses=(B3, B1, TERTIARY),
    voltages=(20000, 6000, 10000),
    impedances=(0.2 + 2j, 0.03 + 0.3j, 0.1 + 1j),
    neutral=0.5 + 0.5j,
)
AUTOTRANSFORMER_READINGS = {
    ("D", B1, _3PH): {
        "a": {"fault": 243680, "Ip": 626570, "Ib": 160130, "F1": 7239.7, "CT7": 7239.7,
              "CT1": 27710.2, "G1": 211840, "motor": 4210.8, "I3": 2155.3,
              "MS2": 2155.3, "neutral": 0},
    },
    ("D", B1, _LG): {
        "a": {"fault": 65713.5, "Ip": 168970, "Ib": 65713.5, "F1": 3908.4,
              "CT7": 3908.4, "CT1": 11180, "G1": 54124.4, "motor": 757.3, "I3": 320,
              "MS2": 320, "neutral": 48669.6},
        "b": {"fault": 0, "F1": 2564.9, "CT7": 2564.9, "CT1": 4592.5, "G1": 4334.3,
              "motor": 378.2, "I3": 321.1, "MS2": 321.1, "neutral": 48669.6},
        "c": {"fault": 0, "F1": 2570, "CT7": 2570, "CT1": 4573.3, "G1": 4313.8,
              "motor": 379.2, "I3": 17.53, "MS2": 17.53, "neutral": 48669.6},
    },
    ("D", B1, _LL): {
        "a": {"fault": 210950, "Ip": 542420, "Ib": 210950, "F1": 6292.2, "CT7": 6292.2,
              "CT1": 23920.1, "G1": 183440, "motor": 3648.3, "I3": 1026.4,
              "MS2": 1026.4, "neutral": 0},
    },
    ("D", B1, _LLG): {
        "a": {"fault": 224690, "Ip": 577750, "Ib": 224690, "F1": 6586, "CT7": 6586,
              "CT1": 25866.1, "G1": 195130, "motor": 3726.1, "I3": 1099.3,
              "MS2": 1099.3, "neutral": 26932.6},
        "b": {"fault": 197940, "Ip": 577750, "Ib": 224690, "F1": 6457.8, "CT7": 6457.8,
              "CT1": 22631.9, "G1": 172160, "motor": 3568.6, "I3": 2060.8,
              "MS2": 2060.8, "neutral": 26932.6},
        "c": {"fault": 0, "F1": 1445.7, "CT7": 1445.7, "CT1": 2453.8, "G1": 2312.6,
              "motor": 210.8, "I3": 981.6, "MS2": 981.6, "neutral": 26932.6},
    },
    ("D", B3, _3PH): {
        "a": {"fault": 30967.9, "Ip": 76657.1, "Ib": 30889.3, "F1": 28724.2,
              "CT7": 2243.8, "CT1": 7356.9, "G1": 7214, "motor": 143.4, "I3": 73.4,
              "MS2": 73.4, "neutral": 0},
    },
    ("D", B3, _LG): {
        "a": {"fault": 21023.2, "Ip": 52040.1, "Ib": 21023.2, "F1": 16927.8,
              "CT7": 4107.6, "CT1": 5282.3, "G1": 5217.6, "motor": 64.92, "I3": 27.43,
              "MS2": 27.43, "neutral": 5854.4},
        "b": {"fault": 0, "F1": 2592.1, "CT7": 2592.1, "CT1": 286, "G1": 318.3,
              "motor": 32.42, "I3": 27.53, "MS2": 27.53, "neutral": 5854.4},
        "c": {"fault": 0, "F1": 2592.4, "CT7": 2592.4, "CT1": 286.2, "G1": 318.7,
              "motor": 32.5, "I3": 1.503, "MS2": 1.503, "neutral": 5854.4},
    },
    ("D", B3, _LLG): {
        "a": {"fault": 28443.2, "Ip": 70407.4, "Ib": 28443.2, "F1": 25574.1,
              "CT7": 3426.2, "CT1": 6839.3, "G1": 6719.1, "motor": 125.6, "I3": 38.15,
              "MS2": 38.15, "neutral": 4428.6},
        "b": {"fault": 27493.5, "Ip": 70407.4, "Ib": 28443.2, "F1": 25349.5,
              "CT7": 2940.8, "CT1": 6581.6, "G1": 6458.9, "motor": 124, "I3": 70.65,
              "MS2": 70.65, "neutral": 4428.6},
        "c": {"fault": 0, "F1": 1960.1, "CT7": 1960.1, "CT1": 219.2, "G1": 243.7,
              "motor": 24.51, "I3": 37.3, "MS2": 37.3, "neutral": 4428.6},
    },
    ("D", TERTIARY, _3PH): {
        "a": {"fault": 152910, "Ip": 392320, "Ib": 140430, "F1": 36926, "CT7": 36926,
              "CT1": 129620, "G1": 127100, "motor": 2526.5, "I3": 151620, "MS2": 1293.2,
              "neutral": 0},
    },
    ("D", TERTIARY, _LG): {
        "a": {"fault": 229280, "Ip": 588250, "Ib": 229280, "F1": 31976.7,
              "CT7": 31976.7, "CT1": 112260, "G1": 110080, "motor": 2187.1,
              "I3": 228040, "MS2": 1234.3, "neutral": 0},
    },
    ("Y", B1, _3PH): {
        "a": {"fault": 411220, "Ip": 1061500, "Ib": 325150, "F1": 56986.3,
              "CT7": 56986.3, "CT1": 195440, "G1": 211840, "motor": 4210.8, "I3": 3303,
              "MS2": 3303, "neutral": 0},
    },
    ("Y", B1, _LG): {
        "a": {"fault": 78605.8, "Ip": 202900, "Ib": 78605.8, "F1": 10080.6,
              "CT7": 10080.6, "CT1": 34273.7, "G1": 43849.9, "motor": 537.8,
              "I3": 403.1, "MS2": 403.1, "neutral": 50861.6},
        "b": {"fault": 0, "F1": 1176.7, "CT7": 1176.7, "CT1": 4168, "G1": 4372.3,
              "motor": 268.6, "I3": 203.2, "MS2": 203.2, "neutral": 50861.6},
        "c": {"fault": 0, "F1": 1165.3, "CT7": 1165.3, "CT1": 4093.5, "G1": 4303,
              "motor": 269.3, "I3": 201.1, "MS2": 201.1, "neutral": 50861.6},
    },
    ("Y", B1, _LL): {
        "a": {"fault": 355310, "Ip": 917150, "Ib": 355310, "F1": 49172.1,
              "CT7": 49172.1, "CT1": 168430, "G1": 183440, "motor": 3648.2,
              "I3": 2729.2, "MS2": 2729.2, "neutral": 0},
    },
    ("Y", B1, _LLG): {
        "a": {"fault": 371440, "Ip": 958780, "Ib": 371440, "F1": 50781.9,
              "CT7": 50781.9, "CT1": 173880, "G1": 194070, "motor": 3702.6,
              "I3": 2773.9, "MS2": 2773.9, "neutral": 27283.3},
    },
    ("Y", B3, _3PH): {
        "a": {"fault": 39951.2, "Ip": 99915.4, "Ib": 37321.4, "F1": 28724.3,
              "CT7": 11233.2, "CT1": 35005.6, "G1": 34325.5, "motor": 682.3,
              "I3": 1464.1, "MS2": 1464.1, "neutral": 0},
    },
    ("Y", B3, _LG): {
        "a": {"fault": 16628.5, "Ip": 41586.8, "Ib": 16628.5, "F1": 13147.1,
              "CT7": 3490.8, "CT1": 10993.2, "G1": 10802.7, "motor": 190.5, "I3": 389.1,
              "MS2": 389.1, "neutral": 4779.5},
    },
    ("Y", B3, _LLG): {
        "a": {"fault": 35371.5, "Ip": 88461.9, "Ib": 35371.5, "F1": 25346.8,
              "CT7": 10043.7, "CT1": 31438.5, "G1": 30843.5, "motor": 598.1,
              "I3": 1225.6, "MS2": 1225.6, "neutral": 3011.7},
    },
    ("Y", TERTIARY, _3PH): {
        "a": {"fault": 16918.3, "Ip": 45397.4, "Ib": 10998.4, "F1": 9051.5,
              "CT7": 9051.5, "CT1": 56186.1, "G1": 55094.6, "motor": 1095.2,
              "I3": 15627.2, "MS2": 1293.2, "neutral": 0},
    },
    ("Y", TERTIARY, _LG): {
        "a": {"fault": 10406.7, "Ip": 27924.6, "Ib": 10406.7, "F1": 1848.6,
              "CT7": 1848.6, "CT1": 22661.1, "G1": 22210.9, "motor": 450.7,
              "I3": 9899.5, "MS2": 507.9, "neutral": 2706.9},
    },
}  # fmt: skip


def solve_autotransformer(tertiary: str, bus: int, fault_type: str) -> ElplekIecFault:
    """AT1 does not change Elplek's voltage level: every bus and motor has 20 kV."""
    return solve_elplek_iec_fault(
        fault_bus_id=bus,
        system_voltage=20000,
        fault_type=fault_type,
        feeders=[FEEDER],
        generators=[replace(GENERATOR, parallel=2)],
        motors=[MOTOR],
        synchronous_motors=[replace(TERTIARY_MOTOR, system_voltage=20000)],
        autotransformers=[replace(AUTOTRANSFORMER, tertiary=tertiary)],
        load_buses=[B3],
    )


F8_BUS, F9_BUS, LINE3_END = 21, 22, 23
MIDDLE_1, MIDDLE_2, MIDDLE_3 = 31, 32, 33
COUPLED_FEEDERS = (
    IecFeeder(F8_BUS, 20000, 0.04 + 0.4j, 0.04 + 0.4j, 0.16 + 1.6j),
    IecFeeder(F9_BUS, 20000, 0.2 + 2j, 0.2 + 2j, 0.3 + 3j),
)
# Length in km, then per km: impedance, zero-sequence impedance, susceptance.
COUPLED_LINES = (
    (5, 0.1 + 0.35j, 0.25 + 1.2j, 1e-3),
    (6, 0.15 + 0.4j, 0.3 + 1.3j, 5e-4),
    (7, 0.2 + 0.45j, 0.35 + 1.4j, 2e-4),
)
# Pairs 1-2, 1-3 and 2-3: "LengthP", and rm0 + j xm0 per km.
MUTUAL_DATA = ((5, 0.15 + 0.8j), (4, 0.12 + 0.5j), (3, 0.1 + 0.6j))
MUTUAL = tuple(length * impedance for length, impedance in MUTUAL_DATA)

# (Number of lines, line 3 connected to F9, bus of the short, fault type). "line 1"
# to "line 3" are the meters CT29, CT28 and CT30.
COUPLED_READINGS = {
    (2, True, MIDDLE_1, _3PH): {
        "a": {"fault": 16633.3, "Ip": 40543, "Ib": 16633.3, "F8": 13281.7, "F9": 3422.1,
              "line 1": 4073.4, "line 2": 656.6},
    },
    (2, True, MIDDLE_1, _LG): {
        "a": {"fault": 9536.1, "Ip": 23243.7, "Ib": 9536.1, "F8": 7254.3, "F9": 2351.6,
              "line 1": 2569.6, "line 2": 219.9},
        "b": {"fault": 0, "F8": 360.9, "F9": 390.8, "line 1": 234.4, "line 2": 156.6},
        "c": {"fault": 0, "F8": 360.9, "F9": 390.8, "line 1": 234.4, "line 2": 156.6},
    },
    (2, True, MIDDLE_1, _LL): {
        "a": {"fault": 14404.9, "Ip": 35111.3, "Ib": 14404.9, "F8": 11502.3,
              "F9": 2963.6, "line 1": 3527.6, "line 2": 568.6},
    },
    (2, True, MIDDLE_1, _LLG): {
        "a": {"fault": 14687.3, "Ip": 35799.8, "Ib": 14687.3, "F8": 11665.3,
              "F9": 3108.9, "line 1": 3638, "line 2": 570.1},
        "b": {"fault": 14886.8, "Ip": 35799.8, "Ib": 14687.3, "F8": 11840.5,
              "F9": 3122, "line 1": 3685.7, "line 2": 568},
        "c": {"fault": 0, "F8": 253, "F9": 273.9, "line 1": 164.3, "line 2": 109.8},
    },
    (2, True, F9_BUS, _3PH): {
        "a": {"fault": 14123.2, "Ip": 34424.5, "Ib": 14123.2, "F8": 8481.5,
              "F9": 5744.9, "line 1": 4924.2, "line 2": 3499.7},
    },
    (2, True, F9_BUS, _LG): {
        "a": {"fault": 9324.8, "Ip": 22728.7, "Ib": 9324.8, "F8": 4732.7, "F9": 4672.3,
              "line 1": 2801.4, "line 2": 1870.7},
        "b": {"fault": 0, "F8": 867.2, "F9": 888.1, "line 1": 450, "line 2": 440.1},
    },
    (3, True, F9_BUS, _3PH): {
        "a": {"fault": 15812.4, "Ip": 38302.1, "Ib": 15812.4, "F8": 10190.5,
              "F9": 5744.9, "line 1": 4520.8, "line 2": 3213.3, "line 3": 2393.9},
    },
    (3, True, F9_BUS, _LG): {
        "a": {"fault": 10073.5, "Ip": 24400.9, "Ib": 10073.5, "F8": 5526.8,
              "F9": 4642.7, "line 1": 2435.7, "line 2": 1655.2, "line 3": 1365},
    },
    (3, True, F9_BUS, _LLG): {
        "a": {"fault": 13972.4, "Ip": 33844.9, "Ib": 13972.4, "F8": 8881.4,
              "F9": 5378.2, "line 1": 3957.5, "line 2": 2784.8, "line 3": 2083.1},
        "b": {"fault": 14391.2, "Ip": 33844.9, "Ib": 13972.4, "F8": 9082.2,
              "F9": 5394.3, "line 1": 4007.7, "line 2": 2857, "line 3": 2155.8},
        "c": {"fault": 0, "F8": 707.8, "F9": 727.6, "line 1": 326.4, "line 2": 287.6,
              "line 3": 118},
    },
    (3, True, MIDDLE_2, _3PH): {
        "a": {"fault": 13911.3, "Ip": 32783.9, "Ib": 13911.3, "F8": 11209.6,
              "F9": 2765.4, "line 1": 630.7, "line 2": 3728.6, "line 3": 336.7},
    },
    (3, True, MIDDLE_2, _LG): {
        "a": {"fault": 8129.9, "Ip": 19159.3, "Ib": 8129.9, "F8": 6220.9, "F9": 1976.1,
              "line 1": 206, "line 2": 2289.4, "line 3": 108.7},
        "b": {"fault": 0, "F8": 330.8, "F9": 360.8, "line 1": 162.6, "line 2": 110.6,
              "line 3": 88.08},
    },
    (3, False, MIDDLE_2, _3PH): {
        "a": {"fault": 13874.2, "Ip": 32702, "Ib": 13874.2, "F8": 11082.8, "F9": 2854.8,
              "line 1": 768.2, "line 2": 3622},
    },
    (3, False, MIDDLE_2, _LG): {
        "a": {"fault": 8120.2, "Ip": 19139.6, "Ib": 8120.2, "F8": 6183.1, "F9": 2004.1,
              "line 1": 249.3, "line 2": 2253.1},
        "b": {"fault": 0, "F8": 304, "F9": 334.2, "line 1": 200.4, "line 2": 134},
    },
}  # fmt: skip


def solve_coupled(count: int, third: bool, bus: int, fault_type: str) -> ElplekIecFault:
    lines = tuple(
        IecLine(
            F8_BUS,
            F9_BUS if third or number < 2 else LINE3_END,
            impedance=length * impedance,
            zero=length * zero,
            susceptance=length * susceptance,
        )
        for number, (length, impedance, zero, susceptance) in enumerate(COUPLED_LINES[:count])
    )
    group = IecCoupledLines(
        lines,
        MUTUAL[: count * (count - 1) // 2],
        middle=0.3,
        middle_buses=(MIDDLE_1, MIDDLE_2, MIDDLE_3)[:count],
    )
    return solve_elplek_iec_fault(
        fault_bus_id=bus,
        system_voltage=20000,
        fault_type=fault_type,
        feeders=COUPLED_FEEDERS,
        coupled_lines=[group],
    )


# 1:1 is Elplek's component of its own; the others are transformers with the button
# "ideal transformer" down.
IDEAL_READINGS = {
    ("Y-D", B1, _3PH): {
        "a": {"fault": 1.6043e5, "Ip": 4.0234e5, "Ib": 1.3565e5, "F1": 28724.2, "CT7": 28724.2,
              "CT1": 95747.5, "G1": 63550.5, "motor": 1263.2, "neutral": 0},
    },
    ("Y-D", B1, _LG): {
        "a": {"fault": 16077.8, "Ip": 40320.6, "Ib": 16077.8, "F1": 1661.6, "CT7": 1661.6,
              "CT1": 6396.8, "G1": 9602.1, "motor": 84.4, "neutral": 16077.8},
        "b": {"fault": 0, "F1": 0.6219, "CT7": 0.6219, "CT1": 3196.6, "G1": 3238.8,
              "motor": 42.17, "neutral": 16077.8},
        "c": {"fault": 0, "F1": 1662.2, "CT7": 1662.2, "CT1": 3200.2, "G1": 3242.4,
              "motor": 42.22, "neutral": 16077.8},
    },
    ("Y-D", B1, _LLG): {
        "a": {"fault": 1.4242e5, "Ip": 3.5716e5, "Ib": 1.4242e5, "F1": 28724.2, "CT7": 28724.2,
              "CT1": 83624.3, "G1": 57878.1, "motor": 1103.3, "neutral": 8273.5},
    },
    ("Y-D", B3, _3PH): {
        "a": {"fault": 48130.1, "Ip": 1.2070e5, "Ib": 40695.9, "F1": 28724.3, "CT7": 19442.9,
              "CT1": 64809.6, "G1": 63550.5, "motor": 1263.2, "neutral": 0},
    },
    ("Y-D", B3, _LG): {
        "a": {"fault": 24888.1, "Ip": 62415.5, "Ib": 24888.1, "F1": 14514.1, "CT7": 10483,
              "CT1": 19343, "G1": 18967, "motor": 377.2, "neutral": 0},
    },
    ("Y-D", B3, _LLG): {
        "a": {"fault": 44865.2, "Ip": 1.1251e5, "Ib": 44865.2, "F1": 25696.1, "CT7": 19184.3,
              "CT1": 34853.5, "G1": 34175.5, "motor": 680.2, "neutral": 0},
    },
    ("D-Y +30", B3, _3PH): {
        "a": {"fault": 48130.1, "Ip": 1.2070e5, "Ib": 40695.9, "F1": 28724.2, "CT7": 19442.9,
              "CT1": 64809.7, "G1": 63550.5, "motor": 1263.2, "neutral": 0},
    },
    ("D-Y +30", B3, _LLG): {
        "a": {"fault": 42128.6, "Ip": 1.0565e5, "Ib": 42128.6, "F1": 25276.4, "CT7": 16866.6,
              "CT1": 64808.9, "G1": 63549.7, "motor": 1263.2, "neutral": 0},
    },
    ("D-Y +30", B1, _LG): {
        "a": {"fault": 57275.2, "Ip": 1.4364e5, "Ib": 57275.2, "F1": 5921.6, "CT7": 5921.6,
              "CT1": 37426.8, "G1": 19550.4, "motor": 300.7, "neutral": 13653.3},
    },
    ("D-Y +30", B1, _LLG): {
        "a": {"fault": 1.5062e5, "Ip": 3.7773e5, "Ib": 1.5062e5, "F1": 15577, "CT7": 15577,
              "CT1": 90707.8, "G1": 58806.8, "motor": 1124, "neutral": 7933},
        "b": {"fault": 1.2837e5, "F1": 28724.2, "CT7": 28724.2, "CT1": 76182.9, "G1": 51438,
              "motor": 1065, "neutral": 7933},
    },
    ("Y-Y", B1, _LG): {
        "a": {"fault": 33060.7, "Ip": 82911.3, "Ib": 33060.7, "F1": 5816.3, "CT7": 5816.3,
              "CT1": 19387.7, "G1": 13549.6, "motor": 173.5, "neutral": 14932.4},
        "b": {"fault": 0, "F1": 469.7, "CT7": 469.7, "CT1": 1565.6, "G1": 1589.9, "motor": 86.72,
              "neutral": 14932.4},
    },
    ("Y-Y", B3, _LG): {
        "a": {"fault": 17889.4, "Ip": 44863.8, "Ib": 17889.4, "F1": 12503.6, "CT7": 5399.9,
              "CT1": 17999.8, "G1": 17686.9, "motor": 313, "neutral": 8001.7},
    },
    ("Y-Y", B3, _LLG): {
        "a": {"fault": 42708.5, "Ip": 1.0711e5, "Ib": 42708.5, "F1": 25365.6, "CT7": 17349.7,
              "CT1": 57832.5, "G1": 56736.3, "motor": 1101.2, "neutral": 4907},
    },
    ("D-D", B3, _LG): {
        "a": {"fault": 16593.6, "Ip": 41614.2, "Ib": 16593.6, "F1": 12131.7, "CT7": 4468.7,
              "CT1": 14895.7, "G1": 14606.3, "motor": 290.3, "neutral": 0},
    },
    ("D-D", B1, _LLG): {
        "a": {"fault": 1.4242e5, "Ip": 3.5716e5, "Ib": 1.4242e5, "F1": 25087.3, "CT7": 25087.3,
              "CT1": 83624.3, "G1": 57878.1, "motor": 1103.3, "neutral": 8273.5},
        "b": {"fault": 1.3550e5, "F1": 24665.3, "CT7": 24665.3, "CT1": 82217.6, "G1": 52246.8,
              "motor": 1084.7, "neutral": 8273.5},
    },
    ("Y-Y-Y", B1, _3PH): {
        "a": {"fault": 1.6259e5, "Ip": 4.0786e5, "Ib": 1.3724e5, "F1": 28724.2, "CT7": 28724.2,
              "CT1": 97894.3, "G1": 63550.5, "motor": 1263.2, "neutral": 0, "MS2": 1293.2},
    },
    ("Y-Y-Y", B1, _LG): {
        "a": {"fault": 33108.7, "Ip": 83056.8, "Ib": 33108.7, "F1": 5774.7, "CT7": 5774.7,
              "CT1": 19528.5, "G1": 13460.2, "motor": 171.6, "neutral": 14954.1, "MS2": 167.7},
        "b": {"fault": 0, "F1": 464, "CT7": 464, "CT1": 1580.2, "G1": 1607, "motor": 85.75,
              "neutral": 14954.1, "MS2": 83.99},
    },
    ("Y-Y-Y", B3, _LLG): {
        "a": {"fault": 43246, "Ip": 1.0849e5, "Ib": 43246, "F1": 25362.6, "CT7": 17890.1,
              "CT1": 57831.2, "G1": 56735.1, "motor": 1101.1, "neutral": 4914.7, "MS2": 1081.7},
    },
    ("Y-Y-Y", TERTIARY, _LG): {
        "a": {"fault": 12948.3, "Ip": 32482.2, "Ib": 12948.3, "F1": 4147.2, "CT7": 4147.2,
              "CT1": 7599.1, "G1": 7487.3, "motor": 111.8, "neutral": 6001.3, "MS2": 109.3,
              "I3": 12839.2},
    },
    ("Y-Y-D", TERTIARY, _LL): {
        "a": {"fault": 84431.9, "Ip": 2.1181e5, "Ib": 84431.9, "F1": 28724.2, "CT7": 28724.2,
              "CT1": 64808.7, "G1": 63549.5, "motor": 1263.2, "neutral": 0, "MS2": 1069.9,
              "I3": 83365.8},
    },
    ("Y-Y-D", TERTIARY, _LG): {
        "a": {"fault": 0, "Ip": 4.7795e-6, "Ib": 1.9053e-6, "F1": 0, "CT7": 0, "CT1": 0, "G1": 0,
              "motor": 0, "neutral": 0, "MS2": 0, "I3": 0},
    },
    ("Y-Y-D", B1, _LG): {
        "a": {"fault": 57421.8, "Ip": 1.4405e5, "Ib": 57421.8, "F1": 6767.2, "CT7": 6767.2,
              "CT1": 37717.5, "G1": 19409.9, "motor": 297.6, "neutral": 13688.2, "MS2": 252.1,
              "I3": 252.1},
    },
    ("Y-Y-D +30", B1, _LLG): {
        "a": {"fault": 1.5243e5, "Ip": 3.8238e5, "Ib": 1.5243e5, "F1": 25551, "CT7": 25551,
              "CT1": 92526.6, "G1": 58794.4, "motor": 1123.7, "neutral": 7943.2, "MS2": 1237.3,
              "I3": 1237.3},
        "b": {"fault": 1.3011e5, "F1": 24221.6, "CT7": 24221.6, "CT1": 77908.4, "G1": 51446,
              "motor": 1065.2, "neutral": 7943.2, "MS2": 578.4, "I3": 578.4},
    },
    ("Y-Y-D +30", B3, _LG): {
        "a": {"fault": 24995.6, "Ip": 62704.3, "Ib": 24995.6, "F1": 14451.1, "CT7": 10653.1,
              "CT1": 22154.4, "G1": 21724, "motor": 431.8, "neutral": 0, "MS2": 365.4,
              "I3": 365.4},
    },
    ("1:1", B3, _3PH): {
        "a": {"fault": 2.4468e5, "Ip": 6.2514e5, "Ib": 2.1454e5, "F1": 28724.2, "CT7": 2.1603e5,
              "CT1": 2.1603e5, "G1": 2.1184e5, "motor": 4210.8, "neutral": 0},
    },
    ("1:1", B3, _LG): {
        "a": {"fault": 20351.3, "Ip": 51997, "Ib": 20351.3, "F1": 8373.4, "CT7": 11979.1,
              "CT1": 10373.7, "G1": 10172, "motor": 202.3, "neutral": 0},
    },
    ("1:1", B1, _3PH): {
        "a": {"fault": 2.4468e5, "Ip": 6.2514e5, "Ib": 1.6174e5, "F1": 28724.3, "CT7": 28724.3,
              "CT1": 28724.3, "G1": 2.1184e5, "motor": 4210.8, "neutral": 0},
    },
    ("1:1", B1, _LLG): {
        "a": {"fault": 2.2357e5, "Ip": 5.7122e5, "Ib": 2.2357e5, "F1": 28724.2, "CT7": 28724.2,
              "CT1": 25339.9, "G1": 1.9466e5, "motor": 3714.7, "neutral": 27302.2},
        "b": {"fault": 2.0047e5, "F1": 13570.1, "CT7": 13570.1, "CT1": 24415.2, "G1": 1.7251e5,
              "motor": 3579.1, "neutral": 27302.2},
    },
    ("1:1", B1, _LG): {
        "a": {"fault": 51342.2, "Ip": 1.3118e5, "Ib": 51342.2, "F1": 3478.5, "CT7": 3478.5,
              "CT1": 4018.3, "G1": 46747.2, "motor": 589.1, "neutral": 51342.2},
    },
    ("1:1 earthed", B3, _LG): {
        "a": {"fault": 3.6701e5, "Ip": 9.3770e5, "Ib": 3.6701e5, "F1": 28724.2, "CT7": 3.3836e5,
              "CT1": 1.8708e5, "G1": 1.8344e5, "motor": 3648.2, "neutral": 0},
    },
    ("1:1 earthed +30", B3, _LG): {
        "a": {"fault": 3.6701e5, "Ip": 9.3770e5, "Ib": 3.6701e5, "F1": 28724.2, "CT7": 3.3836e5,
              "CT1": 1.8710e5, "G1": 1.8346e5, "motor": 3645.2, "neutral": 0},
    },
    ("1:1 earthed +30", B1, _LLG): {
        "a": {"fault": 2.2357e5, "Ip": 5.7122e5, "Ib": 2.2357e5, "F1": 15171.1, "CT7": 15171.1,
              "CT1": 25339.9, "G1": 1.9466e5, "motor": 3714.7, "neutral": 27302.2},
    },
    ("1:1 earthed +30", B1, _3PH): {
        "a": {"fault": 2.4468e5, "Ip": 6.2514e5, "Ib": 1.6174e5, "F1": 28724.2, "CT7": 28724.2,
              "CT1": 28724.2, "G1": 2.1184e5, "motor": 4210.8, "neutral": 0},
    },
}  # fmt: skip


def solve_ideal(kind: str, bus: int, fault_type: str) -> ElplekIecFault:
    case = {
        "fault_bus_id": bus,
        "system_voltage": 10000 if bus == TERTIARY else SYSTEM_VOLTAGE[bus],
        "ideal_transformers": True,
    }
    if kind.startswith("1:1"):
        clock = 11 if kind.endswith("+30") else 1
        unit = IecIdealTransformer(B3, B1, clock=clock, grounded="earthed" in kind)
        case.update(system_voltage=20000, ideal_units=[unit], ideal_transformers=False)
    elif kind in THREE_WINDINGS:
        case["three_winding_transformers"] = [THREE_WINDINGS[kind]]
        case["synchronous_motors"] = [TERTIARY_MOTOR]
    else:
        transformer = IecTransformer(
            B3,
            B1,
            20000,
            6000,
            impedance=0.2 + 2j,
            zero=0.3 + 1.6j,
            nominal_power=25e6,
            no_load_current=1,
            neutral=0.5 + 0.5j,
        )
        case["transformers"] = [replace(transformer, **CONNECTIONS.get(kind, {}))]
    return solve_elplek_iec_fault(
        fault_type=fault_type,
        feeders=[FEEDER],
        generators=[replace(GENERATOR, parallel=2)],
        motors=[MOTOR],
        load_buses=[B3],
        **case,
    )


def line_sections(parallel: int, position: float) -> list[IecLine]:
    """Return TL1 split where the short is."""
    sections = []
    ends = [(B3, LINE, position)]
    if position < 1:
        ends.append((LINE, OPEN_END, 1 - position))
    for start, end, share in ends:
        length = 5 * share
        sections.append(
            IecLine(
                start,
                end,
                impedance=length * (0.1 + 0.35j) / parallel,
                zero=length * (0.25 + 1.2j) / parallel,
                susceptance=length * 1e-3 * parallel,
            )
        )
    return sections


def solve(
    nominal_power: float,
    correction: bool,
    bus: int,
    fault_type: str,
    *,
    power_station: bool = False,
    from_system_voltage: float | None = None,
    lines: Sequence[IecLine] = (),
    connection: str | None = None,
    synchronous: bool = False,
    generators: int = 1,
    transformers: int = 1,
    no_load_current: float = 1.0,
) -> ElplekIecFault:
    transformer = IecTransformer(
        B3,
        B1,
        20000,
        6000,
        impedance=0.2 + 2j,
        zero=0.3 + 1.6j,
        nominal_power=nominal_power,
        no_load_current=no_load_current,
        neutral=0.5 + 0.5j,
        from_system_voltage=from_system_voltage,
        parallel=transformers,
    )
    if connection is not None:
        transformer = replace(transformer, **CONNECTIONS[connection])
    voltage = SYSTEM_VOLTAGE[bus]
    if bus == B3 and from_system_voltage is not None:
        voltage = from_system_voltage
    return solve_elplek_iec_fault(
        fault_bus_id=bus,
        system_voltage=voltage,
        fault_type=fault_type,
        feeders=[FEEDER],
        generators=[replace(GENERATOR, parallel=generators)],
        transformers=[transformer],
        motors=[] if power_station or synchronous else [MOTOR],
        synchronous_motors=[SYNCHRONOUS_MOTOR] if synchronous else [],
        lines=lines,
        load_buses=[B3] if power_station or connection else [B3, B1],
        impedance_correction=correction,
    )


def box_values(result: ElplekIecFault, bus: int, phase: str) -> dict[str, float]:
    """Return the port's magnitudes for the boxes of one phase."""
    index = "abc".index(phase)
    fault = result.fault.phase_currents[index]
    if result.coupled_line_currents:
        values = {
            "fault": abs(fault),
            "Ip": result.peak_current,
            "Ib": result.breaking_current,
            "F8": abs(result.feeder_currents[0][index]),
            "F9": abs(result.feeder_currents[1][index]),
        }
        for number, (_, far_end) in enumerate(result.coupled_line_currents[0], 1):
            values[f"line {number}"] = abs(far_end[index])
        return values
    feeder = result.feeder_currents[0][index]
    generator = result.generator_currents[0][index]
    motors = result.motor_currents or result.synchronous_motor_currents
    motor = motors[0][index] if motors else 0j
    # CT7 and CT1 carry T1's current on its B3 and B1 side; CT7 balances the
    # other boxes on B3, so it contains the charging current shown for a line.
    on_b3 = bus not in (B1, TERTIARY)
    from_b3 = result.line_currents[0][0][index] if result.line_currents else fault
    values = {
        "fault": abs(fault),
        "Ip": result.peak_current,
        "Ib": result.breaking_current,
        "F1": abs(feeder),
        "CT7": abs(from_b3 - feeder) if on_b3 else abs(feeder),
        "CT1": abs(generator + motor) if bus != B1 else abs(fault - generator - motor),
        "G1": abs(generator),
        "motor": abs(motor),
        "neutral": abs(sum(result.generator_currents[0])),
    }
    if len(result.motor_currents) + len(result.synchronous_motor_currents) > 1:
        tertiary = result.synchronous_motor_currents[-1][index]
        values["MS2"] = abs(tertiary)
        values["I3"] = abs(fault - tertiary) if bus == TERTIARY else abs(tertiary)
    if result.line_currents:
        values["TL1 in"] = abs(from_b3)
        values["TL1 out"] = abs(result.line_currents[-1][1][index])
    return values


def box_errors(
    result: ElplekIecFault, bus: int, phases: dict[str, dict[str, float]], scale: float = 1.0
) -> dict[str, tuple[float, float]]:
    """Return the error and its limit in amperes for every box of one fault."""
    errors = {}
    for phase, boxes in phases.items():
        values = box_values(result, bus, phase)
        for name, expected in boxes.items():
            # Half a displayed digit, then the unexplained remainder.
            display = 50.0 if expected >= 1e6 else 5.0 if expected >= 1e5 else 0.05
            remainder = {"CT7": 1.2e-4, "CT1": 1.2e-4, "G1": 1.2e-4, "F1": 1.2e-4,
                         "motor": 1.2e-4}.get(name, 6e-5)  # fmt: skip
            errors[f"{name} {phase}"] = (
                abs(values[name] - expected),
                display + remainder * scale * expected,
            )
    return errors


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
    for (parallel, position, fault_type), phases in LINE_READINGS.items():
        case = f"{parallel} line(s), {fault_type} at {position:.0%}"
        result = solve(
            25e6,
            True,
            LINE,
            fault_type,
            power_station=True,
            lines=line_sections(parallel, position),
        )
        cases.append((case, LINE, phases, result))
    for (connection, bus, fault_type), phases in CONNECTION_READINGS.items():
        case = f"{connection}, {fault_type} on {'B3' if bus == B3 else 'B1'}"
        result = solve(25e6, True, bus, fault_type, connection=connection)
        cases.append((case, bus, phases, result))
    for (correction, bus, fault_type), phases in SYNCHRONOUS_READINGS.items():
        option = "" if correction else ", no correction"
        case = f"synchronous motor, {fault_type} on {'B3' if bus == B3 else 'B1'}{option}"
        result = solve(25e6, correction, bus, fault_type, connection="D-D", synchronous=True)
        cases.append((case, bus, phases, result))
    for (connection, correction, bus, fault_type), phases in THREE_WINDING_READINGS.items():
        option = "" if correction else ", no correction"
        place = {B3: "B3", B1: "B1", TERTIARY: "the tertiary"}[bus]
        case = f"{connection}, {fault_type} on {place}{option}"
        result = solve_three_winding(connection, correction, bus, fault_type)
        cases.append((case, bus, phases, result))
    for key, phases in LOW_VOLTAGE_READINGS.items():
        connection, voltage, power, induction, correction, bus, fault_type = key
        option = "" if correction else ", no correction"
        motor = "" if induction is None else f", {induction} V induction motor"
        place = {B3: "B3", B1: "B1", TERTIARY: "the tertiary"}[bus]
        case = f"{voltage} V, {connection}, G1 {power:g} VA{motor}, {fault_type} on {place}{option}"
        cases.append((case, bus, phases, solve_low_voltage(*key)))
    # The unexplained remainder grows with the ratio of no-load to leakage
    # reactance. Parallel units divide the leakage; 50 A makes the ratio small,
    # and the Y-Y equations do not depend on it.
    remainder_scales: dict[str, float] = {}
    for key, phases in PARALLEL_READINGS.items():
        connection, generators, transformers, no_load, station, bus, fault_type = key
        case = (
            f"{generators} G1 and {transformers} {connection} T1{' in a power station' * station}, "
            f"Io1 {no_load} A, {fault_type} on {'B3' if bus == B3 else 'B1'}"
        )
        result = solve(
            25e6,
            True,
            bus,
            fault_type,
            power_station=station,
            connection=None if connection == "Y-D" else connection,
            generators=generators,
            transformers=transformers,
            no_load_current=no_load,
        )
        remainder_scales[case] = 0.05 if connection == "Y-Y" or no_load == 50 else transformers
        cases.append((case, bus, phases, result))
    for key, phases in AUTOTRANSFORMER_READINGS.items():
        tertiary, bus, fault_type = key
        place = {B3: "B3", B1: "B1", TERTIARY: "the tertiary"}[bus]
        case = f"autotransformer, {tertiary} tertiary, {fault_type} on {place}"
        remainder_scales[case] = 0.05
        cases.append((case, bus, phases, solve_autotransformer(*key)))
    for key, phases in COUPLED_READINGS.items():
        count, third, bus, fault_type = key
        place = {MIDDLE_1: "line 1", MIDDLE_2: "line 2", F9_BUS: "F9's bus"}[bus]
        case = f"{count} coupled lines{'' if third else ', line 3 open'}, {fault_type} on {place}"
        # Room for single precision only: 3e-7 of the current.
        remainder_scales[case] = 0.005
        cases.append((case, bus, phases, solve_coupled(*key)))
    for key, phases in IDEAL_READINGS.items():
        kind, bus, fault_type = key
        place = {B3: "B3", B1: "B1", TERTIARY: "the tertiary"}[bus]
        case = f"ideal {kind}, {fault_type} on {place}"
        # Room for single precision only, as for the coupled lines.
        remainder_scales[case] = 0.005
        cases.append((case, bus, phases, solve_ideal(*key)))
    return {
        case: box_errors(result, bus, phases, remainder_scales.get(case, 1.0))
        for case, bus, phases, result in cases
    }


def main() -> None:
    for case, errors in compare().items():
        print(f"{case}:")
        for name, (error, limit) in errors.items():
            print(f"  {name}: error {error:.4g} A (limit {limit:.4g})")
            assert error <= limit, (case, name)


if __name__ == "__main__":
    main()
