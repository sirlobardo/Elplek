# Elplek SLD Reference Cases

The earth-fault files are four variants based on `faultest.sld`, included with Elplek 0.995. Each file
keeps the original diagram and changes the network title and the electrical
parameter(s) named below.

| File | Changed electrical values | Purpose |
|---|---|---|
| `earth_fault_base.sld` | Z1: R = 2.85 ohm, X = 8.15 ohm | Baseline case |
| `earth_fault_z2.sld` | Z1: R = 5.70 ohm, X = 16.30 ohm | Double Z1 R and X |
| `earth_fault_r1.sld` | Z1: R = 1.00 ohm, X = 8.15 ohm | Isolate the effect of Z1 resistance |
| `earth_fault_t1_z2.sld` | T1 R/X and R0/X0 doubled | Change source-to-fault impedance |

## Baseline and Z1-doubled exports

Elplek exported `exports/earth_fault_base.txt` and `exports/earth_fault_z2.txt`.
Both identify the calculation as **Line to earth fault** at **common point of
Z1 CT1**. Each TXT contains 28 samples for `CT1` and 28 for `CT7`, from 0 to
11.032 s. The corresponding CSV files are normalized versions; the original
TXT exports are preserved.

The columns include phase-current magnitudes and angles, residual current,
positive-sequence current (`I1`), and negative-sequence current (`3I2`). Dynamic
superposition mode was selected (confirmed during the runs); IEC 60909 was not
selected. These exports are time-domain results.

The lower-resistance case is exported to `exports/earth_fault_r1.txt` and
normalized to `exports/earth_fault_r1.csv`. Its header confirms **Line to
earth fault** at the same point, with 28 samples each for CT1 and CT7. An
earlier three-phase export was replaced after its header and balanced currents
revealed the wrong fault type. The separate line-to-line and line-to-line-to-
earth exports use the baseline network and have the same CT/sample counts.
The three-phase case is saved as `exports/fault_three_phase.txt` and
`exports/fault_three_phase.csv`.

| Measurement at t = 11.032 s | Baseline | Z1 doubled | Change |
|---|---:|---:|---:|
| CT1 `Ia` | 572.2 A | 574.3 A | +0.37% |
| CT1 `I1` | 300.4 A | 299.5 A | -0.30% |
| CT7 `Ia` | 6295 A | 6318 A | +0.37% |
| CT7 `I1` | 3305 A | 3294 A | -0.33% |

The fault is at the node shared by `CT1` and `Z1`; `Z1` is on a branch leaving
the fault node, rather than in series between the source and the fault. The
small change is consistent with this topology. These cases show the influence
of the `Z1` branch, but are not a strong test of the source Thevenin impedance.

## Source-path impedance case

`earth_fault_t1_z2.sld` doubles T1 series resistance and reactance and its
zero-sequence resistance and reactance (R/X from 0.015/0.0735 ohm to
0.030/0.147 ohm). T1 is upstream of the fault. The Elplek export is saved as
`exports/earth_fault_t1_z2.txt`; its normalized CSV is
`exports/earth_fault_t1_z2.csv`. The export has the same fault type, location,
and 28-sample time grid as the baseline.

| Measurement at t = 11.032 s | Baseline | T1 R/X doubled | Change |
|---|---:|---:|---:|
| CT1 `Ia` | 572.2 A | 515.7 A | -9.9% |
| CT1 `I1` | 300.4 A | 279.2 A | -7.1% |
| CT1 `3I2` | 739.8 A | 634.5 A | -14.2% |
| CT7 `Ia` | 6295 A | 5673 A | -9.9% |
| CT7 `I1` | 3305 A | 3071 A | -7.1% |
| CT7 `3I2` | 8137 A | 6979 A | -14.2% |

The measured decrease confirms that changing T1 affects the source-to-fault
path. Elplek exported dynamic time series, while the current Python sequence
solver calculates steady-state phasors. The comparison below uses the final
sample after matching the generator and transformer sequence models; the full
transient curve remains outside the current Python solver scope.

## Sequence Thevenin impedance comparison

The Elplek `Calculate sequence impedances` report was compared with the
Python sequence network. The match requires the complete path represented in
the SLD: G1's sequence impedances are reflected through T1's 11:1 tap
(impedance factor 121), and the shunt branch at the fault node includes the
series combination `Z1 + Ld1`. The load has no zero-sequence return path.

Run `python-port/reference-cases/compare_earth_fault_thevenin.py` from the
repository root to reproduce the comparison. It checks the normal and
transient positive-sequence equivalents and subtransient `Z1`, `Z2`, and `Z0`
for both cases, with a 0.02 ohm tolerance for Elplek report rounding.

| Case | Elplek quantity | Elplek (ohm) | Python model (ohm) |
|---|---|---:|---:|
| Baseline | Normal `ZT` | 69.394 + j88.997 | 69.4057 + j88.9994 |
| Baseline | Transient `ZT` | 10.816 + j39.870 | 10.8171 + j39.8712 |
| Baseline | Subtransient `Z1` = `Z2` | 8.0725 + j33.343 | 8.0730 + j33.3440 |
| Baseline | Subtransient `Z0` | 2.3474 + j8.8935 | 2.3474 + j8.8935 |
| T1 doubled | Normal `ZT` | 70.665 + j89.070 | 70.6764 + j89.0730 |
| T1 doubled | Transient `ZT` | 14.389 + j44.444 | 14.3894 + j44.4448 |
| T1 doubled | Subtransient `Z1` = `Z2` | 11.550 + j38.567 | 11.5511 + j38.5676 |
| T1 doubled | Subtransient `Z0` | 4.1623 + j17.787 | 4.1624 + j17.7870 |

This validates the sequence-network topology and impedance conversion for this
reference case. The baseline dynamic current waveform is validated separately
against the raw CT1 phase and residual-current measurements.

## Settled earth-fault residual current

`python-port/reference-cases/compare_earth_fault.py` calculates the fault with
G1's normal positive-sequence reactance and the complete `Z1 + Ld1` shunt
branch, then compares the fault residual current with CT1's final exported
sample. Run it from the repository root after installing the root Python
package with `python -m pip install -e .`.

| Case | Python CT1 residual | Elplek CT1 residual | Difference |
|---|---:|---:|---:|
| Baseline | 563.5 A | 563.7 A | -0.03% |
| T1 R/X doubled | 500.6 A | 501.0 A | -0.08% |
| Z1 R/X doubled | 565.7 A | 565.9 A | -0.03% |
| Z1 resistance changed | 562.4 A | 562.6 A | -0.03% |

All four residuals agree within 0.08%. The changes from baseline also match:
doubling T1 R/X changes the residual by -11.17% in Python and -11.12% in
Elplek; doubling Z1 R/X changes it by +0.39% in both; reducing Z1 resistance
changes it by -0.20% in both. The R-only dynamic waveform comparison includes
all 28 samples and passes with maximum errors of 1.67 A and 0.24 degrees.

`python-port/reference-cases/compare_earth_fault_dynamic.py` validates all 28
samples at CT1 and CT7 for `Ia`, `Ib`, `Ic`, and (where applicable) `Isum` in
baseline, T1 R/X doubled,
Z1 R/X doubled, and Z1 resistance-only earth faults. It also validates the
three phase-current channels for all 28 samples of the A-B line-to-line fault,
all four phase/residual channels for the A-B-to-earth fault, and the three
phase-current channels for all 28 samples of the three-phase fault.
The EarthShort cases stay within 2.0 A and 0.24 degrees; the line-to-line case
stays within 1.30 A and 0.27 degrees (2.5 A and 0.30-degree limits); the
line-to-line-to-earth case stays within 3.32 A and 0.33 degrees (4 A and
0.35-degree limits); the three-phase case stays within 1.69 A and 0.33 degrees
(2.5 A and 0.35-degree limits). CT7 is checked at T1's 11:1 current ratio;
the worst CT7 error is 34.49 A and 0.33 degrees for line-to-line-to-earth
(44 A and 0.35-degree limits). The Z1 variants check that a fault-node shunt
change propagates through prefault rotor initialization and the fault network.
The two-phase cases exposed Elplek's A-B phase-pair convention, represented by
`line_to_line_ab` and `double_line_to_ground_ab` in the sequence solver. It
uses the
non-precalculated prefault current derived from the explicit linear-admittance
network and the normal generator impedance used by Elplek for the time-domain
EarthShort path. The exported `I1`/`3I2` values are not used as
symmetrical-component references because they do not reconstruct from the
exported phase currents. Multi-machine coupling remains outstanding.

## Decoupled induction-machine fault

`asm_motor_fault.sld` is also derived from `faultest.sld`. G1 is replaced by a
20 kV feeder F1 (0.04 + j0.4 ohm, R0/X0 0.16/1.6 ohm), T1 becomes a 20/6 kV
transformer with R = 0.2 ohm and X = 2.0 ohm (also used for R0/X0), Z1 is
replaced by current transformer CTM, and Ld1 by asynchronous machine Asm1
(6 kV, 2 MW, nominal slip 0.018, pf 0.8, efficiency 0.94, locked-rotor current
ratio 5). The ground impedance and neutral current transformers of G1 were
removed. The three-phase fault is at the node shared by CTM and CT1, so it
decouples Asm1 from the feeder. The saved file had a damaged line in CTM
(`\r` for the `\` that continues it), corrected when the SLD reader was added;
the exports include CTM, so they were not made from the damaged file.

Elplek 0.995 calculated both cases in DYN mode with the initial-state option
off. Elplek's load-flow button refuses this network because it has no
generator or PQ load, so the prefault state is the "solve network as such"
result read from Asm1's result box:

| Case | Asm1 P | Prefault Vab | Prefault Ia | Export |
|---|---:|---:|---:|---|
| Motor | +2 MW | 5934.5 V at 29.3 deg | 253.1 A at -37.5 deg | `exports/asm_motor_fault_three_phase.txt` |
| Induction generator | -1.5 MW | 5951.5 V at 30.6 deg | 201.1 A at -134.8 deg | `exports/asm_generator_fault_three_phase.txt` |

The generator export was produced from the same file after changing Asm1's
power to -1.5 MW in the Elplek dialog; the saved SLD keeps +2 MW. Each export
has 28 samples for CTM, CT1 and CT7; the CSV files are normalized copies.
CTM starts at 1120 A (motor) and 1116 A (generator) and decays below Elplek's
display resolution within about 0.4 s, while CT1 remains at the feeder's
15.96 kA. `../compare_asynchronous_fault_dynamic.py` compares every CTM
sample: the largest differences are 0.21 A and 0.09 degrees, with angles
compared only above 0.05 A.

## Induction machine coupled to the feeder

`asm_coupled_fault.sld` starts from `asm_motor_fault.sld`. Asm1 and CTM are
moved from the fault node to the 20 kV bus B3, next to feeder F1, and Asm1's
nominal voltage is set to 20 kV (other nameplate values unchanged). The
three-phase fault stays at the 6 kV node at CT1, so the feeder and Asm1 both
feed it through T1 and Asm1's terminal voltage does not collapse. This
exercises the `dV/dI` coupling between an asynchronous machine and a feeder,
which the decoupled model does not cover.

The runs used the same Elplek 0.995 settings as the decoupled case (DYN mode,
initial-state option off, prefault state from "solve network as such"):

| Case | Asm1 P | Prefault Vab | Prefault Ia | Initial V''ab / I'' | Export |
|---|---:|---:|---:|---:|---|
| Motor | +2 MW | 19963.2 V at 29.9 deg | 76.63 A at -37.0 deg | 16673.9 V / 53.07 A at 19.1 deg | `exports/asm_coupled_motor_fault_three_phase.txt` |
| Induction generator | -1.5 MW | 19972.7 V at 30.1 deg | 60.73 A at -135.3 deg | 16679.6 V / 56.42 A at 162.5 deg | `exports/asm_coupled_generator_fault_three_phase.txt` |

The generator run changed Asm1's power in the Elplek dialog; the saved SLD
keeps +2 MW. Each export has 28 samples for CT1, CT7 and CTM. CTM settles at
about 64.5 A (motor) and 51.1 A (generator) instead of decaying to zero, and
CT1 falls from 15.96 kA to 15.93 kA.

`../compare_asynchronous_coupled_fault.py` computes the prefault state from
the network (it agrees with the rounded result-box values above, which shift
the initial current by about 0.1 A if used directly) and compares the
feeder-coupled model with these exports. The largest differences are 0.009 A
and 0.053 degrees at CTM for the motor and 0.010 A and 0.057 degrees for the
generator; at CT1 they are 6.3 A and 0.016 degrees, consistent with the four
significant digits Elplek prints for CT1.

## Two coupled induction machines

`asm_two_machine_fault.sld` extends `asm_coupled_fault.sld`: bus B3 is
widened and a second 20 kV asynchronous machine Asm2 is added behind current
transformer CTG (nameplate 1.5 MW, slip 0.015, PF 0.85, efficiency 0.95,
locked-rotor ratio 6) with output power -1.2 MW, so it runs as an induction
generator while Asm1 stays a +2 MW motor. The two machines turn at different
speeds, which exercises the rotating machine-to-machine terms of
`RotorDQEquations`. One run used the same Elplek 0.995 settings as the cases
above:

| Machine | Prefault Ia | Initial I'' | Export |
|---|---:|---:|---|
| Asm1 (CTM) | 76.57 A at -36.9 deg | 52.99 A at 18.6 deg | `exports/asm_two_machine_fault_three_phase.txt` |
| Asm2 (CTG) | 43.61 A at -142.4 deg | 49.71 A at 151.9 deg | same file |

The prefault bus voltage was 19947.2 V at 30.0 deg (line-to-line). The export
has 28 samples for CT1, CT7, CTM and CTG.
`../compare_asynchronous_two_machine_fault.py` matches CTM within 0.005 A and
0.048 degrees, CTG within 0.011 A and 0.039 degrees, and CT1 within 5.7 A and
0.033 degrees.

## Induction machine behind a Y-D transformer

`asm_yd_coupled_fault.sld` starts from `asm_coupled_fault.sld`. Asm1 is the
6 kV, 2 MW machine of `asm_motor_fault.sld` (+2 MW), connected to bus B3
through CTM and a new 20/6 kV Y-D transformer T2 (`TrafoYD_d_img_m`, 58
parameters following the bundled `beispiel.sld`: X = 4 ohm and R = 0.4 ohm on
the 20 kV side, open-circuit current 1 A, ungrounded neutral, default -30
degree shift). The values were checked in Elplek's T2 dialog before the run.
CTM is on the 20 kV side of T2. One run used the same Elplek 0.995 settings as
above:

| Quantity | Value |
|---|---|
| Prefault Asm1 (6 kV result box) | 5880.2 V at -1.2 deg, 250.8 A at -68.1 deg |
| Initial Asm1 (6 kV result box) | 5010.7 V / 169.6 A at -19.1 deg |
| CTM (20 kV side) | 50.72 A at 10.0 deg at 0 s, 63.79 A at -38.5 deg at 11 s |
| Export | `exports/asm_yd_coupled_fault_three_phase.txt` (CT1, CT7, CTM) |

`../compare_asynchronous_yd_coupled_fault.py` refers everything to Asm1's
6 kV base, leaves the -30 degree shift out of the network and uses it only to
check the 6 kV result box. With T2's magnetizing branch it matches CTM within
0.006 A and 0.044 degrees and CT1 within 6.3 A and 0.020 degrees. Without the
magnetizing branch the CTM error was 0.5 A and 0.97 degrees.

### Machines on both sides of the Y-D transformer

`asm_yd_two_machine_fault.sld` is `asm_yd_coupled_fault.sld` with bus B3
widened and the wire, current transformer CTG and induction generator Asm2 of
`asm_two_machine_fault.sld` (20 kV, -1.2 MW) added on B3, so F1 and Asm2 are on
the 20 kV side of T2 and Asm1 on its 6 kV side. Elplek 0.995 solved the network
as such and ran the three-phase fault with no old initial state.

| Quantity | Value |
|---|---|
| Prefault B3 (F1 and Asm2 result boxes) | 19946.4 V at 30.0 deg (line) |
| Prefault F1 | 78.83 A at -71.8 deg |
| Prefault Asm2 | 43.61 A at -142.4 deg |
| Prefault Asm1 (6 kV result box) | 5875.5 V at -1.1 deg, 250.6 A at -68.0 deg |
| CTM | 50.71 A at 9.5 deg at 0 s, 63.75 A at -38.4 deg at 11 s |
| CTG | 49.76 A at 151.9 deg at 0 s, 36.5 A at -142.5 deg at 11 s |
| Export | `exports/asm_yd_two_machine_fault_three_phase.txt` (CT1, CT7, CTM, CTG) |

`../compare_asynchronous_yd_two_machine_fault.py` uses the model of the
single-machine case with Asm2 referred to 6 kV. It matches CTM within 0.007 A
and 0.051 deg, CTG within 0.010 A and 0.054 deg, CT7 within 0.45 A and
0.029 deg, and CT1 within 5.6 A and 0.029 deg. F1's prefault box is 1.0 A
above the model, almost purely reactive; Elplek warned that T1 uses a default
magnetizing current, and the model leaves T1's magnetizing branch out.

## Synchronous generator and induction motor

`asm_sync_coupled_fault.sld` starts from `earth_fault_base.sld` (generator G1,
T1 15/165 kV, Z1 and load Ld1). Bus B3 is widened and a 12 kV asynchronous
motor Asm1 is added behind current transformer CTM (nameplate 20 MW, slip
0.01, PF 0.88, efficiency 0.97, locked-rotor ratio 6, output +20 MW). A
three-phase fault at the T1 secondary node used the same Elplek 0.995 settings
as the cases above (DYN mode, initial-state option off, prefault state from
"solve network as such").

As in the earth-fault cases, "solve network as such" holds G1's internal
voltage at 12 kV behind Xd = 2.39 ohm, so the prefault terminal voltage is
only 4157.6 V. The case keeps that state because the existing
synchronous-machine port was validated in it.

| Quantity | Value |
|---|---|
| Prefault G1 | internal 12000 V at 30.0 deg, terminal 4157.6 V at -8.6 deg, 2205.3 A at -73.4 deg |
| Prefault Asm1 | 4157.6 V at -8.6 deg, 390.6 A at -67.0 deg |
| Initial G1 | internal 34366.6 V at 4.8 deg, terminal 1223.7 V at -9.2 deg, 8015.4 A at -114.6 deg |
| Export | `exports/asm_sync_coupled_fault_three_phase.txt` (CT1, CT7, CTM) |

CTM falls from 1480 A at 45.3 deg to 34.9 A at -40.5 deg; CT7 (T1 primary)
from 9418 A to 2790 A. `../compare_asynchronous_sync_coupled_fault.py` checks
the prefault state against the result boxes and compares the three CTs with
`elplek.mixed_machine_fault`: CTM within 1.19 A and 0.125 deg, CT7 within
13.9 A and 0.30 deg, CT1 within 1.27 A and 0.30 deg. The synchronous-only
three-phase comparison in `compare_earth_fault_dynamic.py` has CT7 errors of
the same size (18.2 A, 0.33 deg).

## Induction machine with two feeders

`asm_two_feeder_fault.sld` starts from `asm_coupled_fault.sld`. Bus B3 is
widened and a second feeder F2 (20.5 kV at 5 degrees, 0.08 + j1.2 ohm) is
placed directly on it, so the feeders exchange about 680 A before the fault.
F2 was first connected through a vertical wire like F1, but Elplek did not draw
that wire and left F2 unconnected (zero current); placing the feeder on the
bus fixed it. The run used the same Elplek 0.995 settings as the cases above.

| Quantity | Value |
|---|---|
| Prefault B3 | 20094.2 V at 31.2 deg (line) |
| Prefault F1 | 609.3 A at 173.5 deg |
| Prefault F2 | 677.7 A at -9.8 deg |
| Export | `exports/asm_two_feeder_fault_three_phase.txt` (CT1, CT7, CTM) |

`../compare_asynchronous_two_feeder_fault.py` checks the prefault state against
these values (the computed F1 angle is 173.40 deg, 0.1 deg from the display)
and compares the three CTs with the nodal asynchronous network model: CTM
within 0.005 A and 0.053 deg, CT7 within 0.50 A and 0.041 deg, CT1 within
5.3 A and 0.041 deg (CT7 and CT1 are printed with four significant digits).

## Two synchronous generators

`sync_two_generator_fault.sld` starts from `earth_fault_base.sld`. Bus B3 is
widened and a second generator G2 is placed directly on it: 12 kV at 10 deg,
Rs = 0.005 ohm, Xd = 2.0, Xd' = 0.3, Xd'' = 0.22, Td' = 1.0 s, Td'' = 0.03 s,
Xq' = 0.45, Xq'' = 0.22, Tq' = 0.15 s, Tq'' = 0.025 s (X2 = 0.22, X0 = 0). A
three-phase fault at the T1 secondary node used the same Elplek 0.995 settings
as the cases above.

| Quantity | Value |
|---|---|
| Prefault B3 | 7337.1 V at 11.4 deg (line) |
| Prefault G1 | 1344.6 A at -65.0 deg |
| Prefault G2 | 1899.4 A at -47.5 deg |
| Initial G1 | internal 47156.5 V at 18.1 deg, 10674.9 A at -101.2 deg |
| Export | `exports/sync_two_generator_fault_three_phase.txt` (CT1, CT7) |

CT7 falls from 23150 A at -99.6 deg to 5939 A at -83.7 deg.
`../compare_sync_two_generator_fault.py` checks the prefault state and G1's
initial current against the result boxes and compares CT7 and CT1 with
`elplek.mixed_machine_fault`: CT7 within 31.8 A and 0.23 deg, CT1 within
2.9 A and 0.23 deg.

## Two synchronous generators and an induction motor

`sync_two_generator_asm_fault.sld` is `sync_two_generator_fault.sld` with the
wire, current transformer CTM and motor Asm1 of `asm_sync_coupled_fault.sld`
added below bus B3. Elplek 0.995 solved the network as such and ran a
three-phase fault at the T1 secondary node with the same settings as the cases
above.

| Quantity | Value |
|---|---|
| Prefault B3 | 6741.5 V at 7.9 deg (line) |
| Prefault G1 | 1519.5 A at -66.1 deg |
| Prefault G2 | 2090.1 A at -50.2 deg |
| Prefault Asm1 | 633.3 A at -50.5 deg |
| Initial G1 | internal 42748.7 V at 16.0 deg, 9629.3 A at -103.2 deg |
| Export | `exports/sync_two_generator_asm_fault_three_phase.txt` (CT1, CT7, CTM) |

CT7 falls from 22620 A at -102.9 deg to 5895 A at -84.2 deg; CTM from 1859 A
at 59.9 deg to 73.74 A at -34.6 deg.
`../compare_sync_two_generator_asm_fault.py` checks the prefault state and G1's
initial current against the result boxes and compares the three current
transformers with `elplek.mixed_machine_fault`: CTM within 2.2 A and 0.12 deg,
CT7 within 20.0 A and 0.24 deg, CT1 within 1.9 A and 0.24 deg. Python's initial
G1 current is 9620.5 A at -103.16 deg, 8.8 A below the result box; the cause
has not been identified.

## Sequence impedances with a synchronous motor

`z012_synchronous_motor.sld` is `sync_two_generator_asm_fault.sld` with the
induction motor Asm1 replaced by the synchronous motor Ms1 at the same point
(12 kV, Rs 0.05, Xd 9, X' 2.2, X" 1.3, Xq' 2.6, Xq" 1.4 ohm, load 5 MW, 6 MVA).
Elplek 0.995 opened it and its button "Z012" showed, in ohm:

| Impedance | Value |
|---|---|
| Thevenin ZT | 33.86 + j70.351 |
| Transient ZT, Z2, Z0 | 4.8512 + j23.713, 3.9691 + j19.872, 2.3474 + j8.8935 |
| Subtransient Z1, Z2, Z0 | 3.9632 + j19.839, 3.9691 + j19.872, 2.3474 + j8.8935 |

`tests/test_sld_sequence_impedances.py` compares them with
`solve_sld_sequence_impedances`.

## Synchronous generator behind a Y-D transformer

`sync_yd_generator_fault.sld` is `asm_yd_coupled_fault.sld` with Asm1 replaced
by a 6 kV synchronous generator G2 (`Gener_u_img_m`, connected upward to T2):
6 kV at 10 deg, Rs = 0.002 ohm, Xd = 1.0, Xd' = 0.15, Xd'' = 0.11,
Td' = 1.0 s, Td'' = 0.03 s, Xq' = 0.22, Xq'' = 0.11, Tq' = 0.15 s,
Tq'' = 0.025 s (X2 = 0.11, X0 = 0). Elplek 0.995 solved the network as such and
ran the three-phase fault with no old initial state.

| Quantity | Value |
|---|---|
| Prefault F1 | 19904.0 V at 31.0 deg (line), 509.6 A at -158.1 deg |
| Prefault G2 (6 kV result box) | 5787.0 V at 11.2 deg, 1696.5 A at -8.3 deg |
| Initial G2 (6 kV result box) | internal 7523.9 V at 32.4 deg, 1765.6 A at -46.9 deg |
| CTM (20 kV side of T2) | 529.3 A at 163.2 deg at 0 s, 484.3 A at -172.5 deg at 11 s |
| Export | `exports/sync_yd_generator_fault_three_phase.txt` (CT1, CT7, CTM) |

G2's box shows its source at 40 deg (line), the SLD angle plus the 30 deg
display lead, so the angle is taken in the 6 kV frame.
`../compare_sync_yd_generator_fault.py` places the internal voltage at
10 + 30 = 40 deg in the unshifted network and reproduces both G2 boxes
(1765.5 A at -46.88 deg initially). It matches CTM within 0.72 A and
0.13 deg, CT7 within 0.62 A and 0.05 deg and CT1 within 6.2 A and 0.05 deg.
F1's prefault box differs from the model by about 1 A, as in the case above,
where T1's default magnetizing current is left out.

## Generator, feeder and load (load flow)

`lf_generator_load.sld` is `asm_coupled_fault.sld` with Asm1 replaced by load
Ld1 (5 MVA, PF 0.9 at 20 kV, multiplier 1) on bus B3 and the short circuit
replaced by a 6 kV generator G1 (`Gener_u_img_m`, W = 3 MW, Vn = 6 kV, the
machine data of `sync_yd_generator_fault.sld`) on the 6 kV side of T1. Elplek
0.995 ran "Load Flow calculation".

| Quantity | Value |
|---|---|
| F1 | terminal 20000.0 V at 30.0 deg, internal 20053.1 V at 30.1 deg, 84.31 A at -59.0 deg, S = 2.9207 MVA at 59.0 deg |
| Ld1 | 20000.0 V at 30.0 deg, 144.3 A at -25.8 deg, S = 5 MVA at 25.8 deg |
| G1 | terminal 6000.5 V at 30.9 deg, internal 5981.8 V at 35.7 deg, 289.6 A at 5.5 deg, S = 3.0098 MVA at -4.6 deg |

`../compare_load_flow_generator.py` reproduces every box within its display
resolution with `solve_load_flow` and T1's magnetizing branch, taking the
displayed 6000.5 V as G1's set point. With 6000 V, G1's reactive power differs
by about 17 kvar. `../compare_load_flow_unconnected.py` reproduces the boxes,
6000.5 V included, from `Vn` = 6000 V with Elplek's "unconnected" flag.

## Generator, feeder and two loads (load flow)

`lf_generator_two_loads.sld` is `lf_generator_load.sld` with a second load
Ld2 (`Load_d_img_m`, 2 MVA, PF 0.8 at 6 kV, multiplier 1) on G1's 6 kV bus.
Elplek reads `.sld` files only with CRLF line endings; with LF endings it
opens an empty diagram. Elplek 0.995 ran "Load Flow calculation".

| Quantity | Value |
|---|---|
| F1 | terminal 20000.0 V at 30.0 deg, internal 20053.1 V at 30.2 deg, 112.2 A at -37.1 deg, S = 3.8859 MVA at 37.1 deg |
| Ld1 | 20000.0 V at 30.0 deg, 144.3 A at -25.8 deg, S = 5 MVA at 25.8 deg |
| Ld2 | 6000.0 V at 30.4 deg, 192.5 A at -36.5 deg, S = 2 MVA at 36.9 deg |
| G1 | terminal 6000.0 V at 30.4 deg, internal 6201.5 V at 35.0 deg, 306.9 A at -19.4 deg, S = 3.1893 MVA at 19.8 deg |

`../compare_load_flow_two_loads.py` reproduces every box within its display
resolution with G1's set point at its `Vn` of 6000 V.

## Feeder and two loads, one on a free bus (load flow)

`lf_two_loads.sld` is `lf_generator_two_loads.sld` without generator G1, so
Ld2 (2 MVA, PF 0.8 at 6 kV) is alone on the 6 kV side of T1. Elplek 0.995 ran
"Load Flow calculation".

| Quantity | Value |
|---|---|
| F1 | terminal 20000.0 V at 30.0 deg, internal 20081.2 V at 30.3 deg, 202.1 A at -29.4 deg, S = 7.0022 MVA at 29.4 deg |
| Ld1 | 20000.0 V at 30.0 deg, 144.3 A at -25.8 deg, S = 5 MVA at 25.8 deg |
| Ld2 | 5958.2 V at 29.6 deg, 193.8 A at -37.3 deg, S = 2 MVA at 36.9 deg |

`../compare_load_flow_free_bus.py` reproduces every box with Ld2 as a
constant-power load.

## Two parallel generators, feeder and load (load flow)

`lf_parallel_generators.sld` is `lf_generator_load.sld` with a second
generator G2 (`Gener_u_img_m`, same machine data, Vn = 6 kV, W = 1.5 MW) on
G1's 6 kV bus. Elplek 0.995 ran "Load Flow calculation".

| Quantity | Value |
|---|---|
| F1 | terminal 20000.0 V at 30.0 deg, internal 20053.7 V at 30.0 deg, 77.54 A at -89.8 deg, S = 2.686 MVA at 89.8 deg |
| Ld1 | 20000.0 V at 30.0 deg, 144.3 A at -25.8 deg |
| G1 | terminal 6000.3 V at 31.3 deg, internal 5995.3 V at 36.1 deg, 289.1 A at 4.4 deg, S = 3.0042 MVA at -3.1 deg |
| G2 | terminal 6000.3 V at 31.3 deg, internal 5971.4 V at 33.7 deg, 145.7 A at 9.2 deg, S = 1.5143 MVA at -7.9 deg |

`../compare_load_flow_parallel_generators.py` reproduces Elplek's
parallel-generator iteration; G2 is within 0.5 V and 0.1 deg of its boxes.
`../compare_load_flow_unconnected.py` adds Elplek's "unconnected" flag and
stopping rule and reproduces every box within its display resolution.

## Load multiplier and scenarios (load flow)

`lf_load_scaling.sld` is `lf_two_loads.sld` with a global load multiplier of
1.2, Ld2's multiplier m = 0.5, and scenario B lines: Ld1 `4E6 20000 0.8 1`,
Ld2 `1E6 6000 0.9 2`. Elplek 0.995 ran "Load Flow calculation" with no
scenario and again with scenario B selected under Advanced > Load scenario
and multiplier (the selection is not saved in the file). Double-clicking a
load in this diagram gave an access-violation message, so only F1's box was
read.

| Scenario | F1 |
|---|---|
| none | internal 20080.6 V at 30.3 deg, 207.9 A at -28.0 deg, S = 7.2018 MVA at 28.0 deg |
| B | internal 20092.1 V at 30.3 deg, 208.1 A at -33.6 deg, S = 7.208 MVA at 33.6 deg |

`../compare_load_flow_scaling.py` reproduces both boxes with
`elplek_load` and `solve_elplek_load_flow`.

## Tap changer (load flow)

`lf_tap_changer.sld` is `lf_two_loads.sld` with T1's secondary system
voltage `Vs2` set to 6300 V and its tap limits `tapmin` 0.85 and `tapmax`
1.15. Elplek 0.995 ran "Load flow with tap changers" (second toolbar row)
and showed T1's tap as 0.946, with the warning "T1: Small magnetization
current. Default used.". Double-clicking Ld2 gave an access-violation
message, so T1's box gives Ld2's quantities.

| Component | Values |
|---|---|
| T1 | V1 20000.0 V at 30.0 deg, V2 6299.9 V at 29.6 deg, I1 58.76 A at -38.1 deg, I2 183.3 A at -37.3 deg |
| F1 | internal 20081.2 V at 30.3 deg, 202.1 A at -29.4 deg, S = 7.0025 MVA at 29.4 deg |

`../compare_load_flow_tap_changer.py` reproduces them with
`solve_elplek_tap_load_flow`.

## Parallel tap changers (load flow)

`lf_parallel_tap_changers.sld` is `lf_tap_changer.sld` with bus B3 widened and
a second transformer T2 beside T1 (ID 921 44): V2 6100 V, X 3 ohm and R
0.3 ohm, otherwise T1's parameters. Elplek 0.995 ran "Load flow with tap
changers" and showed taps of 0.949 (T1) and 0.964 (T2). It warned "T1,T2:
Small magnetization current. Default used." and "inconsistent voltages in
node 4", because the rated secondary voltages differ by more than 0.5 %.

| Component | Values |
|---|---|
| T1 | V1 20000.0 V at 30.0 deg, V2 6300.0 V at 29.8 deg, I1 35.71 A at -38.6 deg, I2 110.9 A at -37.3 deg |
| T2 | V1 20000.0 V at 30.0 deg, V2 6300.0 V at 29.8 deg, I1 23.54 A at -38.9 deg, I2 72.42 A at -36.9 deg |
| F1 | internal 20081.8 V at 30.3 deg, 202.5 A at -29.6 deg, S = 7.0157 MVA at 29.6 deg |

"Output voltages and tap changers" on the same file showed taps of 0.948 and
0.964, and F1 internal 20084.7 V at 30.3 deg, 208.4 A at -29.8 deg, S = 7.2205
MVA at 29.8 deg. `../compare_load_flow_parallel_tap_changers.py` reproduces
both runs.

## Given generator output voltages

Two more runs of Elplek 0.995, read with `../compare_output_voltages.py`.

"Solve net with given generator OUTPUT voltage" (first toolbar row) on
`lf_generator_two_loads.sld`:

| Component | Values |
|---|---|
| G1 | E 6209.1 V at 32.5 deg, V 6000.0 V at 30.0 deg, 193.3 A at -37.3 deg, S = 2.0092 MVA at 37.3 deg |
| F1 | internal 20053.1 V at 30.2 deg, 144.6 A at -26.0 deg, S = 5.009 MVA at 26.0 deg (the box cut the last digit) |
| T1 | V1 20000.0 V at 30.0 deg, V2 6000.0 V at 30.0 deg, I1 0.4978 A at -84.3 deg, I2 1.691 A at 84.4 deg |

"Output voltages and tap changers" (second toolbar row) on
`lf_tap_changer.sld`, tap shown as 0.945:

| Component | Values |
|---|---|
| T1 | V1 20000.0 V at 30.0 deg, V2 6300.0 V at 29.6 deg, I1 64.76 A at -38.1 deg, I2 202.1 A at -37.3 deg |
| F1 | internal 20084.1 V at 30.3 deg, 208.1 A at -29.6 deg, S = 7.2082 MVA at 29.6 deg |

## Generator on the feeder bus (load flow)

`lf_feeder_bus_generator.sld` is `lf_two_loads.sld` with bus B3 widened and
a generator G2 on it: Vn 20 kV, Rs 0.02 ohm, Xd 4 ohm, W 1 MW (ID 953 42).
Elplek 0.995 ran "Load Flow calculation".

| Component | Values |
|---|---|
| G2 | E 20002.0 V at 30.6 deg, V 20000.0 V at 30.0 deg, 28.87 A at 0.0 deg, S = 1E6 VA at 0.0 deg |
| F1 | internal 20079.1 V at 30.3 deg, 177.5 A at -33.9 deg, S = 6.1503 MVA at 33.9 deg |

`../compare_load_flow_feeder_bus_generator.py` reproduces them.

## Fault from a load flow

`lf_prefault_fault.sld` is `lf_generator_two_loads.sld` with T1 at X 8 ohm and
R 0.8 ohm, Ld2's nominal voltage at 5500 V, G1 at W 1 MW, bus B3 widened and a
short on it. Elplek 0.995 ran "Load Flow calculation" and then "Short Circuit
Calculation" in DYN mode with "use old initial state".

| Component | Load flow | Fault, initial values |
|---|---|---|
| G1 | E 6216.1 V at 30.8 deg, V 6000.0 V at 29.3 deg, 156.4 A at -52.7 deg, S = 1.6251 MVA at 52.0 deg | E 12593.2 V at 32.9 deg, V 5213.5 V at 28.6 deg, 4274.8 A at -84.0 deg |
| F1 | not read | internal 20053.2 V at 30.3 deg, 28800.7 A at -84.0 deg |

CT1 in the same fault, with the time typed into the toolbar's time box:

| Time (s) | CT1 |
|---|---|
| 0 | 4159.9 A at 94.3 deg |
| 0.010 | 4113.8 A at 94.2 deg |
| 0.049149 | 4004.4 A at 93.9 deg |
| 0.241561 | 3850.4 A at 93.2 deg |
| 1.187245 | 3412.0 A at 92.2 deg |
| 8.023367 | 2231.0 A at 92.3 deg |

Repeated with "calculate initial st.", CT1 starts at 4067.5 A at 93.6 deg.
`../compare_load_flow_prefault_fault.py` reproduces both runs.

## Fault from a load flow with tap changers

`lf_tap_prefault_fault.sld` is `lf_parallel_tap_changers.sld` with T2 moved to
its own 6 kV bus (V2 6000 V, secondary system voltage 6000 V) with G1 (the
generator of `lf_prefault_fault.sld`, W 1 MW), G2 on B3 (20 kV, Rs 0.02, X 4,
X' 0.6, X'' 0.44, T' 0.8, T'' 0.04, Xq' 0.9, Xq'' 0.44, Tq' 0.2, Tq'' 0.03,
W 2 MW) and a short on T1's secondary bus. Elplek 0.995 ran "Load flow with tap
changers", showed taps of 0.946 (T1) and 1.000 (T2) and warned "T1,T2: Small
magnetization current. Default used.". It then ran "Short Circuit Calculation"
in DYN mode with "use old initial state".

| Component | Load flow | Fault, initial values |
|---|---|---|
| G1 | E 5993.6 V at 32.0 deg, V 6000.9 V at 30.4 deg, 96.38 A at 3.8 deg, S = 1.0017 MVA at -3.4 deg | E 7316.7 V at 32.6 deg, V 5837.5 V at 30.3 deg, 867.0 A at -78.4 deg |
| G2 | E 20006.0 V at 31.1 deg, V 20000.0 V at 30.0 deg, 57.74 A at 0.0 deg, S = 2 MVA at 0.0 deg | E 35283.6 V at 32.1 deg, V 18109.2 V at 29.9 deg, 2482.9 A at -85.2 deg |
| F1 | 135.8 A at -48.7 deg, S = 4.705 MVA at 48.7 deg (internal voltage not read) | internal 20077.0 V at 30.2 deg, V 18109.2 V at 29.9 deg, 2828.6 A at -81.9 deg |

| Time (s) | CT7 (T1 primary) | CT8 (T2 secondary) |
|---|---|---|
| 0 | 5498.0 A at -84.4 deg | 867.0 A at 101.6 deg |
| 0.01 | 5481.4 A at -84.4 deg | 870.5 A at 101.4 deg |
| 0.049149 | 5439.0 A at -84.4 deg | 880.9 A at 101.0 deg |
| 0.241561 | 5373.8 A at -84.4 deg | 894.9 A at 99.9 deg |
| 1.187245 | 5243.3 A at -84.4 deg | 845.9 A at 99.0 deg |
| 8.023367 | 5124.5 A at -84.3 deg | 464.5 A at 103.3 deg |

CT1 starts at 17337.6 A at -84.4 deg. Repeated with "calculate initial st.",
the initial values are F1 internal 20000.0 V at 30.0 deg, V 18137.9 V at 29.6
deg, 2680.3 A at -80.7 deg, CT7 5210.0 A at -84.7 deg and CT8 825.1 A at 95.8
deg. `../compare_load_flow_tap_prefault_fault.py` reproduces both runs.

## Fault from a load flow with an induction motor

`lf_asm_prefault_fault.sld` is `lf_prefault_fault.sld` with T1 at X 2 ohm and
R 0.2 ohm, and the induction motor Asm1 on B1 behind the current transformer
CTA (6300 V, 2 MW, slip 0.01, pf 0.88, efficiency 0.95, Is/In 5.5, actual power
1.6 MW). Elplek 0.995 ran "Load Flow calculation" and then "Short Circuit
Calculation" in DYN mode with "use old initial state".

| Component | Load flow | Fault, initial values |
|---|---|---|
| G1 | E 6395.8 V at 30.9 deg, V 6000.0 V at 29.4 deg, 246.6 A at -67.6 deg, S = 2.5628 MVA at 67.0 deg | E 24341.0 V at 32.9 deg, V 3795.1 V at 27.5 deg, 11873.4 A at -86.0 deg |
| Asm1 | V 6000.0 V at 29.4 deg, 170.5 A at -31.9 deg, S = 1.7714 MVA at 31.3 deg | V 3795.1 V at 27.5 deg, 327.7 A at 82.8 deg |
| F1 | not read | internal 20053.6 V at 30.4 deg, 28801.2 A at -83.9 deg |

| Time (s) | CTA (motor) | CT1 |
|---|---|---|
| 0 | 327.7 A at 82.8 deg | 12112.3 A at 93.2 deg |
| 0.01 | 292.7 A at 77.9 deg | 11728.9 A at 93.0 deg |
| 0.049149 | 183.8 A at 55.7 deg | 10838.8 A at 92.2 deg |
| 0.127768 | 103.8 A at 5.1 deg | 10166.4 A at 91.7 deg |
| 0.241561 | 87.35 A at -24.8 deg | 9695.8 A at 91.4 deg |
| 1.187245 | 61.45 A at -30.1 deg | 7069.1 A at 90.9 deg |
| 8.023367 | 28.53 A at -35.5 deg | 3198.2 A at 91.1 deg |

Repeated with "calculate initial st.", the initial values are G1 E 23850.3 V at
32.4 deg, V 3716.1 V at 27.0 deg, 11635.7 A at -86.5 deg, CTA 326.5 A at 82.6
deg and CT1 11860.1 A at 92.7 deg.
`../compare_load_flow_asm_prefault_fault.py` reproduces both runs.

### Unbalanced faults on the same file

With the same load flow, the toolbar's "Line to earth fault", "Line To Line To
Earth Fault" and "Line to Line Short" were run at B3 in DYN mode with "use old
initial state" and repeated with "calculate initial st.". The phase button
selects phase a, b or c or the positive-, negative- or zero-sequence values.
Initial values from the load flow:

| Fault, phase | G1 | F1 | CT1 | CTA (motor) |
|---|---|---|---|---|
| Line to earth, a | 3806.1 A at -85.3 deg | 13871.8 A at -83.5 deg | 3725.4 A at 91.0 deg | 117.4 A at 18.1 deg |
| Line to line to earth, a | 10338.1 A at -59.9 deg | 25442.3 A at -64.6 deg | 10408.3 A at 119.9 deg | 210.6 A at 117.7 deg |
| Line to line to earth, b | 10266.5 A at 127.9 deg | 25321.5 A at 136.8 deg | 10595.5 A at -53.4 deg | 353.8 A at -69.0 deg |
| Line to line, b | 10238.3 A at 124.6 deg | 24850.2 A at 126.2 deg | 10586.8 A at -56.7 deg | 362.6 A at -72.0 deg |

All the values read, including later times, the other phases, the sequence
components and the runs from the nominal state, are in
`../compare_load_flow_unbalanced_fault.py`, which reproduces them.

## Fault from a load flow with a Y-D transformer and an earthed generator

`lf_yd_earthed_fault.sld` is `lf_asm_prefault_fault.sld` with two changes:

- T1 is an earthed-wye/delta transformer: 20000/6000 V, X 2 ohm, R 0.2 ohm,
  Io 1 A, X0 1.6 ohm, R0 0.3 ohm, neutral 0.5 + j0.5 ohm, tap 0, "+30?" 0.
- G1 has "fi" -30 deg and X0 0.05 ohm, and is earthed through 0.4 + j0.2 ohm.

The file was written by a script and **has not been opened in Elplek**. The
values below come from the same parameters entered on screen in Elplek, in the
open `lf_asm_prefault_fault.sld`, which was not saved. For the faults on B1 the
short was dragged from B3 to B1; the file has it on B3.

Load flow, phase b: G1 246.6 A at 142.4 deg, V1 6395.8 V at -119.1 deg, F1
199.5 A at -136.8 deg, CT7 61.32 A at -115.1 deg, CT1 204.7 A at -144.1 deg, CTA
170.5 A at 178.1 deg. The three unbalanced faults were then run in DYN mode with
"use old initial state". Initial values, phase a:

| Fault | G1 | F1 | CT7 | CT1 | CTA (motor) |
|---|---|---|---|---|---|
| B3, line to earth | 4137.9 A at -82.8 deg | 15590.3 A at -81.2 deg | 3328.5 A at 108.6 deg | 3946.6 A at 96.3 deg | 37.15 A at -26.2 deg |
| B3, line to line to earth | 6346.9 A at -70.4 deg | 25675.6 A at -65.3 deg | 4042.9 A at 101.5 deg | 6224.5 A at 110.0 deg | 51.42 A at 132.5 deg |
| B1, line to earth | 5706.4 A at -66.3 deg | 566.3 A at -47.1 deg | 436.2 A at -53.8 deg | 1738.0 A at -57.0 deg | 60.10 A at -77.1 deg |
| B1, line to line to earth | 28951.2 A at -91.3 deg | 4854.2 A at -82.9 deg | 4790.2 A at -84.1 deg | 14103.3 A at -84.6 deg | 847.6 A at 97.6 deg |
| B1, line to line | 27522.3 A at -89.6 deg | 4854.2 A at -82.9 deg | 4790.2 A at -84.1 deg | 13931.7 A at -84.1 deg | 834.3 A at 98.1 deg |

For the short on B1 its box gives the fault current: 7188.5 A at -63.8 deg to
earth (the same through G1's neutral), 43757.5 A at -88.9 deg line to line to
earth and 42167.1 A at -87.6 deg line to line. All the values read are in
`../compare_load_flow_yd_earthed_fault.py`.

## IEC 60909 faults with a Y-D transformer

Same network as in the previous section, again on the diagram open in Elplek,
which was not saved. The mode button was set to "IEC 60909". T1's "VAn" is 1 VA
in the diagram; 25e6 was then entered on screen, with the other parameters
unchanged. "IEC impedance correction" (Options menu) was on except where noted,
and was switched on again afterwards. Phase a, or b for balanced faults:

| Short, T1 VAn, fault | I'' | Ip | Ib | F1 | G1 | CTA (motor) |
|---|---|---|---|---|---|---|
| B1, 1 VA, three-phase | 49654.8 A | 1.2581E5 A | 36936.1 A | 4995.7 A | 31775.3 A | 1263.2 A |
| B1, 1 VA, line to earth | 7859.4 A | 19913.1 A | 7859.4 A | 456.4 A | 5972.1 A | 133.3 A |
| B1, 25 MVA, three-phase | 50671.1 A | 1.2832E5 A | 37952.5 A | 5299.7 A | 31775.3 A | 1263.2 A |
| B3, 25 MVA, three-phase | 32652.4 A | 80775.1 A | 32062.7 A | 28724.2 A | 12592.9 A | 500.6 A |
| B3, 25 MVA, line to earth | 19271.2 A | 47673.0 A | 19271.2 A | 15642.2 A | 4290.2 A | 170.6 A |
| B3, 25 MVA, three-phase, correction off | 32709.7 A | 80908.4 A | 32151.7 A | 28724.3 A | 12816.6 A | 467.5 A |

All the values read, with the line-to-line and line-to-line-to-earth faults and
the other phases, are in `../compare_iec60909_fault.py`.

### Power station

On the same open diagram, with T1 at 25 MVA, Asm1 and Ld2 were set to "not in
use" (context menu), which leaves G1 and T1 as a power station. CTA stayed as an
open end. "Vs1" of T1 was 0 and then 21e3. Phase a, or b for the first row:

| Short, Vs1, fault | I'' | Ip | Ib | F1 | G1 |
|---|---|---|---|---|---|
| B3, 0, three-phase | 32534.3 A | 80469.4 A | 31987.3 A | 28724.3 A | 12698.2 A |
| B3, 0, line to earth | 19153.6 A | 47374.0 A | 19153.6 A | 15622.1 A | 4315.8 A |
| B3, 21 kV, three-phase | 33789.5 A | 83562.2 A | 33268.6 A | 30160.5 A | 12094.1 A |
| B1, 21 kV, three-phase | 49009.2 A | 1.2407E5 A | 36937.5 A | 5179.5 A | 31775.3 A |
| B1, 21 kV, line to earth | 7853.4 A | 19880.8 A | 7853.4 A | 479.0 A | 6011.7 A |

The other values are in the same comparator.

### Line

On the same diagram, with Vs1 back to 0, a transmission line TL1 was dragged from
the component palette to the right end of B3: length 5, R1 0.1, X1 0.35, R0 0.25,
X0 1.2, B 1e-3 (per km). The short was dragged to its lower end, and later to its
middle with s1 0.3. Phase a:

| parall, position, fault | I'' | Ip | Ib | F1 | G1 | TL1 I1 | TL1 I2 |
|---|---|---|---|---|---|---|---|
| 1, end, three-phase | 5760.1 A | 12060.5 A | 5750.4 A | 5085.6 A | 2248.2 A | not read | not read |
| 1, end, line to earth | 3243.0 A | 6790.1 A | 3243.0 A | 2645.0 A | 730.7 A | 3246.1 A | 3223.6 A |
| 2, end, three-phase | 9801.5 A | 20989.3 A | 9759.8 A | 8653.7 A | 3825.5 A | 9801.5 A | 9801.5 A |
| 2, end, line to earth | 5547.4 A | 11879.4 A | 5547.4 A | 4524.6 A | 1250.0 A | 5558.3 A | 5508.7 A |
| 2, 30 %, three-phase | 19223.2 A | 43533.7 A | 19035.8 A | 16972.0 A | 7502.8 A | 19223.2 A | 0 A |
| 2, 30 %, line to earth | 11036.1 A | 24992.8 A | 11036.1 A | 9001.3 A | 2486.7 A | 11042.6 A | 27.46 A |

### Other transformer connections

TL1 was deleted and Asm1 put back in use; Ld2 stayed out of use. T1 was then
deleted and replaced from the palette by a D-Y, a Y-Y and a D-D transformer:
V1 20e3, V2 6e3, X 2, R 0.2, Io1 1, VAn 25e6; except for D-D X0 1.6 and R0 0.3;
Rg2 and Xg2 0.05, and for Y-Y Rg1 and Xg1 0.5. Phase a:

| T1, short, fault | I'' | Ip | F1 | CT1 | G1 | G1 neutral |
|---|---|---|---|---|---|---|
| D-Y, B3, line to earth | 14962.2 A | 37013.3 A | 13762.1 A | 3463.1 A | 3331.1 A | 0 A |
| D-Y, B1, line to earth | 27813.1 A | 70431.4 A | 1679.1 A | 14020.9 A | 13344.4 A | 5648.1 A |
| D-Y, "+30?" 1, B1, line to earth | 27813.1 A | 70431.4 A | 1680.1 A | 14020.9 A | 13344.4 A | 5648.1 A |
| Y-Y, B3, line to earth | 15568.3 A | 38512.8 A | 14025.4 A | 5218.1 A | 5060.1 A | 4195.4 A |
| Y-Y, B1, line to earth | 19299.0 A | 48872.4 A | 2669.1 A | 8903.2 A | 10110.5 A | 6557.7 A |
| D-D, B3, line to earth | 14962.2 A | 37013.4 A | 13762.1 A | 3999.8 A | 3847.3 A | 0 A |
| D-D, B1, line to earth | 7868.7 A | 19926.0 A | 548.7 A | 1829.7 A | 5911.5 A | 7868.7 A |

The comparator has the other faults and phases.

### Synchronous motor

With the D-D transformer in place, Asm1 was deleted and a synchronous motor MS1
put on CTA: Vn 6300, Rs 0.03, Xd 15, fi 20, X' 3, X'' 2, T' 1, T'' 0.05, ef 0.95,
Load 2e6, Xq' 5, Xq'' 2.6, Tq' 0.5, Tq'' 0.05, VAn 3e6. Phase a:

| Short, fault | I'' | Ip | Ib | F1 | G1 | MS1 |
|---|---|---|---|---|---|---|
| B1, three-phase | 51395.3 A | 1.3015E5 A | 38711.9 A | 5300.7 A | 31775.3 A | 1983.4 A |
| B1, line to line | 44397.6 A | 1.1243E5 A | 44397.6 A | 4592.0 A | 27513.5 A | 1608.2 A |
| B1, line to earth | 7875.9 A | 19943.9 A | 7875.9 A | 542.9 A | 5879.1 A | 189.9 A |
| B3, three-phase | 32686.7 A | 80856.0 A | 32125.1 A | 28724.3 A | 12430.9 A | 775.9 A |
| B3, line to earth | 14966.1 A | 37021.1 A | 14966.1 A | 13758.2 A | 3804.0 A | 221.9 A |
| B1, three-phase, correction off | 53771.5 A | 1.3628E5 A | 40038.4 A | 5179.2 A | 34635.3 A | 1905.0 A |

The comparator has the other faults and phases.

### Three-winding transformer

The D-D transformer was deleted and a three-winding transformer T14 put in its
place, with winding 2 wired to CT1 and winding 3 to a new bus B9, which feeds a
second synchronous motor MS2 through a current transformer. MS1 stayed on CTA.

- T14: Vp 20e3, Vs 6e3, Vt 10e3, X12 2, X13 3, X23 0.2, R1 0.1, R2 0.012, R3 0.03,
  VAp 25e6, VAs 20e6, VAt 10e6, Vs1 20e3, Vs2 6e3, Vs3 10e3, Rg1 and Xg1 0.5, Rg2
  and Xg2 0.05, Rg3 0.1, Xg3 0.2, Z0/Z1 0.8 (1-2), 0.9 (1-3) and 0.85 (2-3).
- MS2: Vn 10000, Rs 0.05, Xd 30, fi 20, X' 8, X'' 5, T' 1, T'' 0.05, ef 0.95,
  Load 3e6, Xq' 12, Xq'' 6, Tq' 0.5, Tq'' 0.05, VAn 4e6.

"IEC impedance correction" on and "3w trafo impedances checked" off. Phase a:

| Type, short, fault | I'' | Ip | F1 | CT1 | G1 | G1 neutral |
|---|---|---|---|---|---|---|
| YYY, B1, three-phase | 52305.6 A | 1.3142E5 A | 5172.0 A | 18597.0 A | 31775.3 A | 0 A |
| YYY, B1, line to earth | 19439.8 A | 48841.8 A | 2624.4 A | 9071.7 A | 9942.2 A | 6585.8 A |
| YYY, B3, line to earth | 15605.4 A | 38548.1 A | 13992.7 A | 5109.6 A | 4892.2 A | 4225.6 A |
| YYY, B9, line to earth | 6263.1 A | 15819.5 A | 1858.5 A | 3517.4 A | 3361.6 A | 2238.8 A |
| YYD -30, B1, line to earth | 27896.8 A | 70227.5 A | 2398.7 A | 14188.1 A | 13061.4 A | 5706.2 A |
| YYD -30, B3, line to earth | 18669.1 A | 46138.9 A | 15327.0 A | 5051.1 A | 4786.4 A | 1434.0 A |
| YYD -30, B9, three-phase | 11450.1 A | 28894.9 A | 2749.0 A | 7769.2 A | 7312.7 A | 0 A |
| YYD -30, B9, line to earth | 0 A | 0.04808 A | 1997.6 A | 1747.6 A | 1747.6 A | 5242.8 A |
| YYD +30, B9, line-line-earth | 9861.3 A | 24885.5 A | 2164.0 A | 4737.6 A | 4522.5 A | 2635.9 A |

The comparator has the other faults and phases.

### Low voltage

The same diagram, T14 as YYD +30, with these values changed and the others kept:

- T14: Vs and Vs2 400, Vt and Vs3 100, X12 24, X13 30, X23 0.004, R1 2, R2 0.001,
  R3 0.0002, VAp 1e6.
- G1: Vn 400, VAn 5e5 (Vs 0, that is, not given). MS1: Vn 400, VAn 5e4.
  MS2: Vn 100, VAn 1000.
- For 1000 V on B1: T14 Vs and Vs2 1000, X23 0.025; G1 and MS1 Vn 1000.
- G1 with VAn 1e8 for one fault, then 5e5 again.
- MS1 replaced by an induction motor Asm5: Vn 1000, then 1001, Pn 5e4, sn 0.01,
  pf 0.88, eff 0.95, IsIn 5.5, P 5e4, m 1.

"IEC impedance correction" on. Phase a:

| B1, short, fault | I'' | Ip | Ib | F1 | CT1 | G1 | Motor on CTA |
|---|---|---|---|---|---|---|---|
| 400 V, B1, three-phase | 27978.1 A | 62853.9 A | 27608.5 A | 506.2 A | 25320.3 A | 2532.0 A | 158.8 A |
| 400 V, B1, line to earth | 3615.1 A | 8121.4 A | 3615.1 A | 50.44 A | 3226.6 A | 376.0 A | 12.79 A |
| 400 V, B9, three-phase | 79876.9 A | 1.5257E5 A | 79756.4 A | 364.9 A | 1717.3 A | 1616.0 A | 101.3 A |
| 1000 V, B1, three-phase | 15963.7 A | 39968.7 A | 13806.2 A | 512.3 A | 10249.0 A | 5420.9 A | 306.0 A |
| 1000 V, G1 100 MVA, B1, three-phase | 50411.0 A | 1.3109E5 A | 50302.1 A | 512.3 A | 10249.0 A | 39883.1 A | 306.0 A |
| 1000 V, Asm5 1000 V, B1, three-phase | 15847.3 A | 39638.7 A | 13681.8 A | 512.3 A | 10249.0 A | 5420.9 A | 199.4 A |
| 1000 V, Asm5 1001 V, B1, three-phase | 15856.7 A | 39689.4 A | 13645.7 A | 512.3 A | 10249.0 A | 5420.9 A | 199.0 A |

The comparator has the other faults and phases. The diagram was not saved.

### Parallel units

The same diagram with T14 deleted and MS2 left alone on B9. G1 back to Vn 6000 and
VAn 5e6, with paral 2; Asm5 Vn 6300 and Pn 2e6. In T14's place, from the palette,
one two-winding transformer after another: V1 20e3, V2 6e3, X 2, R 0.2, VAn 25e6;
except for D-D X0 1.6 and R0 0.3; Rg1 and Xg1 0.5 on an earthed B3 side, Rg2 and Xg2
0.05 on an earthed B1 side. For the power station Asm5 was not in use. Phase a:

| T, parall, Io1, short, fault | I'' | Ip | Ib | F1 | CT1 | G1 |
|---|---|---|---|---|---|---|
| Y-D, 1, 1 A, B1, three-phase | 82437.4 A | 2.0983E5 A | 57646.5 A | 5299.7 A | 17672.0 A | 63550.5 A |
| Y-D, 3, 1 A, B3, three-phase | 38231.5 A | 94844.2 A | 36463.5 A | 28724.3 A | 31700.9 A | 31085.0 A |
| Y-D, 3, 50 A, B3, three-phase | 38322.6 A | 95075.0 A | 36565.5 A | 28724.2 A | 31602.9 A | 30988.9 A |
| Y-D, 3, 1 A, power station, B3, three-phase | 38093.1 A | 94470.1 A | 36437.0 A | 28724.2 A | 31238.4 A | 31238.4 A |
| Y-Y, 3, 1 A, B1, line to earth | 38286.1 A | 96872.9 A | 38286.1 A | 5500.1 A | 18341.3 A | 19749.8 A |
| D-Y, 3, 1 A, B1, line to earth | 68014.0 A | 1.7209E5 A | 68014.0 A | 4329.1 A | 36345.0 A | 31121.7 A |
| D-Y, 3, 50 A, B1, line to earth | 68111.8 A | 1.7236E5 A | 68111.8 A | 4310.6 A | 36469.5 A | 31095.7 A |
| D-D, 3, 50 A, B1, three-phase | 1.0263E5 A | 2.5974E5 A | 77836.0 A | 11252.9 A | 37891.3 A | 63550.5 A |

The comparator has the other faults and phase b of one. The diagram was not saved.

### Autotransformer

The same diagram with the two-winding transformer replaced by an autotransformer AT1
from the palette (the circle with three terminals) and bus B8 deleted: with B8 there,
Elplek put the secondary and the tertiary terminal on one node and showed currents of
1E12 A. B9, CT27 and Ms2 were moved to the tertiary terminal, on the right. The node
numbers at the bottom left, after a calculation, show what is connected.

AT1: V1 20e3, V2 6e3, X1 2, R1 0.2, Rg 0.5, Xg 0.5, V3 10e3, X2 0.3, R2 0.03, X3 1,
R3 0.1; D 1 for a delta and 0 for a wye tertiary. Ms2: Vn 10e3, VAn 4e6. G1 paral 2.
Phase a:

| D, short, fault | I'' | Ip | Ib | F1 | CT1 | I3 | G1 | Ms2 |
|---|---|---|---|---|---|---|---|---|
| 1, B1, three-phase | 2.4368E5 A | 6.2657E5 A | 1.6013E5 A | 7239.7 A | 27710.2 A | 2155.3 A | 2.1184E5 A | 2155.3 A |
| 1, B1, line to earth | 65713.5 A | 1.6897E5 A | 65713.5 A | 3908.4 A | 11180.0 A | 320.0 A | 54124.4 A | 320.0 A |
| 1, B3, line to earth | 21023.2 A | 52040.1 A | 21023.2 A | 16927.8 A | 5282.3 A | 27.43 A | 5217.6 A | 27.43 A |
| 1, B9, line to earth | 2.2928E5 A | 5.8825E5 A | 2.2928E5 A | 31976.7 A | 1.1226E5 A | 2.2804E5 A | 1.1008E5 A | 1234.3 A |
| 0, B1, three-phase | 4.1122E5 A | 1.0615E6 A | 3.2515E5 A | 56986.3 A | 1.9544E5 A | 3303.0 A | 2.1184E5 A | 3303.0 A |
| 0, B3, three-phase | 39951.2 A | 99915.4 A | 37321.4 A | 28724.3 A | 35005.6 A | 1464.1 A | 34325.5 A | 1464.1 A |
| 0, B9, line to earth | 10406.7 A | 27924.6 A | 10406.7 A | 1848.6 A | 22661.1 A | 9899.5 A | 22210.9 A | 507.9 A |

The comparator has the other faults and phases. CTA, the meter beside the induction
motor, showed far more than the motor's own box (59631.2 A against 4210.8 A in the
first row); the motor's box was used. The diagram was not saved.

### Mutually coupled lines

A separate network in the free part of the same diagram, 20 kV, not connected to the
rest. From the palette: "Mutual impedance", a bus on its upper and one on its lower
ends, feeder F8 on the upper and F9 on the lower bus, and a current meter between each
line and the lower bus (CT29 on line 1, CT28 on line 2, CT30 on line 3). The component
has no result box of its own.

F8: Vpp 20e3, R1 = R2 0.04, X1 = X2 0.4, R0 0.16, X0 1.6. F9: Vpp 20e3, R1 = R2 0.2,
X1 = X2 2, R0 0.3, X0 3. Lines, s1 0.3:

| Line | LengthT | R | X | R0 | X0 | B |
|---|---|---|---|---|---|---|
| 1 | 5 | 0.1 | 0.35 | 0.25 | 1.2 | 1e-3 |
| 2 | 6 | 0.15 | 0.4 | 0.3 | 1.3 | 5e-4 |
| 3 | 7 | 0.2 | 0.45 | 0.35 | 1.4 | 2e-4 |

Button "Mutual", LengthP/rm0/xm0: 1-2 5/0.15/0.8, 1-3 4/0.12/0.5, 2-3 3/0.1/0.6.
IEC 60909 mode, phase a:

| Lines, short, fault | I'' | Ip | Ib | F8 | F9 | CT29 | CT28 | CT30 |
|---|---|---|---|---|---|---|---|---|
| 2, middle of line 1, three-phase | 16633.3 A | 40543.0 A | 16633.3 A | 13281.7 A | 3422.1 A | 4073.4 A | 656.6 A | - |
| 2, middle of line 1, line to earth | 9536.1 A | 23243.7 A | 9536.1 A | 7254.3 A | 2351.6 A | 2569.6 A | 219.9 A | - |
| 2, lower bus, line to earth | 9324.8 A | 22728.7 A | 9324.8 A | 4732.7 A | 4672.3 A | 2801.4 A | 1870.7 A | - |
| 3, lower bus, line to earth | 10073.5 A | 24400.9 A | 10073.5 A | 5526.8 A | 4642.7 A | 2435.7 A | 1655.2 A | 1365.0 A |
| 3, middle of line 2, line to earth | 8129.9 A | 19159.3 A | 8129.9 A | 6220.9 A | 1976.1 A | 206.0 A | 2289.4 A | 108.7 A |
| 3, line 3 open at the lower end, middle of line 2, line to earth | 8120.2 A | 19139.6 A | 8120.2 A | 6183.1 A | 2004.1 A | 249.3 A | 2253.1 A | 0 |

The comparator has the other faults and phases. The diagram was not saved.

### Ideal transformers

The first network again, G1 paral 2, the load on B1 not in use. The transformer between
CT7 and CT1 was replaced in turn, with the button "tr" (View, Buttons) down. Two-winding:
V1 20e3, V2 6e3, X 2, R 0.2, Io1 1, X0 1.6, R0 0.3, VAn 25e6, Rg1 = Xg1 0.5 for a wye on
the B3 side and Rg2 = Xg2 0.05 for one on the B1 side, +30? 0 for Y-D and 1 for D-Y.
Three-winding: the data of T14 above, winding 3 on B9 with Ms2 (VAn 4e6). Phase a:

| Transformer, short, fault | I'' | Ip | Ib | F1 | CT1 | G1 | G1 neutral |
|---|---|---|---|---|---|---|---|
| Y-D, B1, three-phase | 1.6043E5 A | 4.0234E5 A | 1.3565E5 A | 28724.2 A | 95747.5 A | 63550.5 A | 0 |
| Y-D, B1, line to earth | 16077.8 A | 40320.6 A | 16077.8 A | 1661.6 A | 6396.8 A | 9602.1 A | 16077.8 A |
| Y-D, B3, line to earth | 24888.1 A | 62415.5 A | 24888.1 A | 14514.1 A | 19343.0 A | 18967.0 A | 0 |
| D-Y, B1, line to earth | 57275.2 A | 1.4364E5 A | 57275.2 A | 5921.6 A | 37426.8 A | 19550.4 A | 13653.3 A |
| Y-Y, B1, line to earth | 33060.7 A | 82911.3 A | 33060.7 A | 5816.3 A | 19387.7 A | 13549.6 A | 14932.4 A |
| D-D, B3, line to earth | 16593.6 A | 41614.2 A | 16593.6 A | 12131.7 A | 14895.7 A | 14606.3 A | 0 |
| YYY, B9, line to earth | 12948.3 A | 32482.2 A | 12948.3 A | 4147.2 A | 7599.1 A | 7487.3 A | 6001.3 A |
| YYD -30, B1, line to earth | 57421.8 A | 1.4405E5 A | 57421.8 A | 6767.2 A | 37717.5 A | 19409.9 A | 13688.2 A |
| YYD -30, B9, line to earth | 0 | 4.7795E-6 A | 1.9053E-6 A | 0 | 0 | 0 | 0 |

Then the component "Ideal 1:1 YD transformer" with the button up. Its parameters are
edited in the row at the bottom left. G1's bus is then at 20 kV for Elplek.

| +30?, grnd, short, fault | I'' | Ip | Ib | F1 | CT7 | CT1 | G1 |
|---|---|---|---|---|---|---|---|
| 0, 0, B3, three-phase | 2.4468E5 A | 6.2514E5 A | 2.1454E5 A | 28724.2 A | 2.1603E5 A | 2.1603E5 A | 2.1184E5 A |
| 0, 0, B1, three-phase | 2.4468E5 A | 6.2514E5 A | 1.6174E5 A | 28724.3 A | 28724.3 A | 28724.3 A | 2.1184E5 A |
| 0, 0, B3, line to earth | 20351.3 A | 51997.0 A | 20351.3 A | 8373.4 A | 11979.1 A | 10373.7 A | 10172.0 A |
| 0, 1, B3, line to earth | 3.6701E5 A | 9.377E5 A | 3.6701E5 A | 28724.2 A | 3.3836E5 A | 1.8708E5 A | 1.8344E5 A |
| 1, 1, B3, line to earth | 3.6701E5 A | 9.377E5 A | 3.6701E5 A | 28724.2 A | 3.3836E5 A | 1.871E5 A | 1.8346E5 A |
| 0, 1, B3, line-line-earth | 2.4468E5 A | 6.2514E5 A | 2.4468E5 A | 28724.2 A | 2.1603E5 A | 2.1603E5 A | 2.1184E5 A |

The last row is a rounding error of Elplek and is not in the comparator; see
`SOURCE_MAP.md`. The comparator has the other faults and phases. The diagram was not saved.

## Short circuit on a line (relay coordination and ATP/EMTP export)

`relay_coordination.sld` is `beispiel.sld` of `elplek_0995.zip` with its short circuit
moved to the middle of TL1, (384, 192), and the title "Calpos Beispiel, short circuit on
TL1". It was written by `write_sld`, not by Elplek, and Elplek 0.995 read it. The
relay coordination tests rebuild the same diagram from `beispiel.sld`.

With it open, after the button "Yv=i", Elplek 0.995's "Export diagram" wrote
`exports/relay_coordination.atp` (ATP input file) and `exports/relay_coordination.dat`
(EMTP). Their node names give Elplek's node numbers: the short circuit is numbered
after all other components (`FaultLast`), so the middle of TL1 is node 46.

The export came after the relay coordination cases, and the calculator leaves the position
of its last case in TL1's parameter s1 in memory. The two sections of TL1 in the ATP file
have 0.679 and 0.321 of its impedance and capacitance, the position the last case ("LLE",
zero sequence) showed, so the ATP test sets s1 to 0.679.

Later, in the same state, Elplek's "Save Impedances with Time" after the three-phase fault,
with the button of the distance relays at "auto", wrote
`exports/relay_coordination_impedances_three_phase.txt`.

`relay_coordination_mutual.sld` is the network of `compare_sld_mutual_fault.py`, three
lines with mutual impedances (M2), with the short circuit at the middle of line 2 and
the title "relay coordination on coupled lines". `write_sld` wrote it from that script's
drawing; the wire B15 loses its label, which a wire does not keep in the file. Elplek
0.995 read it, with no load scenario, and calculated the relay coordination cases of
`tests/test_sld_relay_coordination.py` in the order three-phase 1000 A, line to line 600
A, line to earth 600 A, line-line-earth 300 A and 700 A, three-phase 700 A ("multi Z"),
720 A and 730 A. It was not saved.
