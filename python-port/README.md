# Elplek Python Port

The Python implementation is an incremental numerical port alongside the
original Delphi application. It is not a drop-in replacement and has not been
validated for certified engineering use. `VALIDATION.md` sums up what was compared with
Elplek, what follows its source only and what the port refuses.

## Current scope

- Positive-sequence Y-bus construction for branches, nominal-pi line charging,
  shunts, and simplified transformer taps and phase displacement.
- Linear network and conventional short-circuit solvers.
- Symmetrical-component sequence networks and several asymmetrical fault
  types.
- A balanced Newton-Raphson load flow with one fixed-voltage slack bus, PQ
  buses, and PV buses with specified active power and voltage magnitude. Net
  bus power injections use per-unit values; loads are negative injections.
  Optional per-bus reactive limits switch a PV bus to PQ when reached.
  Elplek's own load flow has the same slack/PV/PQ structure, with no reactive
  limits; a generator, feeder and load case is checked against its result
  boxes.
- `solve_elplek_load_flow`, Elplek's internal-voltage load-flow formulation,
  including its parallel-generator condition, checked against an Elplek case
  with two generators on one bus, its "unconnected" flags
  (`elplek_unconnected`), Elplek's load multiplier and load scenarios, its
  load flow with tap changers, parallel transformers included
  (`solve_elplek_tap_load_flow`), and its calculation with given generator
  output voltages (`solve_elplek_output_voltages`).
- A dynamic three-phase fault that starts from that load flow, as with
  Elplek's "use old initial state" (`load_flow_prefault_state`,
  `load_flow_three_phase_fault`), checked against Elplek with one generator,
  with two generators and a tapped transformer, and with an induction motor.
- The same for line-to-earth, line-to-line and line-to-line-to-earth faults
  (`load_flow_unbalanced_fault`), checked against Elplek on the case with the
  induction motor, with a Y-Y transformer and an unearthed generator and with a
  Y-D transformer and an earthed generator.
- A single-machine dynamic fault path and synchronous-machine parameter
  conversion, checked against saved Elplek reference exports.
- Elplek's steady-state asynchronous-machine equivalent impedance from motor
  nameplate data, including induction-generator operation at negative output
  power. The reconstructed `Calpos Beispiel` load-flow case compares motor
  equivalents with the saved terminal results.
- Elplek's dynamic-fault parameters and prefault rotor current for induction
  motors and generators (`CalcAsmotPar`, `GetAsMotSteadyCurrents`), checked
  against the source formulas and the steady-state equivalent circuit.
- The dynamic fault contribution of one induction motor or generator that the
  fault decouples from all other sources, of one that shares a bus with one
  feeder, of two machines and a feeder on one bus, of a machine behind a
  Y-D transformer, and of machines on both sides of that transformer,
  checked against Elplek CT exports; the coupling entries can be derived from
  any faulted nodal network.
- Synchronous machines coupled to each other and to induction machines in the
  dynamic fault, checked against Elplek exports with two generators, two
  generators and a motor, a generator and a motor, and a generator behind a
  Y-D transformer.

- A reader for Elplek's single-line diagrams (`read_sld`, `connect_sld`):
  components, parameters and nodes, see `SLD_FORMAT.md`.
- Elplek's load flow directly from a diagram (`solve_sld_load_flow`), with tap
  changers, load scenarios and given output voltages.
- Elplek's IEC 60909 faults directly from a diagram (`solve_sld_iec_fault`),
  also with impedances, capacitors, isolating and sequence impedances.
- Elplek's dynamic faults directly from a diagram (`solve_sld_dynamic_fault`),
  from the nominal state or from a load flow.
- Elplek's sequence impedances at a fault, its button "Z012"
  (`solve_sld_sequence_impedances`).
- Elplek's faults at all buses, its menu item "Short Circuit all buses", with its three
  methods: IEC 60909 (`solve_sld_iec_all_buses`), superposition, also from a load flow
  (`solve_sld_superposition_all_buses`), and Z012 (`solve_sld_sequence_impedances_all_buses`).
- Terminating stars in these calculations; the IEC 60909 faults leave them out, as Elplek
  does.
- Elplek's calculation of a network without a fault, also with unsymmetrical loads
  (`solve_sld_initial_state`).
- Elplek's calculation with one or two open phases of a line
  (`solve_sld_open_line_fault`), also from a load flow; the other calculations close the
  open line, as Elplek does.
- The activation times of overcurrent relays after both kinds of faults
  (`sld_relay_activations`).
- Elplek's shunt capacitor calculator (`elplek.capacitor_bank.capacitor_bank`).
- Elplek's impedance sum of lines and transformers (`elplek.impedance_sum.impedance_sum`).
- Elplek's per unit calculator (`elplek.per_unit.per_unit_calculator`).
- Elplek's k0 calculator of complex numbers (`elplek.k0_calculator`).
- Writing diagrams as Elplek 0.995 saves them (`elplek.sld_write.write_sld`).
- Elplek's relay coordination calculator for faults on ordinary lines and on lines with
  mutual impedances
  (`elplek.sld_relay_coordination.solve_sld_relay_coordination`), for a fault between
  two buses (`elplek.sld_relay_between_buses.solve_sld_relay_coordination_between_buses`),
  and with the old initial state of a load flow.
- Elplek's automatic change of the parameter groups of relays by the breakers
  (`elplek.sld_relay_groups.sld_relay_parameter_groups`).
- Elplek's warnings about machine reactances and time constants, asynchronous machines,
  zero-sequence impedances, three-winding leakages and no-load currents that it replaces
  (`elplek.sld_warnings.sld_warnings`), and about directional relays in an IEC 60909
  calculation.
- Elplek's export of a diagram as an ATP input file (`elplek.sld_atp.write_atp`).
- Elplek's export of a diagram as an EMTP input file (`elplek.sld_emtp.write_emtp`).
- Elplek's "Save Currents with Time" of a dynamic fault
  (`elplek.sld_results_export.write_currents_with_time`), and its "Save Impedances with
  Time" (`write_impedances_with_time`).

- A command line, `pyplek` or `python -m elplek` (`elplek.cli`), for everything above:
  `info`, `load-flow`, `initial-state`, `fault` (also with "Save Currents" and "Save
  Impedances with Time"), `iec`, `z012`, `all-buses`, `open-line`, `relays`, `distance`,
  `coordination` (also "multi Z" and a fault between two buses), `impedance-sum`, `k0`,
  `complex` (the buttons of the k0 window's calculator of complex numbers),
  `export` (ATP and EMTP), `write`, the calculators `capacitor`, `per-unit`, `feeder` and
  `transformer`, and
  `bench`, which times the calculations on many diagrams in one process, and `check`,
  which runs the comparators of `reference-cases/`.
  `--set LABEL.PARAMETER=VALUE` calculates with other values than those of the file.
  `pyplek COMMAND --help` lists the options; `--csv` writes the numbers as CSV.

## Development and validation

From the repository root, install the package and test dependencies, then run the suite:

```powershell
python -m pip install -e ".[test]"
python -m pytest -v
```

The repository workflow runs the tests on Python 3.10 and 3.14. Reference-case
comparators and saved Elplek `.sld`/text exports are under
`reference-cases/`.

## Limitations

The graphical interface (`src/elplek/gui/`) shows diagrams and results, draws
and saves; it does not change the conditions for the parameter
groups of relays or user defined equations. Elplek 0.995 has no generator
capability curves or reactive limits, so neither has the port. Current drains,
which Elplek 0.995 has disabled, and an open line with an end at earth in IEC
60909 faults are refused. A "Ground current trafo" has a current only in earth faults,
at the earthing of a generator or of a terminating star. Diagrams
with odd values (no voltage, a tap that leaves no
voltage, no reactance at an IEC 60909 fault, numbers that are not finite) are refused
with a message; values so large that a calculation overflows end in `OverflowError`,
as Elplek's in a floating point overflow.
The transformer zero-sequence and magnetizing-branch models remain
simplified.
Check `docs/calculations.md` and `SOURCE_MAP.md` for feature-specific assumptions and
validation coverage.

## Attribution

The parent repository identifies Ilkka Leikkonen as the original author.
Preserve that attribution and verify the applicable license and third-party
component terms before redistribution.
