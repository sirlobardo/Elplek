# Original Elplek source map

This map was prepared by inspecting the uploaded `elpleksource.zip` and the original Delphi units. It is a planning aid, not a claim that every dependency has been exhaustively traced.

`VALIDATION.md` gathers what the headings below say was compared with Elplek, what follows
the source only and what the port refuses.

## Application entry point and UI

- `Imagopro.dpr`: Delphi application entry point; registers forms and units.
- `Imagopas.pas`: main application form and orchestration. It imports the load-flow, short-circuit, IEC, node, component and diagram units.
- `Imagopas.dfm` and the other `.dfm` files: Delphi VCL form resources.
- `Drawcomp.pas`, `Skemadef.pas`, `Skemproc.pas`, `Nodes.pas`: diagram/component model, interactions and connectivity logic. These are tightly coupled to UI objects and global component state.

## Numerical calculation areas

- `LoadFlow.pas`: load-flow entry point `LoadFlowCalculation` and class `TLoadFlow`; the source imports `Nodes`, `Elplex`, `Compdef`, `Skemproc`, `GenVolt`, `Cmatmul` and `Matmul`.
- `IEC.pas`: IEC 60909 short-circuit entry points `IECShort`, `IECTwoPhase`, `IECEarthFault`, and `IECLineLineEarth`; depends on node topology, component data and multiple fault-analysis units.
- `Shortcir.pas`: dynamic/superposition short-circuit calculations, generator/motor models and relay/current-transformer calculations; very large and strongly coupled.
- `TWOSHORT.PAS`: phase-to-phase faults and symmetrical-component conversions. Exposes `PhaseToPhaseShort`, `PhaseToSeq`/related sequence transformations and fault-current routines.
- `earthflt.pas`: earth-fault calculations.
- `AllShort.pas`: orchestration/UI for calculations across buses and measurement points; not a good first numerical module to port.
- `GenProc.pas`: synchronous-machine parameter and equation helpers; imports `Shortcir`, so it is not yet a clean standalone numerical library.
- `Elplex.pas`, `Matmul.pas`, `Cmatmul.pas`, `Utildef.pas`, `Imagodef.pas`, `Compdef.pas`: shared types, complex/matrix utilities, component definitions and global application data. These dependencies need tracing before translating algorithms.

## Current Python load-flow path

`src/elplek/load_flow.py` implements a balanced positive-sequence Newton-Raphson
calculation over `build_ybus()`. It accepts net per-unit complex power
injections for PQ buses, accepts active power and a fixed voltage magnitude for
PV buses, fixes one slack bus voltage, and calculates slack power and PV
reactive injections from the resulting voltages. Optional per-bus reactive
limits switch a constrained PV bus to PQ at its limit. Its Jacobian is the
conventional polar-form P/Q Jacobian. Load-flow conversion of constant-power
loads for short-circuit calculations is not implemented. Focused unit tests are
in `tests/test_load_flow.py`.

Elplek's `TLoadFlow.SolveLoadFlow` (`loadflow.pas`) starts from the network
solved with the nominal sources (`FindNominalSolution` in `genvolt.pas`: each
generator's internal voltage is `Vn/sqrt(3)` at its angle, behind Rs + jXd)
and iterates on the generators' internal voltages and the load currents.
Each generator gets two equations: its one-phase power equals `W/3` (times
the number of parallel units) and its terminal voltage squared equals
`Vn^2/3`. A generator whose terminal responds to another generator's internal
voltage as to its own (`FindParallelGenerator`, in practice the same bus) is
parallel to that earlier generator: its voltage equation is replaced by
`dP/dEi*(dEr - dEr_p) - dP/dEr*(dEi - dEi_p) = 0` on the Newton corrections,
which keeps the difference of the two corrections along its power gradient.
With no right-hand side, the resulting reactive split is the end of the
iteration path rather than the solution of bus equations. A generator that
cannot change its terminal voltage (|dU/dE| <= 0.01, for example on the
feeder bus) keeps only the power equation: both its rows use dI/dE of its
own current with the terminal taken as fixed, the second row becomes
`dP/dEi*dEr - dP/dEr*dEi` with the voltage equation's right-hand side, and
if also |dI/dE| <= 0.01 (amperes per volt) the rows are those of the
identity. Its correction therefore follows its power gradient; starting from
E = Vn = U on a feeder bus it ends with no reactive power, and with a `Vn`
other than the bus voltage the right-hand side never vanishes and the load
flow does not converge. `Unconnected` flags generators and loads whose
current in a first plain solution is below a small current (0.01 A for
loads; for generators the smaller of 7 % of the current of the desired
power W at Vn and Vn/80 amperes, at least 1 A). That solution is the usual
calculation (`AdmatOper`), with the feeder impedance, nominal sources and
impedance loads; for "Load flow with tap changers" it is the tap-derivative
network. A flagged load stays a nominal impedance with identity rows. A
flagged generator gets the two rows of a generator with a fixed terminal,
and a zero right-hand side if |dI/dE| <= 0.01. `elplek_unconnected` and the
`unconnected` argument of `solve_elplek_load_flow` port this. `compare_load_flow_feeder_bus_generator.py`
(`lf_feeder_bus_generator.sld`) matches a 1 MW generator on the feeder bus:
Elplek shows it at 1 MW and 0 var. Loads get constant P and Q from `VA`,
`pf`, the load multiplier and the scenario factors. The source also handles a
"Load (current drain)" (`gCurr`): constant P and Q from its `VA` and `cosfii`,
without multiplier or scenario, starting from its current Ix + jIy
(`Drain_Mat`). Elplek 0.995 cannot use it: its palette image
`CurrDrain_a_img` is stored with `Enabled = False` in `elplek.exe`, and
`Skemadef.pas` builds component models, which both the palette and the SLD
reader need, only from enabled images. A hand-written SLD record for a drain
was missing from the diagram Elplek opened. The drain is therefore not ported:
no Elplek reference can be produced for it. `Feedmat` (`elplex.pas`) sets the feeder's internal
impedance to zero for `SolvingLoadFlow`, `AdjustVolt`, `TapLoad` and
`TapVolt`, so the feeder terminal is the slack bus at its nominal voltage; its
displayed internal voltage is computed afterwards as terminal + Z*I. There are
no reactive limits or capability curves: the generator ampacity limits
`gGen_A1..A4` only mark currents after a calculation. The toolbar also offers
"Load flow with tap changers" and "Output voltages and tap changers"
(`LoadTapCalculation` in `TapChanger.pas`, see below). The iteration stops when the mean absolute correction is
at most `1e-5` times the largest source term.

`compare_load_flow_generator.py` checks one feeder, one load and one generator
behind a transformer (`lf_generator_load.sld`) against Elplek's result boxes.
With T1's magnetizing branch, `solve_load_flow` reproduces every box within
its display resolution when the generator's PV set point is the displayed
6000.5 V; Elplek's terminal is 0.5 V above `Vn` = 6000 V because G1 is
flagged "unconnected" (see `compare_load_flow_unconnected.py` below). `compare_load_flow_two_loads.py` adds a constant-power
load on the generator bus (`lf_generator_two_loads.sld`); there Elplek's
terminal is at 6000.0 V and every box matches with `Vn` as the set point.
`compare_load_flow_parallel_generators.py` (`lf_parallel_generators.sld`)
puts G2 (W = 1.5 MW) on G1's bus and runs `solve_elplek_load_flow`
(`src/elplek/elplek_load_flow.py`), which ports this formulation: unknown
internal voltages behind Rs + jXd and unknown load currents, the nominal
start, the derivative-based parallel detection with Elplek's 1e-3 threshold
and the parallel correction condition.

Loads draw `P = VA*m*M*pf` and `Q = VA*m*M*sqrt(1 - pf^2)` per
`TLoadFlow.SolveLoadFlow`, with m the load's parameter 4 and M the global
load multiplier saved after the `)` flag of the `.sld` file. With a load
scenario A, B or C selected (Advanced > Load scenario and multiplier; not
saved in the file), `GetLoadParam` (`Skemadef.pas`) takes VA, Vn, pf and m
from the load's corresponding scenario line, falling back to the load's own
parameters when the line cannot be read. `elplek_load` ports this, and
`compare_load_flow_scaling.py` (`lf_load_scaling.sld`) matches Elplek's
feeder box with no scenario and with scenario B; ignoring the multiplier
would put F1's current 35 A away. In that diagram Elplek reported an access
violation whenever a load was double-clicked, so the loads' own boxes were
not read.

"Load flow with tap changers" (`LoadTapCalculation`, `TapChanger.pas`) lists
every two-winding transformer and iterates on its tap t, a fraction of the
secondary voltage: `TrafoTap`/`Trafomat` (`elplex.pas`) divide the primary
voltage, R1, X and the magnetizing current by 1 + t. The derivative matrix
dV2/dt comes once from a linear network (`TapDeriv`) at zero taps: feeders
and generators are sources at nominal voltage behind 0.001j ohm, loads are
constant impedances at nominal voltage (`NominalLoadPar`), and each tap is
moved by 0.01. A tap whose own derivative is below 5 % of its secondary
voltage is held at zero. Each step solves dV2/dt * dt = Vs2 - |V2| (Vs2 is
the secondary system voltage, or the rated secondary voltage), clips t to
`1/tapmax - 1 .. 1/tapmin - 1` (ratios clipped to 0.5..1.5) and reruns the
load flow (`TapLoad`); a tap at a limit stays there until the unlimited step
moves it back by more than 0.001. The loop stops when the mean relative
error before the step is below 0.005 or the mean step below 0.0005, after at
most eight steps, and Elplek shows "not converged" otherwise. `CheckMagnetizingCurrent` raises a magnetizing current
below 0.4 % of rated current (or below 1 A when no rated power is given) to
that floor, and it applies to Io/(1+t), so a positive tap can change the
magnetizing reactance. `solve_elplek_tap_load_flow` ports the iteration
(the 0.001j ohm is its `source_impedance`, which `solve_sld_load_flow` gives),
and `compare_load_flow_tap_changer.py`
(`lf_tap_changer.sld`) matches Elplek's tap of 0.946 and T1's and F1's
boxes; without the magnetizing floor F1's power would be 1 kVA off.

Transformers whose rows of dV2/dt differ by less than 1 % are parallel
(`FindParallelTrafos`). The one with the largest own derivative, m, keeps its
voltage equation; each other one, i, gets `dt_i - a*dt_m = b`
(`ModifyMatrForParallelTrafos`, `ModifyRhsForParallelTrafos`), with
`a = r_m*(V1_m + dV1_m/dt_m) / (r_i*(V1_i + dV1_i/dt_i))`,
`b = (r_m*V1_m - r_i*V1_i) / (r_i*(V1_i + dV1_i/dt_i))` and r = V2/V1 rated.
b is used in the first step only, from the `TapDeriv` solution; a is renewed
when the matrix is decomposed again, that is when a tap reaches or leaves a
limit. A following transformer is not held for a small derivative, and it
leaves its limit together with m. So taps are equal only for equal rated
ratios. `compare_load_flow_parallel_tap_changers.py`
(`lf_parallel_tap_changers.sld`: T1 20/6 kV, T2 20/6.1 kV with 1.5 times the
impedance) matches Elplek's taps of 0.949 and 0.964 and the T1, T2 and F1
boxes, and for `TapVolt` the taps of 0.948 and 0.964 and the F1 box.

`lf_parallel_tap_limits.sld`, which the port wrote, has four pairs of parallel transformers
that reach a limit: only the following one, only the one followed, both, and a following one
that is at its lower limit after the first step and leaves it as its partner moves on.
Elplek 0.9945 ran its four calculations, those with tap changers for two limits of the last
(`exports/lf_parallel_tap_limits_reports.txt`, `tests/test_sld_load_flow_tap_limits.py`). All
taps agree with the 0.01 % shown, all voltages within half a unit of the last digit and 2e-6.
Without tap changers so do the currents. With them the current of TB1, whose partner TB2
keeps the tap of the first step, was up to 0.02 A in 128 A too far until the 0.001j ohm were
ported; 0.009 A beyond half a unit are left. `TapChanger.pas` stores the voltages in 32 bits and
divides their change by 0.01, which makes the rounding error 100 times larger, and TB2 keeps the
tap that comes from it. With the voltages from Elplek's own equations, in the order of the file
and solved in 32 bits, 0.0013 A are left, less than the 0.0026 A by which the last bit of one of
these voltages moves the current; in 64 bits the same equations give the port's voltages
(`tests/test_tap_derivatives_single_precision.py`). Elplek shows "inconsistent voltages in node"
with one of these buses, because the rated secondary voltages there differ by more than 0.5 %
(`TVoltComp`), and calculates all the same; the port gives no warning.

`reference-cases/sld/lf_tap_limit_release.sld` has two regulating taps that `RemoveConstraintsIf`
releases, one from its upper and one from its lower limit. Without the release they would end
at the ratios 0.855 and 1.080; Elplek 0.9945 shows 0.906 and 1.007, as the port does. The five
taps agree with the digits shown, the currents and voltages within half a unit of the last
digit and 1e-5 (`exports/lf_tap_limit_release_reports.txt`,
`tests/test_sld_load_flow_tap_release.py`).

"Solve net with given generator OUTPUT voltage" (`SolveNetWithGivenOutputVoltages`
in `genvolt.pas`, problem `AdjustVolt`) is linear. Feeders are slack buses,
loads constant impedances at nominal voltage (the `Loadmat` branch for
problems other than `SolvingLoadFlow` and `TapLoad`), generators internal
voltages behind Rs + jXd. Elplek solves once with nominal sources
(`FindNominalSolution`), computes dU_i/dE_j at the generator terminals
(`CalculateGeneratorVoltageDerivative`) and corrects E once so that each
terminal is at `Vn` at its angle (`FindInternalVoltages`); a parallel
generator (`FindParallelGenerator`) is given the internal voltage of the
generator it is parallel to, and a generator with |dU/dE| <= 0.001 or a
nominal source below 0.1 V keeps its source. Without generators Elplek falls
back to `SolveNet`, the same linear network. "Output voltages and tap
changers" (`TapVolt`) is the tap iteration around this calculation.
`solve_elplek_output_voltages` and `solve_elplek_tap_load_flow(...,
calculation="output_voltages")` port them. `compare_output_voltages.py`
matches the tap case (`lf_tap_changer.sld`, tap 0.945) and the generator case
(`lf_generator_two_loads.sld`).

The generator case depends on where the transformer's resistance is.
`Trafoimp` (`elplex.pas`) puts all of it in the primary winding (`cc11.x :=
R1e`, `R2 := 0`) and half the leakage reactance on each side. With both
terminals of T1 held in phase, half the 1 A magnetizing current drops 0.1 V
across the 0.2 ohm, 8.7e-6 rad, and 1.7 kW crosses T1. Earlier comparisons
split the resistance between the sides and missed this (0.15 A in G1's
current, about 1.5 kVA in the powers). It is not an effect of Elplek's
single-precision arithmetic: evaluating its equations with every stored value
rounded to single precision moves G1's and F1's powers by about 5 VA only.

In the parallel-generator case, with the displayed 6000.3 V as set point, G1
matches its boxes and G2 is within 0.5 V and 0.1 deg; Elplek's G2, with half
the power, absorbs more reactive power than G1, and the reproduction does
too.

`compare_load_flow_unconnected.py` explains the terminal offsets of 0.5 and
0.3 V and that residual split difference. In the plain solution G1 carries
14.4 A (one generator) or 12.3 A (parallel), below its limit of 20.2 A, so
Elplek flags it although it is connected; G2's limit is 10.1 A and it is not
flagged. G1's second row is then no longer the derivative of its voltage
equation, the iteration converges linearly (16 and 11 iterations instead of
3 or 4) and Elplek's stopping rule ends it at 6000.48 and 6000.34 V. Run in
volts, amperes and ohms with that rule, `solve_elplek_load_flow` matches
every box of both cases within display resolution, with `Vn` as the target.
With Ld2 on the bus G1 carries 48.3 A, is not flagged, and ends at 6000.0 V,
as Elplek shows. Isolated generators and loads are compared in
`lf_parallel_tap_limits.sld`: a generator with nothing connected keeps its nominal voltage
without current, one with only an unloaded transformer keeps its nominal internal voltage in
the load flow (404.4 V behind the transformer) and has its nominal voltage at its terminal with
given output voltages (406.5 V), and loads without supply have no voltage and no current.

`compare_load_flow_free_bus.py` removes the generator, leaving Ld2 alone on
the 6 kV bus (`lf_two_loads.sld`): Elplek shows 2 MVA at 5958.2 V, matched by
a PQ load, whereas a constant impedance would give 5958.8 V and 1.973 MVA.

## Dynamic synchronous-generator path

The single-machine time-domain EarthShort path is now matched against every
exported baseline CT1 phase and residual-current sample. The relevant source
path is:

- `Shortcir.pas`: `ShortCircuit` creates the generator/motor state model;
  `Calc_dIdV` couples machine-current changes to network-voltage changes;
  `TGenMot.RotorDQEquations` integrates rotor winding currents with the
  trapezoidal method; and `TGenMot.TraFDQPVolt` advances the machine state and
  updates the network source terms at each time step.
- `Shortcir.pas`: `GetGenPar` reads stator resistance, d-axis reactances and
  time constants, plus transient/subtransient q-axis reactances and time
  constants. It assigns the internal `Rot_res=0.3` estimate to the rotor
  resistance field in its parameter record.
- `GenProc.pas`: `SolveGenPar`, `SolveInductances`, and `SolvePhysPar` convert
  the reactances and short-circuit time constants into the physical winding
  parameters used by the dynamic equations. `SolveGenPar` uses source defaults
  `Mdp/Mf=0.5`, `Rf=0.3`, `Rd=0.1`, `Rq=0.2`, and `Rp=0.1`; these winding
  resistances are not SLD inputs. `SolveInductances` finds the mutual inductance
  with which the short-circuit current of the machine alone has the amplitude
  `1/X' - 1/X` for `Td'`; `SolvePhysPar`, with `Mdp/Mf=0.5`, is only for data
  without such a solution. Until this was corrected the port had `k2` in place of
  `k1` in `y1o := Rf*ifo+k1*Rd*ido` of `inductances`, found no solution and always
  used `SolvePhysPar`. This gave errors of up to 0.2 % and 0.35 degrees in the
  first second of every fault with a synchronous machine.
- `earthflt.pas`: the fault is solved through the positive-, negative-, and
  zero-sequence networks, then the resulting sequence currents are converted
  and combined for phase and residual-current outputs.

The `faultest.sld` generator supplies `Rs=0.0044`, `Xd=2.39`,
`Xd'=0.3445`, `Xd''=0.26`, `Td'=0.8433 s`, `Td''=0.0251 s`, `X2=0.26`,
`X0=0`, `Xq'=0.534`, `Xq''=0.26`, `Tq'=0.123 s`, and `Tq''=0.02 s`.
`src/elplek/synchronous_machine.py` now ports the conversion from these
reactances and time constants to rotor inductances and resistance assumptions,
provides a trapezoidal update for the four rotor winding currents, and includes
a Newton-coupled one-machine step with a network-current solver.
`src/elplek/dynamic_fault.py` adapts a one-source `Network` to that hook by
solving the fault in all sequence networks, calculating their linear `dI/dV`
sensitivity once, and reusing it during rotor iterations. The source positive-
sequence current is projected into Elplek D/Q coordinates. When the callback
provides that linear sensitivity, the dynamic step uses Elplek's direct coupled
rotor/network matrix; arbitrary callbacks can use the numerical 2x2 Newton
fallback. This remains a one-machine port, not Elplek's full multi-machine
`dIdV` matrix.
`initialize_rotor_state`
now ports Elplek `InitialRotorCurrents` when
the initial D/Q voltage corrections are provided. The one-machine linear
equations from `ConstrVeq` are now solved by
`solve_initial_rotor_voltage_corrections`; it estimates the network current
sensitivity by a centered voltage perturbation and uses the generator's
positive-sequence stator current, matching `ConstrVeq`. The phase-A sum of all
three sequences is retained for CT comparisons. `initialize_dynamic_fault_rotor_state`
can derive that prefault current from the explicit linear admittances in a
one-source `Network`, or accept a load-flow current for constant-power loads.
`simulate_coupled_rotor_steps` now advances a supplied initial state over
nonuniform intervals and holds the prefault field excitation. The script
`python-port/reference-cases/compare_earth_fault_dynamic.py` compares all 28
CT1 samples for phase currents `Ia`, `Ib`, `Ic` and residual current `Isum` in
the baseline, T1 R/X doubled, Z1 R/X doubled, and Z1 resistance-only cases;
it also compares CT1/CT7 phase currents for A-B line-to-line and three-phase
faults, and phase and residual currents for an A-B-to-earth fault. At CT1,
errors stay below 1.2 A, or 1.8 A for line-to-line-to-earth, and 0.08 degrees. CT7
is compared using T1's 11:1 current ratio, with errors below 13 A and 23 A. This
network leaves out the no-load current of T1; `compare_sld_dynamic_fault.py` has it
and agrees within half of the last printed digit. A separate steady-state residual comparison covers all four
EarthShort cases and matches within 0.08%. For this
EarthShort path, Elplek uses the normal
generator impedance Xd for both the initial fault network and later steps;
the separately printed subtransient Thevenin values are not the impedance
selected by that path. The prefault current is calculated from the explicit
linear-admittance network when no precomputed load-flow state is supplied.
As in `TraFDQPVolt` without asynchronous machines,
`simulate_coupled_rotor_steps` splits every grid interval longer than
`maxalldt = 0.1` s into `int(dt/0.1) + 1` local steps. See `mixed_machine_fault.py` for
several synchronous machines, and the next section for constant-power prefault
loads. The
exported `I1`/`3I2` columns are not treated as symmetrical components because
they do not reconstruct from Elplek's exported phase currents.

## Dynamic fault from a load flow

`CopyPosSeqResults` (`elplex.pas`) saves every component's results after a
load flow or output-voltage calculation, and with "use old initial state"
`ShortCircuit` starts from them. Feeders and generators keep their internal
voltages from the load flow behind their own impedances, `LoadImped` turns
each load into the saved V/I, `Trafoimp` uses the saved taps, and the rotors
start from the saved currents (`PutLDCurrVolt`). With "calculate initial st."
Elplek solves the network with nominal sources and nominal load impedances
instead. `src/elplek/elplek_prefault.py` ports the first option on top of
`solve_elplek_load_flow` and `mixed_machine_fault.py`.

`compare_load_flow_prefault_fault.py` (`lf_prefault_fault.sld`) checks one
feeder, one generator and two loads. The load-flow boxes and F1's fault
current match within display resolution, CT1 and G1 within 1.0 A (0.02 %) and
0.05 degrees from 0 to 8 s; from the diagram all of them match within display
resolution (`compare_sld_dynamic_fault.py`). The other readings of the source are ruled
out: the nominal load impedance would give 4294.9 A for G1 and the nominal
state 4202.2 A, where Elplek shows 4274.8 A.

`compare_load_flow_tap_prefault_fault.py` (`lf_tap_prefault_fault.sld`) starts
from "Load flow with tap changers" with two generators of different data on
different buses, and a short behind the tapped transformer T1. The taps
(0.946 and 1.000) and the load-flow boxes match within display resolution,
except F1's power, which is 106 VA (0.002 %) away; that was not traced. The
fault currents match within 0.8 A and 0.06 degrees from 0 to 8 s. T1 keeps the
saved tap: at tap zero CT7 would carry 5228.7 A, where Elplek shows 5498.0 A.
With "calculate initial st." Elplek shows 5210.0 A, which is the nominal state
with T1 at its tap parameter, zero. `load_flow_prefault_state` takes the
network with the tap load flow's taps.

`negative_loads.sld` has loads with a negative VA, a negative pf and both, and
`tests/test_negative_loads.py` compares them with Elplek 0.9945: the load flow, and the
three-phase fault from the nominal state and from the load flow. Of the 84 values, the parts of
the phase currents, 78 are within half a unit of the fourth digit, and the other six at most
0.0015 A beyond. Elplek measures these currents on the other side of the bus, where the current
of the line comes from the difference of two voltages in 32 bits; with this arithmetic the
port's equations scatter by up to 0.001 A, but do not give Elplek's last digits. With the sign
of VA left out the fault is 1399.7 A, where Elplek shows 1481 A. With both negative the load is
capacitive in the load flow. `Loadmat` says "The generating PQ bus ... cannot be used in this
calculation" of every load with a VA of zero or less outside the load flow and calculates all
the same; the last such load stays on the screen. The port gives one `NegativeLoadWarning` with
all the loads whose VA is negative. It gives none for a VA of zero, in the relay coordination
calculator, nor in IEC 60909 faults, where Elplek has the message too, by its source, although
loads have no effect.

In the load flow `Loadmat` also puts 1e-7 S to earth at the bus of each load that is not
isolated, "for numerical reasons": 1.2 mA per load at 20 kV and 23 mA at 400 kV. The port left it
out until this comparison, where the current transformers showed 0.005 A more than the loads. It is
`LOAD_CONDUCTANCE` now. The angle in Elplek's export after a load flow, which has seven digits,
confirms it (see "ATP export").

Asynchronous machines have no code of their own in `loadflow.pas`: they are the
constant impedance of the nameplate equivalent (`ASMotmat`). In the fault,
`PutLDCurrVolt` takes the machine's prefault voltage and current from the saved
results, and its slip still comes from the nameplate (`AsMotLoad`).
`load_flow_fault_network` removes the steady impedance and adds the dynamic
machine from the load-flow voltage and current.

`compare_load_flow_asm_prefault_fault.py` (`lf_asm_prefault_fault.sld`) adds a
2 MW motor to the one-generator case, with T1 at 2 ohm. The load flow matches
within display resolution, and in the fault so does the motor; G1 and CT1 are
within 0.5 A in 12 kA. A motor starting from the nominal state would give 315.4 A at 80.7 degrees.

### Unbalanced faults from a load flow

`elplek_unbalanced_fault.py` follows `EarthFault` (`earthflt.pas`) and
`PhaseToPhaseShort` (`twoshort.pas`). Their negative- and zero-sequence
networks are constant and have no sources, so the fault is equivalent to an
impedance in the positive-sequence network: `Z2 + Z0` for phase A to earth,
`Z2` for A-B, and `Z2` in parallel with `Z0` for A-B to earth. The machine
equations are those of the three-phase fault. The third-harmonic source
(`AdditionalVoltageSource`) is disabled in Elplek 0.995.

| Element | Negative sequence | Zero sequence |
|---|---|---|
| Feeder | `R2 + jX2` | `R0 + jX0 + 3Zg` |
| Generator | `Rs + jX2` | `Rs + jX0 + 3Zn`; `Zn` is `1e6 + j1e6` ohm when unearthed |
| Asynchronous machine | equivalent circuit at slip `2 - s` (`Znegseq`) | open |
| Load | V/I of the load flow | open |

`compare_load_flow_unbalanced_fault.py` runs the three faults on
`lf_asm_prefault_fault.sld`, from the load flow and from the nominal state.
All vector errors are within the resolution of the displayed angles.

`compare_load_flow_yd_earthed_fault.py` replaces T1 by an earthed-wye/delta
transformer and earths G1 through 0.4 + j0.2 ohm, with the short on B3 (wye
side) and then on B1 (delta side):

- `TrafoYDMat` and `TrafoYDNeg` (`elplex.pas`) with "+30?" = 0 are
  `vector_group_clock=1`. The negative sequence shifts the opposite way.
- `TrfYDzero` gives an earth path of `R0 + jX0 + 3*Zn` on the wye side and an
  open delta side. Elplek also puts a 1e6 ohm resistance to earth there, which
  is not ported.
- `Generzero` gives G1 `Rs + jX0 + 3*Zg`. Zg is the "Grounding Impedance" whose
  node coincides with the generator's neutral.

All values agree within the resolution of the displayed angles, except the motor
in the line-to-earth fault on B1 after the first instant: 0.9 A at 0.049 s and
1.2 A at 8 s. This comes from the phase shift left in this hand-made network, see
"Dynamic faults from a diagram".

D-Y transformers (delta on the high side), "+30?" = 1 and a solidly earthed generator are in
`reference-cases/sld/lf_delta_wye_earthed_generator.sld`: T1 with "+30?" = 1 and T2 with
"+30?" = 0 from a 20 kV bus to two 6.3 kV buses, with a generator, a motor, loads and a
line. Elplek 0.9945 calculated the four fault types at the middle of the line and on three
buses, from its load flow, and one at 0.1 s
(`exports/lf_delta_wye_earthed_generator_reports.txt`,
`tests/test_sld_delta_wye_earthed_generator.py`). The currents of six current transformers
agree within half a unit of the last digit shown and 1.2e-4 of the largest current in the
row (1.4 A in 8.1 kA at most). At 0.1 s Elplek shows the values interpolated between two of
its times; with the time given to the port the generator's current differs by 2 A in 4.1 kA.

The 1.2e-4 are Elplek's transformers. `Trafoimp` holds the inductances in 32 bits, and
`TrafoDYMat` takes the leakage reactance from `L11*L22 - L12*L12`. The no-load reactance is some
2900 times the leakage reactance of T1, so the rounding changes the latter by 5.2e-5, and that of
T2 by -4.1e-5. The resistance missing in the equation of the wye matters less. With both in the
faults, 46 instead of 110 of the 576 values at 0 s are beyond half a unit, by 3.7e-5 of the
largest current in the row at most (`test_the_rest_is_the_transformers_of_elplek`). In a trial
with them in the load flow too, 31 were left, by 2.1e-5 at most. Without the
rounding, Elplek's equations change almost nothing, which is why they were ruled out before. The
port keeps the exact circuit.

## IEC 60909 path

`src/elplek/elplek_iec60909.py` ports Elplek's "IEC 60909" mode. The sources are
zero and the fault is the voltage `-c Un / sqrt(3)`, so neither a load flow nor
the initial-state setting enters. Routines and values:

- `VoltageFactor`: c is 1.1 above 1000 V, 1.05 above 100 V, 1.0 otherwise.
- Feeder: Z1, Z2 and Z0 times c of its nominal voltage; its neutral is not
  multiplied.
- Generator: `Kg = c (Vs/Vn) / (1 + xd'' sin phi)`. Positive sequence
  `Kg (Rs + jXd'')`, zero sequence `Kg (Rs + jX0) + 3 Zg`. The negative sequence
  is `Kg (Kg Rs + jX2)`: its resistance is corrected twice.
- Transformer (`Trafoimp`, `TrafoImpedCorr`): `KT = 0.95 c / (1 + 0.6 xT)` on
  R, X, R0 and X0, not on the no-load reactance or the neutral.
  `CheckMagnetizingCurrent` raises the no-load current to 0.4 % of nominal, or
  to 1 A when the nominal power is not given.
  `Trafoimp` skips this for a negative current and takes the magnitude, and so does the port.
  `iec_negative_no_load_current.sld` has two equal transformers with -0.1 and 0.1 A side by side;
  in two faults Elplek's 48 numbers agree to the last digit
  (`tests/test_sld_negative_no_load_current.py`).
- Induction motor: the impedance of its starting current with R/X 0.1, 0.15 or
  0.42; the negative sequence equals the positive. Load: 1e-6 S.
- Peak current: the 20 Hz network has 0.4 times every reactance except that of
  the motors, and generators have R = 0.15, 0.07 or 0.05 Xd''. Unbalanced faults
  use the factor of the three-phase fault.
- Breaking current: at 0.1 s and for the three-phase fault only, with mu and q;
  for the others it is the initial current.

`compare_iec60909_fault.py` runs 14 faults on the Y-D network of the previous section: T1
with its nominal power not given and at 25 MVA, the short on B1 and on B3, and "IEC
impedance correction" on and off. Elplek shows magnitudes only, so angles were not compared.
The fault currents differ by at most 1.9 A in 50 kA and the component currents by at most
0.012 %. The cause is that `Trafoimp` holds the inductances in single precision and takes
the leakage reactance as a small difference of them. With its inductances, computed in its
order and rounded to 32 bits at each step, the values read with ordinary two-winding
transformers in this comparator agree to the last digit shown, those below included, but for
one Ib that is 0.0003 A beyond it. Before, more than 200 did not, by up to 12.8 A. A first
emulation had not reproduced them (`tests/test_iec_transformer_single_precision.py`). The
port keeps double precision.

Undoing one rule at a time (the double resistance correction, the unscaled motor
reactance, the uncorrected neutrals of G1 and T1, KT and Kg in the zero sequence,
the peak resistance, the no-load limit, q) makes the comparison fail. It says
nothing about the feeder's neutral, which is zero, or the exact load admittance.
System voltages of 1000 V or less and the other R/X classes have their own cases,
under "Low voltage" below.

### Synchronous motors

`SMotmat` treats a synchronous motor as a generator with these differences:

- `Kg = c (Vs/Vn) / (1 + 0.6 xd'')`: the power factor is fixed at 0.8, c belongs
  to the motor's rated voltage, and Vs is the voltage level that
  `VoltagesOfComponents` (`nodes.pas`) finds for its bus.
- `SMotNeg2`: the negative sequence is `Kg (Kg Rs + j (Xd'' + Xq'')/2)`, again
  with the resistance corrected twice.
- An X" below 0.001 ohm is refused; `SMotmat` puts 0.001 ohm there.
- `Smotzero`: the neutral is not earthed, so it carries no zero sequence.
- `BreakingCurrent`: mu as for a generator, without q.
- It counts as another component on a generator's bus, so it ends a power
  station.

`compare_iec60909_fault.py` has 11 faults (113 values) with one on B1, in the
D-D network below. The motor current differs by at most 0.06 A and the fault
current by 1.5 A in 51 kA, as before in this network. Leaving out Kg, taking Vn
for Vs, another power factor, Xd'' in the negative sequence, its resistance
corrected once, Rs in the peak network, or no share in the breaking current each
make the comparison fail.

`reference-cases/sld/iec_large_synchronous_motor.sld`, which the port wrote, has two
synchronous motors of 120 and 50 MVA behind Y-D transformers on a 110 kV bus. Elplek 0.9945
calculated six faults on the three buses (`exports/iec_large_synchronous_motor_reports.txt`,
`tests/test_sld_iec_large_synchronous_motor.py`). The fault currents, Ip and Ib agree within
half a unit of the last digit shown, apart from 8.4 A in an Ip of 99.4 kA; the currents of
the current transformers differ beyond that by up to 0.2 A (7.4e-5). With 0.07 Xd'' for the
motor of 120 MVA the Ip on its bus would be 1723 A lower, with 0.05 Xd'' for that of 50 MVA
1042 A higher.

`reference-cases/sld/iec_synchronous_motor_ends_station.sld` is `iec_power_stations.sld`
with a synchronous motor of 30 MVA on station B's generator bus, which ends that station:
its generator and transformer get Kg and KT instead of KS. Elplek 0.9945 calculated six
faults, on the 110 kV bus and on both generator buses
(`tests/test_sld_iec_synchronous_motor_ends_station.py`). They agree as those above, within
0.2 A (5.4e-5) beyond the last digit at the current transformers. Had the station been kept,
CTB's current would change by 77 to 278 A.

`reference-cases/sld/iec_synchronous_motor_system_voltages.sld` gives the transformers of
`iec_large_synchronous_motor.sld` system voltages on the motors' side, 15 kV for 15.75 kV and
10 kV for 11 kV. Elplek 0.9945's reports of the same six faults agree within the same limit
(`tests/test_sld_iec_synchronous_motor_system_voltages.py`); with Vn in Kg the fault currents
would change by 108 to 1357 A.

These differences are the single precision of `Trafoimp` too. With its inductances one of the
120 values of `iec_large_synchronous_motor.sld` is beyond half a unit instead of 21, and none
instead of 14 and 20 in the two others. In eight diagrams with power stations or synchronous
motors 48 of 1962 are instead of 229, by 1.7e-6 of the largest current in the row at most
instead of 7.4e-5 (`tests/test_iec_transformer_single_precision.py`).

Not compared: Elplek's replacement of reactances that are not in the order
Xd'' < Xd' < Xd and Xq'' < Xq' < Xd.

### Three-winding transformers

`IecThreeWindingTransformer` ports `TrafoYYYMat` and the second, active
`TrafoYYDMat` (`elplex.pas`; an older one is commented out), `TrafoYYDNeg`
(`Twoshort.pas`), and `TrfYYYzero` and `TrfYYDzero` (`earthflt.pas`):

- `TrafoImpedCorr` is called for X12, X13 and X23, always with the voltage of
  side 1, although X23 belongs to side 2. KT12, KT13 and KT23 also multiply R1,
  R2 and R3, except in the 20 Hz network of a Y-Y-Y transformer.
- c belongs to the lower of the system voltage of side 1 (or its rated voltage)
  and the rated voltage of side 2. Only the primary power is used.
- The no-load current is not a parameter: `Trafo3wimp` sets it to
  `0.002 sqrt(V1/sqrt(3))`, at least 0.04 A.
- Zero sequence: the reactances and the resistances of the pairs are multiplied
  by the Z0/Z1 ratios. For Y-Y-D, R2 takes the 1-2 ratio twice in the pair 2-3,
  and R3 stays as it is.
- The delta bus has 1 Mohm to earth in the zero sequence.
- `TrfYYDzero` clears the voltage of the delta bus from the equation of winding
  2, but the saved coefficients, written back afterwards, contain it again. A
  fault to earth on the delta side then drives zero-sequence currents through
  windings 1 and 2. In the case below Elplek shows 1997.6 A in the feeder and
  1747.6 A in the generator for a fault current of 0 A. This looks like an error
  in Elplek; the port reproduces it.
- In a power station it counts as an auxiliary transformer, never as the unit
  transformer (compared in `iec_station_neighbours.sld`, see "Neighbours of a power station").

`compare_iec60909_fault.py` has 19 faults (198 values) on its three sides, with
Y-Y-Y and Y-Y-D. No value differs by more than 0.06 A where Elplek shows tenths
of an ampere. One common KT, KT23 from side 2, the other treatment of R in the 20 Hz network, the zero-sequence
rules of R2 and R3, the ratios, the term of the delta voltage or its angle, and
an unturned negative sequence each make the comparison fail. It cannot tell three
details, which follow the source only: the mutual reactance 1-2 without KT, the
50 Hz mutual reactances in the 20 Hz network, and the positive-sequence X23 in
one zero-sequence coefficient.

`reference-cases/sld/iec_three_winding_system_voltages.sld`, which the port wrote, has a
Y-Y-D transformer rated 115/21/10.5 kV with the system voltages 110/20/10 kV, feeders on the
110 kV and 20 kV buses and an induction motor on the 10 kV one. Elplek 0.9945 calculated a
three-phase and a line-to-earth fault on the first two buses and a three-phase and a
line-to-line fault on the third (`exports/iec_three_winding_system_voltages_reports.txt`,
`tests/test_sld_iec_three_winding_system_voltages.py`). The port's values, written down first,
agree within half a unit of the last digit shown at the fault and at the three current
transformers, Ip and Ib as well. Each system voltage is the voltage of faults on its bus;
without one, the three-phase current there would be 746 to 850 A higher.

`reference-cases/sld/iec_three_winding_earthed_delta.sld` adds a 10 kV feeder, an earthed
source, to the delta bus of that file. Elplek 0.9945 calculated six faults: line-to-earth on
the 110 kV bus, line-to-earth and line-to-line-to-earth on the 20 kV bus, and three-phase,
line-to-earth and line-to-line-to-earth on the delta bus
(`tests/test_sld_iec_three_winding_earthed_delta.py`). All agree within half a unit of the
last digit shown. In the line-to-earth fault on the delta bus, 14.3 kA, Elplek shows the
zero-sequence currents of `TrfYYDzero` on the wye sides (808 A in CT1, 145 A in CT2), and
the port has the same.

`reference-cases/sld/iec_three_winding_low_voltage_primary.sld` has the same network with
the primary at low voltage: 2 MVA, rated 1050 V / 21 kV / 10.5 kV, system voltages
1000 V / 20 kV / 10 kV, and the feeder at 1000 V. Vs1 moves the c of KT below the 1000 V
limit, 1.05 instead of the 1.1 of the rated 1050 V. Elplek 0.9945 calculated the same six
kinds of fault (`tests/test_sld_iec_three_winding_low_voltage_primary.py`); all agree within
half a unit of the last digit, Ip and Ib as well. With the rated voltage in place of Vs1 the
three-phase fault on the 10 kV bus no longer agrees.

Not compared: a transformer at a power station. Elplek's option "3w trafo
impedances checked", which reduces a reactance larger than the sum of the other
two, was off; the manual asks for consistent values. It is ported and was compared in
dynamic faults only, see "IEC 60909 faults from a diagram".

### Low voltage

The rules that change at low voltage, with their limits as the source has them:

| Routine | Rule |
|---|---|
| `VoltageFactor` | c is 1.1 above 1000 V, 1.05 above 100 V, 1.0 up to 100 V |
| `Genmat`, `SMotmat` | 20 Hz resistance 0.15 Xd'' below 1000 V; from 1000 V 0.07 Xd'', or 0.05 Xd'' from 100 MVA |
| `ASMotmat` | R/X 0.42 up to 1000 V; above, 0.1 from 1 MW per pole pair, else 0.15 |

A 1000 V network therefore has the low-voltage c and induction motors, but the
high-voltage resistance of synchronous machines. A generator uses its system
voltage for the limit, a motor its rated voltage.

`compare_iec60909_fault.py` has 13 faults (161 values) in the network of the
three-winding transformer, with 400 V or 1000 V on B1 and 100 V on the tertiary.
No value differs by more than 0.07 A where Elplek shows tenths of an ampere.
Moving any of these limits to its other side, or using the high-voltage value of
a class below it, makes the comparison fail.

One fault is not in the comparator: line to line to earth on B1 at 400 V with the
Y-Y-D transformer.

| Phase | Elplek I'' | Port I'' | Elplek F1 | Port F1 |
|---|---|---|---|---|
| a | 24805.9 A | 24804.3 A | 443.2 A | 442.6 A |
| b | 23659.3 A | 23660.9 A | 433.8 A | 434.4 A |
| c | 5.528 A | 0 A | 7.911 A | 8.023 A |

Phase c is not faulted, so Elplek's 5.528 A is an error of its solution. With
Y-Y-Y it shows 0 A and agrees with the port. The cause is Elplek's 32-bit arithmetic: in
the zero sequence only the 1 Mohm resistance fixes the voltage of the delta bus, so a
rounding error of about 1e-6 A becomes about 1 V there instead of 0 V, and the leftover
term described above carries it into winding 2.

`tests/test_iec_delta_single_precision.py` repeats Elplek's equations and its solution with
every stored number in 32 bits. It gives 24805.9, 23659.3 and 5.526 A, and 443.2, 433.8 and
7.911 A in F1; without the rounding the same equations give the port's currents. The error
depends on the order of the components in the diagram, which numbers the equations. Of the
5040 orders of the seven components 6 % give an error above 1 A, in phase c 3.3, 5.5 or 6.0 A.
The diagram was not saved, so its own order is not known; 21 orders give the values above and
also those that Elplek showed for the line to earth faults on B1 at 400 V and 1000 V. In the
same emulation other orders change the line to earth current by up to 0.7 %, which was not
seen in Elplek. The port keeps the exact solution.

A feeder at 1000 V, with c = 1.05 for itself and for the faults on its bus, was compared in
`iec_three_winding_low_voltage_primary.sld` ("Three-winding transformers"); with c = 1.1 at
1000 V the faults there no longer agree.

`reference-cases/sld/iec_low_voltage_side.sld` has faults on the low-voltage side itself: two
D-Y transformers of 1 MVA and 300 kVA from 13.8 kV to 400 V, one solidly earthed and one with
a system voltage of 380 V, "+30?" = 1 and an impedance in the neutral, with a cable and motors
on the 400 V buses. Elplek 0.9945 calculated ten faults, all four types among them
(`exports/iec_low_voltage_side_reports.txt`, `tests/test_sld_iec_low_voltage_side.py`). The
port's values, written down first, agree within half a unit of the last digit shown and 3.4e-5
of the largest current in the row (at most 0.9 A, in an Ib of 30 kA). With c = 1.1 none agrees.

26 of the 380 values are beyond half a unit. With the inductances of `Trafoimp` rounded to
single precision, in its order and with its 0.57735, 3 are, by 1.1e-5 at most: the leakage
reactance of 9.2 ohm is there the difference of numbers near 10000 ohm. This is the cause
of the first comparisons as well.

Not compared: faults at the low-voltage side of a two-winding transformer. Those of `ex3.sld`,
Y-Y ones to 400 and 660 V, only bring the current of their motors to a fault at high voltage.

### Power stations

`FindPowerStations` (`nodes.pas`) marks the generators of a bus and the first
transformer there whose far voltage is more than 1.2 times the generator's, if
the bus has nothing else except other transformers, wires, current transformers
and relays. `TrafoImpedCorr` and `Genmat` then use:

- fault elsewhere: one factor for the transformer and its generators,
  `KS = (Vs/Vg)^2 (Vt/V)^2 c / (1 + |xd'' - xT| sin phi)`, with Vs and V the system
  and rated voltage of the far side, Vt the transformer's rated voltage on the
  generator side and xd'' divided by the number of generators;
- fault on the bus of any generator (`short_pwr`): KT = 1 and the ordinary Kg,
  also in stations elsewhere in the network;
- fault on a station's bus that has an auxiliary transformer as well
  (`ShortNearPowerStation`): if the short is drawn on the branch to that transformer,
  `KT = c / (1 - xT sin phi)`, with c of the far side and sin phi of the station's first
  generator, in all stations of the network; otherwise as before. The argument
  `fault_at_auxiliary` tells which, and a fault there without it is refused.

The same comparator runs 11 more faults with the motor and the load on B1 not in
use, so that G1 and T1 form a station: on B3, on B3 with T1's Vs1 at 21 kV, and on
B1. They agree as the others do (at most 1.4 A in 49 kA). When a transformer's
system voltage is given, Elplek also uses it as Un of a fault on that voltage
level; callers pass it as `system_voltage`.

`reference-cases/sld/iec_power_stations.sld`, which the port wrote, has two stations on a
110 kV bus, A with two generators and B with one, and a current transformer on the 110 kV side
of each. Elplek 0.9945 calculated the four faults on that bus and the three-phase and
line-to-line faults on each generator bus, the short circuit dragged there on the screen
(`exports/iec_power_stations_reports.txt`, `tests/test_sld_iec_power_stations.py`). The port's
values, written down first, agree within the last digit shown or 3e-5 of the largest current
of a row, Ip and Ib as well. This checks KS with several generators, whose xd'' Elplek divides
by their number (not dividing would move CTA's current by 15 A in 1991 A), and a station away
from a fault on another generator's bus, which then has KT = 1 and the ordinary Kg.
Auxiliary transformers were compared from a diagram, see "Auxiliary transformer of a
power station".

### Parallel units

"paral" of a generator and "parall" of a two-winding transformer put one unit in
place of n equal ones (`nGenP`, `GetACSpar`, `ReadGenReact`, `GenCorPar`,
`Trafoimp`, `GeneratNeg2`, `Generzero` and the `...zero` routines):

- every impedance is divided by n, the neutral impedances too;
- a generator's power is multiplied by n, so xd'', Kg and the breaking factor are
  those of one unit;
- a transformer's power is not. `TrafoImpedCorr` then gets its reactance divided
  by n, so `KT = 0.95 c / (1 + 0.6 xT / n)`, not the factor of one unit;
- the no-load current is multiplied by n, but its lower limit of 0.4 % stays that
  of one unit;
- in a power station `Genmat` passes the undivided reactance and `Trafoimp` the
  divided one to the same routine. The generators get KS with xT, the
  transformers KS with xT/n.

Lines have "parall" as well; give them as one equivalent line. Motors and
three-winding transformers have no such parameter.

The comparator runs 20 faults with two parallel generators and one or three
parallel transformers: Y-D, also as a power station, Y-Y, D-Y and D-D. Predictions
were saved before Elplek was read. Undoing one of these rules at a time (13
variants) makes the comparison fail in 2 to 20 cases.

With three transformers and Io1 1 A, Elplek's currents differ by up to 0.02 %: 7 A in the 68
kA line-to-earth fault of D-Y, and in CT1 6.9 A of 37.6 kA with Y-D. That is more than with
one transformer, and their limits in the comparator are three times as wide, set after
reading. This is the rounding of the inductances told above, and disappears with those of
Elplek: the leakage reactance is a third, so the two numbers it is the difference of are
closer. Two checks support it. With Io1 50 A, which makes those numbers smaller, the same
Y-D and D-Y faults agree to 0.2 A; and Y-Y, which uses the leakage directly, agrees to the
last digit.

### Autotransformers

`AutoTrafoMat` with `AutoTrafoeqD` and `AutoTrafoeqY` (`elplex.pas`),
`AutoTrafoYDNeg` (`Twoshort.pas`) and the first `AutoTrafozero` (`earthflt.pas`; the
two after it are commented out) are ported as `IecAutotransformer.equations`. With
P = V1, S = V2, T = V3, currents into the transformer, r = (P - S)/S and the
impedances Z1 (series winding), Z2 (common winding) and Z3 (tertiary):

- the series winding: `U1 - (P/S) U2 = Z1 I1 + r Z2 (I1 + I2)`. With a delta
  tertiary Elplek has `I1 - I2` there, with a wye the sum. The short-circuit
  impedance seen from the primary is then `Z1 + r (r + 2) Z2` with a delta and
  `Z1 - r^2 Z2` with a wye, where the two windings give `Z1 + r^2 Z2`. The readings
  confirm Elplek's signs, and the port keeps them. Only with Z2 = 0 do the three agree;
- the ampere-turns: `P I1 + S I2 + T I3 = 0`, the delta current turned by 30 degrees;
- the tertiary, delta: `U3 = (T/S) U2` turned by 30 degrees. Z3 is not used;
- the tertiary, wye: `U3 = (T/P) U2 + r (T/P) U1 + Z3 I3`. At no load and rated
  voltages this is not V3: 26.3 kV instead of 10 kV with the data of the comparison. With a
  load there the powers of the three sides do not add up either: `AY` of
  `distance_voltage_before.sld` takes 14.7 MW and gives 57.3 MW in the port's load flow. Each
  calculation gives a `WyeTertiaryWarning`, which Elplek does not have;
- the zero sequence has the same impedances, and three times the neutral impedance in
  the common winding. With a delta tertiary the winding voltages are zero and so is
  U3, as if the delta bus were earthed. A fault to earth on it draws a large
  current although nothing there is earthed.

The component has no rated power. No correction factor is applied, and `AutoTrafoMat`
does not look at the type of problem, so its reactances stay at 50 Hz in the 20 Hz
network of the peak current.

`IsTrafo` (`nodes.pas`) does not count it as a transformer. `TVoltComp` therefore
gives all its buses one voltage level. In the case read that was 20 kV, also for
faults on the 6 kV and 10 kV buses and for the correction of the synchronous motor
on the 10 kV bus. For the same reason it ends a power station (`FindPowerStations`);
that rule was compared in `iec_station_neighbours.sld`, see "Neighbours of a power station".

The comparator runs 18 faults, nine with each tertiary connection, on all three
buses. The equations, their currents at both voltage levels included, were written
down before Elplek was read. The first predictions had the 10 kV level for the
synchronous motor and one generator unit; after the first fault read, both were set
to what the diagram has. All values agree to about the last digit shown. Undoing one
rule at a time (11 variants) makes the comparison fail in 4 to 18 cases.

A tertiary with nothing connected gets a bus of its own, whose current is zero.
`iec_autotransformer_open_tertiary_d.sld` and `..._y.sld` are the case above without the
synchronous motor. Elplek 0.995 (`Imagopro.exe` of `elpleksource.zip`) calculated a
three-phase and a line-to-earth fault on B3 and on the 6 kV bus with each tertiary, and
all values agree with the port's, written down before, within half a unit of the last
digit, Ip and Ib as well (`tests/test_sld_iec_autotransformer_open_tertiary.py`).

Elplek 0.9945 gave other values for the same eight faults: 33.4 kA instead of 30.9 kA for
the three-phase fault on B3, and the same three-phase currents with a delta and a wye.
They all fit, within half a unit (two small parts within 2e-6 of their row), an
autotransformer of two windings with `U1 - (P/S) U2 = Z1 I1 - r Zc (I1 + I2)` and
`P I1 + S I2 = 0`, where Zc = 0.01 + j0.01 ohm replaces Z2. In the zero sequence Zc has
3 Zn added; with a delta the equations become `U1 - U2 = Z1 I1` and `U2 = Zc (I1 + I2)`.
0.01 ohm is the common winding that `AutoTrafoImp` gives in the 0.995 source, used only by
the old autotransformer without a tertiary, which that source has commented out. Why 0.9945
takes that model was not found. The port keeps the calculation of 0.995.

Not compared: V2 >= V1 (Elplek warns; the port refuses it), a negative neutral reactance,
and several voltage levels in one group.

### Mutually coupled lines

`MutualMat` with `Mutualres` (`elplex.pas`) and `Mutualzero` (`earthflt.pas`; in both
files two later versions are commented out) are ported as `IecCoupledLines`. Two to
eight lines each have an upstream, a middle and a downstream node:

- every line is two pi sections, split at `s1`, the share of the length from the
  upstream end. Half of B is at the middle node, the rest at the ends in proportion
  to the sections. B takes part in the calculation in all sequences, while Elplek leaves
  that of an ordinary line out;
- the mutual impedance, `LengthP (rm0 + j xm0)` for each pair, exists in the zero
  sequence only and is divided over the sections like the lines. The pairs come in the
  order 1-2, 1-3, 2-3, 1-4 and so on;
- the reactances stay at 50 Hz in the 20 Hz network of the peak current, because
  `MutualMat` does not look at the type of problem. Those of an ordinary line are
  multiplied by 0.4;
- with one line only, Elplek keeps the positive-sequence impedance in the zero
  sequence. The port refuses fewer than two lines;
- the currents at the ends include the charging currents.

The comparator runs 13 faults on a network of its own, two feeders joined by two or
three lines of different data with `s1` 0.3: at the middle of line 1, at the middle of
line 2 and on the downstream bus, also with the downstream end of line 3 open. The values
were calculated and saved before Elplek was read, and nothing was changed afterwards.
All agree to the last digit shown, apart from one peak current 0.0006 A beyond its
rounding in 35.8 kA. Undoing one rule at a time (10 variants) makes the comparison fail
in 4 to 13 cases.

`reference-cases/sld/iec_four_coupled_lines.sld`, which the port wrote, has the same
network with four lines and six mutual impedances, and a current transformer at each
feeder. Elplek 0.9945 calculated five faults: at the middle of lines 1, 3 and 4 and on the
downstream bus (`exports/iec_four_coupled_lines_reports.txt`,
`tests/test_sld_iec_four_coupled_lines.py`). The fault currents, the currents of the two
current transformers, Ip and Ib agree within half a unit of the last digit; without the
couplings of line 4 the earth faults on line 4 and on the bus no longer agree.

`reference-cases/sld/iec_negative_mutual_impedance.sld`, also written by the port, has
three lines, with a negative mutual reactance for lines 1 and 2 and a negative mutual
resistance and reactance for lines 1 and 3. Elplek 0.9945 calculated line-to-earth faults
at the middle of lines 1 and 2 and on the downstream bus, and a line-line-earth fault at the
middle of line 3 (`exports/iec_negative_mutual_impedance_reports.txt`,
`tests/test_sld_iec_negative_mutual_impedance.py`). All values agree within half a unit of
the last digit; with the same mutual impedances made positive, no fault agrees.

In `reference-cases/sld/iec_coupled_voltage_levels.sld`, also written by the port, the
three lines are of 45, 110 and 20 kV, each between feeders of its own voltage. `TVoltComp`
gives the ends of all of them one voltage level, and without a transformer that is the
voltage of the first source it finds; the check that would warn of different sources is
commented out in `TVoltComp.Source`. Elplek 0.9945 calculated a fault on each line with
45 kV, the voltage of the feeder on node 1, and showed no warning: on the 110 kV line it
gives 45/110 of the current of that line, on the 20 kV line 45/20 of it. The port gives the
same values, those of the current transformers in the other lines included, within half a
unit of the last digit, but for one part of a current that is 1.5e-6 A beyond it, 3e-7 of
that current; it also gives a `SourceVoltageWarning` when feeders and generators of a level
differ by more than 1 %, the limit in the commented check (`exports/iec_coupled_voltage_levels_reports.txt`,
`tests/test_sld_iec_coupled_voltage_levels.py`). For a fault on such lines, the voltages of
the sources have to be looked at first. With transformers of different voltages at the lines
Elplek warns and the port refuses the diagram, see "IEC 60909 faults from a diagram"; that
was not read.

`reference-cases/sld/eight_coupled_lines.sld`, also written by the port, has eight lines, the
most Elplek has, with 28 different mutual impedances and a current transformer at the upstream
end of each line. They join a feeder to a bus with a generator, an induction motor and a load.
Elplek 0.9945 calculated six IEC 60909 faults at the middle of lines 1, 5 and 8 and eight
dynamic faults there and on the lower bus, see "Dynamic faults from a diagram"
(`exports/eight_coupled_lines_reports.txt`, `tests/test_sld_eight_coupled_lines.py`). The
fault currents, Ip and Ib agree within half a unit of the last digit, the current of each line
within that and 5e-6 of the largest in its row. Without the couplings of lines 5 to 8 no earth
fault agrees.

That coupled lines end a power station (`FindPowerStations`) was compared, see "Neighbours of
a power station".

### Ideal transformers

Elplek has two features of that name, and both are ported.

The button "ideal transformer" (View, Buttons; caption "tr") applies to every two- and
three-winding transformer: `TrafoYYEqIdeal`, `TrafoYDeqIdeal`, `TrafoDDeqIdeal` and the
ideal branches of `TrafoYYYMat` and `TrafoYYDMat` (`elplex.pas`), `...Neg`
(`twoshort.pas`) and `Trafozero`, `TrfYDzero`, `TrfDYzero`, `TrfDDzero`, `TrfYYYzero`
and `TrfYYDzero` (`earthflt.pas`). It is `ideal_transformers=True`:

- the rated ratio V2/V1, the phase shift and the neutral impedances are left;
- in the zero sequence a wye of a transformer that also has a delta winding is connected
  to earth through three times its neutral impedance, and the delta side carries no
  current. In a Y-Y-D transformer this separates windings 1 and 2;
- the autotransformer does not look at the button;
- the IEC factors of generators and power stations still use the transformer's data.

The component "Ideal 1:1 YD transformer" (`TrafoIdealYDMat`, `IdealYDzero`,
`IdealYDNeg`) is `IecIdealTransformer`. Its "+30?" is 0 for -30 degrees and n for
+30 n degrees; "grnd" 0 leaves the wye's neutral isolated, any other value earths it
solidly. `IsTrafo` (`nodes.pas`) does not count it as a transformer. It therefore does
not separate voltage levels, ends a power station and, because its shift is unknown to
`BreakingCurrent`, adds the currents of machines beyond it without turning them back.
That lowers the reduction: for a three-phase fault on B3 Ib is 2.1454E5 A, not the
1.6174E5 A of the same fault on B1.

An ideal winding can leave a bus without any zero-sequence path. `CLUdecomp` then puts
1e-10 in place of the zero pivot, and an earth fault draws a current of microamperes; the
port does the same.

The comparator runs 33 faults with two generators G1: 24 with the button, over six
connections, and nine with the component. The values were calculated and saved before
Elplek was read and nothing was changed in the calculation afterwards. All 33 agree to
the last digit shown. Undoing one rule at a time (14 variants) makes the comparison fail
in 1 to 17 cases.

One more fault was read and does not agree. For a line-to-line-to-earth fault on the
earthed wye side of the 1:1 component, where the zero-sequence impedance is exactly zero,
Elplek shows 2.4468E5 A in phases a and b, the three-phase current, and the port
423790 A, the square root of three times that. `IECLineLineEarth` (`iec.pas`) imposes
phase voltages at the fault and takes the zero-sequence current as their sum divided by
the 1e-10 pivot. An emulation of these steps in single precision gives a
zero-sequence current of zero and 244675.5 A in all three phases, phase c included,
although that phase is not faulted; in double precision it gives the port's values. The
port keeps the exact solution. The same must be expected with the button down for any
solidly earthed wye of a transformer with a delta winding, but only the component was read.

`reference-cases/sld/iec_ideal_transformer_ends_station.sld` has two power stations on one
110 kV bus, and on station B's generator bus the component, with "+30?" = 5, leading to a
third generator. Elplek 0.9945 calculated six faults with the button up and four with it down
(`tests/test_sld_iec_ideal_transformer_ends_station.py`). Nine were predicted. They agree
within half a unit of the last digit shown and 5.4e-5 of the largest current in the row
(at most 1.5 A, in 97 kA), as other Y-D transformers with small no-load currents. The component does end
station B, and station A remains one with the button down.

The tenth is a line-to-earth fault on the 110 kV bus with the button down. The wyes of both
unit transformers are then short circuits to earth in parallel, and their shares of the
zero-sequence current are undetermined. Elplek gives all of it to TA and none to TB; the port
raises "Singular zero-sequence network". With 1 ohm in TB's neutral, which leaves TA as the
only short circuit, the port gives Elplek's report. Give the neutrals impedances to
calculate such a fault.

`reference-cases/sld/iec_ideal_parallel_transformers.sld` has three stations with "parall"
above 1 and impedances to earth: two Y-Y units, three D-Y ones and four Y-D ones. Elplek
0.9945 calculated six faults with the button down and two with it up
(`exports/iec_ideal_parallel_transformers_reports.txt`,
`tests/test_sld_iec_ideal_parallel_transformers.py`). The port's values, written down first,
agree to the last digit shown. The neutral impedances are divided by "parall" with the button
down too, and the generators keep KS with the reactance of one unit.

### Transformer connections

`TrafoYYMat`, `TrafoYDMat`, `TrafoDYMat` and `TrafoDDMat` (`elplex.pas`) with the
`...Neg` routines of `Twoshort.pas` and the `...zero` routines of `earthflt.pas`
are ported as the 2x2 matrix `IecTransformer.admittance`, reduced to equivalent
wyes. Each transformer has one winding equation and one combination of both:

- Y-D and D-D combine them on the primary side, D-Y on the secondary side, and
  Y-Y uses the leakage reactance itself there instead of
  `w (L11 L22 - L12^2)`;
- R0 and X0 enter only the combined equation, as ratios of R and X, so R0 has no
  effect when R is zero;
- D-D has R instead of 3 R in its first equation, which only affects the no-load
  current, and no zero-sequence data;
- in the zero sequence every delta bus is earthed through 1 Mohm (`XLRes`);
- every wye is earthed through its own impedance, in ohms of its side.

"+30?" = 0 is clock 1 for both Y-D and D-Y, and 1 is clock 11. KT and the
power-station rules do not depend on the connection.

`compare_iec60909_fault.py` replaces T1 by each connection and runs 21 faults on
both buses, with "+30?" = 1 for D-Y as well. D-Y agrees within 0.5 A, D-D within
1.4 A in 46 kA and Y-Y to the last digit shown. Y-Y is the only one whose
equations do not take a small difference of single-precision inductances, which
supports that explanation of the remaining differences without proving it. These
readings do not test the 1 Mohm, the first equation of D-D or the leakage term of
Y-Y: changing them leaves every value within its limit.

`reference-cases/sld/iec_power_station_connections.sld` has three power stations on one
110 kV bus, with a Y-Y, a D-D and a Y-D transformer, the last with "+30?" = 5. Elplek 0.9945
calculated eight faults, on that bus and on each generator bus
(`exports/iec_power_station_connections_reports.txt`,
`tests/test_sld_iec_power_station_connections.py`). The port's values, written down first,
agree within half a unit of the last digit shown and 5e-5 of the largest current in the row
(at most 2.3 A, in 80 kA). Each station has KS whatever the connection, and only "+30?" = 5
gives the currents of the faults behind the Y-D transformer.

`reference-cases/sld/iec_transformer_shifts.sld` has the other odd values of "+30?": ten
stations on one bus, with Y-D transformers of 1, 3, 7, 9 and 11 and D-Y ones of 3, 5, 7, 9
and 11, and current transformers on the lower side. Elplek 0.9945 calculated eight faults, on
the 110 kV bus and behind a transformer of each connection
(`exports/iec_transformer_shifts_reports.txt`, `tests/test_sld_iec_transformer_shifts.py`).
The port's values, written down first, agree within half a unit of the last digit shown and
4e-5 of the largest current in the row (at most 1.8 A, in 49 kA).

Stations with D-Y transformers are in `iec_ideal_parallel_transformers.sld`, see "Ideal
transformers".

### Lines

`TrSmat` (`elplex.pas`) leaves the capacitance of a line out in IEC mode, and
`Trlinzero` (`earthflt.pas`) only replaces Z1 by Z0. `IecLine` is therefore a
series impedance without a correction factor, with 0.4 times its reactance in the
20 Hz network. Elplek's "parall" divides the impedances and multiplies the
susceptance; a short in the middle of a line splits it at "s1". Callers do both.

`TrSres` adds the charging current of the zero-sequence voltage to the currents it
shows at the line ends, although the calculation has no capacitance. A current
transformer that balances such a bus shows it too. `line_currents` reproduces
this; with a susceptance of zero it gives the series current.

`compare_iec60909_fault.py` runs 8 faults on a 5 km line connected to B3: at its
open end with one and with two parallel lines, and at 30 % of its length. All
currents agree within 0.6 A, fault currents within 0.2 A. The line is radial. A line at the
generator's voltage was compared later, see "Neighbours of a power station"; for coupled ones see "Mutually coupled lines". All lines of `beispiel.sld` but one lie
between its feeder and its generator, and its four IEC 60909 faults were compared at its
16 current transformers (see "The diagrams that come with Elplek").

## Dynamic asynchronous-machine path

This section records the `Shortcir.pas` routines that couple induction motors
and induction generators to the time-domain short-circuit calculation. Both
operating modes use the same code; the sign of the output power selects the
slip calculation.

Routines on the active path, in call order:

- `TGenMot.CalcSaveAsmPar` calls `CalcAsmotPar`, which calls `AsMotPar` and
  `AsMotLoad` (`elplex.pas`; `AsMotLoad` calls `AsMotPower` for negative
  power). It stores the `AsymPar` record: `Msr = 2*X3/(3*omega)`,
  `Ls = (X1 + X3)/omega`, `Lr = Ls`, `Rr`, `Rs`, the slip, the rotor speed
  `omegam = omega*(1 - s)`, `Zint = Rs + j*omegam*Ls`, and
  `Vint = Vmot - Zint*Imot` from the prefault terminal voltage and current.
  `omega` is computed there with the literal `3.141593`.
- `elplex.pas` `ASMotmat` stamps the machine differently in each calculation
  phase: `Zapp` (the loaded equivalent) in steady state, a voltage source
  behind `Zint = Z1 + Z3` at network frequency for the `Derivates` network
  used by `Find_dIdV`, and a pure current injection (`Ic = rhs`) in the
  `Transient` network solved at every time step.
- `Find_dIdV` solves the faulted steady state, saves each machine's
  steady-state fault current, and computes the internal voltage behind
  `AP.Zint`. `Calc_dVdI` inverts the reduced `dI/dV` matrix to `dV/dI`,
  first rotating entries that couple an asynchronous machine to a synchronous
  machine or feeder by the phase of an internal voltage.
- `CalcCurrents` calls `TGenMot.InitialVoltagesAndCurrents` (not the older
  `SolveDQVoltages`, which is commented out). Its `ConstrCurrEq` builds the
  asynchronous-machine rows of the initial-condition equations with
  `GetAsMotSteadyCurrents`, `CopydIdVreal`, `PartialElimination`,
  `dImotors_dIsources`, `RotorToRhs`, `CompleteMotMotMatrix`, and `FilldIdI`.
  The solution is the initial machine current stored by `PutVorCinit`.
- At every step, `VoltAtTt` calls `TraFDQPVolt`, which builds
  `RotorDQEquations`. Each asynchronous machine adds two rows for a complex
  current state held in a frame rotating at `omegam`. The coupling to other
  machines and feeders uses the `dV/dI` entries with clamping thresholds
  (`dVdICrit`) and flags for negative resistance, which counts as zero, and
  for capacitive coupling, which is kept. Elplek shows "negative resistance !?"
  or "capacitive impedance !?" and goes on; the port goes on as well and gives
  a `MachineCouplingWarning`. The
  self term uses `2.25*Msr/((Lr + Rr*dt/2)/Msr)` and the trapezoidal factor
  `(Lr - Rr*dt/2)/(Lr + Rr*dt/2)`. `VoltAtTt` then rotates the state by
  `exp(j*(omegam - omega)*t)` and writes it into the network right-hand side
  as the machine's current injection. `TraFDQPVolt` limits the local step to
  `1/(800*max slip)`, bounded by its global minimum and maximum steps.
- `AsmVolt` (commented out) and `AsmCurr` (its call is commented out) are
  earlier fixed-time-constant approximations and are not on the active path.

The source comments in these routines leave several choices open: the sign of
the machine-to-synchronous-machine coupling, `1.5` versus `2.25` factors,
and whether `omega` or `omegam` should be used in several places. Python ports
of these couplings need Elplek time series that exercise them.

`src/elplek/asynchronous_motor.py` now ports `CalcAsmotPar` as
`solve_asynchronous_machine_dynamic_parameters` and the rotor-current part of
`GetAsMotSteadyCurrents` as `asynchronous_machine_prefault_rotor_current`, for
motors and induction generators. Tests check the stored parameters against
the source formulas and check that the rotor current reproduces the
equivalent-circuit rotor-branch current. In the motor and generator fixtures
tested, the source's `arctan(...) + pi` phase expression selects the opposite
direction of that branch current.

`src/elplek/asynchronous_fault.py` ports the decoupled case, in which the fault
leaves the machine's `dV/dI` entries with respect to every synchronous machine
and feeder equal to zero (for example, a bolted fault between the sources and
the machine). `ConstrCurrEq` then reduces to
`x = -j*(Xk*Io + 1.5*omega*Msr*J)/(Z - j*Xk)`, where `Z = -dV/dI`,
`Xk = 2.25*omega*Msr**2/Lr`, `Io` is the prefault stator current and `J` the
`GetAsMotSteadyCurrents` rotor current. For these machines the result equals
the prefault voltage behind the transient impedance `Rs + j*(X1 + X2*X3/(X2 + X3))`
divided by that impedance. The `RotorDQEquations` self term is
`(Z/omega - j*K)*J_new = (a*Z/omega - j*K)*J_old`, with
`K = 2.25*Msr**2/(Lr + Rr*dt/2)` and `a = (Lr - Rr*dt/2)/(Lr + Rr*dt/2)`,
including the `dVdICrit` clamp. `VoltAtTt` rotates the state by
`exp(j*(omegam - omega)*t)`, and the `TraFDQPVolt` local-step limit uses the
largest signed slip, so an induction generator alone uses the 0.1 s maximum.
`python-port/reference-cases/compare_asynchronous_fault_dynamic.py` compares
this model with Elplek CT exports for a motor and an induction generator; see
`reference-cases/sld/README.md`.

The same module ports one machine coupled to one feeder
(`FeederCoupledAsynchronousMachine`). `RotorDQEquations` adds, for a feeder
(`jdir = -1`), the entry `C(t) = Zfm/omega*exp(-j*(omegam-omega)*t)`, with
`Zfm = dV(machine)/dI(feeder)` passed through the same `dVdICrit` thresholds.
The feeder current is taken from the hybrid `dI/dIV` entries,
`If = Hff*Vf + Hfm*I`, with the feeder internal voltage `Vf` held constant;
the old-time feeder term is multiplied by the same `a` factor as the self term.
Solving for the new state gives
`(Z/omega - j*K - Zfm*Hfm/omega)*J1 = (a*Z/omega - j*K)*J0 - a*C(t0)*If0 + C(t1)*Hff*Vf`.
For the initial current the port uses the decoupled expression with the
feeder eliminated: the machine sees the network Thevenin impedance and the
feeder's open-circuit voltage. That closed form reproduces Elplek's initial
currents (0.004 A for the motor, 0.010 A for the generator) but was not
derived term by term from `ConstrCurrEq`, whose feeder terms (`dcb`, `dcf`,
`FilldIdI`, `Isf`) are not ported individually.
`python-port/reference-cases/compare_asynchronous_coupled_fault.py` compares it
with the `asm_coupled_fault.sld` exports.

`AsynchronousFaultNetwork` generalizes this to several machines and feeders,
and the one-machine functions delegate to it. Machine-to-machine entries use
`jdir = 1`: `C_ij(t) = Z_ij/omega*exp(j*(omegam_j - omegam_i)*t)` with
`Z_ij = -dV_i/dI_j`, the old-time terms multiplied by machine `i`'s `a`
factor, and the local step limit taken from the largest signed slip of all
machines. The initial currents solve the same Thevenin-extended expression as
a linear system; `CompleteMotMotMatrix`'s `Xk` enters only the diagonal.
`python-port/reference-cases/compare_asynchronous_two_machine_fault.py`
validates two machines at different speeds and one feeder against
`asm_two_machine_fault.sld`, and
`compare_asynchronous_two_feeder_fault.py` validates one machine with two
feeders at different internal voltages (`asm_two_feeder_fault.sld`) within
0.005 A and 0.053 degrees at the machine. In that SLD the second feeder sits
directly on the bus: when it was first connected through a vertical wire,
Elplek did not draw the wire and left the feeder unconnected; the reason was
not investigated.

`make_nodal_asynchronous_network` derives these entries from a faulted nodal
admittance matrix as `Find_dIdV` and `Calc_dVdI` do: machines are voltage
sources behind `Z1 + Z3` and feeders voltage sources behind their impedance
in the `Derivates` network, and the inverted source admittance matrix is split
into machine and hybrid feeder entries. It also returns node voltages as a
function of the machine currents, for branch currents such as a current
transformer between a bus and a transformer. `elplex.pas` models a
two-winding transformer as coupled inductors whose open-circuit impedance is
`0.57735*V1/Io` (`Io` in amperes on the primary side) with the leakage split
between the windings, i.e. a magnetizing branch `0.57735*V1/Io - X/2` between
two halves of the leakage impedance.

`compare_asynchronous_yd_coupled_fault.py` checks a machine behind a Y-D
transformer (`asm_yd_coupled_fault.sld`). Elplek's currents match a model in
which the transformer's -30 degree shift is left out of the network and
applied only as a rotation of the machine-side quantities. This shows that,
for one machine and one feeder, Elplek's `GetRelativePhase` rotations in
`RotorDQEquations` act as a change of reference frame; how they combine with
the `dV/dI` entries was not traced term by term.
`compare_asynchronous_yd_two_machine_fault.py` adds the 20 kV induction
generator Asm2 on the other side of T2 (`asm_yd_two_machine_fault.sld`); the
same model matches CTM within 0.007 A and 0.051 degrees, CTG within 0.010 A
and 0.054 degrees, and CT7 within 0.45 A and 0.029 degrees. In that radial
network the shift is still only a change of reference frame for the 6 kV side;
networks in which D-Y shifts close a loop are compared below (`dynamic_transformer_loops.sld`).
`compare_sync_yd_generator_fault.py` puts a 6 kV synchronous generator behind
T2 (`sync_yd_generator_fault.sld`). Elplek's result boxes show that the
generator's SLD angle (10 degrees) is taken in the 6 kV frame, so in the
unshifted network its internal voltage is at 40 degrees; with that the
prefault and initial generator boxes are reproduced, and `mixed_machine_fault`
matches CTM and CT7 within the printed digits. Elplek's prefault F1 current is 1.0 A
above the model's, almost purely reactive: T1 has no open-circuit current in
the SLD, Elplek warns that it uses a default, and the model leaves T1's
magnetizing branch out. The
magnetizing branch of T2 had to be included: without it the CTM current
differed by 0.5 A and 0.97 degrees.

`src/elplek/mixed_machine_fault.py` ports the coupling of one synchronous
machine to the asynchronous machines. In `RotorDQEquations` the synchronous
rotor rows (field, D, Q, P) keep their self terms and add, through
`GetdIdI(sm, asm)`, the coefficients
`1.5*sqrt(2)*(-Mf*Im, -Md*Im, Mq*Re, Mp*Re)` of each asynchronous current,
rotated by `exp(j*(omegam - omega)*t)` and with the old-time current in the
right-hand side. The port writes these rows as
`(L + R*dt/2)*i1 + G(Is1) = (L - R*dt/2)*i0 + G(Is0) + Ef*dt`, where
`Is = Hss*V(i) + Hsf*Vf + Hsa*Ia` is the synchronous current from the hybrid
`dI/dIV` entries (`GetdIdIVp` for the synchronous columns, `GetdIdI` for the
asynchronous ones) and `V(i)` the internal voltage of the rotor currents.
The asynchronous rows treat the synchronous machine as a source (`jdir = -1`)
whose current is `Is`, as `paasm` and `pWsa` do in the source. Elplek forms
the same products through `pdIdVsm` and `apu = -omega/sqrt(2)` times the
mutual inductances; the port solves the unknowns together instead of
assembling `paa` term by term. The initial state solves `ConstrVoltEq`'s
synchronous rows, including its `dIdI` terms
(`dVd = -(Xd - Xd'')*Im(I - Ild)`, `dVq = (Xd - Xq'')*Re(I - Ild)` in the
machine frame), together with the asynchronous Thevenin-extended expression.
For the synchronous machines' voltage changes `ConstrVoltEq` and `ConstrCurrEq`
(`shortcir.pas`) use `GetdIdV`, for which the asynchronous machines keep their
internal voltages, and then add the effect of their changed currents through
`dIdI` as well. `GetdIdIV`, which goes with that term and is used by
`RotorDQEquations` in the steps that follow, is commented out beside it. The port
repeats this; with `GetdIdIV` the first instant was wrong by up to 18 A in 16.6 kA
at a generator and 2 A in 143 A at a motor. `GetdIdI` is not an entry of `GetdIdIV`
either: `Find_dIdV` changes the voltage of one asynchronous machine and divides the change of
the synchronous machine's current by that of the asynchronous machine's own, while the other
asynchronous machines keep their voltages. `ConstrVoltEq` multiplies it by the difference from
the steady-state fault current, and `RotorDQEquations` uses it in the synchronous rows
(`_asynchronous_current_ratio`). With one asynchronous machine both are the same. The port
had the entry of `GetdIdIV` in both places until the comparison with `ex3.sld`, whose 26
motors made the generator's first current up to 20 A in 36.9 kA too small in unsymmetrical
faults. The difference exists only with
synchronous and asynchronous machines together;
as for the feeders, this combination was checked against Elplek rather than
derived from `ConstrCurrEq` term by term.
`compare_asynchronous_sync_coupled_fault.py` validates one synchronous machine
with an induction machine against `asm_sync_coupled_fault.sld`, within 0.9 A at
9400 A and 0.05 degrees.

The same module handles several synchronous machines. `Find_dIdV` perturbs
each machine's internal voltage along its prefault direction and projects the
other machines' currents onto their own prefault voltages, so the
machine-to-machine entries of `ConstrVoltEq` and `RotorDQEquations` are the
network admittances rotated into the two frames, `Ykj*u_j*conj(u_k)`. The port
builds them by rotating network-frame voltages and currents with each
machine's unit voltage `u`. `TraFDQPVolt` splits every grid interval longer
than its local limit into `int(dt/limit) + 1` steps; without asynchronous
machines the limit is `maxalldt = 0.1` s. `compare_sync_two_generator_fault.py`
validates two generators with different data and a 10 degree difference in
internal voltage (`sync_two_generator_fault.sld`): CT7 within 5.3 A and 0.05
degrees, with exports rounded to 10 A. The one-generator path in `synchronous_machine.py` uses the same
local steps. `compare_sync_two_generator_asm_fault.py` adds Asm1 of
`asm_sync_coupled_fault.sld` to the two generators
(`sync_two_generator_asm_fault.sld`): CTM within 0.7 A and CT7 within 5.2 A,
both within 0.05 degrees.

The comparison also exposed a difference in the steady-state generator
equivalent: `AsMotPar` fits the equivalent circuit with the nominal current
`Pn*eff/(Vn*pf*eff)` when the power is negative, and `Pn/(Vn*pf*eff)` for a
motor. The Python equivalent now follows this, which reproduces Elplek's
prefault generator current.

## Single-line diagram files

`read_sld` and `connect_sld` (`src/elplek/sld.py`) port `ReadDiagram`
(`Skemproc.pas`), `ReadAndRestoreComp` (`Skemadef.pas`) and the node search of
`DetermineNodes` (`nodes.pas`). `SLD_FORMAT.md` documents the format, the
connections and the checks.

### Writing diagrams

`write_sld` and `format_sld` (`src/elplek/sld_write.py`) port `SaveDiagram` (`Skemproc.pas`)
and `TComp.WriteComp` (`Skemadef.pas`), with the number formats `RemoveSpaces` and
`EngFormat` (`routines.pas`) in `src/elplek/delphi_format.py`. They write what the reader
gives, as Elplek 0.995 would save it: `version 0.995`, all the parameters with the defaults
and conversions of older files, the 12 descriptions of each label, the four descriptions of
the load scenarios, the setting for 3 I2 or I2 (3 I2 when the file has none, as Elplek
starts), and the lines between the "in use" line and the `2` that 0.995 writes and older
files do not have: the scenarios of a new load (`1 1 1 1`), `0` for the damage curves of a
Y-Y transformer, empty descriptions of the parameter groups and `end of info` of relays.
Parameter lines and the parameter groups of relays are split at 70 characters with a `\`
(`WriteSeveralLines`); the curves of a user defined relay are split when the last group is
longer than 70 characters, as `WriteParamGroups` does. The reader now keeps the position of
the additional image of a component (`image_offset`). The lines that the reader skips are
left out, and the lines from `}` on are written in the order of `SaveDiagram`, as they were
read. To read the reader's `reference_voltage` and `reference_power` back, they are written
as they are; Elplek keeps them only when both are above 0.

The diagrams `distDemo.sld` (0.9878), `ex3.sld` (0.9892), `faultest.sld` (0.9932) and
`open.sld` (0.9934) of Elplek's archive, which Elplek saved, are written as the same text but
for the version line and the 3 I2 setting, which these versions do not write. `autotrafo.sld`
(0.994) has an autotransformer with 8 parameters, which 0.995 writes with 12. Every diagram
of `python-port/reference-cases/sld` and of the archive reads back as the same diagram. A
file saved by Elplek 0.995 itself was not compared: saving from Elplek would need its "Save
as" dialog. The equations of PQ relays are written as read; Elplek writes those that its
relays use, once each (`CollectPQEquations`), which was not ported on purpose. A relay
gives its equation by its number in Elplek's whole list, the equations of Elplek's folder
and then those of the file, and that list would change: written so,
`reference-cases/sld/relay_folder.sld` reads back with a relay that used the equation "Two"
using "Four". By the source, Elplek would do the same when the file is opened by an Elplek
just started; while it runs, it keeps its list, and the numbers stay right. This was not
seen on the screen.

### Load flow from a diagram

`sld_load_flow_network` and `solve_sld_load_flow` (`src/elplek/sld_load_flow.py`)
build the load flow from the components, with the rules of `Trafoimp`,
`CheckMagnetizingCurrent`, `TrafoTap`, `TrafoYYMat` to `TrafoDDMat`, `AdmTrl`,
`TrSmat`, `AdmImp`, `AdmCap`, `GetACSpar`, `ASMotmat`, `GetSMotEqpar`,
`Trafo3WMat`, `AutoTrafoMat`, `TrafoIdealYDMat`, `Z012Mat` and `Isolmat`
(`elplex.pas`). The module docstring lists them. The last five are the equations
of the IEC 60909 port, as an `AdmittanceBlock` of the network.

`reference-cases/compare_sld_load_flow.py` runs 17 calculations on 13 diagrams
with nothing but the file as input and compares 125 values with the result
boxes of the hand-made cases. All agree to about half of the last displayed
digit, except:

- 0.0006 A in the 72.42 A of one of two parallel transformers. With the
  transformers' inductances rounded to single precision the value is displayed
  as Elplek's.
- 0.15 V in 65.7 kV and 0.015 % of the feeder's power in `beispiel.sld`, whose
  cause was not examined further.

In `beispiel.sld` the feeder's and the generator's reactive powers were 0.66 and
0.16 MVAr off in `calpos_beispiel_load_flow.py`; here they are within 0.005
MVAr. The transcription leaves out the no-load currents of the transformers.

Lines with mutual impedances are the block of `IecCoupledLines`, with the parameters in
the order of `GetMutualLinePar` and `Mutualzero`: the number of lines, length, rm0 and
xm0 of every pair, and from the 90th on `s1` and seven values for each line. The middle
of a line is always a node. `compare_sld_mutual_fault.py` has a load flow with three
such lines, whose values agree within the display.

`reference-cases/compare_sld_three_winding_fault.py` has two load flows with the
five other components, a three-winding transformer (Y-Y-D and Y-Y-Y), an
autotransformer (delta and star tertiary), an ideal Y-D transformer (both phase
shifts), a sequence impedance and an isolating impedance. All values agree within
the display. Elplek shows the secondary current of an autotransformer with the
opposite sign (`AutoTrafoRes`; see `autotrafo.sld` below).

`reference-cases/sld/lf_transformer_connections.sld`, which the port wrote, has a D-Y
transformer with "+30?" = 1 and a fixed tap of +2.5 %, two D-D units in parallel with a fixed
tap given in volts, a bank of three capacitors in parallel, a line with a load at its middle
and a generator of two units. Elplek's boxes agree within the last digit shown or 1e-5 of the
value (`tests/test_sld_load_flow_transformer_connections.py`). The boxes show phase a with
the size of the line voltage and the angle of the phase voltage, 30 degrees behind the
port's. The voltage at the middle of the line was not read, since a double click on a load
gives an access violation; the currents at both ends of the line agree. Not compared: the
delta winding currents in the boxes of the transformers.

The same test sets "+30?" = 5 (a lead of 150 degrees) and three parallel units of the line,
as was done on Elplek's screen, and they agree as well. With two parallel units Elplek says
"load flow did not converge", and the port does not converge in 25 iterations either: the
correction of the generator's internal voltage changes its sign every iteration and grows.

With one unit of the line again, T1's "+30?" was set on Elplek's screen to 3, 7, 9 and 11
(leads of 90, 210, 270 and 330 degrees): its secondary voltage and current agree in the same
way. "+30?" = 2, a lead of 60 degrees that no wye-delta transformer has, is not the same in
both: `PhaseShiftWarning` (`elplex.pas`) only notes it, and Elplek showed "Warnings in T1"
and the secondary turned by 60 degrees, while the port refuses it with an `SldError`. The
refusal is kept on purpose: Elplek's own comment calls any phase shift "a test"; in a meshed
network a shift that this connection cannot have would give circulating currents of no real
device; and the port's `Transformer` (`model.py`) accepts only the clock numbers of its
connections. Wye-wye and delta-delta transformers have the even ones. It can be revisited if
Elplek files with such values must be calculated.

A "+30?" that is not whole is refused in the same way. With 2.5 at the Y-D transformer T5 of
`lf_tap_limit_release.sld`, set on the screen, Elplek says "phase shift not physically possible"
and turns the secondary by 75 degrees; the sizes stay those of "+30?" = 1. `distDemo.sld` does not converge in 25 iterations, because it has no
solution; see "The diagrams that come with Elplek".

Refused: unsymmetrical loads, current drains and two feeders on one bus.
Unsymmetrical loads have no
part in Elplek's load flow and dynamic faults either; they have a calculation of
their own, which is the next section, and so have open-line faults. In its other
calculations Elplek takes an open-line fault as a closed connection, and so does the port
(see "Open line faults").

### Unsymmetrical loads

`solve_sld_initial_state` (`src/elplek/sld_initial_state.py`) ports Elplek's button "Yv=i",
"solve network as such": `AdmatOper`, and with unsymmetrical loads `UnsymmLoad2`,
`UnsymmMat` and `EquationsForCurrents2` (`allshort.pas`, `elplex.pas`). The network is the
one from which a dynamic fault starts without a load flow, and `SldDynamicFault` and
`SldInitialState` share the code for it. The rules are in the module's docstring. Two
results of Elplek are not those of the circuit, and the port follows both:

- With unsymmetrical loads on both sides of a transformer that turns the phases, the
  currents do not fit the impedances of the loads, because the effects of the loads on each
  other are exchanged. In the two cases below they are wrong by 1 to 3 %. The port gives an
  `UnsymmetricalLoadWarning`; Elplek says nothing.
- A synchronous motor takes a negative-sequence current that fits its impedance, but its
  result box has that current divided by 1 - jX2. In the case without earth below it has
  92.72 A in phase a where the current transformer beside it has 91.37 A.

`reference-cases/compare_sld_unsymmetrical_load.py` compares 165 voltages and currents and
their 164 angles in six cases: none, one and two unsymmetrical loads, one behind a Y-D
transformer, and one on each side of it with and without an earthed neutral. All are within
the display, but the neutral voltage with 1e6 ohm to earth, which differs by up to 1.1 V in
390 V. Single precision has steps of 0.06 ohm there, and errors of half a step move this
voltage in the port by up to 20 V.

The port was written before Elplek was read. The first case with a load then showed another
current at the current transformer of the synchronous motor: the port had the motor's
negative-sequence impedance in a fault. `SMotmat` and `SMotNeg2` explained the difference,
and this one rule was changed. The current in the motor's own box was predicted with it
before it was read. 28 of 29 changes of one rule each are detected by the tests; the other
one only calculates sequences without a source.

`unsymmetrical_load_machines.sld`, written by the port, has an unsymmetrical load earthed
through an impedance beside an induction motor, a synchronous generator and a feeder on one
bus. The port's values were written down first; Elplek 0.9945 then showed, after "Yv=i", the
bus voltage, the currents of all four components in all three phases and the neutral voltage
of the load within the last digit of its boxes (`tests/test_sld_unsymmetrical_load_machines.py`).
The machines take unequal currents from the negative sequence; a generator X2 of 8 instead of
6 ohm would move them by ten times the limit. Elplek's boxes switch phase with the toolbar
button "a/b/c"; a single click on the motor or the load opens its box, a double click on the
motor gives an access violation, as on loads.

From the source only: a current transformer with the synchronous motor on its first side.

A feeder may have no impedance, as in `Feedmat`: its bus is held at its voltage in the
positive sequence and at 0 V in the negative one where it has no impedance there, and its
current is what the rest of its bus takes, also with an unsymmetrical load there. Two such
feeders on one bus are refused. With feeder F1 of `lf_asm_prefault_fault.sld` set to 0 ohm
on screen, Elplek 0.995 showed 244.4 A at -149.5 deg in phase b of F1 and 60.6 A at
-160.2 deg in G1 (236.1 A at -149.8 deg in F1 as saved); the port gives the same.

### Open line faults

`solve_sld_open_line_fault` (`src/elplek/sld_open_line.py`) ports Elplek's buttons for one
and two open lines: `OpenLineFault` (`IEC.pas`), `OpenLineMat`, `OpenLineres` and the feeder's
smallest impedance in `Feedmat` and `FeedNeg` (`elplex.pas`). The network is that of
`solve_sld_initial_state`. Elplek finds the voltages at both ends of the open line from
solutions with test voltages of 1000 V. The port solves the same linear conditions for the
currents in the closed phases. The rules are in the module's docstring.

In every other calculation `OpenLineMat` gives both ends one voltage, so the open line is
closed; `sld_load_flow` makes it a connection of 1e-6 ohm. In the IEC 60909 faults
`sld_iec60909` makes its two ends one bus. The open line still counts as another component
on the bus of a generator (`FindPowerStations`), and `OpenLineres` saves its current, so that
a current transformer beside it measures what passes it. An end at earth is refused there.
`reference-cases/compare_sld_iec_open_line.py` compares the four faults of the case "one
line in a loop" (`sld/iec_open_line.sld`) with Elplek's report: fault, zero-sequence, peak
and breaking currents and CT36 and CT38, where CT38 has only the open line on its first
side. All 47 currents and 34 angles agree; they were calculated before Elplek was read.
With "use old initial state" the open
line fault starts from the last load flow (`ConstrMatr` with `IsInitState`): feeders and
generators have their internal voltages from it, loads its V/I and transformers its taps, as
in the dynamic faults. Motors are the same impedances with or without it.

`reference-cases/compare_sld_open_line_load_flow.py` compares the case "one line in a loop"
written to `sld/open_line_load_flow.sld`: Elplek's load flow with the line closed, and from
it one and two open lines, 18 currents and their angles at two current transformers from
the report. All are within 0.0015 A and 0.05 degrees. From the nominal state CT36 would
carry 53.078 A where Elplek shows 54.172 A.

`reference-cases/compare_sld_open_line.py` compares 203 voltages and currents and their 181
angles in nine cases. Five are not earthed: one and two open lines in the loop of two
parallel lines with mutual impedances, the first of these also with a feeder without impedance, and one and two open
lines before a synchronous motor. All were calculated with the port before Elplek was read,
and no rule was changed. Voltages above 10 V and currents above 10 A are within one unit of
the last digit. Smaller ones differ by up to 0.006 V and 0.004 A. Elplek's method in single
precision, repeated with eight orders of the buses, scatters by up to 0.008 V and 0.003 A,
and by 0.008 A with the feeder without impedance; in double precision it gives the port's
values. 29 of 29 changes of one rule each are detected by the tests.

An end of the open line may be at earth, as in Elplek's example `open.sld`. The equation of
the current at this end is then empty. `CheckUnconnectedNodes` puts a one into its diagonal and
`PosToNegMat` and `PosToZeroMat` keep it, so that Elplek has 1 ohm to earth there, or -1 ohm if
it is the first end. The port follows this. The other four cases of the comparator have such an
end, two of them in the network of `open.sld`: with one open line Elplek has 288.6 A in phases a
and b, where an end at earth potential would give 577 A. The values were calculated before
Elplek was read and agree within one unit of the last digit.

`tests/test_sld_open_line_generators.py` compares seven of Elplek's reports with eight current
transformers each, on `sld/open_line_generators_star.sld`, which the port wrote: a load flow
and one and two open lines between three generators, from the nominal state and from the load
flow, and both from the nominal state with a terminating star behind a line. Two of the
current transformers have only the open line on their first side. The six open line
faults agree within the last digit and 2e-5 of the largest current; the port was not changed.
In the load flow the current through the closed open line differs by 0.025 A in 40 A:
`OpenLineMat` has its 2 uS and -2 uS in every calculation, and the port only in the open line
fault. With them in the load flow it agrees too (the test does this).

A star at the bus where the open line ends makes Elplek's equations singular in the positive
and negative sequence: `Starmat` and `OpenLineMat` both give the voltage of that bus, and their
two currents are only in its current balance. `CLUdecomp` goes on with a tiny pivot. Elplek
then shows up to 2.4E6 A, and 1088 A in an open phase. In the port the star is a connection of
1e-6 ohm, the currents on both sides of the open line are the same and the open phases carry
none.

### The diagrams that come with Elplek

`elplek_0995.zip` has nine diagrams, and `tests/test_bundled_diagrams.py` runs the calculations
with them. This shows what the port accepts; only some of the results were compared with Elplek.

| Diagram | Load flow | Faults and relays |
|---|---|---|
| `autotrafo`, `beispiel` | calculated | calculated |
| `ex3`, `GPP` | calculated, but not by Elplek | calculated |
| `distDemo` | has no solution | calculated |
| `faultest`, `netdrw` | refused, also by Elplek | calculated |
| `elgerd` | calculated | there is no short circuit in it |
| `open` | refused: no generator and no load | calculated as an open line fault |

"Faults" are the four kinds, IEC 60909 and dynamic.

- `distDemo.sld`: the load of 100 kVA is behind 9 + j10 ohm at 1000 V, which can supply
  18.76 kVA at its power factor. The port converges up to this limit. Elplek shows "load flow
  did not converge" and the initial state in such cases (`SolveLoadFlow`).
- `Unconnected` and `SolveLoadFlow` take a connected generator for an isolated one when its current
  in the first solution is below 1 A or 7 % of that of its power. Its equations are then simpler, and
  with |dI/dE| of at most 0.01 A/V it keeps its nominal internal voltage and the iteration ends as if
  solved. The same simpler equations are used where |dU/dE| is at most 0.01. The port does the same
  first. If that does not converge or leaves a generator without its power although a feeder is
  connected, it solves again with the exact derivatives, which Elplek does not
  (`complete` of `solve_elplek_load_flow`, `tests/test_small_generators.py`). What Elplek does here is
  from the source; it was not read from its screen.
- `ex3.sld`: Elplek shows "load flow did not converge" and the nominal initial state, with
  440.98 A at G1. The port finds a solution with 7423.2 A at G1 after four corrections, with the
  starting values and the stopping limit of `SolveLoadFlow`; the last average correction is
  0.0002 where 1.27 is allowed. Elplek takes G1 for an isolated generator by mistake; see
  `GPP.sld` below. With "defined output voltages" both have a solution, and it is the same.

  `reference-cases/compare_sld_dynamic_ex3.py` compares that state and eight pages of dynamic
  faults at the 51 current transformers: the four faults at the first instant and two of them
  at 0.1 s from the nominal state, and two from the state with defined output voltages. These
  are 1395 sizes with five digits and their angles (`exports/dynamic_ex3_*.txt`). The
  unsymmetrical faults led to the correction of `GetdIdI` described with
  `mixed_machine_fault.py`.
- `beispiel.sld`: `reference-cases/compare_sld_beispiel.py` compares the load flow, the state
  with defined output voltages, the four IEC 60909 faults and ten pages of dynamic faults at the
  16 current transformers, 809 sizes and 760 angles. With load scenario A Elplek showed
  5373.9 A at the fault and the port 7169.8 A, because of that scenario. `LoadStart`
  (`skemproc.pas`) gives a new load `1 1 1 1` in every scenario, and files up to version 0.9843
  have no lines that replace this, so the load was 1 VA at 1 V. The port used the load's own
  data; `_load_scenarios` now does the same as Elplek and gives 5373.89 A.

  At the first instant of the line-to-earth fault the three motors have 0.10 to 0.25 A more in
  Elplek in every phase, for instance 356.11 A instead of 355.86 A at CT4. At 0.1 s and at
  3 s, and in the other faults, the motors agree within 0.05 A. The nine differences are one:
  the fault changes the three motors' currents by 0.76 % less in Elplek, which leaves at most
  0.006 A of them. Elplek 0.9945's report of the sequence currents ("Aq") has them in the
  positive sequence too.

  The size is that of Elplek's rounding to 32 bits. `reference-cases/rounding_sld_beispiel.py`
  writes the matrix of `ConstrMatr` for this diagram with Elplek's numbers of the nodes and its
  equations, and repeats `CLUdecomp`, `CLUbacksub` and `SolveEarthFaultCurrent` in single
  precision. In 64 bits its `dI/dV` is that of the port to 1e-9. In 32 bits the entries get
  errors of 1e-6 to 1e-4, the largest at the feeder, whose current for 1 V, 1.3 mA, comes from
  a voltage difference of 4 mV. `ConstrCurrEq` divides by these entries: one part in 1000 of the
  feeder's moves the motors by 3 to 5 A, all in the direction of their change by the fault.
  With the data of the file the motors move by 0.06 to 0.10 A, and with data varied by 3e-7 by
  0.1 A (median) and up to 0.4 A; in the line-to-line and line-to-line-to-earth faults, whose
  short-circuit impedance is some 25 times smaller, by 0.01 A and at most 0.03 A. A difference
  put into the port's first instant is below 0.02 A at 0.1 s. The sign and the exact
  value were not reproduced: they depend on the last bits, and Elplek's processor keeps 80 bits
  between two operations.

  With Asm2 and Asm3 out of use Asm1 agreed within 0.07 A, and with Asm1 and Asm2 the motors
  within 0.09 A. That was taken for an effect of the coupling between the motors; the errors by
  rounding are as large there, and half of the variations are below 0.1 A.

  The search found an error of the port. `ConstrVoltEq` needs the steady-state fault currents
  (`GetSScurr`), which Elplek solves with an asynchronous motor as `Zapp`. The port put that
  impedance in the place of `AP.Zint`, at the speed of the rotor, where its network has
  `Zint = Z1 + Z3` of `ASMotmat`, at the frequency of the network. The current of Asm3 was
  476 A instead of 551 A. This does not show in `beispiel.sld`, but in `ex3.sld` the current of
  the line-to-earth fault was 0.16 A from Elplek's and is now 0.006 A from it.
- `GPP.sld`: `reference-cases/compare_sld_gpp.py` compares the state with defined output
  voltages, the four IEC 60909 faults and five pages of dynamic faults at the 14 current
  transformers. Nothing in the port had to be changed. Elplek shows some angles at 0.1 s up to
  73 degrees off, because `GetCTCurr` interpolates between -180 and 180 degrees linearly; the
  port gives phasors at the calculated instants and does not interpolate.

  Elplek's load flow "did not converge" here either, and shows 163.47 A at each generator. The
  port converges after two corrections with 146.89 A. Elplek flags the generators as unconnected
  by mistake, here and in `ex3.sld`:

  1. `LoadFlowCalculation` solves the network and calls `Unconnected`, which sets the flag
     `int1_s` of a generator with a small current. These have 163 A and 447 A, far above their
     limits of 10 A and 262 A, so the flag is 0.
  2. `TLoadFlow.Create` then calls `TSetVoltage.Create`, which determines the nodes again
     (`NodeButClick`).
  3. For a fault on the bus of a power station with an auxiliary transformer,
     `FindPowerStations` calls `ShortNearPowerStation`, and `FindCompOfNode` writes the index of
     the node into `int1_s` of all components there. It is 1 for a generator.
  4. `SolveLoadFlow` takes `int1_s` as the flag, and gives the generators the equations of a
     fixed terminal voltage, which is not theirs.

  The fault does not take part in a load flow, but its place on the drawing is enough. The
  conditions are those of `FindPowerStations`: a generator, a two-winding transformer to more
  than 1.2 times its voltage, a second transformer and the fault on one bus, and nothing else but
  relays, meters and breakers. Among the diagrams compared only these two meet them. With the
  flags the port's equations do not converge either: in `GPP.sld` not in 400 iterations, and in
  `ex3.sld` after 26, where Elplek stops at 25. The port does not repeat the mistake.

  Elplek 0.9945 confirmed this on 2026-12-28 for `GPP.sld`. With nothing changed but the place of
  the fault, on bus B1 instead of the generators' bus, its load flow converges, and the currents of
  the 14 current transformers are the port's within the rounding of the page, but for 0.004 A in
  288 A at two of them (`exports/dynamic_gpp_load_flow_fault_on_B1.txt`). `ex3.sld` was not tried with its fault
  elsewhere. Faults that start from such a load flow were not compared.

  Single precision is not the cause. With Elplek's matrix, `CLUdecomp` and `CLUbacksub` in 32 bits
  the load flow of `GPP.sld` converges after the same two corrections.
- `autotrafo.sld`: `reference-cases/compare_sld_autotrafo.py` compares the load flow, the state
  with defined output voltages, the four IEC 60909 faults and six dynamic faults at the two
  current transformers, 110 sizes and 71 angles. The sizes agreed at once. The angles of CT5,
  between the autotransformer and the load, were 180 degrees off: `AutoTrafoRes` (`elplex.pas`)
  saves the negative of the secondary current as the current out of the autotransformer, for the
  boxes and for `SumCurr`. That is right for the two-winding transformers, whose secondary
  current flows in, but in `AutoTrafoeqD` and `AutoTrafoeqY` it flows out. The port reverses the
  current at such a current transformer too and gives an `AutotransformerCurrentWarning`. Where
  something else is on the same first side, Elplek's sum is then wrong in size as well
  (`TComp.SumCurr`, `Skemadef.pas`); this and the IEC 60909 faults follow the source, without a
  reference from the running program.
- `faultest.sld` and `netdrw.sld`: a generator has no power, and Elplek's load flow stops
  with "nonpositive desired power in some generator(s)".
- `open.sld`: Elplek takes the open line as closed in a load flow, and so does the port. Its
  load flow is refused here because the network has no generator and no load.

### Terminating stars

A "Terminating Star" connects the three phases with each other: `Starmat` (`elplex.pas`) and
`Starzero` (`earthflt.pas`), here `_add_star` of `src/elplek/sld_load_flow.py`. Elplek sets
the voltage of its bus to zero in the positive and the negative sequence; the port connects
the bus to earth there with the 1e-6 ohm of its other stiff connections. In the zero sequence
the star carries a current only with a "Grounding Impedance" drawn at the neutral itself.

- An impedance with neither R nor X above zero is none for Elplek, so that a pure capacitor
  (R = 0, X = -10) earths the neutral solidly. The port follows this, and Elplek showed it.
- The star never adds its current to the results of its bus. A current transformer with the
  star on its first side shows 0 A where 284.4 A flow. The port gives the same value with a
  `TerminatingStarWarning`, in a load flow too; Elplek says nothing.

`reference-cases/compare_sld_terminating_star.py` compares 148 voltages and currents and 127
angles in 11 cases: a network with two stars, one of them behind a Y-D transformer, without a
fault, in two load flows and in the four faults, and the line-to-earth fault also with the
capacitor, without earthing and with the current transformer at the star. The port was
written before Elplek was read, and no rule was changed. All values are within one unit of
the last digit. 18 of 18 changes of one rule each are detected by the tests.

Refused, because Elplek's equations are then singular or wrong according to the source: a
fault at the bus of a star, two stars on one bus and another component at the neutral. In IEC
60909 faults (`IECFault`, `IECEarth`, `IECPeak`) `Starmat` sets the current of a star to zero
and its neutral voltage to zero; `Starzero` keeps the current at zero in the zero sequence. A
star is then no part of the network, and `sld_iec60909` leaves it out with a
`TerminatingStarWarning`. Without a grounding impedance `Starzero` replaces the equation of
the neutral by a second "current = zero", so that the neutral voltage has no equation; the
other unknowns do not depend on it.

`reference-cases/compare_sld_iec_terminating_star.py` compares the four IEC 60909 faults of
`sld/iec_terminating_star.sld`, the network above written to a file, with both stars: 39
currents and 21 angles from Elplek's report, among them 0 A in the current transformer at
the star. The report writes currents below 0.1 A as 0 (`smalcur` in `OutputCurrents`,
`skemproc.pas`).

A star together with open lines is compared too, see "Open line faults".

### IEC 60909 faults from a diagram

`sld_iec_network` and `solve_sld_iec_fault` (`src/elplek/sld_iec60909.py`) build
the arguments of `solve_elplek_iec_fault` from the components. The diagram also
gives what has to be found by hand otherwise: the system voltage of a bus
(`TVoltComp`, `nodes.pas`), the earthing of a generator (`FindZg`) and what is
connected to its bus (`FindPowerStations`). The module docstring has the rules.
For the last one `solve_elplek_iec_fault` has the argument `other_buses`: in
Elplek a voltmeter on the generator's bus is enough to end a power station.

A feeder may have no impedance: `Feedmat` gives it c Z, which stays 0, and `PutFeedmat`
keeps its current as an unknown. The port does the same (`_Equipment.transfer`), holding
its bus at 0 V, and gives that current for the feeder's share of the fault; a fault at
that bus is refused, as its current has no limit. With the feeder of the Gai diagram
(see "Published calculations") set to 0 ohm on screen, Elplek 0.995 showed 4893.8 A for
it in a three-phase fault and 683.4 A in phase b in a line-to-earth fault; the port
gives the same. With its j1 ohm, Elplek gave Ik" = 4653.6 A at -75.1 deg and ip = 9616 A
in the three-phase fault, as the port does.

`reference-cases/compare_sld_iec60909_fault.py` runs 181 faults and compares 2063
values with the readings of `compare_iec60909_fault.py`, within the same limits.
Those readings were made with the diagram edited on the screen and not saved.
Only `lf_yd_earthed_fault.sld` is a file of Elplek: 4 faults are on it with
nothing changed but the place of the short circuit, and the other 177 are on
diagrams made by the script, with Elplek's parameters and symbols but not its
drawing. The 13 faults with mutual impedances use the symbols of the four directions
in turn; the order of their points comes from the source only (`GetNnod`).

`SldIecFault` also has the currents of transformers, out of each side into its bus, and
of current transformers. Elplek adds up what everything on the first side of a current
transformer gives out, as far as other current transformers lead (`TComp.SumCurr`,
`CountConnectedComp`). It adds the zero sequence charging current to the ends of a line but
not to the network, so that a current transformer beside the line shows the charging and
one farther away does not. The small conductance in place of a load is a part of the current,
which is seen only where there is hardly any other. `compare_sld_iec60909_relays.py` has 46 currents of current
transformers and faults, also with a line and a Y-D transformer beside one; all agree
within half a unit of the last digit. The currents of the other transformers are checked
only against the source and the fault at both sides of them.

The following come from the source only: the choice between transformers that
give a level different voltages, voltmeters and open breakers on a generator's bus,
synchronous-motor reactances out of order, and negative or missing values.

Elplek goes on with the first voltage found when the transformers of a level
differ by more than 0.5 %, after a warning; this is refused here, because the
result would depend on the order of the drawing. Induction-motor data that Elplek
replaces after a warning are refused too.

Refused components: unsymmetrical loads, current drains and an open-line fault with an
end at earth; other open lines are closed, see "Open line faults". Elplek
turns off its fault, load-flow and tap buttons while a diagram has an unsymmetrical load
(`UnsymmEditChange`, `imagopas.pas`). Terminating stars carry no current here, see
"Terminating stars". "IEC impedance correction", "ideal transformer" and "3w trafo impedances
checked" are not saved in the file; the first two are arguments and the third is
`SldDiagram.checked_three_winding_impedances`, off as when Elplek starts. With it,
`CheckW3Imped` (`elplex.pas`) reduces the largest leakage reactance of a three-winding
transformer, in ohms of side 1, to 0.99 times the sum of the other two when it is not
smaller than that sum, after the IEC correction and before the delta's factor 3; the
mutual reactance 1-2 keeps the reactance of the file. Elplek's warning of such a
transformer (`T3w_warn`), which it gives with the option on or off, is in
`src/elplek/sld_warnings.py`.
`reference-cases/compare_sld_three_winding_checked.py` compares the current at the feeder
of `gai_2021_fig6.sld` in three-phase and line-to-earth faults at the 38.5 kV terminal of
T3, whose X23 the option reduces, with the option off and on. All four agree within the
digits Elplek writes; the port was not changed by the comparison. The line-to-earth fault
changes from 412.2 - j1491.5 A to 125.9 - j1117.9 A at the feeder.

`reference-cases/compare_sld_iec60909_ex3.py` compares the four faults of `ex3.sld`, Elplek's
own IEC 60909 example, unchanged: a power station with 26 induction motors behind a
three-winding auxiliary transformer. The report window of Elplek gave 624 sizes with five
digits, their angles and the peak and breaking currents (`exports/iec_ex3_*.txt`). The expected
values were calculated before Elplek was read, and nothing was changed in the calculation
afterwards. The three-phase fault has 90159 A and a peak of 242.0 kA in both. The largest
difference of an initial current, apart from the rounding, is near 0.2 A, beside a fault of 91 kA.
The comparison does not show that Elplek's results are those that the standard prints.

#### Auxiliary transformer of a power station

The generator, the unit transformer and the auxiliary transformer are at one node, so that
the place of the fault has to come from the drawing. `fault_at_auxiliary`
(`src/elplek/sld_station.py`) follows `ShortNearPowerStation`, `NodesNearPowerStation` and
`FictiveVoltages` (`nodes.pas`). They make up a network of 1 ohm resistances from the wires,
current transformers, relays and breakers of that node and look where a current in the
auxiliary transformers lowers the voltage. A wire has one node between its ends for all that is
connected there. A bus is one node, so that a fault on the station's bus is never on the branch.

`FindPowerStations` replaces `short_aux` at every generator. If the last generator in the
file, apart from others of the same station, is elsewhere, Elplek does not apply KT for a
fault on the branch, whatever the place of the fault is. The port follows this and gives a
`DrawingOrderWarning`. `tests/test_order_of_components.py` calculates all reference diagrams also
with their components in the opposite order. Without a warning only `distance_open_breakers.sld`
changes: its transformers give one bus 10460 and 10500 V, and Elplek takes the first one.

`reference-cases/compare_sld_iec60909_auxiliary.py` has 8 faults: 82 currents from a network
that was edited on Elplek's screen and not saved. The fault is at the auxiliary transformer,
at the middle of the wire to it or at the generator (12301.0, 12301.0 and 12827.5 A), and with
a second generator at the lines, drawn after or before that of the station (13442.5 and
12834.3 A for the same fault). The expected values were calculated before Elplek was read,
and nothing was changed in the calculation afterwards. The largest difference is 0.34 A.

`ex3.sld` has its fault between two current transformers on the branch to a three-winding
auxiliary transformer. Elplek counts it as on the branch, like the port (90159 A; at the bus it
would be 97918 A).

`reference-cases/sld/iec_auxiliary_transformers.sld` has three power stations on one 110 kV
bus: A with one auxiliary transformer, B with three, two of them on a bus of their own, and C
without any. Elplek 0.9945 calculated seven faults
(`exports/iec_auxiliary_transformers_reports.txt`,
`tests/test_sld_iec_auxiliary_transformers.py`). The port's values, written down first, agree
within half a unit of the last digit shown and 4e-5 of the largest current in the row (at most
0.8 A, in 80 kA). A fault on a branch of B, the bus included, changes KT in all three stations.
One on A's branch counts as one on A's bus, because B's generator is the last in the file. The
other answer would change the currents of the unit transformers by 8 to 21 %.

`reference-cases/sld/iec_auxiliary_breakers.sld` has a station with two generators and four
branches: through a closed "Breaker", a closed "breaker-2", an open "Breaker" at the end of a
wire and a "relay" in series; a PGQ relay is connected to the first. Elplek 0.9945 calculated
seven faults (`exports/iec_auxiliary_breakers_reports.txt`,
`tests/test_sld_iec_auxiliary_breakers.py`). A fault right behind a closed breaker or the relay
is on the branch, and one on the wire to the open breaker is not, as the port had predicted.
The values agree within half a unit of the last digit shown and 5e-5 of the largest current in
the row (at most 0.2 A, in 118 kA). The other answer would change the unit transformer's
current by 9 to 13 %.

`NodesNearPowerStation` starts at the fault and connects each component once, to the one it is
found from, in the order of the file. A ring of wires is therefore open somewhere, and the
answer can depend on the order of the components. The port had connected all of a ring and could
count a wire of it with a negative resistance; it now goes the same way as Elplek.
`reference-cases/sld/iec_station_rings.sld` has such a ring and, below it, two crossing wires.
Elplek 0.9945 calculated seven faults there (`exports/iec_station_rings_reports.txt`,
`tests/test_sld_iec_station_rings.py`). At two points of one wire of the ring the fault is not on
the branch (81.2 kA), where the port had said that it is (76.6 kA); at the other five both
gave Elplek's answer. All currents agree within half a unit of the last digit shown and 1e-4.

#### Impedances and capacitors

Impedances (`Impedmat`, `AdmImp`), capacitors (`Capmat`), isolating impedances (`Isolmat`)
and sequence impedances (`Z012Mat`, `Z012Neg`, `Z012Zero`) enter an IEC 60909 fault with
their own admittance and no correction factor. They are the argument `impedances` of
`solve_elplek_iec_fault`. The bus before an isolating impedance does not feel its current, so
that a fault behind one gets `c Un / (sqrt(3) Z)`, whatever the network is.

In the 20 Hz network of the peak current Elplek departs from R + j0.4X, and the port follows:

- an impedance keeps its 50 Hz conductance, and its susceptance is multiplied by 2.5, or by
  0.4 if it is capacitive. This is right only for R = 0;
- an isolating impedance has these two factors exchanged. The fault behind 3 + j4 ohm has a
  peak current of 4035.5 A in Elplek and here, for 2540.3 A initially;
- a sequence impedance is not changed at all.

All four connect the buses of one voltage level; earth does not connect. An impedance, a
capacitor or a sequence impedance on the generator's bus ends a power station and an isolating
impedance does not (`FindPowerStations`).

`reference-cases/compare_sld_iec60909_impedances.py` has 15 faults behind each of the four
components: 216 currents, and the delta winding currents of a Y-D transformer with their
angles. The network was edited on Elplek's screen and not saved. The expected values were
calculated before Elplek was read, and nothing was changed in the calculation afterwards. All
agree within one unit of the last digit but one: a generator current of 2841.8 A, where the
port has 2841.91 A. A solution of the network in single precision moves it by 0.002 A only, so
that the reason is not known; `compare_iec60909_fault.py` has remainders of the same kind. The
power station with an isolating impedance is one of the cases (646.7 A from the generator;
it would be 682.7 A if the impedance counted).

The following come from the source only: a capacitive impedance at 20 Hz, components with an
end at earth other than a capacitor, and negative resistances and impedances of zero.

#### Neighbours of a power station

`reference-cases/sld/iec_station_neighbours.sld`, which the port wrote, has seven separate
networks with a feeder at 110 kV, a transformer to the bus of a 10.5 kV generator, and one more
component there. Elplek 0.9945 calculated "Short Circuit all buses" with IEC and all types, with
the option "3w trafo impedances checked" off and on (`exports/iec_station_neighbours_reports.txt`,
`tests/test_sld_iec_station_neighbours.py`). The port's values were written down first.

- A three-winding transformer as the only one, an autotransformer, coupled lines, a capacitor, a
  sequence impedance and a line each keep the generator's bus from being a power station. With
  the rule undone the three-phase currents of the third to the sixth network differ by more than
  2 %. In the seventh network a three-winding transformer is the auxiliary one, and the station
  remains.
- All currents agree within half a unit of the last digit and 1e-4, except those below. An earth
  fault where nothing is earthed gives 0.238 A in Elplek and 0.241 A here.
- The autotransformer has nothing at its tertiary. Elplek 0.9945 has its other model there (see
  "Autotransformers"), and with that model the second network agrees too.
- The option changes the transformer of the seventh network as `CheckW3Imped` tells.
- The earth faults on the 10.5 and 6.3 kV sides of that transformer, W7, differ by up to 3 % with
  the parameters of the file, for example 8779.9 A in Elplek and 8707.8 A here. Its three-phase
  and line-to-line faults agree.

Elplek calculated W7 with another ratio Z0/Z1 for the windings 2-3. The file has 0.9 for all three
pairs, but Elplek's parameter window showed 0 for this one, and `W3eq1and2` takes 0 as 1. With 0
there the port gives Elplek's currents at L7, with the option off and on. The comparison takes
Elplek's value.

Elplek 0.9945 loses this parameter when it opens a file, before any calculation, in every
three-winding transformer after the first one. This was read from the parameters it copies to the
clipboard, with ten more transformers added to the diagram: a copy of W7, other ratios, a
different number in nearly every parameter, a copy of the first transformer W1, and lines of 69,
70, 71 and more than 100 characters. All ten and W7 had 0 for Z0/Z1(2-3) and every other
parameter right, and W1 had its 0.9. So neither the values nor the way the port writes the file
matter. The same parameters pasted into W7 in Elplek keep the 0.9. The source of 0.995 has nothing
that would do this, and 0.995 itself was not tried. In a file with several three-winding
transformers whose ratio 2-3 is not 1, earth faults of 0.9945 therefore differ from the port's.

At E7 up to 0.08 % are left (10138.3 A here, 10131 A in Elplek), and they are Elplek's rounding.
`TrfYYDzero` leaves the voltage of the delta bus in the equation of winding 2, and only 1 Mohm
fixes that voltage in the zero sequence, so that a small error of a current comes back a million
times larger. The zero-sequence equations with the components in the order of the file, every
stored number in 32 bits and the algorithm of `CLUdecomp` give Elplek's currents at both buses,
with the option off and on (`tests/test_iec_station_neighbours_single_precision.py`). The port
keeps the exact solution.

### Dynamic faults from a diagram

`solve_sld_dynamic_fault` (`src/elplek/sld_dynamic_fault.py`) builds the sequence
networks, the machines and the initial state from the components and runs
`mixed_machine_fault` on them. The positive sequence is the network of the load
flow; the module docstring has the rules of the other two. The dynamic model takes
networks without generators or without induction machines, so that all diagrams go
the same way. The current of a current transformer, which is a plain connection in
the network, is the sum of what everything on its first side gives out.

`times=` may name any times. Elplek calculates at those of `GetAndSaveTime`, whose first steps
are of 1 ms, and interpolates between them for the time shown. The port steps through the same
times (`mixed_machine_fault_at`) and reaches a time between two of them with a step of its own
from the one before. Values between Elplek's times therefore differ from those that Elplek
shows. At 0.02, 0.1 and 1 s the generators and motors of three diagrams are within 0.4 % of
their current from a calculation in 2000 steps.

A feeder may have no impedance. `Feedmat` (`elplex.pas`) writes a feeder as the equation
V + Z I = E with its current as an unknown, so Elplek takes Z = 0, and so does `FeedNeg`
(`twoshort.pas`) in the negative sequence; `Feedzero` (`earthflt.pas`) puts 0.0001 ohm
into a zero sequence without impedance. The port solves the positive sequence in the same
form (`solve_with_feeders`, `make_nodal_asynchronous_network`), also the derivatives
dI/dE of the sources, which it used to form as (1 - Zn/Z)/Z. That expression loses its
digits as Z becomes small: with 1 nohm in place of 0 a fault current moved by 1e-5 of
itself. In the negative sequence the bus of such a feeder is held at 0 V, and the feeder
carries what the rest of the bus takes. A fault at that bus is refused, its current has no
limit, and so are two such feeders on one bus. A fault from a load flow takes such a
feeder as well, and so do an IEC 60909 fault and the initial state (see there); the open
line fault gives it 0.001 ohm, as Elplek does.

In `RotorDQEquations` Elplek sets small components of the impedances between
machines to zero and reports negative ones, and takes the phase shifts of the
transformers out first (``GetRelativePhase``, ``DetermineRelativePhase`` in
`nodes.pas`). The same is done here for every bus. Without it a diagram with
machines on both sides of a Y-D transformer stops at a negative resistance, or
loses part of an impedance. The hand-made network of
`compare_load_flow_yd_earthed_fault.py` still has the shift, which explains the
differences of 0.9 and 1.2 A that its motor has after the first instant of the
line-to-earth fault on B1; here there is none.

`reference-cases/compare_sld_dynamic_fault.py` compares 404 values or maxima with
Elplek: 19 exports of 28 times with three phases, which start from the nominal
state, and the result boxes of 4 diagrams, from a load flow and from the nominal
state. All of them agree within half of the last digit that Elplek shows, or
barely more. `lf_yd_earthed_fault.sld` was written by a script; Elplek
calculated the same parameters, drawn on its screen.

`reference-cases/compare_sld_dynamic_line_fault.py` compares 241 more values, read
from a drawing edited on Elplek's screen that was not saved: earth faults on both
sides of a D-Y transformer, inside and at the end of a double line and with two
transformers in parallel at a tap of 5 %, with two generators in G1 that each
have their own earthing impedance.

`reference-cases/compare_sld_dynamic_connection_fault.py` compares 611 more
values, read in the same way: line-to-earth and two-line-to-earth faults on both
sides of Y-D, D-D and Y-Y transformers with a tap of 5 %, from the nominal state and,
for the first kind, from a load flow (not for Y-Y on B3), and at the end of a line
behind a Y-D one. The feeder has an earthing impedance, the load has a scenario and three current
transformers are in a row. The scenario counts in the nominal state as well
(`GetLoadParam` in `NominalLoadPar`, `elplex.pas`); that was missing here and is
now the argument `scenario`.

`reference-cases/compare_sld_three_winding_fault.py` compares 14 faults with the
components listed in "Load flow from a diagram", read in the same way: the four
fault types on the 10 kV sides of the three-winding transformer and of the
autotransformer, faults from a load flow and from
the nominal state, and two variants of the connections. With its two load flows it
has 231 values, all within the display, at the first instant and, for three faults,
up to 0.3 s later. Elplek interpolates the displayed magnitude and angle between
the calculated times. Three rules of the source matter here:

- The phase shift of an ideal Y-D transformer and of an autotransformer is not
  taken out of the network (`IsTrafo`, `nodes.pas`); that of a three-winding
  transformer is. Elplek showed its warnings of negative resistance or capacitive
  impedance in two of these faults, and the port warns in the same ones.
- A machine or feeder whose current changes by less than 0.25 %, and which is not
  coupled to one that changes more, does not feel the fault and keeps its current
  (`IsFaultFeltHere`, `shortcir.pas`). Behind an
  isolating impedance no one feels it, and the fault current is constant. The port
  has this case only: when at least one feels the fault, all of them are in the
  equations.
- A line-to-earth fault on the unearthed delta side of a Y-Y-D transformer has no
  fault current, but the primary winding shows almost 1 kA. This is the term of the
  delta voltage in the zero-sequence equations of `Trafo3WMat`, although no voltage
  drives the delta there. It is kept as it is in Elplek.

`reference-cases/compare_sld_mutual_fault.py` compares eight faults and a load flow on a
network with three lines coupled by mutual impedances (`mutual8_d`), read in the same
way. The faults are in the middle of line 2 and at the downstream ends of lines 1 and 2,
from the nominal state or from a load flow, with all fault types between them; a load is
connected to the middle of line 3. The 191 values of phases and sequences, up to 0.1 s,
are all within the display. The port was not changed after Elplek was read. Elplek shows
no current of the lines themselves; those of line 1 follow from the two current
transformers beside it. Undoing one rule at a time makes that comparison fail for eleven
of fourteen changes, and the tests detect the other three: the side that a middle gives
its current to, the order of the points and an earthed end. With eight lines, eight faults of
`eight_coupled_lines.sld`, from the nominal state and from a load flow, at 0 and 0.1 s, agree
within half a unit of the last digit and 5e-6 of the largest current in the row; see "Mutually
coupled lines".

`reference-cases/sld/coupled_lines_two_voltages.sld`, which the port wrote, has three groups of
coupled lines in a row, drawn to the right, upwards and to the left. In each, one line is of
20 kV, one of 45 kV and one earthed at both ends. Elplek 0.9945 calculated ten faults at seven
places, all four types among them, one from its load flow and read at 0 and 0.1 s too
(`exports/coupled_lines_two_voltages_reports.txt`,
`tests/test_sld_coupled_lines_two_voltages.py`). The port's values, written down first, agree at
the eleven current transformers within half a unit of the last digit and 2e-5 of the largest
current of the report. The earthed lines carry up to 224 A in an earth fault and nothing in a
three-phase one. Without the coupling of the two voltages in any one group the earth fault does
not agree. Lines joined to transformers of different voltages, and a line earthed at one end
only, were not compared.

In the comparisons of two-winding transformers the values with a Y-Y transformer agree
within the display, but for 0.2 A in one current of 13 kA. With a delta winding currents
differ by up to 0.04 %, most with a tap. `Trafoimp` holds L11, L22 and L12 in single
precision and `TrafoYDMat`, `TrafoDYMat` and `TrafoDDMat` take the leakage reactance as
`L11*L22 - L12*L12`; for the transformers drawn here the rounding changes it by 59 to
413 parts per million. In a trial with these three values rounded, the largest relative
difference of the faults on B1 fell from 340 to below 5 parts per million with Y-D and
from 48 to 6 with D-D; with Y-D and the fault on B3 up to 175 were left, and with two
D-Y transformers in parallel up to 305. The zero-sequence equations were not rounded in
the trial. The port keeps double precision.

Synchronous motors are impedances until the fault (`GetSMotEqpar`). In the fault
`SMotmat` makes them sources behind Rs + jXd, and `GetSMotPar` gives them the dynamic
data of a generator. Their internal voltage is the one of the current before the fault
(`SMotRes`). In the negative sequence they have Rs + j(X" + Xq")/2 (`SMotNeg2`), and the
neutral is not earthed (`Smotzero`).

`reference-cases/compare_sld_synchronous_motor_fault.py` compares eight faults and two
load flows on the network of `compare_sld_mutual_fault.py` with a synchronous motor
added, read in the same way: beside a generator and an induction motor, and as the only
machine. The faults are of all types, from the nominal state or from a load flow, on two
buses. All 198 values, up to 0.5 s, are within the display, and the port was not changed
after Elplek was read. Undoing one rule at a time makes the comparison fail for seven of
eight changes; the eighth is the shortest T' of 0.01 s, which a test detects.

`dynamic_two_synchronous_motors.sld` has two synchronous motors with different data, M1 at
10.5 kV and M2 at 6.3 kV behind a Y-D transformer. Elplek 0.9945 calculated faults of all types
at three buses, one of them beside M2, from the nominal state and from a load flow
(`exports/dynamic_two_synchronous_motors_reports.txt`, `tests/test_sld_two_synchronous_motors.py`).
In twelve reports at 0, 0.1 or 0.5 s the currents are the port's, written down before, within
half a unit of the last digit shown and 1e-5 of the largest current in the row. The port was not
changed. The report shows a real or imaginary part below 0.1 A as 0 (`CurrentLine`).

Refused: the components that the load flow refuses. Reactances and time constants of
generators and synchronous motors out of order are replaced as in `GetGenPar`,
`ReadGenReact`, `GetSMotPar`, `ReadSMotReact` and `ReadSMotqPar`, which also give the
warnings of `elplek.sld_warnings`: X' is 1.5 X" when X' <= X", Xq' is X/2 and Xq" Xq'/2
when out of order, a generator's T' is 0.02 s when not positive and T" 0.01 s or T'/2, a
motor's T' at least 0.01 s and T" T'/2, Tq' is T' and Tq" Tq'/2. The negative sequence of a
synchronous motor (`SMotNeg2`) has the replaced X" and Xq" too. Refused, since the
network before the fault keeps the file's Rs + jX: X <= X', which Elplek makes 1.5 X',
and a motor's Rs <= 0, which it makes 1e-4 ohm; and a generator's X" <= 0, which Elplek
takes as 0 and the machine model cannot.
`reference-cases/compare_sld_replaced_machine_data.py` compares a three-phase fault of
`z012_synchronous_motor.sld` with Elplek 0.9945's report, as it is, with G1 X' < X",
G2 T' = 0, Ms1 X" > X' and Ms1 Tq" = 0, and with G2 Tq" = Tq' and Ms1 Xq' = Xd, at up
to four instants to 0.5 s, and `asm_motor_fault.sld` with IsIn = 30 for Asm1: 216 values
within half a unit of the fourth digit plus 3e-5 of the phase's current. Beyond the half
digit Asm1's currents differ by up to 2.2e-5 of their size (0.13 A), and the others by less
than 1e-6. Asm1's replaced data have almost no leakage: the step equations take 21.35 ohm from
21.35 ohm, which leaves its 0.46 ohm of resistance. One last place of 32 bits more in the
reactance of `dV/dI`, 1.9e-6 ohm, changes the current at 0.09 s by 3.3e-5, and by 1.3e-6 with
the data of the file. With it 8.8e-6 of the difference are left instead of 2.2e-5
(`test_asm1_differs_by_the_last_place_of_a_reactance`). So the difference has the size of
Elplek's single precision.

The whole calculation of this motor was then repeated with each stored number in 32 bits:
`SolveAll`, `AsMotLoad`, `CalcAsmotPar`, `ConstrCurrEq`, `RotorDQEquations`, `LUdecomp`,
`LUbacksub` and `VoltAtTt` (`tests/test_asm1_single_precision.py`). In 64 bits it gives the
port's currents to 1e-7. In 32 bits the current changes by 1.8e-5 at 0.09 s and 2.6e-5 at
0.46 s, the size of Elplek's difference, but Elplek's digits do not come out: the angle has
another error. With the data changed by up to 3e-7, the error at 0.09 s is anything up to
6e-5, and in 3 of 400 such draws the port's currents with this error have all 18 values that
Elplek showed. The error is made in the steps, where X/omega is taken from 2.25 Msr/LpRpM. X3,
and with it `dV/dI`, is one last place too large in 32 bits, but Msr and Lr follow it: with
only the circuit in 32 bits the current changes by 1.4e-6. Which operation of Elplek rounds
otherwise is not known.

Elplek's warnings for the changed files were the port's. Elplek's report interpolates
between its calculated instants linearly in magnitude and angle; in a three-phase fault
the angles of phases b and c are stored as that of a minus and plus 120 degrees, outside
-180..180 (`TCurrT.SaveCurr`, `shortcmp.pas`), so all phases turn the same way.
"Ideal transformer" is not saved in the file and is taken as off.

A generator whose zero sequence has no impedance, Rs, X0 and its earthing all 0, is no
problem for Elplek, whose `Generzero` writes it as an impedance; the port inverts it, and
holds the generator's bus at 0 V instead, as for a feeder without impedance in the
negative sequence (and in the sequence impedances of a diagram). On
`generator_zero_sequence_zero.sld`, `earth_fault_base.sld` with Rs = 0, Elplek 0.9945's
report of a line-to-earth fault (`exports/generator_zero_sequence_zero_report.txt`) gives
the initial current of the fault and the sequence currents of CT1 and CT7: the port's are
within the display, and so are the sums of the three phases of its sum current
transformers ST1 and ST5, both 3I0 of the generator.

ST5 stands behind the "Ground current trafo" gct3, a wire from the generator's earthing
to nothing else. `grCTres` (`elplex.pas`) gives such a wire the current of the generator
in each sequence, given out at its first point, and `GrImpedPhase` turns them into
phases; the line that would put three times the current into its variables is commented
out. `FindGrCurrT` (`earthflt.pas`) links it, the first in the drawing whose second point
is on the node of the earthing impedance, when `Generzero` builds the zero sequence of
the generator. The port does the same in the line-to-earth and line-to-line-to-earth
faults, dynamic and IEC 60909. Before ST5 was compared the port gave gct3 no current.
Elplek's report of the IEC 60909 line-to-earth fault on the same file
(`exports/generator_zero_sequence_zero_iec_report.txt`) gives the fault current, Ip, the
currents of CT1 and CT7 and the sums of ST1 and ST5, again 3I0 of the generator; the
port's are within the display. That fault was calculated after the dynamic one in the
same session, so the link may have been made by the dynamic fault.

From the source only: Elplek clears the link only when a component is deleted, so after
an earth fault the wire keeps the generator's current in faults without earth as well,
and a three-phase fault after opening a file has none; the port gives none in faults
without earth. When two hosts share an earthing node the later one in the drawing takes
the wire.

`Starzero` links a wire at the earthing of a terminating star in the same way, and the
wire gets the star's current variable, which `Starmat` counts into the star (a generator's
counts out of it). `star_ground_current.sld` is `iec_terminating_star.sld` with CT36 made
a wire and gct3 and ST5 moved to the earthing of the star at Z1. Elplek 0.9945's report of
a dynamic line-to-earth fault (`exports/star_ground_current_report.txt`) gives ST5 =
-45.81 + j30.92 A, 3I0 into the star, a small part of the fault's current; the port's
ST5, the fault current and CT37 are within the display. In the IEC 60909 fault on the
same file (`exports/star_ground_current_iec_report.txt`), where the star has no current,
ST5 is 0 in both. The IEC fault was calculated first, so no earlier dynamic fault had
made the link.

An induction motor without supply, as behind an open breaker, has no voltage and no current
before the fault. `IsFaultFeltHere` leaves a machine out of the equations when the fault does
not change its current and it is not connected to one that feels the fault. The port keeps the
motor, with a current that stays zero. In `iec_auxiliary_breakers.sld` the motor MA3 is behind
the open breaker Q3. Elplek 0.9945 calculated a three-phase, a line-to-line and a
line-to-earth dynamic fault behind the relay R4
(`exports/dynamic_auxiliary_breakers_reports.txt`, `tests/test_sld_without_supply.py`). Its
currents at 0 and 0.1 s are the port's within half a unit of the last digit shown and 1e-4 of
the largest current in the row. At 0.1 s Elplek interpolates the phase currents and takes the
sequence currents from them, so that a line-to-line fault shows a small zero sequence.

The slip of the motor without supply still counts in the limit of the time step
(`maxslip_gm`). `dynamic_transformer_loops.sld` shows it: its motor M3, with a slip of 10 %
where the others have 0.8 and 1 %, is alone behind an open breaker. Without M3's slip the
currents of the others would differ by up to 4.6 % at 0.5 s; with it they are Elplek's. The
transformer of MA3 gives it a path to earth. M3 has none, and the port had refused such a
diagram. It now earths each part without voltage, which changes no current.

The same file has transformers of different shifts in one loop: two Y-D transformers and a Y-Y
one between B1 and three 6 kV buses joined by impedances. `DetermineRelativePhase` goes
through the transformers in the order of the file, and a bus keeps the first phase it gets, also
over an open breaker. The rest of the shift stays in the impedances between the machines, where
`RotorDQEquations` compares their signs with its limits, so that the currents after the first
instant depend on the order. The port had started at the fault instead, and differed by up to
5.8 % of a motor's current. Elplek 0.9945 calculated five faults at B1 and B3
(`exports/dynamic_transformer_loops_reports.txt`, `tests/test_sld_dynamic_transformer_loops.py`);
the port's values, written down for both orders before they were read, agree within half a unit
of the last digit shown and 6e-5 of the largest current in the row, or 4 mA (a motor's current
that has fallen from 613 to 7 A; the cause was not looked for). Elplek shows "negative
resistance !?" in the unsymmetrical faults, for which the port has a `MachineCouplingWarning`.

A generator or motor can also be apart from the fault with a voltage of its own. Without a
path to earth but the machines themselves, the equations had no solution and the port refused
the fault. It now puts 1e-7 of the largest admittance to earth in such a part, and gives its
machines their currents before the fault at every time, which is what `IsFaultFeltHere` does
with a machine whose current does not change. `dynamic_separate_parts.sld` has three stations
that current transformers out of use keep apart from the fault. Elplek 0.9945 calculated a
three-phase fault at 0 and 1 s and a line-to-earth one at 0 s
(`exports/dynamic_separate_parts_reports.txt`). The currents of the four transformers in the
stations are the same in all of them, and the port's within half a unit of the last digit and
4e-5 of the largest current in the row; before 0.3.2 the port let CA1 rise from 262.5 to 269.8 A
in 1 s. The 4e-5 come from the transformers: `TrafoDYMat` leaves the resistance out of the
winding equation of the wye (`cc22.x` is R2, zero), and `TrafoDDMat` has R there instead of 3 R.
With these equations 2e-6 are enough for all 72 numbers, which is Elplek's single precision. The
port keeps the exact circuit in load flows and dynamic faults; `IecTransformer` has Elplek's
equations. The difference grows with the resistance over the no-load impedance: in
`iec_negative_no_load_current.sld`, with 30 ohm and 1 A at 13.8 kV, it is 0.4 % of the primary
current (0.36 A of 96 A). No part of `dynamic_separate_parts.sld` was refused before, so the small
admittance itself is not compared with Elplek. In 348 faults of the reference diagrams, each
with one current transformer or breaker opened, the fault current is that of the diagram
without the part within 1e-8 (`tests/test_sld_without_supply.py` has 15 of them).
The admittance is only for the equations of the machines; the voltages of the part are solved
without it. An autotransformer has 1e6 S inside, 1e-7 of which had taken a third of the voltage.

A synchronous motor without supply has no internal voltage either. `InitialRotorCurrents`
then puts its D axis at zero degrees, and with no field current it stays at 0 V. A load
without current in the load flow gets its nominal impedance in the fault (`LoadImped`); the
port does so in every calculation that starts from a load flow
(`SldLoadFlowResult.load_admittances`). In an earth fault the part of the zero sequence
behind the breaker has no earth, and `CLUdecomp` goes on with a very small pivot. The port
holds every part of the zero sequence that is not connected to the fault at 0 V, which is
the same, since nothing gives it a current. `dynamic_unsupplied_loads.sld` has such a motor
and load behind an open breaker. Elplek 0.9945 calculated a three-phase, a line-to-line and a
line-to-earth fault from the nominal state and from its load flow
(`exports/dynamic_unsupplied_loads_reports.txt`, `tests/test_sld_without_supply.py`). The
currents at 0 and 0.1 s are the port's within half a unit of the last digit shown and 2e-6 of
the largest current in the row; the branch without supply has none.

Elplek 0.9945 also calculated this diagram's IEC 60909 faults, "Z012" and the three methods of
"Short Circuit all buses" (`exports/iec_unsupplied_loads_reports.txt`,
`tests/test_sld_iec_without_supply.py`). The branch without supply has no current in the IEC
faults and changes nothing at the other buses. The port's currents, Ip and Ib are within half a
unit of the last digit shown and 5e-5 of the largest current in the row, the impedances within
5e-5.

- The bus behind the open breaker has the voltage level of the bus before it.
  `ConnectionsOfNodes` (`nodes.pas`) goes through every component that is not a wire, and an
  open breaker is none. An IEC fault at all buses therefore shows 11990 A at that bus (three
  phases) and 10158 A (line to line), from the synchronous motor there. The superposition
  shows 0, because the bus has no voltage before the fault.
- `SMotmat` takes 1 V for a synchronous motor at a bus without any level, and the fault itself
  takes 0 V. Elplek 0.9945 shows no current, peak or breaking current for a fault at such a bus
  (`iec_station_rings.sld`). The port gives the same with a `NoVoltageLevelWarning`, since a
  real fault there would have a current. It had refused the fault, and with it the faults at
  all the other buses. The 1 V changes nothing
  in these faults, since nothing has a voltage there.
- That part of the zero sequence has no earth. `CLUdecomp` (`cmatmul.pas`) replaces a pivot of
  0 by 1e-10 and goes on, and Elplek shows Z0 = 1E8 + j5.51E9 ohm there. The port puts 1e-10 S
  at the faulted bus and gets about 1e10 ohm (`solve_nearly_unearthed`). The two sizes differ,
  since Elplek's follows from its rounding; the earth-fault current is 0 A in both.

A dynamic fault at a bus without supply has no current, and the rest of the network keeps its
state (`tests/test_sld_distance_open_breakers.py`: the four fault types at the first instant,
Elplek 0.9945). The zero sequence there has no earth, so for the earth faults the port replaces
the pivot of 0 by 1e-10 S, as `CLUdecomp` does and as after an IEC 60909 fault.

### Sequence impedances of a diagram

`elplek.sld_sequence_impedances.solve_sld_sequence_impedances` ports Elplek's button
"Z012" (`ZthButClick` in `imagopas.pas`, then `IECEarthFault` in `iec.pas` with
`appl_but = 15`). Elplek builds the network of an IEC 60909 line-to-earth fault, but with
c = 1 (`VoltageFactor`) and no correction factors; transformers are at their tap
(`Trafoimp`), loads have their nominal impedance (`Loadmat`) and lines their capacitance
(`TrSmat`). The port builds it from the passive parts of the dynamic faults, with
terminating stars left out. A test current at the fault gives:

- the Thevenin impedance with Rs + jXd of generators (`GetACSpar`) and synchronous motors
  (`SMotmat`) and the asynchronous machine's equivalent circuit at its slip (`Zapp`);
- the transient one with Rs + jX' and without asynchronous machines (`ASMotmat` gives
  them 1e6 + j1e6 ohm), and its negative sequence;
- the subtransient Z1 with Rs + jX" and the machine's R1 + j(X1 + X2 X3/(X2 + X3))
  (`Zdd`), with Z2 and Z0 as in the dynamic faults.

Generator reactances follow `ReadGenReact`: divided by the number of units, and X' at
least 1.5 X" when it is not above X". A synchronous motor's X" is at least 0.001 ohm. A
feeder without impedance holds its bus at 0 V. Elplek also prints a Z0 under the transient
impedances; it is the same Z0.

Compared with Elplek 0.995 on screen, to the digits it shows: the Gai diagram of
"Published calculations" with the feeder at 0 ohm (no machines), and
`sync_two_generator_asm_fault.sld` (two generators, an asynchronous motor and a load),
where all six impedances differ, and Elplek's example `ex3.sld` (a three-winding
transformer and 26 asynchronous motors), as it is and with a tap of 5 % set in T4 on screen.
`z012_synchronous_motor.sld` is `sync_two_generator_asm_fault.sld` with a synchronous
motor in place of the asynchronous one; it was compared in the same way.

### IEC 60909 faults at all buses

`elplek.sld_iec_all_buses.solve_sld_iec_all_buses` ports the IEC method of Elplek's menu item
"Short Circuit all buses" (`TAllShortForm` in `allshort.pas`): `SolveNet` with
`appl_op = 14` for the three-phase fault (`elplex.pas`) and `AsymmFaults` for the others.
The network is built once, as for an IEC 60909 fault, and Elplek neglects the short circuits
drawn in it. A test current of 1000 A at each place gives Z1, Z2 and Z0 there; with the fault
impedance Zf of the dialog and c Un / sqrt(3) of that place the currents are those of the
usual formulas, Zf in the path to earth in the line-line-earth fault. Elplek keeps only the
sizes of the currents. The places are the buses, the voltmeters or both, and always the short
circuits in use; a place at a feeder without impedance is refused.

The correction factors of a power station come from `FindPowerStations` (`nodes.pas`), which
runs once: a fault is in the station only if the drawn short circuit is at its generators
(`short_pwr`, `short_aux`), and then at every place. So in all-bus mode a fault at a station's
generator bus can differ from a single fault there. The port gives Elplek's values, with a
`PowerStationWarning` for the places where the difference is more than 1 %.

Compared with Elplek 0.995's report: `ex3.sld`, whose short circuit is at the generator by
the auxiliary transformer, with the four fault types at its six buses, with Zf = 0 and
1 + j2 ohm: all 144 sizes agree to the digits shown, one in its last digit (10.706 A for
10.707 A). And `beispiel.sld`, whose short circuit is elsewhere, with Zf = 0: at the station's
bus B13 Elplek has 36931 A, where a single fault gives 36481 A and the port 36928 A. The
others agree within the limits of this diagram's single faults (`compare_sld_beispiel.py`),
2e-4 of the current and 0.05 A.

### Bus matrices

`elplek.sld_bus_matrices` has no counterpart in Elplek's windows. It gives the matrices of the network
of "Z012", with the points inside the transformers eliminated, and their inverses. The diagonal of
Zbus is compared with `solve_sld_sequence_impedances` at the buses of all reference diagrams
(`tests/test_bus_matrices.py`); they agree within 1e-8. Where a part has no earth Elplek adds
1e-10 S and shows some 1e10 ohm, and the matrix has infinity.

### Calculation step by step

`elplek.sld_fault_steps` is not from Elplek. It calculates a fault by superposition from the bus
matrices and gives every value on the way. `tests/test_fault_steps.py` compares the current with
`solve_sld_superposition_all_buses`, and with the dynamic fault at 0 s. The latter is the same
without synchronous machines, and with them if Xq" = X" and Xq' = X'. Only with synchronous and
asynchronous machines together a difference of up to 1.4 % remains, in unsymmetrical faults more than
in three-phase ones: `ConstrVoltEq` takes `GetdIdV` for them, see the coupling of the machines above.
`tests/test_faults_two_ways.py` compares the four faults at every bus of all reference diagrams.
Terminating stars are in these matrices, as in the superposition at all buses, but not in those of
`sld_bus_matrices` without its argument `stars`, which are those of "Z012". A fault at a place that a
star itself short-circuits is refused.

`elplek.sld_iec_steps` gives the values of the IEC 60909 calculation on its way, for the same report.
It is no second calculation: factors, impedances and the parts of the breaking current are those of
`elplek_iec60909`. `tests/test_iec_steps.py` puts them into the equations of the report, at every bus
of the reference diagrams, and compares the results with the calculation.

This comparison found that the port had left the phase shifts out of the breaking current.
`BreakingCurrent` (`elplex.pas`) subtracts from the real current of the fault, and turns the current of
each machine by `GetRelativePhase`. Both are the same unless transformers of different shifts are in
one loop: of 230 faults only those at four buses of `dynamic_transformer_loops.sld` and one of
`distance_open_breakers.sld` changed, by 0.6 to 2.4 %. Elplek 0.9945 then calculated the four faults of the
first diagram (`exports/dynamic_transformer_loops_iec.txt`). Initial, peak and breaking currents agree
within 4e-5; the port's values were written down before Elplek's were read. The second diagram was not
opened.

### Superposition and Z012 at all buses

`elplek.sld_all_buses` ports the other two methods of the dialog. Both use the network of
`ConstrMatr` with `Superpos` (`elplex.pas`), built once: generators with Rs + jX", without
correction factors, synchronous motors with X" at least 0.001 ohm, asynchronous machines with
`Zdd`, and the rest as in the calculation without a fault, terminating stars included. It is
the network of the button "Z012" with the stars in, and the module shares it with
`sld_sequence_impedances`. A test current at each place gives Z1, Z2 and Z0, as for the IEC
method.

`solve_sld_superposition_all_buses` ("Superpos") gives the complex phase currents from the
voltage before the fault: that of "Yv=i" with the loads at their nominal impedance, or with
"old init.state" the load flow's, the loads at V/I and the transformers at its taps
(`GetPref`, `UseInitSt`). `solve_sld_sequence_impedances_all_buses` ("Z012") gives the
impedances, parts below 0.0005 ohm set to 0 as `AsymmFaults` does. Its negative sequence
differs from that of the button: `ASMotNeg` (`twoshort.pas`) leaves the asynchronous machines
at `Zdd` when `appl_op = 14` and the method is not "Superpos", where the button turns them to
the impedance of the slip 2 - s. In `beispiel.sld` Elplek therefore shows Z2 = Z1 at all buses.

Compared with Elplek 0.995's report of `beispiel.sld`, buses, Zf = 0: "Superpos", the four
fault types without and with the old initial state of a load flow, sizes and angles of the
currents; and "Z012", the sizes and angles of the 39 impedances. All agree within the limits
of `compare_sld_beispiel.py`, 2e-4 of the current and 0.05 A, and the impedances to the
digits shown. At the drawn short circuit of `ex3.sld` the superposition is the dynamic fault
at t = 0.

The toolbar's IEC button must be up for "Superpos". With it down, `ImpedMult` (`earthflt.pas`)
multiplies the negative and zero sequence impedances of the feeders by the voltage factor c,
and leaves the positive sequence alone; "Z012" (`Appl_but = 23`) is exempt. In
`dynamic_unsupplied_loads.sld` this makes the line-to-earth current at B3 5 % smaller. The port
has the values of the button up, which agree with Elplek's. With c = 1.1 put into those two
sequences it gives the others too. By the source, the button also scales X2 of generators and
synchronous motors with their last correction factor (`GeneratNeg2`, `SMotNeg2`); no effect of
that was seen here.

### Overcurrent relays of a diagram

`src/elplek/sld_relays.py` ports the activation time that Elplek shows beside its simple
relays after a dynamic fault: `TRelGroup.ActivationTime` (`shortcmp.pas`), with `GetTime`,
`GetCTCurr`, `GetCurrMagn`, `GetInvTime`, `TimeAtInvCurr`, `SecondaryCTCurrents` and
`CurrentsFromDelta` (`Skemproc.pas`), the curves of `InvTimePar` (`relcurr.pas`) and the
groups of `ConnectCurrTrafosAndRelays` (`nodes.pas`). The eight routines that 0.995 has in
`Skemproc.pas` are equal in the older complete source.

- The relays at one current transformer stand side by side and act as one. Their current
  is the largest phase current at the calculated instants, or the sum of the phases behind
  a sum current transformer, with straight lines between the instants.
- The current transformer's setting mode gives primary amperes, secondary ones or
  multiples of the nominal secondary current. A delta counts in the last two only. The
  ratio that Elplek saves is divided by sqrt(3) with a delta.
- The definite times are examined from the largest I0 down. One acts if the current at its
  time is I0 or more, or when the current crosses I0 between its time and the next one's;
  the last calculated interval is not searched. The first that acts gives the time, also
  when the inverse relay would be faster.
- The inverse relay acts where the current meets `k*beta/((I/Is)^alpha - 1)`, beginning at
  the smallest I0 of the definite ones, or where the current passes between the two
  characteristics at that I0. The current of the instants before is not added up.

`reference-cases/compare_sld_relays.py` compares 62 activation times in 10 cases on the
network of the synchronous motor, read beside the relays on Elplek's screen with two
decimals: the five kinds of relay, one to three at a current transformer, the three
setting modes, both deltas, a sum current transformer, all fault types, and faults from
the nominal state and from a load flow. All agree within half a unit of the last decimal,
but for one that is 0.000001 s beyond it, and the port was not changed after Elplek was
read. Where a relay does not act in one program, it does not in the other. Undoing
one rule at a time makes the comparison fail for 12 of 20 changes and the tests for all.

Differences: for a delta the port interpolates the difference of two phases between the
instants, and Elplek the size and the angle of each phase. Refused are two inverse relays
at one current transformer, of which Elplek uses the first after a warning, a definite
time beyond the calculated instants, for which Elplek takes the current of the first one,
and a delta at a sum current transformer, which Elplek's dialog does not offer.

### Combined overcurrent relays of a diagram

`src/elplek/sld_relays.py` also gives the times of the "PGQ", electromechanical and recloser
relays. `src/elplek/relay_curves.py` has their inverse characteristics: the formulas of
`PQTimeOrCurr` (`relcurr.pas`) and the tables of `elmech.pas` and `recldata.pas`, which are
in `relay_curves.json`. The array lengths agree with the declarations in the source. The values
and the time that is looked for have 32 bits, as in Elplek: where a time repeats in a table, which
of its currents `FindInterval` ends at depends on that.

- A module gets the largest phase current (P), the sum of the phases (G) or the negative
  sequence current (Q). Q counts three times unless "Use I2 (not 3*I2) in relays" is
  selected, and always behind a delta, where G is zero. Behind a sum current transformer P
  is the sum, too.
- Each module acts alone, by the rules of the simple relays, with up to four definite times.
- A combined relay gets its current at a fixed point of its picture, 16 px below the
  corner, and not at its connection point, which is for the voltage (`FindCTcurr`,
  `elplex.pas`). It may be at the current transformer or at the right end of a simple relay.

Elplek does some things here that its dialogs do not suggest. They are ported as they are:

- A pickup factor above 3 is a limit of the time instead (`GetFactCrit`), but the search for
  the inverse time still begins at that multiple of the set current.
- After a definite time, `GetTime` takes the number of a recloser relay's module for the
  quantity. The second phase module then waits for the sum of the phases to cross its
  current, and the third to sixth for the negative sequence current, or from the fourth on
  for the phases behind a delta.

`reference-cases/compare_sld_combined_relays.py` compares 165 times in 10 cases of these
relays, and 114 modules that do not act, read on Elplek's screen on the network of the simple relays. They
cover the curve groups 1 to 11 of the "PGQ" relay, the four makes of the electromechanical
one, 16 of the 42 recloser curves, the two quirks above, the option for Q, a sum current
transformer and a delta. All agree within half a unit of the last decimal and 0.1 %. The
settings were pasted into the relays from the clipboard. The calculated times were not
changed after Elplek was read; the place where the relays get their current was, since the
first ones drawn at their connection point showed no times. Undoing one rule at a time makes
the comparison fail for 23 of 36 changes and the tests for 35. The last one is a shortcut
in the search of a table that changes no result tested.

`reference-cases/sld/relays_last_cases.sld` has all 42 recloser curves and electromechanical
relays with a current or a factor below the first current of their table. Its times in seven
dynamic and four IEC 60909 faults agree, too (`exports/relays_last_cases_times.txt`,
`tests/test_sld_relays_last_cases.py`). An IEC 60909 fault has no pickup: Elplek gives the
first time of the table for a current up to 0.1 below its first one, and so does the port.

Not compared, and only from the source: the repeated values in some tables, and the quirk
behind a delta beyond one module. User defined equations (group 12) are below.
Of a combined relay's groups of settings only the main one is used.

### Directional overcurrent relays

A module of a combined relay may be directional. After a dynamic fault `ActivationTime`
(`shortcmp.pas`) then calls `SeqZone` (`elplex.pas`), which also tells the direction for
the distance relays, and Elplek writes "R" when the fault is not ahead.
`_is_in_direction` in `src/elplek/sld_relays.py` is the port for both. The rule is in the
docstring of that module. What differs from a real relay:

- The voltage is the primary one at the relay (`PGQrelayRes`), but `RelayCurrFromCT` puts
  the current behind the ratio and the delta of the current transformer in place of the
  primary one. The negative sequence impedance is larger by the ratio then, and a delta
  turns the direction by 30 degrees, to one side in a three-phase fault and to the other
  side in the negative sequence.
- The direction is that of the first instant, whenever the module acts.
- A relay that is not at a bus has zero voltage, also before the fault. A three-phase
  fault is then reverse, and another one ahead if the impedance of the line is positive.
- Elplek's window of the recloser relay accepts the impedance and the angle of the line
  for the first module only and shows them for all, but the calculation reads those of each.

`reference-cases/compare_sld_directional_relays.py` compares 41 times and 43 reverse faults
in 23 faults, with primary and secondary currents, both deltas, two places of the short
circuit and a relay without a voltage. The settings are within 1 % or half a degree of
where the direction changes. All agree. Nothing was changed after Elplek was read, except
that a relay without a voltage had been refused.

On the screen the three-phase fault was first calculated with "use old initial state" and a
state from before the relay was drawn. Both modules were reverse then, and one acted after
"calculate initial st.". Elplek saves the voltage before the fault at the relay only when it
calculates that state, which would explain it. The port always has this voltage.

A "PGQ", an electromechanical and a user defined relay, which keep the impedance and the
angle of the line in other places of their settings, were read in
`reference-cases/sld/relays_directional_pgq_em_ud.sld`, which the port wrote; the test is
`tests/test_sld_relays_directional_pgq_em_ud.py`. Their directional modules lie 0.5 degrees
or 1 % on both sides of where the port's direction changes, in the three-phase angle and in
the negative sequence impedance, and Elplek agreed in all four dynamic faults. Its window
shows the line settings of the first module in every column, but the parameters it copies
to the clipboard keep those of each module.

A directional recloser relay at a sum and one at a summing current transformer were read
in `reference-cases/sld/relays_at_sum_transformers.sld`, which the port wrote; the test is
`tests/test_sld_relays_at_sum_transformers.py`. R2 is at the sum current transformer ST1,
and its pairs of modules were set at 0.99 and 1.01 times the impedance of 2e6 ohm where the
port's rule changes direction there: without a negative sequence current it measures 1e6
ohm. Elplek agreed in all four dynamic faults: nothing acted in the three-phase fault, and
of each pair the first module was "R" and the second acted. R1 is chained behind a simple
relay at the summing current transformer SCT1. Its pairs were set on both sides of the
boundaries that the port then gave, but Elplek added only CT36 to SCT1 (see the summing
current transformer below), and with that current all of R1's modules that had a current
acted forward, as the port gives now. R1 then got new line impedances and angles on the
screen, pasted from the clipboard and not saved, with each pair 0.5 degrees or 1 % on both
sides of the port's boundaries for that current: -22.63 degrees in the three-phase fault,
and 10.82 ohm at 45 degrees and 7.24 ohm at 135 degrees for the negative sequence
impedance, which is the same in the three unsymmetrical faults. Elplek split every pair as
the port does in all four faults. With R1 then out of use, the polygonal relay at SCT1
and the Mho relay at CT38 showed in all four faults the impedance, its angle, the zone and
the time that the port gives. The simple relay covered the impedance of the polygonal
relay, which was read in its box only after the three-phase fault.

On the screen the Mho relay once lost all its settings after the window of the polygonal
relay was closed with "Cancel": its parameters were zero, with 1.015625 in the rows of the
zone names, as when an empty parameter group is loaded. The file's settings were pasted
back before the readings above. What caused it was not found.

### User defined equations of PGQ relays

Group 12 of a "PGQ" module is an equation (`TEquation`, `pqequation.pas`), and the curve
number chooses it from Elplek's list: first the `.equ` files of its folder, then those of the
diagram in their order (`AddEquations`, `skemadef.pas`). `PQTimeOrCurr` (`relcurr.pas`)
calculates it at I/Is, or at 1.002 below Is, with the multiplier and the adder in the places
that the equation names; an error gives no time. `src/elplek/relay_equations.py` is the
port, and `_relay_equation` in `src/elplek/sld_relays.py` picks the equation. The number is
rounded and kept within the list; without any equation there is no time. `FindEquations`
replaces the number while the components are read, with that of the equation of the list
that has the name and text in the relay's information. The equations of the file are not in
the list yet, so that it finds only those of Elplek's folder, and an equation of the file
with the name and text of one in the folder gets the folder's values.

The list is never cleared (`FreeEquLists` runs only when Elplek closes), so that it also
holds the equations of every file opened before, which the numbers of a later file may
reach. `sld_relay_activations` takes the folder's equations as `folder_equations`, by
default those of Elplek 0.995, which has only `InverseEPAC.equ`: the list of an Elplek that
was just started. The `.equ` files are in the folder of `elplek.exe` and the folders right
under it, in the order of `FindFirst`, which the port leaves to the caller.

`TMathParser` is not in the source. Its rules were read in the code of `elplek.exe` 0.995,
disassembled without running it, and are in the docstring of `relay_equations.py`. Two of
them are faults of the reader of numbers: after a number that begins with a point it leaves
out the next character, since it adds a zero in front and goes on by the new length, and it
gives `5.` to `Val`, which refuses a point at the end. `MOD` divides integers, and a divisor
rounded to zero raises an exception that nothing catches: Elplek shows "Division by zero"
and draws no more relay times.

`reference-cases/compare_sld_relay_equations.py` compares 21 times and 27 modules that do
not act in three dynamic faults, on a file written for this, with 18 equations that test the
rules, and the stop in the fault to earth. The port was not changed by the comparison except
for the two faults of the reader of numbers and the stop: it gave a time for
`.5E1+5.+1e-1-M` and no time for `M MOD 0.4`. Elplek writes two decimals.

`reference-cases/compare_sld_relay_folder.py` compares the choice of the equation: the
number of a folder's equation replaced by name and text, a number above the list, 0 and 2.5
(rounded to 2), a name of the file that is not yet known and two equations with the same
name and text. Elplek had opened the other file before, and its readings agree with the port
only with those 18 equations in the list; the port, which had picked the equations by name
and text in the file, was changed for this. Elplek's own window of a relay refuses 2.5 as
the number.

`reference-cases/sld/relays_last_cases.sld` has currents below Is, a pickup factor above 3 and
IEC 60909 faults. A current below Is gets the time at 1.002, in an IEC 60909 fault always, even
without a current, and in a dynamic one where the current falls to the start of a definite
time. Elplek 0.9945 was also started with three more files in its folder, which are in
`reference-cases/equations`: it takes the files of the folder by name, then those of the folder
under it, reads decimal commas and leaves out an adder without a place. The times agree
(`tests/test_sld_relays_last_cases.py`).

`CalculateCurrent` gives the current for a time. `tests/test_curves_against_elplek_source.py`
repeats it from the source and agrees; the running program was not compared. Where Elplek draws
a curve it also starts from the current of the last point, with 12 steps instead of 25, which
the port does not need: it draws from the times.

Not compared: the precision of 80 bits, with which a number may be as large as 1e4932.

### Parameter groups of relays

`src/elplek/sld_relay_groups.py` ports the automatic change of the parameter groups
(`condition.pas`: `RestoreRelConditions`, `GetGroupIf`, `TGroupChanger.GetGroup`,
`AutoChangeOneRelay`; `ParamFromSetToComp` and `FromGroupToCurrTime` in `pqrelay.pas` and
`TDist.FromParamGroupToComp` in `distance.pas`). Elplek runs it at the end of reading a
file, and `sld_relay_parameter_groups` gives the diagram as Elplek then has it;
`sld_relay_activations` and `sld_distance_relays` use it. The change when a breaker is
opened or closed on the screen ("Parameters changed automatically") is the same function of
the new diagram.

`reference-cases/compare_sld_relay_groups.py` compares the times of six PGQ relays in a
dynamic three-phase fault, on a file written for this, with the groups chosen by an open
and a closed breaker, AND and OR, an inactive condition, a relay without conditions, one in
manual mode and one already in its group. All six agree; the port was not changed by the
comparison. Two more files of it, written by the port from the networks of the distance and
of the combined relays, compare the other kinds in a dynamic three-phase and line-to-earth
fault: a "Mho" relay that BR1 open takes to the group 2, a polygonal relay in the group 3
without conditions that goes to the group 1, a recloser relay whose group 2 needs BR1
closed OR BR2 open and whose group 3 BR1 open and BR2 closed, and a user defined relay
whose group 2 has another curve. The impedances, angles, zones and times of the distance
relays and the times of the others agree (eight readings); without the change the zones
and times would differ. With "Parameters changed automatically" ticked, BR1 was then closed
on the screen (the recloser relay goes to the group 2 and the user defined one back to the
group 1), and after that BR1 and BR2 opened (both relays in the group 2, the recloser
relay by the OR): the times agree with the port's for the diagram with these breakers (eight more readings). Not
compared: the electromechanical relay and the names of the load and additional zones
(Elplek's flag ``Improbg``).

### User defined relays

`UserDefinedCurve` in `src/elplek/relay_curves.py` ports `GetUDCurrOrTime`, `GetUDInterval`
and `CheckedTimeAdder` (`userdef.pas`). The relay is a recloser relay with its own curves:
up to 120 points for each of its six modules, with the current as a multiple of the set
current. Everything else is as for the recloser relay, with these differences:

- Between two points the logarithms are interpolated. Below the first current there is no
  time, and above the last one its time holds. At a vertical part the longest time counts.
- The pickup factor does not limit the time, however large it is. It multiplies the first
  current of the curve, and a result at less current is dropped. The search for it begins
  at the first current without the factor.
- The time adder leaves at least 0.011 s at the last point. Without an adder the time
  multiplier is forgotten in that check. The number of the last point is a parameter of its
  own, and without it there is no check.
- The interval is found by halving 120 places. Where the currents do not always rise, this
  decides which part of the curve counts.

`compare_sld_combined_relays.py` and `compare_sld_iec60909_relays.py` each have two cases
more for these relays. They add 50 times and 46 modules that do not act in dynamic faults,
and as many after IEC 60909 ones. The curves have a vertical and a level part, a current
that goes back, 1 to 120 points or none; one takes 8 points of the fuse in Elplek's example
`beispiel.sld`. All agree within half a unit of the last decimal and 0.1 % in dynamic faults.
One time, 1000.97 s, was cut off after four digits. The port was complete before the times
were read and was not changed afterwards. The tests detect all of 26 changes to the rules
and to the reading of old files.

From the source only: the middle of a level part in which the search ends. Refused is a
curve with a point that is not positive before the last one. A combined relay that is not
in use has no entry, as `FindGroups` intends; Elplek leaves its number of the group
undefined, and on the screen it showed times in most faults.

### Overcurrent relays after an IEC 60909 fault

`TRelGroup.ActivationTime` is also used after these faults, with the current of
`GetIEC_CTcurrent`. The same function of the port, `sld_relay_activations`, takes the result
of `solve_sld_iec_fault`. The differences from a dynamic fault:

- There is one current, the initial one. The first definite time, from the largest I0 down,
  whose I0 the current reaches gives the result. `GetTime` finds no crossing, because
  `CreateCurrT` clears the instants before the calculation.
- An inverse time is that of the curve at this current. It may lie above the smallest I0
  and has no upper limit; Elplek showed 1169 s.
- Q is the negative sequence current, never three times it, whatever the option says and
  also behind a delta.
- Behind a sum current transformer all three phases have the sum (`SumCurrents`). P is
  therefore the sum, G three times the sum and Q zero.
- The direction is not examined. Elplek shows a warning sign, and the relay acts.
- A module whose factor is a limit of the time acts at that limit even without current: the
  "PGQ" relay with the factors 4 and 5 for G and Q shows 4.00 s and 5.00 s in a three-phase
  fault.

`reference-cases/compare_sld_iec60909_relays.py` compares 134 times, 107 modules that do not
act and 46 currents in 10 cases, besides those of the user defined relays, read on Elplek's
screen on the network of the simple relays with its faults in "IEC 60909" mode. The port was complete before the times were read and
was not changed afterwards. All agree within half a unit of the last decimal. Two times
were cut off on the screen after four digits, and seven behind the text of another relay
are left out. Undoing one rule at a time makes the comparison fail for 11 of 28 changes and
the tests for all. From the source only: a current equal to I0, and settings without a
current or a time.

### Summing current transformer

`src/elplek/sld_summing.py` ports the weighted sum of the "Summing Current Transformer":
`WeighedSumCurrent` and its place in `ResultsToComp` (`elplex.pas`), `GetCTmainPar` and
`ProcessCTcurr` (`Skemproc.pas`), and `LinkSpecialCurrentTrafos` (`Skemadef.pas`). The sum
takes the place of the transformer's own current in both kinds of faults, for overcurrent
and distance relays. Its formula and the use of the file are in the module's docstring.
Two results of Elplek depend on what the user did before:

- A fault calculation adds the sequence currents, and the secondary current of a delta has
  the phases of a positive sequence in all of them. Opening and closing the window of a
  current transformer, or "apply" in the list of the added ones, adds the phase currents
  instead. In one line-to-line fault phase a was 1508.9 A after the calculation and
  1299.2 A after that. The port gives the first.
- The coefficients belong to the rows of the list. When a file is read, the rows get the
  current transformers in the order of the drawing's components. A list that was made in
  another order therefore has other results after it is saved and read. The port does what
  Elplek does on reading. On the screen the routine was seen after "undelete": it added
  CT36 before CT38, while the list and the identifiers had CT38 first.
- On reading, Elplek looks at one identifier per 15 characters of the list
  (`nid := length(desQ) div 15`), since its own identifiers are longer. The file
  `relays_at_sum_transformers.sld`, written by the port with identifiers of 12 and 13
  characters, has a list of 26 characters, and Elplek added only CT36: the current of SCT1
  in its report was that of SCT1 and CT36 alone. The port now does the same; before, it
  added CT38 too. The identifiers of `compare_sld_summing_transformer.py`, whose values came
  from a drawing on the screen, were made as long as Elplek's.

`reference-cases/compare_sld_summing_transformer.py` compares 41 currents, 21 angles, 36
times of a PGQ relay and 12 modules that do not act, in 17 faults of all types with both
kinds of calculation. Primary currents are added, or secondary ones with both deltas. The
port was complete before Elplek was read and was not changed afterwards, and all values
are within the display. 25 changes of one rule each are detected by the tests.

A distance relay at a summing current transformer was read with
`relays_at_sum_transformers.sld` (see the directional relays above). From the source only:
a delta of the summing current transformer itself, which Elplek's dialog does not offer,
and the rule for an added one that is missing
or not in use. Refused is a file in which more than ten current transformers would be
added because identifiers are repeated. Elplek's "multiplier" of a current transformer has
no effect in the routines that are ported here.

### Distance relays

`src/elplek/sld_distance_relays.py` ports `CalculateGrImped` and `BothImpedanceZones`
(`elplex.pas`) with `corners` (`polygon.pas`) for the "Mho" and the polygonal relay after
dynamic and IEC 60909 faults. The relay measures the voltage at its connection point and
the primary phase currents of its current transformer, also of a sum current transformer.
The rules are in the docstring of the module. Elplek does these things that its dialogs do
not suggest, and the port does the same:

- When an impedance is not above 0.01 ohm, the direction decides. For this Elplek reads the
  angle and the impedance of the line at the places that they had before the relays got a
  fifth zone. They are now T3N and T2N of a "Mho" relay and X4N and R4N of a polygonal one.
  On the screen a change of X4N alone turned the direction around.
- After an IEC 60909 three-phase fault at the relay, the direction comes from the change of
  the voltage, without the voltage before the fault. A fault ahead is then one behind.
- After the first instant of a three-phase fault a sum current transformer has no phase
  currents (`TCurrT.SaveCurr`), and the relay shows 1E6 ohm. A polygon whose R is negative
  shrinks to a point that contains everything, so that such a zone is active then.
- The voltage before an IEC 60909 fault follows the nominal ratios and the clock numbers of
  the transformers, but not the shift of ideal Y-D transformers or of the tertiary of an
  autotransformer. All buses of an autotransformer also have one nominal voltage there.
- That voltage reaches across open breakers (`ConnectionsOfNodes`, `DetermineRelativePhase`,
  `nodes.pas`). The phases follow the transformers in the order of the file, and a bus keeps
  the first one it gets. A transformer behind an open breaker can so change what a relay with
  supply shows, if its shift is another: 0.681 ohm at -37.3 degrees instead of 0.553 at -91.3
  in `distance_open_breakers.sld`.
- A relay with neither voltage nor current shows no impedance and no zone (`ImpedanceBox`).

`sld_distance_characteristics` gives the shapes of the zones for a graph. The load zones and
the out-of-step zones follow `DrawLoadZones` and `DrawOutOfStepChar` (`distance.pas`).
`tests/test_curves_against_elplek_source.py` repeats both from the source, with the rows of the
parameters read from it, and agrees; the screen was not compared. Elplek takes an angle of the
line within 0.001 rad of 90 degrees as 90 degrees, and the port takes it as it is. The impedance of the line is read from where it is now, as
Elplek does for its graph, and not from the old places above.

`src/elplek/sld_distance_coordination.py` places several relays in one plane, for which Elplek
has `AddImpedance`, `ImpedImgClick` and `CharMovedBy` (`distance.pas`). It is not a port of
them: it finds the path, refers the impedances to one voltage and turns the relays that look the
other way. The tests check it with the impedances that the relays measure in a fault.

An autotransformer is in the path with the impedances and ratios of `AutoTrafoeqD` and
`AutoTrafoeqY` for no current in the third terminal, which `AddImpedance` does not have. A relay at a
current transformer beside its secondary shows Elplek's reversed current (`AutoTrafoRes`), so that
its mark is not at the place of the others.

`src/elplek/sld_distance_markers.py` reads and writes the points and lines that the user adds
(texts G3 and Q1 of the relay), also in the older forms. `distDemo.sld` of Elplek has some, which
are written again as they were.

`src/elplek/sld_saved_graphs.py` has the saved lists of relays: `TRelayCurr.SaveButClick` and
`RecallButClick` (`relcurr.pas`), `TDist.SaveButClick` and `RecallButClick` (`distance.pas`), and
`ReadDistRelays` (`skemproc.pas`). For the relays of a graph of `distDemo.sld` it gives the lines
that Elplek wrote, but for the place of the origin on the screen. Elplek 0.9945 read the
coordination lists written here, and saved them again without a change beside one of its own
(`coordination_lists.sld`), whose lines the same relays give here, but for the note and the
markers. A deleted relay goes out of the lists; Elplek leaves its identifier there.

`src/elplek/sld_drawings.py` has the free drawings of `drawmenu.pas`: `OneElementToList` writes one,
with the corners of `MemoBoxExit` for a text. A text can have line feeds alone inside a file with
CR LF, which `parse_sld` keeps in one line of the drawing. This comes from the source,
as no file with drawings was available; Elplek 0.9945 shows those of a file written here, with all
shapes and directions, as the window does.

`src/elplek/sld_notes.py` has the notes of relays: those of distance relays are a text of the relay
with a `£` after each line (`NotesMemoKeyUp`, `distance.pas`), which `distDemo.sld` has, and those of
the others are the comment lines of the component. The window shows them always, for which Elplek
has a choice of none, filtered or all.

`src/elplek/sld_own_equations.py` changes the equations of PGQ relays, for which Elplek has the
window of `Equation.pas`, `CollectPQEquations` (`pqrelay.pas`), `AddEquations` and
`FindEquations` (`skemadef.pas`). Elplek saves the equations in use and keeps their old numbers; the
port gives the numbers of the list that is saved. The result was not opened in Elplek.

One result depends on what the user did before. With a delta of 0, `BluntDelta` reads beta
from the window of the polygonal relays instead of the relay. A relay with a negative beta
gave the zones 2, 2, 2 and 1 in the four faults, and none, 4, 2 and 1 after its window had
been opened and cancelled. The port gives the first ones.

`reference-cases/compare_sld_distance_relays.py` compares 201 magnitudes and angles and 106
zones in 18 cases, read on Elplek's screen: both kinds of faults, all fault types, another
instant, faults at the relays with both ways to decide the direction, reversed relays, and
six other polygons chosen to pass through most branches of `corners`. All agree within half
a unit of the last digit. Three things were changed after Elplek was read: the current of
the sum current transformer after the first instant, the conductance of the load in the
current of a current transformer, and beta for a delta of 0. The tests also compare convex
polygons with the region between their lines. Undoing one rule at a time makes them fail for
47 of 54 changes. One of the others changes nothing. The rest are
cases of `corners`: reversed zones with a delta above 90 degrees or a side that meets the
bottom line on the other side, sides that do not meet the bottom line, and a delta above 180.
Those were compared with `corners` and with the test of `BothImpedanceZones` for the inside, run
from the source (`tests/test_unusual_data_against_elplek_source.py`). They agree, but for the
third corner of a reversed zone with alpha of 90 degrees ("Known differences" in `VALIDATION.md`).

`tests/test_sld_distance_open_breakers.py` compares `distance_open_breakers.sld`, with two
relays at a bus without supply and one with supply beside an open breaker, with the reports of
Elplek 0.9945 (`exports/distance_open_breakers_reports.txt`): the ground and the phase
impedances, zones and times after four IEC 60909 and four dynamic faults, all within half a
unit of the last digit and 5e-5 of the impedance.

`tests/test_sld_distance_voltage_before.py` compares `distance_voltage_before.sld`, which the
port wrote: relays at the secondary and the tertiary (delta and wye) of two autotransformers,
beyond a Y-D transformer and an ideal one, and behind an open breaker with a feeder of its own.
Elplek 0.9945 calculated 14 IEC 60909 faults on four buses and two dynamic ones
(`exports/distance_voltage_before_reports.txt`).

- The port's values, written down before, did not fit at first: 0.9945 has its other
  autotransformer (see "Autotransformers"), and the currents differ. With that model in the port,
  its tertiary voltage in the ratio T/S to the secondary one, the impedances, zones, times and
  currents agree within half a unit of the last digit and 6e-5. The rules of the relays needed no
  change. They were not compared with 0.995 itself.
- With the 30 degrees of the ideal transformer, or of the delta tertiary, in the voltage before
  the fault, the relay beyond it no longer agrees.
- The relay behind the open breaker shows 1E6 ohm after an IEC 60909 fault, and its load after a
  dynamic one.
- In a double line-to-earth fault on the delta tertiary Elplek has 1.3E7 A, because its equations
  hold the zero-sequence voltage there at zero. The current there and the zones are left out.

`reference-cases/compare_sld_distdemo.py` compares Elplek's own example `distDemo.sld`,
seven relays on a 1000 V line, with what Elplek 0.9945 showed beside them after
three-phase, line-to-line and line-to-earth dynamic faults and three-phase and line-to-earth
IEC 60909 faults: 105 magnitudes, angles and zones. All agree within half a unit of the last
digit but zm3, which measures only the 8 mA of a load: Elplek shows 7.46E4 ohm at 36.8
degrees after the three-phase fault and 7.47E4 ohm after the line-to-line one, the port
74627 ohm at 36.87 degrees after both. Its current is the feeder's 39.24 A less the 39.23 A of
TL2, which Elplek calculates from voltages of 32 bits, in steps of 0.02 mA or 0.3 % of 8 mA (see
"Save Currents with Time"). Elplek also showed "load flow did not converge" for this
diagram, as described under "The diagrams that come with Elplek".

### Published calculations

`reference-cases/compare_sld_belyaeva_example6.py` compares a calculation with Elplek that
was published in April 2009 on the page "Elplek" of the wiki relayprotection.pbworks.com:
example 6 of E. N. Belyaeva's book "Kak rasschitat' tok korotkogo zamykaniya" (1983, pages
45 to 47), three-phase faults at 10.5 kV in a 37/10.5 kV network with two transformers, a
cable and two overhead lines. The page shows the result boxes: -j7540.2 A at K-1,
1650.9 - j2171.0 A at K-2 and 484.0 - j203.1 A at K-3, and compares their sizes with the
book's 7550, 2670 and 530 A.

With the book's data the port gives 7540.6, 2662.6 and 529.3 A; the last two agree with the
book's own sums of impedances (r = 1.15 and x = 1.964 ohm to K-2). The impedances behind the
2009 currents at K-2 and K-3 are 1.345 + j1.769 and 10.645 + j4.469 ohm: those of the book's
network with r and x of the line Z5 exchanged. The port with that Z5 gives -j7540.6,
1650.7 - j2170.5 and 483.8 - j203.0 A, within 0.05 % of the 2009 boxes, which came from an
older version and from parameters the page does not give.

`sld/belyaeva_example6.sld` is this network, with Z5 as in 2009. Elplek 0.995 opened it and
gave 7540.6, 2726.9 and 524.68 A at -90.0, -52.7 and -22.8 degrees; the three short circuits
were switched with "in use/not in use" on the screen. The port gives the same within half a
unit of the last digit. The 160 kVA transformer has uk = 4.5 %, which the book does not give;
it carries no current in these faults.

`reference-cases/compare_sld_gai_2021_fig6.py` compares fig. 6 of O. Gai, V. Bodunov and
A. Zhiltsov, "Features of asymmetric short circuit currents calculation in the Elplek
software product" (Energetika i avtomatika No. 4, 2021): a line-to-earth fault at a
158 kV three-winding transformer fed by one of two parallel lines. The article shows
Elplek's box, 654.7 - j3427.4 A with a feeder of j1 ohm and 694.9 - j3522.2 A with a feeder
without impedance. The port gives 654.68 - j3427.09 A for the first. Elplek wants R2 and R3
of a three-winding transformer in ohm at the voltage of their own winding; the article's
0.896 ohm at 158 kV is referred to 38.5 and 11 kV, which it does not give.
`sld/gai_2021_fig6.sld` is this network; Elplek 0.995 gave 3489.1 A at -79.2 degrees, which
the port matches within half a unit, and 3589.8 A at -78.8 degrees with the feeder's
impedances set to 0 on the screen; the port gives 3589.81 A at -78.84 degrees, see
"Dynamic faults from a diagram". The published values lie 0.27 and 0.29 A from Elplek
0.995's and are compared within 0.05 %.

### Networks of the literature

`reference-cases/compare_published_networks.py` compares three networks whose published results do
not come from Elplek; none of the diagrams was opened in it.

`published/iec_tr_60909_4.sld` is the test network of IEC TR 60909-4. The report was not read: data
and results are those of pandapower's test of its IEC 60909 calculation. Ik'' agrees within
0.4 % at eight of ten buses. The other two show rules of Elplek that the standard has not: all KT of a
three-winding transformer from the primary power (B8, 14 %), and KS in place of KSO for a
station whose transformer has no on-load tap changer (HG2, 3.4 %). A third one changes Ip near the
motors (B7, 1.5 %): their 50 Hz reactance in the 20 Hz network. With the standard's
rules, in the tests only, Ik'' and Ip agree within 0.05 %, and line-to-earth faults at five buses
within 0.1 %. The zero-sequence data were taken from the same file, where that comparison is switched off.

`published/wscc_9_bus.sld` is the load flow of nine buses and three machines of P. M. Anderson and
A. A. Fouad, "Power System Control and Stability", with the impedances as in MATPOWER's `case9.m`.
The angles agree within half a unit of the last digit published and the sizes within one unit
(B5: 0.9955 against 0.996). Elplek's transformers have a no-load current of at least 0.4 %, which
the book's do not have; a larger one moves the voltages further away.

`published/ieee_14_bus.sld` is the load flow of the IEEE 14-bus test system, with the data and
voltages of MATPOWER's `case14.m`. The angles agree within 0.025 degree and the voltages within
0.0015, at bus 4. The archive's voltages are not an exact solution of its rounded data: the port is
within 0.0003 of a separate Newton solution of them. Elplek takes no generator without active
power, so the condensers give 1 kW. The load of bus 4, 47.8 MW and -3.9 Mvar, has a negative VA and
a negative pf: `SolveLoadFlow` multiplies them without looking at their signs.
The reactances of the machines are not in the archive. They matter only if Elplek takes a
generator for an unconnected one, which then does not hold its voltage: here G2 from three
times the reactance on.

### Warnings about parameters

`sld_warnings` (`elplek.sld_warnings`) ports the lines of Elplek's "Warnings" box
(`ShowWarnings` in `imagopas.pas`) for the parameters Elplek replaces: the reactances and
time constants of generators (`ReadGenReact`, `GetGenPar`) and synchronous motors
(`ReadSMotReact`, `ReadSMotqPar`), R0 or X0 without R or X in a two-winding transformer
(`R0X0Warning`), an asynchronous machine whose locked-rotor current cannot be reached
(`SolveAll`), the leakages of a three-winding transformer (`CheckW3Imped`) and a small
no-load current (`CheckMagnetizingCurrent`). The texts are Elplek's, with the labels joined
by commas in the order of the diagram. The `pyplek` command writes them to the error
stream.

The port checks every component with the values of the file; Elplek sets each warning in
the calculation that reads the value (the zero-sequence one only in an earth fault, the
three-winding limit after the IEC correction in an IEC calculation) and keeps only the
last three-winding transformer. The phase-shift and autotransformer warnings are not
ported, because the port refuses those diagrams, nor the slip, efficiency, power factor
and locked-rotor current that Elplek replaces silently in `AsMotPar` and the port
refuses. Elplek's "directionality not in use" of an IEC 60909 relay calculation
(`RelayTime`, `shortcmp.pas`) is a `DirectionalityNotInUseWarning` of
`sld_relay_activations`, for each relay with a module set directional, whether it acts or
not. Elplek showed it for the directional case of `compare_sld_iec60909_relays.py`.

After a three-phase dynamic fault in `gai_2021_fig6.sld`, Elplek 0.9945 showed
"3w Transformer T3: X23 >=    6.705" and "NOTE: only one warning of each type", the line
of the port for T3; the port also gives the same line for T8, which Elplek does not keep.
After a line-to-earth dynamic fault in `belyaeva_example6.sld` it showed
"T1,T2,T3,T4 : R0 or X0 > 0, while R1 or X1 = 0. Set R1 or X1 to > 0", the port's line.
After a three-phase dynamic fault of `z012_synchronous_motor.sld` with G1 X' < X", G2
T' = 0, Ms1 X" > X' and Ms1 Tq" = 0 it showed the port's XXd, Tdg and Tqm lines, and
with G2 Tq" = Tq' and Ms1 Xq' = Xd its XXq and Tqg lines. After a three-phase
dynamic fault of `asm_motor_fault.sld` with IsIn = 30 it showed the port's Asm line. After a
load flow of `relay_coordination.sld` it showed "T1,T2,T3,T4,T5: Small
magnetization current. Default used. See parameter Hint", the port's line. It showed no
warning for `distDemo.sld`, for which the port gives none. After a three-phase IEC 60909 fault of
`relay_coordination.sld` with module P of q3 directional (parameter 58 = 1) it showed
"q3 : directionality not in use", the port's warning, and tP = 0.10 beside q3, the
port's time. Every warning text of the port has now been seen on the screen. In
Elplek's box the directionality line comes before that of the magnetizing current. The
port finds the latter when it reads the diagram and the former with the relays, and
`pyplek` prints its warnings in Elplek's order: the directionality line after Tqm and
before Asm, RX0, T3w and TIo (`sld_warning_kinds`, `tests/test_cli.py`).

## Calculators of the menu "Advanced"

### Shunt capacitor calculator

`elplek.capacitor_bank.capacitor_bank` ports the window "Shunt Capacitor Calculator"
(`TCapForm.CalculateButClick`, `capcalc.pas`): the capacitance and current of one capacitor,
the voltage over it, the current, capacitance and impedance of one branch, the current and
reactive power of one step and of the bank, and, for two wyes with connected neutrals and
faulted capacitors, the neutral current and the overvoltage. The defaults are those of the
window. Elplek calculates in single precision with pi = 3.14159265 and sqrt(3) = 1.7320508;
the port does not, which is far below the five digits shown. Values that Elplek marks in
yellow, and more faulted capacitors than are in parallel, where it shows "?", are refused.
`capacitor_bank_parameters` is the copy button (`CopyParam`), which takes one capacitor's
voltage, numbers in parallel and in series and 2 pi f V^2 C as its reactive power from a
capacitor of the diagram; no diagram at hand has a capacitor, so it is checked only against
that formula.

Compared with Elplek 0.995's window to the five digits it shows: the defaults (a wye at
50 Hz), a delta at 60 Hz with three steps, and three steps of two connected wyes with one
and with two faulted capacitors and of two earthed wyes.

### Impedance sum

`elplek.impedance_sum.impedance_sum` ports the window of "Impedance sum"
(`TImpedCalcForm`, `impedcalc.pas`): the sum of the lines, or of the lines and transformers,
clicked with "Σ+" (`PutComp`, `UpdateSums`), with |Z|, its angle and k0 = (Z0 - Z1)/3Z1
(`DisplayImped`, which shows 0 when R or X is 0). Lines add their length times the values
per km, the impedances divided and S multiplied by the parallel lines. A transformer adds
R + jX, and R0 + jX0 for Y-Y, for Y-D when its given Z0 is chosen in the box that Elplek
shows, else 1e6 + j1e6 ohm; a three-winding transformer the pair of windings chosen.
`ImpedanceSum.line_parameters` is the button "Σ=>" (`GetParam`).

With transformers, every impedance is referred to the voltage of the first component by the
squared ratio of voltages from `SolveNet` with `Imped_Sum` (`elplex.pas`): only lines and
transformers stay in the network (`NotInImpedSum`, `skemadef.pas`), the transformers are
ideal with their nominal ratios (`IdealTrafo`), a voltage source holds the first end of the
first component, and `AdmTrl` leaves out the capacitance of the lines. With it, B6 of
`beispiel.sld` would be 0.025 % higher and the sums visibly different; Elplek's are not.
A component that the network does not connect to the first one is refused here.

`impedance_fraction` is the tab "Analyze" (`UpdateFraction`, `DisplayFractions`): the line
at which a fraction of the sum of R, X, |Z|, R0, X0, |Z0|, S or the length is reached, and
the part of it. As in Elplek, the partial sums leave out the parallel lines, and |Z| is
taken only when both sums are at least 0, else R. The button "Find", which also moves the
diagram, is not needed for this.

Compared with Elplek 0.995's window on `beispiel.sld`, to the five digits it shows: TL1, and
TL1, TL7 and TL3, with B, the length and k0; T1, T1 and TL1, T1, TL1 and TL10, and T1 and
T2 with both choices of Z0; and the tab "Analyze" for R and |Z| at 0.5 and X0 at 0.3.

Compared with Elplek 0.9945's window on `sld/impedance_sum_loops.sld`, which the port wrote
(`tests/test_impedance_sum_loops.py`): the three pairs of a wye-wye-wye and of a wye-wye-delta
transformer, five lines of which three are parallel, eight fractions with S and the length
among them, and a loop of two transformers of 110/20 and 110/21.5 kV. All digits agree, but for
one share of a line: 0.72430 in Elplek and 0.7243054 in the port. Two ideal transformers directly in parallel share their current in any way, so the port, which
refused them, now takes the voltages from a least squares solution; different ratios or phase
shifts are still refused. Elplek's result depends on its pivots there: from the
line below them it agrees, from a transformer above them it finds 0 V, and then refers nothing
to the first voltage (`UpdateSums`). A line without length adds nothing and gives no reference
voltage, which is from the source only.

### Relay coordination calculator

`solve_sld_relay_coordination` (`src/elplek/sld_relay_coordination.py`) ports the button
"calculate 2" ("Fault on given line") of the "Relay coordination calculator" (`relcalc.pas`,
`CalcButClick`) for an ordinary line: the diagram's short circuit drawn at the middle of a
line (`ToRelayCalc`) moves along it, by s1, until the current at the coordinated current
transformer is the setting, and the current at the other one is given there. As Elplek does,
it brackets the position between 0.001 and 0.999, then bisects 20 times, and reports a
current that increases at the measuring transformer, "End of zone not found (Ikz > Isz)",
"current setting too large" and "Solution NOT found". Each position is a fault by
superposition with `appl_op = 18`: the network of the superposition at all buses with the
line cut at s1 and the short left out (`Shortmat`), and as the voltage before the fault
(1 - s1) V1 + s1 V2 from the line's ends in the state "Yv=i" (`PrefaultState`,
`GetPrefVoltage`). The three-phase fault (`SolveNet` with `Superpos`) compares phase a; the
others (`AsymmFaults`) the chosen positive, negative or 3 x zero sequence, phase a or the
largest phase, with the currents before the fault taken as balanced from phase a. Each
transformer's share of the fault currents comes from the dynamic fault at t = 0, the same
linear network. `sld_fault_on_line` gives one such fault.

Compared with Elplek 0.995 on `beispiel.sld` with the short moved to the middle of TL1, CT7
with the setting and CT8 measuring: the four fault types, nine cases of setting and current.
The positions agree to the three decimals shown except the three-phase one, 0.4492 against
0.450, and the measured currents within 7e-4. Elplek's three-phase result depends on
where TL1's middle point was before the calculation; from s1 = 0.45 it agrees (see below).

The window's fields for a fault impedance (`ResEdit`, `ReactEdit`) cannot be reached in Elplek:
their box `ImpedanceBox` and the menu "Options", whose item shows the box, are not visible in
the form (`relcalc.dfm`), and nothing in the source makes the menu visible. The fault
impedance that the calculation uses, `fault_imped`, was compared with "multi Z" instead, see
below. A typed impedance of the port therefore has no counterpart on Elplek's screen.

**A "Ground current trafo".** `AsymmFaults` builds the zero sequence, and with it the link of the
wire to its generator or star, only for the faults 'LE' and 'LLE', and `SolveNet` never does. The
port took the shares from a three-phase and a line-line-earth fault, of which only the second
gives the wire a current, so those of ST5 in `star_ground_current.sld` were wrong. With such a
wire the two faults are now both to earth or both not, like the one that is calculated, and the
currents are within 0.3 % of those of the dynamic fault at the same place (CT37 0.1 %).

Compared with Elplek 0.9945 on 2026-12-29 with `coordination_ground_current.sld`, which is
`lf_delta_wye_earthed_generator.sld` with a "Ground current trafo" at the earthing of G1 and the
current transformer CT9 on its wire (the calculator lists no sum current transformers). CT3 has
the setting, CT9 measures, "calculate 2" on TL1:

| fault, current, setting | Elplek: position, CT9 | port | port before the correction |
|---|---|---|---|
| line to earth, largest phase, 3000 A | 0.490, 976.567 A | 0.4904, 976.49 A | 806.37 A |
| line to earth, largest phase, 4000 A | 0.331, 1324.08 A | 0.3314, 1323.98 A | 1103.87 A |
| line to earth, positive sequence, 3000 A | 0.068, 875.082 A | 0.0684, 875.01 A | 1653.45 A |
| line to earth, negative sequence, 3000 A | 0.065, 889.755 A | 0.0648, 889.67 A | 889.67 A |
| line-line-earth, largest phase, 3000 A | 0.698, 888.314 A | 0.6978, 888.25 A | 1393.00 A |
| line-line-earth, largest phase, 4000 A | 0.461, 1187.53 A | 0.4614, 1187.44 A | 1934.88 A |
| line-line-earth, positive sequence, 3000 A | 0.370, 859.534 A | 0.3702, 859.46 A | 1267.80 A |
| line-line-earth, negative sequence, 3000 A | 0.112, 889.751 A | 0.1120, 889.68 A | 889.68 A |
| line-line-earth, 3 x zero sequence, 3000 A | 0.357, 1330.12 A | 0.3573, 1330.01 A | 1330.01 A |

The order of the calculations changes Elplek's result, because it keeps the link once it has it:

- The first calculation after opening the file has no link yet when Elplek solves the state
  before the fault, so its current lacks what the generator had before the fault. The first of
  the table showed 1027.92 A that way (1027.84 A in the port without that state) and 976.567 A
  when repeated. The port has the state, as in the dynamic fault.
- After an earth fault the wire has a current in the faults without earth too: CT9 showed
  852.394 A (three-phase, 0.798) and 925.734 A (line to line, 0.663) with 3000 A, the first
  being the current of the generator, 852.395 A at CT4 in the table below. The port has none, as
  the source gives for a file just opened; that was not read in Elplek.

**The shares of the fault current.** `lf_delta_wye_earthed_generator.sld` showed an error of the
port. `SolveNet` with `Superpos` has a synchronous machine as Rs + jX" in the positive
sequence. The port took the shares of the current transformers from the dynamic fault, which
has Xq" as well, so with Xq" different from X" they were wrong: with X" = 1.0 and Xq" = 1.05
ohm the generator's current was 0.9 % too small and that of the transformer beside it 0.6 %
too large. The shares of the positive sequence now come from the diagram with Xq" = X". CT3
with the setting, Elplek against the port after it:

| fault, current, setting | Elplek: position, current | port |
|---|---|---|
| three-phase, 3000 A | 0.798, CT2 2299.16 A | 0.7985, 2299.24 A |
| the same | CT4 852.395 A, CT1 725.012 A | 852.319 A, 725.037 A |
| line to line, phase a, 3000 A | 0.663, CT2 2426.53 A | 0.6633, 2426.61 A |
| line to line, positive sequence, 1700 A | 0.687, CT2 1424.71 A | 0.6873, 1424.76 A |
| line to earth, phase a, 2400 A | 0.650, CT2 1799.25 A | 0.6497, 1799.32 A |
| line-line-earth, phase a, 4000 A | 0.461, CT2 3028.68 A | 0.4614, 3028.80 A |

The negative and zero sequence did not have the error and agree too. The generator of
`beispiel.sld` has Xq" = X", so its comparison could not show it.

The line may be one of the lines of a "Mutual impedance": `ToRelayCalc` finds the short
circuit at the middle point of line k (node 5(k - 1) + 3), and the calculator then moves
the parameter of the middle points, `gMutuStrt - 1` (p90), which all the lines share
(`GetLinePar`, `PutMiddlePar`). The voltages before the fault are those of line k's ends
(`MutualRes` saves them in `var3_s` to `var6_s` for that line), and "multi Z" takes line
k's length, R and X (`gMutuStrt + (k - 1) gMutuNpar`). `relay_coordination_mutual.sld` is
the network of `compare_sld_mutual_fault.py` with the short circuit at the middle of line
2; there the port's faults at the drawn s = 0.3 agree with its dynamic fault at t = 0
within 0.1 %, the asynchronous motor Asm7 making the difference.

Compared with Elplek 0.995 on that file, CT36 with the setting and CT37 measuring:

| fault, current, setting | Elplek: position, CT37 | port |
|---|---|---|
| line to line, positive sequence, 600 A | 0.666, 582.459 A | 0.6657, 582.457 A |
| line to earth, 3 x zero sequence, 600 A | 0.217, 514.576 A | 0.2170, 514.574 A |
| line-line-earth, 3 x zero sequence, 300 A | 0.109, 231.236 A | 0.1094, 231.238 A |
| line-line-earth, 3 x zero sequence, 700 A | 0.445, 639.43 A | 0.4451, 639.430 A |
| three-phase, 1000 A | 0.571, 994.658 A | 0.5683, 994.576 A |
| three-phase, 730 A | 0.459, 722.396 A | End of zone not found |
| three-phase, 720 A | 0.448, 712.184 A | End of zone not found |
| three-phase, 700 A | End of zone not found | End of zone not found |
| "multi Z" after it | Z = 0.01 + j 0.03, 708.314 A | Z = 0.02 + j 0.06, 708.775 A |

The unsymmetrical faults agree. The three-phase fault does not. Here the current at CT36
falls from about 730 A at 0.001 to near zero at 0.2 and rises again, so Elplek finds a
position at 720 and 730 A, where its current at 0.001 is below the setting, and the port,
whose current there is 730.8 A, does not. "multi Z" fits this: Elplek needs about half the
port's fault impedance.

The cause found: Elplek's three-phase fault is `SolveNet` with `Superpos`, which adds the
saved solution before the fault (`Solx_List`) to the injected one, unknown by unknown, and
then `MutualRes` takes the currents at the ends of each line from that sum: the current
of the section, an unknown, plus the current through the capacitance at the end,
0.5 len B s V upstream and 0.5 len B (1 - s) V downstream, with s where the fault now
is. The saved solution was solved with the middle point where it was when "calculate 2"
was pressed (`PrefaultState`), and `CalcButClick` does not put the middle point back
at the end (`PutMiddlePar(pTrLine_r, rPos)` is commented out), so that is where the
previous calculation left it. The capacitive current of the state before the fault is
then taken at the wrong position: line 1 has B = 1 mS/km over 5 km, and its two
currents change by 0.5 x 5 x 0.001 x (s - s0) x 11.4 kV, about 29 A times (s - s0).
`AsymmFaults` takes the currents before the fault as `PrefaultState` saved them
(`GetPrefaultRefCTCurrent`), which is why the unsymmetrical faults agree.

With this term added to the port's currents, CT36's minus j 0.5 len B (s - s0) Vu and
CT37's plus j 0.5 len B (s - s0) Vd, Elplek's results follow
(`tests/test_sld_relay_coordination.py`):

| setting | s0 | Elplek: position, CT37 | port with the term |
|---|---|---|---|
| 1000 A | 0.3, as drawn | 0.571, 994.658 A | 0.5713, 994.659 A |
| 720 A | 0.999, where a search without a solution ends | 0.448, 712.184 A | 0.4484, 712.212 A |
| 730 A | 0.34 to 0.43 | 0.459, 722.396 A | 0.4593, 722.403 A (s0 = 0.4) |
| 700 A | any of these | End of zone not found | End of zone not found |
| "multi Z" at 700 A | 0.43 to 0.57 | Z = 0.01 + j 0.03, 708.314 A | Z = 0.01 + j 0.03, 708.329 to 708.183 A |

"multi Z" does not solve the state before the fault again, so it keeps the one of the
search before it. The order in which the cases were calculated in Elplek was not
recorded, so the positions s0 other than the drawn 0.3 are inferred from the results,
not known. The current of "multi Z" fits s0 = 0.444, near 0.448, where the search at 720 A ended.
The measured currents were 0.03 to 0.05 % below Elplek's before the shares were corrected as
told above (G9 has X" = 8 and Xq" = 9.5 ohm). They now agree within 4e-5, and those of the
unsymmetrical faults within 1e-5.

On an ordinary line the three-phase fault also depends on where the middle point was. On
TL1 of `beispiel.sld`, CT7 with 2500 A and CT8 measuring, Elplek gives 0.450 and 695.211 A
at CT8 when TL1's s1 is 0 before "calculate 2", as in the file, and 0.449 and 694.739 A
when it is 0.45; the port gives 0.44915 and 694.756 A, and Elplek left s1 at 0.449146.
With s1 = 0.45 Elplek's ordinary three-phase fault agrees with the port's to the digits
shown (TL1's currents 1118.0 - j15491.0 A and -168.4 + j2497.6 A at its ends), so the
network is the same and the dependence is in the calculator. Exactly, the state before
the fault does not depend on the middle point of a line with 1.7 uS, so the difference is
numerical; with s1 = 0 (0.001) the first section is 1000 times the line's admittance and
Elplek solves in single precision, which fits, but this was not reproduced. Ruled out
besides: a fault impedance left by "multi Z" (each "calculate 2" reads the window's
impedance again, `InitializeCalculations`, `ReadFaultImpedance`).

`sld_relay_coordination_fault_impedance` ports the button "multi Z" that "calculate 2"
shows after "End of zone not found" (`MultiButClick`, `IncreaseFaultImpedance`,
`FindFaultImpedance`): the fault goes to 0.001 of the line (0.999 if the line is reversed),
and its impedance becomes x (R + jX) times the line's length (`GetLineImpedance`; j0.001 ohm
if both are not above 0.001). x is doubled from 1, at most 20 times, until the current at
the reference transformer is below the setting, and then bisected 20 times between the last
value above and the first below; the impedance is shown as Elplek's "Z = R + j X"
(`TwoDecimalsAtMost`).

Compared with Elplek 0.995 on the same diagram, CT7 with the setting and CT8 measuring:

| Fault, current, setting | Elplek | Port |
| --- | --- | --- |
| three-phase, 100 A | Z = 1.55 + j 6.08, 26.3736 A | Z = 1.55 + j 6.09, 26.3649 A |
| line to line, positive sequence, 100 A, from s1 = 0.999 | Z = 1.10 + j 4.33, 25.2893 A | Z = 1.09 + j 4.28, 26.0933 A |
| the same from s1 = 0 | Z = 1.09 + j 4.28, 26.076 A | the same |
| line to earth, 3 x zero sequence, 3 A | Z = 2.24 + j 8.78, 1.04652 A | Z = 2.42 + j 9.49, 1.04998 A |
| the same from s1 = 0.999 and from s1 = 0 | Z = 2.24 + j 8.77 and 2.23 + j 8.73, 1.04652 A | the same |
| line to earth, 3 x zero sequence, 2 A | Z = 7.86 + j 30.78, 0.6976815 A | Z = 8.36 + j 32.71, 0.69999 A |
| line to earth, 3 x zero sequence, 1 A | Z = 24.60 + j 96.27, 0.3488427 A | Z = 26.04 + j 101.90, 0.34999 A |

The three-phase fault agrees. "s1" is TL1's middle point before "calculate 2", which a search
leaves where it ended (0.999 without a solution) and Elplek's result depends on: the line to
line fault agrees from s1 = 0, the drawn value, and from 0.999 Elplek's impedance is 1 %
larger and the measured current 3 % smaller. The line to earth impedances are 5.5 to
7.5 % smaller in Elplek from either start. `AsymmFaults` adds the fault impedance as the
port does (`Isc := Uab/(Zf - kf)`, `Isc := IECVolt/(kf + Zf)`), and without one the same
faults agree near that end of the line (line to line at 320 A: 0.005 and 73.6623 A in
Elplek, 0.0053 and 73.599 A in the port; line to earth at 3.8 A: 0.033 and 4.81515 A,
0.0329 and 4.828 A; three-phase at 710 A: 0.001 and 174.78 A, 0.0014 and 174.83 A).

On `lf_delta_wye_earthed_generator.sld`, CT3 with the setting and CT2 measuring, all types
agree, the line to earth fault too:

| Fault, current, setting | Elplek | Port |
| --- | --- | --- |
| three-phase, 2000 A | Z = 0.12 + j 0.35, 1629.07 A | Z = 0.12 + j 0.35, 1629.19 A |
| line to line, phase a, 2000 A | Z = 0.10 + j 0.29, 1740.7 A | Z = 0.10 + j 0.29, 1740.79 A |
| line to line, positive sequence, 1000 A | Z = 0.27 + j 0.81, 972.74 A | Z = 0.27 + j 0.81, 972.829 A |
| line to earth, phase a, 1200 A | Z = 0.28 + j 0.83, 1057.01 A | Z = 0.28 + j 0.83, 1057.12 A |
| line to earth, 3 x zero sequence, 1200 A | Z = 0.25 + j 0.73, 668.244 A | Z = 0.25 + j 0.73, 668.285 A |
| line to earth, 3 x zero sequence, 300 A | Z = 3.06 + j 8.95, 167.061 A | Z = 3.06 + j 8.94, 167.071 A |
| line-line-earth, 3 x zero sequence, 600 A | Z = 0.47 + j 1.38, 334.122 A | Z = 0.47 + j 1.38, 334.142 A |
| line-line-earth, phase a, 2000 A | no result | no result |

So the difference in `beispiel.sld` belongs to that network and not to the way in which the
fault impedance is added. Elplek keeps the impedance of the last "multi Z" in `fault_imped`:
a line to earth fault from the toolbar was then calculated with it (780 A at CT2 instead of
1366 A), until "calculate 2" set it to zero. The port has no such memory.

What was found about the line to earth fault of `beispiel.sld`:

* With the fault impedance, the reference current is the one without it times
  |kf| / |kf + Zf|, kf = (Z1 + Z2 + Z0)/3, whatever the share of the current transformer.
  The three cases of Elplek fit this with |kf| = 36.03 ohm (to 2e-4) and a current of
  3.74 A without a fault impedance at 0.001, which Elplek confirms between 3.7 and 3.8 A
  ("End of zone not found" at 3.7 A, a position at 3.8 A). The port has |kf| = 37.83 ohm.
* Elplek's own button "Z012", with the short at the middle of TL1, gives Z0 = 3.2972 +
  j109.42 ohm with s1 = 0.033 (the port 3.3335 + j109.53) but 2.6726 + j106.89 ohm with
  s1 = 0.001 (the port 3.3308 + j109.50). Z1 and Z2 agree at both positions. Moving the
  fault by 0.032 of a line whose Z0 is 0.94 ohm cannot change Z0 by 2.5 ohm.
* Elplek's matrices and their LU decomposition are single precision (`Complex` of
  `compdef.pas`, `CLUdecomp`). With s1 = 0.001 the first section of TL1 is an admittance
  of about 1000 S in the zero sequence network, beside an earthing of about 0.009 S; the
  port's zero sequence matrix there has a condition number of 2.1e9 (6.5e7 at 0.033).
  Solved in single precision (numpy, complex64) it gives Z0 = 110.07 ohm instead of
  109.50 at 0.001 and the same value at 0.033.
* `Trlinzero` does not build the zero sequence matrix anew: it adds (Y0 - Y1)/s to the
  positive sequence entries of each section. With s = 0.001 the first section's entry is
  about 4000 S, and its rounding to single precision remains when the addition takes it
  to about 1000 S.
* The whole matrix was then made as `ConstrMatr` and `PosToZeroMat` make it, in the order of
  the file, and solved with the steps of `CLUdecomp` and `CLUbacksub`
  (`tests/test_relay_zero_sequence_single_precision.py`). In 64 bits it gives the port's Z0
  and currents to 1e-8. In 32 bits, at 0.001, Z0 = 2.262 + j104.16 ohm and |kf| = 36.04 ohm,
  Elplek's 36.03 and not the port's 37.83. At 0.033 it gives 3.299 + j109.45 ohm.
* With this Z0 and the currents of the same solution at CT7 and CT8 in the port, and nothing
  else changed, "multi Z" gives:

| Setting | Elplek | Port | Port with these 32-bit values |
| --- | --- | --- | --- |
| 3 A | Z = 2.24 + j 8.78, 1.04652 A | Z = 2.42 + j 9.49, 1.04998 A | Z = 2.30 + j 9.02, 1.05774 A |
| 2 A | Z = 7.86 + j 30.78, 0.6976815 A | Z = 8.36 + j 32.71, 0.69999 A | Z = 7.95 + j 31.14, 0.70516 A |
| 1 A | Z = 24.60 + j 96.27, 0.3488427 A | Z = 26.04 + j 101.90, 0.34999 A | Z = 24.79 + j 97.01, 0.35258 A |

* What is left are last bits. The currents come from differences of about 1 V between voltages
  of 35 kV, stored in steps of 0.004 V. With the data of the file changed by up to 3e-7, |kf| is
  36.03 to 36.7 ohm, and the current at CT8 is 0.342 to 0.370 of that at CT7, Elplek's
  0.3488 among them.
* Near 0.001 the rounded entry takes Z0 in steps: about 104.1, 105.4 and 106.8 ohm for s1
  between 0.001 and 0.001015. The 106.89 ohm of "Z012" are near the third. s1 was read with
  three decimals, so it is not known whether it was 0.001 exactly.

So the single precision of Elplek is the cause of the line to earth differences. The port
calculates in double precision and keeps its own values. After the line to
line fault the prefault current at CT7, 97.5 A, is nearly the setting of 100 A, and the
result is sensitive: 3 % in that current changes the impedance by 2.5 % and the measured
current by 2 %, 0.3 % in a transformer's share of the fault current changes both by
0.5 %. The deviation of the line to line fault comes from the start of the search (the
table above). The port calculates in double precision and keeps its own values.

"calculate 1" ("Fault somewhere between buses", `LinesCalcButClick`,
`FindFaultPositionEtc`) is `solve_sld_relay_coordination_between_buses`
(`elplek.sld_relay_between_buses`). The path between the two buses is found as Elplek
finds it: the ordinary lines in use and each line of a mutual impedance
(`FindLineSections`); in the first search without the lines on any other bus, or on the
"forbidden" buses only when there are any (`FindBuses`, `FlagLinesConnectedToOtherBuses`),
and without that restriction in a second search when the first finds no path and no bus is
forbidden; the lines the upstream bus reaches (`FindConnectedLines`); a resistance of one
ohm for each, 270720 V at the upstream bus and 0 V at the downstream one, and the lines
carrying the current of the buses within 1/512 of it ordered by their voltages
(`CalculateFictiveCurrents`, `FindLinkBetweenBuses`). Elplek appends the ends and the
direction of a line in that ordering loop also when it does not add the line in that pass,
and the port does the same. The short circuit is then moved onto the ends of the lines in
turn (`PutFaultOnNode`), with the voltage before the fault at that end as the line has it
(`FaultNodeU`), until the current at the reference transformer passes the setting; on that
line the fault goes to the middle point and is moved by bisection as in "calculate 2"
(`IterateFaultPosition`), and the messages where no position is found are Elplek's. Where
the measuring or the reference transformer is at the upstream end of a line other than the
first, the fault is first calculated there and Elplek's warning "Current transformer between
buses" is given. "multi Z" after "calculate 1" leaves the fault at the last end calculated
and multiplies the sum of the impedances of the path (`GetLineImpedance`), a line of a
mutual impedance counted with the impedance of the line chosen in the calculator
(`Iline_r`: that of the drawn short circuit, else the first). Elplek adds the current of the
short circuit to a current transformer whose node is the node of the fault (`CheckShort`);
the port's short circuit is a component at that node, and its current transformers count it
on their first side. Not ported: the markers and the button "check parallel paths", which
choose the lines where the buses have parallel paths.

"use old initial state" (`PrefaultState` with `InitBut` down) is the argument
`old_initial_state` of both calculations: Elplek then repeats the last of its load flow
calculations (`List_Probl`: load flow, output voltages, each with or without tap
changers), which the argument names. The voltages before the fault are those of that
calculation, the loads of the faults are its load currents divided by the bus voltages,
and the taps are its taps; the currents of the transformers before the fault come from
the dynamic faults with that load flow (`solve_sld_dynamic_fault(load_flow=...)`), the
three-phase current at t = 0 less the share of the fault current. Without the old initial
state the same derivation gives the currents of `solve_sld_initial_state` within 1e-4 on
`beispiel.sld`.

Compared with Elplek 0.995 on `beispiel.sld` as Elplek opens it (the short circuit near
CT12, which "calculate 1" moves). Elplek puts the setting on the transformer of zone C-D,
the port's `reference`, and shows the current at that of zone A-B, its `measurement`.
Without the old initial state, then after a load flow with it:

| Buses, forbidden | C-D (setting) | A-B | Fault, current | Setting (A) | Old state | Elplek | Port |
|---|---|---|---|---|---|---|---|
| B2-B8, B4 B5 | CT6 | CT9 | 3ph | 4800 | no | TL1 0.575, 16244.6 | TL1 0.5748, 16244.6 |
| B2-B8, B4 B5 | CT6 | CT9 | 3ph | 4600 | no | TL7 0.392, 15567.6 | TL7 0.3921, 15567.6 |
| B2-B8, B4 B5 | CT9 | CT7 | 3ph | 15500 | no | TL7 0.550, 11235.7, CT between buses | TL7 0.5497, 11235.2, the same |
| B3-B8 | CT7 | CT9 | 3ph | 11000 | no | TL7 0.636, 15466.5 | TL7 0.6359, 15466.6 |
| B3-B8 | CT7 | CT9 | 3ph | 11000 | load flow | TL7 0.649, 15460.9 | TL7 0.6487, 15461.1 |
| B3-B8 | CT7 | CT9 | LL, positive | 6000 | load flow | TL7 0.310, 7829.7 | TL7 0.3105, 7829.9 |
| B3-B8 | CT7 | CT9 | LE, 3 I0 | 700 | load flow | TL7 0.314, 991.732 | TL7 0.3136, 991.780 |
| B3-B8 | CT7 | CT9 | LE, 3 I0 | 700 | no | TL7 0.288, 986.037 | TL7 0.2867, 986.106 |

The messages agree as well: B2-B8 with B4 and B5 forbidden, CT6 and CT9, gives "current
setting too large" at 8000 and 16000 A and "End of zone not found" at 4000 A, where
"multi Z" gives Z = 0.07 + j 0.29 and 13536.7 A (port 13536.6 A); with CT7 and CT9 at
1000 A "Warning: Current increases in CT9 and decreases in CT7" with 15773.4 A; without
forbidden buses B2-B8 gives "Error. Probably parallel paths between buses". The last line
to earth case differs by 0.0013 in the position, as the line to earth faults of "calculate
2" near the end of a line do (above).

### ATP export

`format_atp` and `write_atp` (`src/elplek/sld_atp.py`) port the file type "ATP input file"
of "Export diagram" (`AtpFile`, `atp.pas`), with the six and ten character numbers of
`emtp.pas` (`SixChar`, `SixNegChar`, `SixSignedChar`, `TenChar`, `NoZeroesExp`,
`NoDecPoint`, `AddDecimalPoint`) and its node names (`NodeNames`, `NodeNamez`,
`PhaseNames`, `FindStar`). The state is the port's "Yv=i" (`solve_sld_initial_state`) and
the node numbers those of `connect_sld`. The components are written in the order of the
diagram into the lists of `AtpFile`: impedances (`ImpedanceATP`, `CapacitorATP`, `LoadATP`,
`UnsymmLoadATP`, `LineATP` with `WriteATPline`, `TrafoATP`, the internal impedance of
`SourceATP`, the separating lines of `AsynchMotATP`), switches (`FaultATP`, `OpenLineATP`,
the initialisation of each induction machine), sources (`SourceATP`, `GeneratorATP` with
`GetGenPar` and `SolveGenPar`, the voltage sources of the induction machines), the
universal machines (`AsynchMotATP`, `InitialCurrent`) and TACS for the generators.

Compared with the file Elplek 0.995 wrote for `relay_coordination.sld` (TL1 split at 0.679):
the same 361 lines; 29 of them differ in the fifth or sixth digit of a number, within
3e-5, the voltages and currents of the machines in "Yv=i" and impedances that Elplek
computes in single precision.

Elplek writes the voltages and currents that its components keep from the last calculation
(`LoadATP`, `SourceATP` and `GeneratorATP` read them with `GetVar`), so that after the
button "Load Flow calculation" the file has the load flow's state: the feeder's internal
voltage, the generator's terminal voltage and loads of V / I instead of their nominal
impedance. `format_atp` takes such a load flow with `load_flow`. Compared with the file
Elplek 0.9945 wrote right after the load flow of `lf_transformer_connections.sld`, with a D-Y
and a D-D transformer, a capacitor bank, a line with a load at its middle and a generator:
the same 128 lines, one of them differing in the last digit of the feeder's angle
(0.1528176 for 0.1528178 degrees; 0.1528148 before the port had the conductance at the
loads). And with the file Elplek 0.9945 wrote after "Yv=i" of
`export_open_line_unsymmetrical.sld`, which the port wrote, with an impedance, an
unsymmetrical load earthed through an impedance and an open line fault: the same 62 lines,
one differing in the last digit of the feeder's angle (-0.0309970 for -0.0309969 degrees).
Both files were predicted before Elplek's were read.

Synchronous motors (`GeneratorATP` with `GetSMotPar`, `ReadSMotReact` and `ReadSMotqPar`),
three-winding transformers (`Trafo3WATP`), mutual impedances (`MutualLineATP`) and loads
without voltage or current (`NominalLoadPar`) were compared with the file Elplek 0.9945 wrote
after "Yv=i" of `export_motors_three_winding_mutual.sld`, which the port wrote: two
three-winding transformers with earthings, one with a tertiary in delta, three coupled lines,
two synchronous motors, one with data out of order, and a load without supply. The port's file
was written before. Of its 201 lines four differed in a last digit, 455.62 for 455.63 and 4.9062
for 4.9063: numbers exactly between two others, which Delphi rounds up and Python to the even
digit. `src/elplek/delphi_format.py` now rounds as Delphi, and the files are the same byte for
byte. `tests/test_atp_against_elplek_source.py` runs Elplek's procedures from
`elpleksource.zip` beside the port: `Trafo3WATP` writes the same lines for the 12 three-winding
transformers of the reference diagrams with 40 sets of data each, but for last digits at a tie
of the rounding, `MutualLineATP` with `WriteATPline` the same for their mutual impedances, and
`GetSMotPar` gives the same data for 2000 motors, most of them out of order. What Elplek writes is
kept:

- X0 of a synchronous motor is its efficiency: `GeneratorATP` reads the parameter with the
  number of the generator's X0. The diagram has no X0 of the motor, so there is no right value to
  write. It has no effect while the neutral is not earthed: the file has 1e6 + j1e6 ohm there, and an
  earth fault at 10.5 kV takes 1.4 mA from the motor with any X0. Who earths the neutral in the
  file has to give the X0 of the motor too;
- the no-load current of a three-winding transformer is the one `Trafo3wimp` guesses, 0.002
  times the root of the phase voltage and at least 0.04 A;
- a three-winding transformer whose three reactances no transformer can have together has 1e-5 ohm
  for the negative one of its star, as T8 of `gai_2021_fig6.sld` with -143.7 ohm.

Not kept: the lines of a mutual impedance as lines of their own, each in two parts at its middle
node, without the coupling between them, as the comment of `MutualLineATP` says. The port writes each
part as one pi circuit of all phases, up to 24, with a third of the zero sequence mutual impedance
between each phase of one line and each phase of another. The cards have the format of
"$VINTAGE, 1", with one element on each. Their columns were read from the ATP files printed in the
"EMTP Reference Models for Transmission Line Relay Testing" of the IEEE PSRC
(https://www.pes-psrc.org/kb/report/074.pdf): a line of three phases with R, L and C, and a
transformer of six phases with R and L; the Rule Book itself could not be read. When all mutual
impedances are 0 the lines are Elplek's. `test_coupled_lines` compares faults at the end and at the
middle of 2, 3 and 8 lines with the calculations, within 1e-5.

Not kept: a negative reactance in the star of a three-winding transformer, and R3 of a delta.
`Trafo3WATP` writes 1e-5 ohm for the first, and R3 as it is for the second, though V3 is the voltage
of the delta there: a third of what the calculations take. The port writes both. A negative
inductance in this model of ATP is known to make calculations in time unstable, so it is written
only when the matrix of the inductances, with the magnetizing one, is positive definite
(`_is_passive_star`): the transformer is passive then. The files have no saturation; who adds it
should look at such a transformer again.

Not kept: the zero sequence of a three-winding transformer. `Trafo3WATP` adds (Z0/Z - 1) Z / 3 of
each winding in wye to its earthing impedance, with "Z0_12" for winding 1, "Z0_13" for winding 2 (but
"Z0_12" for its X) and "Z0_23" for winding 3. These are ratios of the pairs of windings: that is
how the calculations take them, for the impedances 1-2, 1-3 and 2-3. It also writes 0 for a negative
value of windings 2 and 3, and nothing for a delta. The port takes Z0 - Z of the three pairs apart
into the three windings; what belongs to a delta is between the common point of the other two
neutrals and earth. With all ratios at 1 the lines are Elplek's.
`tests/test_exported_transformers.py` compares three-phase and earth faults on the three sides of
Y-Y-Y and Y-Y-D transformers with the calculations, within 0.4 %.

Not kept: the capacitance of a line. `LineATP` and `LineEMTP` read `gTrliS_S` twice, as the
number of parallel lines too, and so write the susceptance squared: 9.0E-5 uS for 10 km with
3 uS/km. The port writes 30 uS, times the parallel lines, as the calculations have
(`tests/test_exported_lines.py`). The comparisons with Elplek's files leave this field out.

Not kept: the parallel units of a two-winding transformer. `TrafoATP` does not read "parall" and
writes one unit. The port divides the impedances, also those to earth, and multiplies the no-load
current by the units, as the calculations do. T2 of `lf_transformer_connections.sld` has two units,
and four of its lines differ from Elplek's for that.

Not kept: the earthing of the secondary of a D-Y transformer. The port writes Rg2 + jXg2 and
(Z0 - Z), at the secondary voltage and the tap, in both files (`delta_wye_earthing`). ATP and EMTP
themselves were not run; `tests/test_exported_transformers.py` solves the circuits that the files
describe, and their three-phase and earth faults have the currents of the port's calculations.
Elplek's files do not:

- the zero sequence impedance of a D-Y transformer is a third of what it should be. `TrafoATP`
  takes 3 X and 3 R for the winding in delta, but X0 and R0 as they are, and writes (R0 - 3 R) / 3
  and (X0 - 3 X) / 3 as the earthing of the secondary, with the ratio of the voltages. With X0 = X
  this is a negative impedance and not zero. An earth fault behind the transformer has too much
  current in ATP; faults without earth are not affected. The calculations of Elplek and of the port
  take X0 and R0 as they are given;
- the earthing impedance of a D-Y transformer is not that of the diagram. `TrafoATP` reads the
  parameters 10 and 11, which are Rg2 and Xg2 of a Y-Y transformer; a D-Y transformer has them at 8
  and 9, and at 10 and 11 its tap in percent and its "+30?". In `lf_transformer_connections.atp`
  Elplek wrote T1, with 1e6 ohm, a tap of 2.5 % and "+30?" of 1, as 2.5044 + j0.9490 ohm: 2.5 and 1,
  with 0.0044 and -0.0510 of the zero sequence impedance above;
- `TrafoEMTP` leaves the earthing out, since it tests for "YY" twice, and earths the secondary
  directly.

Refused: more than 16 line sections, for which Elplek writes empty lines; each line of a
mutual impedance without coupling takes two. A transformer's tap is its tap parameter; the position of a tap changer
after a load flow with tap changers is not used.

### EMTP export

`format_emtp` and `write_emtp` (`src/elplek/sld_emtp.py`) port the file type "EMTP" of
"Export diagram" (`EmtpFile`, `emtp.pas`), with the numbers, node names and state of the ATP
export and `FifteenChar`. The procedures are those Elplek gives each type (`EMTPro_tmp`,
`imagopas.pas`): `ImpedanceEMTP`, `CapacitorEMTP`, `SourceEMTP`, `GeneratorEMTP`,
`AsynchMotEMTP`, `TrafoEMTP` with `Trafoimp` (the coupled coils, computed in single
precision as Elplek does, with `CheckMagnetizingCurrent`), `LoadEMTP`, `UnsymmLoadEMTP`,
`LineEMTP` (one section between the first two nodes), `FaultEMTP` and `OpenLineEMTP`.
Three-winding transformers and mutual impedances have none (`NoProc`), and Elplek writes nothing for
them, so that the network of the file is not that of the diagram. The port writes both with the
values of its ATP export: a three-winding transformer as three coupled coils for each phase, with
its neutrals and, at a delta, the 1e6 ohm to earth that `TrafoEMTP` gives every delta; each part of
the lines as coupled R and X of all phases, with their capacitances to earth as cards of
`CapacitorEMTP`. The coils of `TrafoEMTP` have the cards 51 and 52 with one element of the lower
triangle on each; the port goes on with 53, 54 and so on, up to 74 for eight lines. EMTP itself was
not run with them. `test_three_windings` and `test_coupled_lines` compare both files with the
calculations. A generator's voltage is its internal voltage (`GetGenPar`), in "Yv=i" its given
voltage: the port writes Vn / sqrt(3) and fi. The capacitance of a line, which Elplek squares, and
the earthing of a D-Y transformer's secondary, which Elplek never writes, are right (see the ATP
export). Not kept either: `TrafoEMTP` divides R and X by the parallel units, but not R0, X0 and
the earthing impedances of a Y-Y or Y-D transformer, so that
an earth fault with more than one unit has too little current. With two Y-Y units in
`tests/test_exported_transformers.py` it was 19.6 kA instead of 28.3 kA. The port divides them all.

Compared with the file Elplek 0.995 wrote for `relay_coordination.sld`: the same 187 lines;
five differ in the last digit of a number, within 1e-6, from the equivalent circuits of the
induction machines that Elplek fits in single precision, and one in the generator's angle,
-2.77e-6 degrees in Elplek against the given 0.

As the ATP export, Elplek writes the state of the last calculation; after a load flow a
generator has the load flow's internal voltage (`GetGenPar` reads it with `GetVar`), and
`format_emtp` takes the load flow with `load_flow`. This was predicted before Elplek's file
was read: for `lf_transformer_connections.sld` right after its load flow, the same 78 lines,
one of them differing in the last digit of the feeder's angle. For
`export_open_line_unsymmetrical.sld` after "Yv=i", with an impedance, an unsymmetrical load
and an open line fault, the same 42 lines, one differing in the last digit of the feeder's
angle, as in the ATP file. A synchronous motor is written with its internal voltage (`SMotRes`) and,
as in the ATP file, its efficiency as X0, and a load without voltage or current with its
nominal impedance (`NominalLoadPar`). For `export_motors_three_winding_mutual.sld` (see the ATP
export), without these two kinds of components, the 93 lines are Elplek's byte for byte, after the same
correction of the rounding. Refused: more than 16 lines.

### Save Currents with Time

`format_currents_with_time` and `write_currents_with_time` (`src/elplek/sld_results_export.py`)
port "Save Currents with Time..." (`SaveCurrMenuClick`, `imagopas.pas`;
`SaveCurrentsToFile`, `skemproc.pas`) for a dynamic fault (`solve_sld_dynamic_fault`): the
title, date and time, type and position of the fault (`Fault_pos` of `DetermineNodes`,
`nodes.pas`, with its spaces: `fault_position_text`) and a table for each "Current
Transformer" and "Summing Current Transformer". The values are those Elplek keeps for the
transformers: after a three-phase fault the magnitude of phase a in all phases and the
angles φ, φ - 120 and φ + 120 (`TCurrT.SaveCurr`, `shortcmp.pas`), after the others each
phase and the sum (`PhaseMaxOrSum`, angles of `Cangle`). The columns I1 and 3I2 keep
Elplek's slip, phase c with the magnitude of phase a in its imaginary part.

Compared with the four files Elplek 0.995 wrote for `earth_fault_base.sld`: the line to
earth, three-phase and line to line to earth faults give the same text but for the date and
time. After the line to line fault Elplek writes the sum of the phases as single precision
rounding, up to 1e-3 A, where the port writes 3 I0, exactly 0, and one current differs in
its last digit (664.8 against 664.7 A).

`format_impedances_with_time` and `write_impedances_with_time` port "Save Impedances with
Time" (`SaveImpedMenuClick`; `SaveImpedancesToFile`): the head with the position of the
button "auto", "phase" or "grnd", and for each distance relay the phase and ground
impedances at each time (`GroundAndPhaseImped`) from the phase voltages of its node
(`SaveDistVolt`, `SavePhaseVolt`) and the currents its current transformer keeps, rebuilt
from their magnitudes and angles. A relay on a "Sum Current Transformer" after a three-phase
fault is refused (`TCurrT.SaveCurr` keeps no phase currents for it).

Compared with the file Elplek 0.995 wrote after the three-phase fault of
`relay_coordination.sld` (with TL1's s1 at 0.679, as for the ATP file): the same text but
for the date up to 0.242 s, except one last digit at 0.026 s; from 0.332 s on, where the
relay measures several hundred ohm, the magnitudes differ by up to 0.16 % and the angles by
up to 0.1 degree. This is rounding in Elplek. The relay then measures 0.3 to 0.4 A in the
motor's line TL5, and Elplek has no equation for a line's current: it calculates
I = (V1 - V2) / Z (`lineres`, `elplex.pas`) from voltages of 32 bits. A step of 200 V is
1.5e-5 V, or 0.23 mA through the 0.067 ohm of TL5. All differences of the file are 2.4 such steps
at most. Rounding the port's voltages gives up to 0.08 %, one step more, from the solution of the
equations, the rest; the exact values of Elplek were not reproduced. After 2 s, where nothing
changes any more, Elplek's values go up and down between 646.8 and 647.9 ohm and the port's stay
at 647.7. The steps of the motor's currents in 32 bits do not give it. Elplek writes the position of
this fault, at the middle of TL1, as "Fault at " with no label; the port gives the same by
leaving out the middle node of a line.

### k0 calculator

The item "k0 calculator" starts a program of its own, `k0calcpr.exe` (`TK0Form`,
`k0calc.pas`): a calculator of complex numbers A, B and a result, each shown as real and
imaginary parts and as magnitude and angle. `elplek.k0_calculator` ports its numbers
(`CalculatorNumber`, `RecToPolar`, `PolarToRec`), the operations of `calculate` (+, -, x,
:, x*, k0 = (B - A)/3A, +R, x*+R and the square root of the result), the buttons for the
sign, the conjugate and the multiplication by a real number, the number format
`ManyChars` (`many_chars`) and `line_k0`, a line of a diagram sent with "Tr. line" down
(`SendLineData`, imagopas.pas: R, X, R0 and X0 per km and the length in `%12.6g`) and its
k0. As in the program, the buttons calculate in single precision from the texts, and
`Cmult` and `Cdiv` in double precision with their limits of 1e35; `Cdiv` gives 0 for a
divisor of 0. The memory, the previous result Y, undo and the log are not ported.

`k0calcpr.exe` is not in the installation of Elplek 0.995 used for the comparisons, so the
calculator was not compared with it. The k0 of TL1 of `beispiel.sld` agrees with the one
that Elplek's window "Impedance sum" shows for TL1, 0.93593+0.2086j. The format of
`ManyChars` below 1e-4 assumes Delphi's `%g`, fixed from 1e-5 on; it was not checked.

### Per unit calculator

`elplek.per_unit.per_unit_calculator` ports the window "Per Unit calculator" of the menu
"View" (`TPuForm`, `perunit.pas`): two impedances in % of Base Volt (kV) and Base MVA in
ohm, z/100 V^2/S (`PuToOhms`), and the buttons +, -, sqrt(+) and sqrt(-). The buttons read
the ohm values back from the window (`Values`), so they combine the rounded values of
`SixPlaces` (`emtp.pas`), which the port also gives as `six_places`; it calculates in single
precision, as Elplek does. The window's texts are kept: `***` and `****` where Elplek
cannot combine the values, and `- ` before a negative difference. Elplek's "Previous" keeps
the bases of the last time the window was closed, and a parameter window can open it with
a component's reference values; these are not part of the port.

Compared with Elplek 0.995's window: 10 kV, 25 MVA, 12 and 5 %; 400 kV, 0.63 MVA, 6 and
50 % (`1.27E5`, `- 1.12E5` and `****`); and 1 kV, 1 MVA, 12.346 and 12.346 %, where the sum
is 0.2470 from the rounded 0.1235, not 0.2469. All texts agree.
"Protection Calculator" starts a separate program, `matrixpr.exe`, whose source is not here.

### Parameters in per unit and percent

`elplek.gui.bases` has the conversions of Elplek's windows of parameters. The base voltage in kV
and power in MVA of a component are `Vref_s` and `Pref_s` of the file (`GetVPref`), which the port
already read and wrote.

| Here | Elplek |
| --- | --- |
| per unit | `AVOfromPU`, `PUfromAVO` and `puCap` (`parametr.pas`); `FeederParam.pas` |
| X23 of three windings, of V2 | `X23fromPU`, `PUfromX23` |
| per unit of a whole line | `LineParam.pas` |
| percent, two windings, of VAn or VAnf | `ShowImpedancesInTrafoBase`, `ShowInOhms` |
| percent, three windings, eight choices of the power | `Calculate3wBaseImpedances`, `g3w_bpf` |
| percent of a machine; Elplek shows it per unit | `ImpedInGenPUBase` |
| Z, R, X/R and Z0 of pairs of windings (`impedance_forms.py`) | `Combined3wResistances`, `Winding3wResistances` |
| feeder by its fault currents or powers (`impedance_forms.py`) | `Z0InPowerGrid`, `LLLCurrent`, `LgCurrent` |
| feeder by its three-phase fault and ratios (`impedance_forms.py`) | `Z120` |
| polar form of lines and feeders (`impedance_forms.py`) | `LineParam.pas`, `FeederParam.pas` |
| loads with a scenario | `ScenarioParToFromPU` (`scenarios.pas`) |
| a new base that keeps the per unit values | `ChangeOfBase('A')` |

Differences, all on purpose:

- `AVOfromPU`, for a current that is typed in per unit, takes sqrt(3) S/V for the base current,
  three times the S/(sqrt(3) V) with which `PUfromAVO` shows it and which `BaseCurrent` of the
  feeder's window has. The port uses S/(sqrt(3) V) both ways.
- A new base keeps the physical values unless the box in the panel is checked; Elplek asks each time.
- Elplek shows all its tables side by side; the port shows one form at a time.
- The feeder by its fault: Elplek's sheet "Power" sets Z2 = Z1 as soon as it is chosen for editing,
  the port when a three-phase value is typed. If no zero sequence impedance keeps the one-phase
  current, Elplek warns and does not save; the port changes Z0 as much as Z1.
- The base for the calculator is copied to it, and changing it there does not change the component.

`pyplek feeder` and `pyplek transformer` (`nameplate.py`) use the same formulas without a diagram.
They are calculators of the port; Elplek has them only in its windows of parameters.

The conversions follow the source and were not compared with Elplek's screen.

## Next development stages

1. Couple asynchronous-machine states to the dynamic fault path, including
   induction motors and induction generators. The decoupled single-machine
   case, one machine coupled to one or two feeders, two coupled machines with
   a feeder, a machine behind a Y-D transformer, one synchronous machine
   coupled to an induction machine, two synchronous machines, two
   synchronous machines with an induction machine, and induction machines on
   both sides of a Y-D transformer, and a synchronous generator behind a Y-D
   transformer are ported and validated, as are networks whose D-Y shifts
   close a loop.
2. Validate load flow against Elplek references. Elplek 0.995 has no
   generator capability curves or reactive limits; its load flow is a
   slack/PV/PQ problem with the feeder terminal as slack. A generator, feeder
   and load case, a load on the generator bus and a constant-power load on a
   free bus are validated, and Elplek's parallel-generator iteration is
   reproduced within display resolution by `solve_elplek_load_flow`, which
   follows Elplek's internal-voltage formulation and its "unconnected" flags,
   and so are the load multiplier and load scenarios, the load flow with tap
   changers (parallel transformers included), and the calculations with given
   generator output voltages (with and without tap changers). No known
   difference from Elplek's boxes is left in these cases. A generator that cannot
   change its terminal voltage is ported and checked. Current drains are left
   out because Elplek 0.995 has them disabled.
3. Couple a converged prefault load-flow state to the dynamic fault model.
   Three-phase faults with constant-power loads are ported and validated for
   one generator, for two generators with a tapped transformer, and for one
   generator with an induction motor. Induction generators and faults fed by
   induction machines without a generator use the same code but have no Elplek
   reference from a load flow. Line-to-earth, line-to-line and
   line-to-line-to-earth faults are ported and validated on the case with the
   induction motor, with a Y-Y transformer and with a Y-D transformer and an
   earthed generator.
4. Continue the IEC 60909 path. Feeders, generators, induction motors, lines
   and two-winding transformers are ported and compared, with Y-D also as power
   stations, and so are synchronous motors, three-winding transformers and the
   low-voltage rules, parallel units, autotransformers, mutually coupled lines
   and ideal transformers. What is not compared is listed under each heading.
5. Continue the SLD import. The format is documented in `SLD_FORMAT.md`, and
   `src/elplek/sld.py` reads the saved files, with the components, their
   parameters and their nodes, and `src/elplek/sld_load_flow.py` runs the load
   flow from them and `src/elplek/sld_iec60909.py` the IEC 60909 faults. `src/elplek/sld_dynamic_fault.py`
   runs the dynamic faults. `src/elplek/sld_relays.py` gives the activation times of the
   simple and combined overcurrent relays in both kinds, and
   `src/elplek/sld_distance_relays.py` what the distance relays measure.
6. Continue the graphical interface (`src/elplek/gui/`). It shows diagrams and
   results, changes parameters (`edit.py`, with the meanings of `imagodef.pas` in
   `parameters.py`, and those of relays, current transformers and coupled lines in
   `settings.py`), draws (`draw.py`, with the rules of `Skemadef.pas`) and saves.
   `curves.py` shows the relay curves of `src/elplek/sld_relay_characteristics.py`
   (``DrawCombinedChar``, ``relcurr.pas``), referred to a common voltage
   (``TransformCurr``) with the levels of `sld_voltage_levels.py` (``TVoltComp``, ``nodes.pas``).
   The curves of the equipment are in `src/elplek/sld_equipment_curves.py` (``TrafoDamageCurve``,
   ``DrawTrafoStdCurve``, ``CableDamageCurve`` and ``MotorStartCurve``, ``relcurr.pas``),
   and the fuses in `src/elplek/fuse_curves.py` (``Fusedata.pas``, ``userdef.pas``; ``morefuses.pas``
   for the CSV files), which `fuses.py` puts in a user defined relay.
   `tests/test_curves_against_elplek_source.py` compares both with the numbers and steps of the
   source; Elplek's screen was not compared. According to the source, Elplek cuts the numbers of
   a CSV file after the sixth character (a time below 1 s after the seventh), and of a curve with
   more than 60 points it leaves out the 61st from the end (``CurveFromMoreFuses``: the second
   column starts at ``ii+CharGrid.rowcount``, one too far). The port keeps all of it.
   `report.py` makes the reports of ``tab.pas`` and ``Paramrep.pas`` in its own arrangement. The
   ampacity limits are in `src/elplek/sld_ampacity.py` (``AmpageLimits``, ``elplex.pas``). Those of
   ten components in five calculations were compared with Elplek 0.9945's diagram, with limits
   0.3 % from the currents, and agree (`tests/test_sld_ampacity_elplek.py`); the load flows with
   tap changers were not among them. The
   filter is `SldComponent.marked` (``gFiltChar``, ``utildef.pas``).
   `phasors.py` has the phase currents and voltages that ``GetCurrents``, ``GetVoltages`` and
   ``GetCompCurrents`` (``currphas.pas``) read for the forms of ``phasor.pas``, ``voltphas.pas``
   and ``CompPhas.pas``, and `phasor_chart.py` draws them. The winding currents
   (``GetWindingCurrents``) and the secondary ones (``DeltaCurrentsIf``) are not ported.
   `src/elplek/sld_load_flow_currents.py` gives the currents of current transformers in a load
   flow, compared with the 83 of `exports/dynamic_*_output_voltages.txt`
   (`tests/test_sld_load_flow_currents.py`). A line also gives out current at a node in its middle
   (``Ic3`` of ``lineres``). This follows the source; no value of Elplek was read for it.
   `tests/test_currents_at_nodes.py` adds up the currents at the nodes of all reference diagrams, in
   the load flow and in two faults at every bus, as a dynamic fault and with IEC 60909. They add up to
   nothing if the lines have no capacitance with IEC 60909, which leaves it out of the network but
   shows its current. Not checked are the nodes of neutrals, terminating stars and autotransformers.
   `tests/test_power_balance.py` looks at the power of each component in the load flows: nothing
   passive gives out active power, apart from an autotransformer with a wye tertiary, and the losses
   of lines and two-winding transformers are the 3 R I^2 of their data.
   `tests/test_reversed_components.py` draws the components of all reference diagrams the other way
   round. Lines, impedances and coupled lines give the same results. Two-winding transformers, with
   their data referred to the other side, change a fault by up to 0.2 % and the voltages of a load
   flow by up to 0.01 %, as their no-load current then flows at the other side of their impedance. A
   current transformer shows the opposite current, except where a star, an autotransformer or nothing
   at all is at one side, and with IEC 60909 the capacitance of lines.
   `symbols.py` redraws the icons of `Imagopas.dfm`, with their sizes and connection points;
   `scene.py` puts a result where the file has the "additional image" of its component.

## Important engineering distinction

The Newton-Raphson load-flow implementation supports a fixed slack bus, PQ
buses, and PV buses with fixed voltage magnitude and specified active power.
Optional bus-level reactive limits convert PV buses to PQ; Elplek's own load
flow has no such limits. Tap-changer voltage control is not supported. The wider package remains an
incremental port and is not a certified replacement for Elplek or a validated
engineering study package. The test suite is run locally and in GitHub Actions;
feature-specific comparisons against the original program are documented with
their reference cases.

## License and attribution

The repository README names Ilkka Leikkonen as the original author and asks derivative users to credit the original source. Keep that attribution. The license is not settled: read `LICENSE-STATUS.txt` beside `LICENSE`, and the licenses of third-party components, before publishing a derivative.
