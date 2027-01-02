# Calculations

These notes describe the models of the port, from the network data to each calculation, and how each was compared with Elplek.

Current transformer models support
positive-, negative- and simplified zero-sequence equivalents, winding
connection labels, neutral impedances, and an optional vector-group clock
number.

Example:

```python
from elplek.model import Network, Bus, Shunt, Transformer
from elplek.ybus import build_ybus, build_sequence_ybus

network = Network()
network.add_bus(Bus(1, "HV"))
network.add_bus(Bus(2, "LV"))
network.add_transformer(Transformer(
    from_bus=1,
    to_bus=2,
    positive_sequence_impedance=0.01 + 0.08j,
    negative_sequence_impedance=0.01 + 0.08j,
    zero_sequence_impedance=0.02 + 0.10j,
    from_connection="grounded_wye",
    to_connection="delta",
    vector_group_clock=11,
    tap_ratio=1.05,  # ideal magnitude ratio on the from_bus side
))
network.add_shunt(Shunt(
    bus_id=2,
    admittance=0.0 + 0.04j,
    negative_sequence_admittance=0.0 + 0.04j,
    zero_sequence_admittance=0.0 + 0.0j,
    name="LV capacitor bank",
))
y_positive = build_ybus(network)
y_negative = build_sequence_ybus(network, "negative")
y_zero = build_sequence_ybus(network, "zero")
```

The clock number describes the phase displacement of the `to_bus` winding
relative to `from_bus`: clock 11 means the to-side positive-sequence voltage
leads by 30 degrees; clock 1 means it lags by 30 degrees. Clock 0 is the legacy
no-shift default, while clock 12 is the explicit zero-displacement clock
position. Negative-sequence phase displacement is reversed. Zero-sequence
network behavior depends on the configured winding connections and neutral
impedances; its simplified model does not encode all transformer core designs.

Tap magnitude ratios are supported as ideal complex taps on the from_bus side.
Their positive- and negative-sequence Y-bus stamps are included; zero-sequence
tap treatment follows the simplified connection model. Magnetizing branches,
complete vector-group/terminal conventions, full transformer grounding details,
and transformer magnetizing-current effects in load flow remain outside the
current implementation. The IEC 60909 path covers only the equipment listed in
its section below.
The port is still under validation and should not yet be used as a certified
replacement for the original program or an independently validated
short-circuit study package.


## Bus shunts

The `Shunt` model stamps a complex admittance directly onto the selected
bus diagonal. Use admittance values in the same per-unit or physical-unit
system as the rest of the network. Positive-sequence admittance is required;
negative-sequence admittance defaults to positive sequence if omitted. For
zero-sequence assembly, provide `zero_sequence_admittance` explicitly rather
than assuming that the positive-sequence value is valid. Shunts are included
in both the conventional `build_ybus` and `build_sequence_ybus` matrices.


## Conventional short-circuit solver

`solve_short_circuit(network, fault_bus_id, fault_impedance=...)` uses the
conventional Y-bus with source equivalents and a single fault-current unknown.
Consequently, transformer positive-sequence impedance, ideal magnitude taps,
configured clock displacement, and bus shunts affect its result. This API
remains a single-phase-equivalent solver; use `solve_network_fault` for the
separate, simplified symmetrical-component fault path. Neither API is yet a
certified implementation of IEC 60909.


## Newton-Raphson load flow

`solve_load_flow(network, slack_bus_id=..., specified_power_injections=...)`
solves a balanced positive-sequence AC load flow with one fixed-voltage slack
bus, PQ buses, and PV buses with specified active power and voltage magnitude.
Specify net complex power injections in per unit; loads use negative real and
reactive power. The slack-bus power and PV reactive injections are calculated
from the solved network. Optional per-bus reactive limits convert a PV bus to a
PQ bus when its limit is reached. This solver does not convert
constant-power loads into impedances for short-circuit calculations.

Elplek 0.995's own load flow (`TLoadFlow.SolveLoadFlow`) has the same
structure: the feeder's terminal is the slack bus at its nominal voltage, each
generator holds its desired power `W` and its terminal voltage magnitude at
`Vn`, and loads draw constant power. It has no generator reactive limits,
capability curves or bus voltage controls apart from its tap-changer variants.
Three references (`compare_load_flow_generator.py`,
`compare_load_flow_two_loads.py` and `compare_load_flow_free_bus.py`) match
Elplek's result boxes within their display resolution; the third, with a load
on a bus whose voltage is free, confirms that Elplek's loads draw constant
power rather than behaving as constant impedances. In the first, the generator's set point must be the
6000.5 V that Elplek shows instead of its 6000 V `Vn`; Elplek's handling of
"unconnected" generators, below, explains that difference. In the second, with a load on the generator bus, Elplek
shows 6000.0 V. Parallel generators on one bus do not fit a PV-bus load
flow: Elplek replaces the second generator's voltage equation by a condition
on its Newton corrections, so the reactive split depends on the iteration
path. `solve_load_flow` does not implement it.

## Elplek-formulation load flow

`solve_elplek_load_flow(network, slack_voltages=..., generators=...,
loads=...)` follows Elplek's own formulation: slack (feeder) buses at fixed
voltages, each `ElplekGenerator` an unknown internal voltage behind its
impedance holding its active power and terminal voltage magnitude, and each
`ElplekLoad` an unknown current drawing constant power. Newton's method
starts from the nominal sources and nominal load currents, as Elplek does.
Generators on one bus are detected as parallel, and the later one gets
Elplek's correction condition instead of a voltage equation, so the reactive
split matches Elplek's iteration path: `compare_load_flow_parallel_generators.py`
uses it, in per unit and without the "unconnected" flags described next, and
is within 0.5 V and 0.1 deg of Elplek's boxes. For a diagram with different generators on one
bus, a `DrawingOrderWarning` tells that the split depends on their order in the file.
`ElplekLoadParameters` and `elplek_load` apply Elplek's load parameters (VA,
Vn, pf, m), its global load multiplier and its load scenarios A to C;
`compare_load_flow_scaling.py` checks them against Elplek's feeder box with
no scenario and with scenario B. A generator that cannot change its
terminal voltage (|dU/dE| <= 0.01, such as one on the feeder bus) keeps only
its power equation, as in Elplek; `compare_load_flow_feeder_bus_generator.py`
checks such a generator against Elplek's boxes.

Elplek flags components with a small current in a first plain solution as
"unconnected" and simplifies their equations. `elplek_unconnected` returns
the flags and `solve_elplek_load_flow(..., unconnected=flags,
elplek_stop=True)` applies them with Elplek's stopping rule. Isolated
generators then keep their nominal voltage and isolated loads draw nothing.
A connected generator can be flagged too; Elplek then stops slightly away
from `Vn`, which is where its 6000.5 and 6000.3 V come from.
`compare_load_flow_unconnected.py` reproduces those boxes within their display
resolution without a set point taken from Elplek. The flags need the network
per phase in volts, amperes and ohms. By default nothing is flagged and the
solver uses its own, tighter tolerance, so generators end at `Vn`. Current
drains, which Elplek 0.995 has disabled, are not ported.

### Small generators

These simpler equations may fail for a generator that is small for its network: the iteration does not
converge or, with a reactance above about 100 Ω, the generator keeps its nominal internal voltage and
gives out next to nothing. One of 3 MVA at 13.8 kV with X = 2 per unit has 127 Ω. In both cases
`solve_sld_load_flow`, and so the window and the command line, solves the load flow again with the
exact derivatives of all equations (`complete=True`), and a `CompleteEquationsWarning` tells it.
Elplek does not do this. Its source shows what it does instead; its screen was not compared. All
other load flows are solved as in Elplek, and `elplek_only=True` does that always.

The complete solutions were checked by what they have to fulfil: P and Vn at each generator, the power of
each load and the sum of the currents at each bus. In the reference diagrams that Elplek's equations
solve, both give the same voltages within 0.01 %. If there is no complete solution either, the result is
Elplek's: an error, or a `GeneratorPowerWarning` that names the generator.

### Tap changers

`solve_elplek_tap_load_flow(network_for_taps, tap_changers, ...)` ports
Elplek's "Load flow with tap changers": an outer Newton iteration on the taps
of `ElplekTapChanger`s, with Elplek's fixed derivative matrix dV/dtap, its tap
limits, its limit release and its stopping rule (0.5 % mean voltage error or
0.0005 mean tap change, at most eight steps). The caller supplies the network
for given taps. `compare_load_flow_tap_changer.py` matches Elplek's tap
(0.946) and its transformer and feeder boxes; it also shows that Elplek
raises a transformer's magnetizing current back to its floor when the tap
lowers it. Transformers on the same secondary bus are detected as parallel:
the one with the largest effect regulates the voltage and the others follow
it with Elplek's rule for matching their currents, which needs each tap
changer's `primary_bus_id` and `rated_ratio`.
`compare_load_flow_parallel_tap_changers.py` matches Elplek's two taps (0.949
and 0.964) and its transformer and feeder boxes.

`solve_elplek_output_voltages(network, slack_voltages=..., generators=...,
loads=...)` ports "Solve net with given generator OUTPUT voltage": a linear
network with constant-impedance loads at nominal voltage, in which each
generator's internal voltage is corrected once so that its terminal sits at
`Vn` at its angle. `solve_elplek_tap_load_flow(...,
calculation="output_voltages")` is "Output voltages and tap changers".
`compare_output_voltages.py` checks both against Elplek's boxes. The generator
case shows 1.7 kW crossing a transformer whose terminals are in phase; it
comes from Elplek's T model, which has the transformer's whole resistance on
the primary side.

## Dynamic fault from a load flow

`load_flow_prefault_state(network, flow, feeder_impedances=..., generators=...,
loads=...)` ports Elplek's "use old initial state": feeders and generators
become their load-flow internal voltages behind their own impedances, and each
load the impedance V/I of the load flow. `load_flow_three_phase_fault(state,
fault_bus_id, machines)` then builds a fault for
`simulate_mixed_machine_fault`. `compare_load_flow_prefault_fault.py` matches
Elplek's boxes for one generator within 0.02 % and 0.05 degrees at six times
up to 8 s. `compare_load_flow_tap_prefault_fault.py` does the same for two
generators and a transformer at the tap found by the load flow, within 0.8 A.
Induction machines are passed as `PrefaultAsynchronousMachine` objects in
`asynchronous=...`, with their steady impedance as a shunt in the load-flow
network; `load_flow_fault_network(...)` builds the fault network alone.
`compare_load_flow_asm_prefault_fault.py` checks one generator with one motor:
within 0.5 A in 12 kA at the generator and within the display at the motor, with or
without the load-flow state.

`load_flow_unbalanced_fault(state, network, fault_bus_id, machines,
fault_type=..., source_impedances=...)` does the same for the faults Elplek
calls line to earth (`single_line_to_ground`), line to line
(`line_to_line_ab`) and line to line to earth (`double_line_to_ground_ab`).
The network needs zero-sequence data, and induction machines enter it through
`asynchronous_machine_shunt`. Pass its `machines` to
`simulate_mixed_machine_fault`; `sequence_state(sample)` then gives the
sequence voltages and fault currents of each sample.
`compare_load_flow_unbalanced_fault.py` checks the three faults on the case
with the motor; all values agree within the resolution of the displayed angles.
`compare_load_flow_yd_earthed_fault.py` checks them with an earthed-wye/delta
transformer (clock 1) and an earthed generator, with the fault on either side.
All values agree within the display, except that the motor differs by 1.2 A at 8 s
for the line-to-earth fault on the delta side. `solve_sld_dynamic_fault`, below,
treats the transformer's phase shift as Elplek does and has no such difference.

## IEC 60909 short-circuit currents

`solve_elplek_iec_fault(...)` ports Elplek's "IEC 60909" mode for feeders,
synchronous generators, induction motors, loads, lines, impedances, capacitors and two-winding
transformers (Y-D, D-Y, Y-Y and D-D, with earthed wyes). It gives the initial, peak and breaking currents of the
three-phase, line-to-earth, line-to-line and line-to-line-to-earth faults, and
the initial current of every component:

```python
from elplek import IecFeeder, IecGenerator, solve_elplek_iec_fault

result = solve_elplek_iec_fault(
    fault_bus_id=1,
    system_voltage=6000,
    fault_type="three_phase",
    feeders=[IecFeeder(1, 6000, 0.01 + 0.1j, 0.01 + 0.1j, 0.02 + 0.2j)],
    generators=[IecGenerator(1, 6000, 5e6, 0.8, 0.002, 0.11, 0.11, 0.05)],
)
print(abs(result.fault.phase_currents[0]), result.peak_current, result.breaking_current)
```

It follows Elplek, not the text of the standard; the module docstring lists
where the two may differ. `python-port/reference-cases/compare_iec60909_fault.py`
compares 181 faults with Elplek: the fault currents differ by at most 1.9 A in
50 kA, or 7 A in 68 kA with three parallel transformers. Power stations (generators connected only to
their step-up transformer) are recognized and get Elplek's own correction; for a fault on the bus of a station
that also has an auxiliary transformer, `fault_at_auxiliary` must tell whether it is on the branch
to that transformer. Lines enter with their series
impedance only; give parallel lines as one equivalent line.
`IecGenerator` and `IecTransformer` take the number of equal `parallel` units; the
generator current is then the sum of the units.
Three-winding transformers are Y-Y-Y or Y-Y-D. For a fault to earth on the delta
side, Elplek shows large currents on the other two sides that are not physical;
the port reproduces them. `IecAutotransformer` has a delta or wye tertiary. Elplek
gives all its sides one voltage level, so a fault on the secondary side is calculated
with the primary voltage unless another transformer sets the level; pass that voltage
to reproduce Elplek, or the real one for your own work. Elplek also weighs the impedance
of the common winding in a way that does not follow from the windings, so treat these
results with care (see `SOURCE_MAP.md`). `IecCoupledLines` has two to eight parallel
lines with zero-sequence mutual impedances; `middle_buses` allows a fault along a line.
Unlike single lines, they enter with their susceptance, as in Elplek.
`ideal_transformers=True` leaves only the ratio, phase shift and neutral impedances of
the two- and three-winding transformers, and `IecIdealTransformer` is Elplek's ideal 1:1
wye-delta component. Where an ideal transformer makes the zero-sequence impedance at the
fault exactly zero, Elplek's line-to-line-to-earth fault is wrong by rounding and the
port does not follow it (see `SOURCE_MAP.md`). An earth fault beside two such transformers in
parallel, both solidly earthed, raises an error: their shares of the current are undetermined. Low voltage was compared at 400 V, 1000 V and
100 V; there the line-to-line-to-earth fault next to a Y-Y-D transformer can differ
by a few amperes, because of rounding in Elplek.

## Single-line diagrams

`read_sld(...)` reads Elplek's `.sld` files and `connect_sld(...)` finds the nodes
from the drawing, as Elplek does:

```python
from elplek import connect_sld, read_sld

diagram = read_sld("python-port/reference-cases/sld/lf_tap_prefault_fault.sld")
transformer = diagram.find("T1")
print(transformer["V1"], transformer["X"])
for component, nodes in zip(diagram.components, connect_sld(diagram)):
    print(component.kind, component.label, nodes)
```

`write_sld(diagram, path)` (`elplek.sld_write`) writes a diagram as Elplek 0.995 saves it.
`solve_sld_relay_coordination(diagram, reference, measurement, setting, fault_type)`
(`elplek.sld_relay_coordination`) finds where on a line the fault gives the setting at the
reference current transformer, as Elplek's relay coordination calculator does, also
on a line of a mutual impedance, and `solve_sld_relay_coordination_between_buses`
(`elplek.sld_relay_between_buses`) where between two buses, as its "calculate 1"; both
take Elplek's "use old initial state" as `old_initial_state`.
`sld_relay_parameter_groups(diagram)` (`elplek.sld_relay_groups`) puts relays in automatic
mode in the group of settings that the breakers choose, as Elplek does after reading a file;
the relay calculations use it. `relay_conditions` gives the conditions of a relay and
`with_relay_conditions` changes them.
`write_atp(diagram, path)` (`elplek.sld_atp`) writes the ATP input file that Elplek's
"Export diagram" writes after "Yv=i", and `write_emtp(diagram, path)` (`elplek.sld_emtp`)
its EMTP input file, both with the right capacitance of lines, earthing of D-Y transformers and
parallel units of transformers, which Elplek's files do not have.
`write_currents_with_time(result, path)` (`elplek.sld_results_export`)
writes the currents of the current transformers of a dynamic fault as Elplek's "Save
Currents with Time" does, and `write_impedances_with_time` the impedances of the distance
relays as its "Save Impedances with Time".

`solve_sld_load_flow(...)` runs Elplek's load flow on a diagram and gives the voltages,
currents and powers of each component:

```python
from elplek import solve_sld_load_flow

result = solve_sld_load_flow(diagram, tap_changers=True)
print(abs(result["T1"].currents[0]), result["G1"].powers[0], result.taps)
```

`calculation="output_voltages"` selects "Solve net with given generator OUTPUT voltage",
and `scenario="A"` a load scenario. Unsymmetrical loads and current drains are refused, and
so is a feeder on the bus of another one. An "Open line fault" is closed here, in the
dynamic faults and in the IEC 60909 faults, as in Elplek.
`python-port/reference-cases/compare_sld_load_flow.py` compares 13 diagrams with Elplek,
and `compare_sld_three_winding_fault.py` a network with a three-winding transformer, an
autotransformer, an ideal Y-D transformer and sequence and isolating impedances. Lines with
mutual impedances are compared in `compare_sld_mutual_fault.py`.

A "Terminating Star" connects the three phases with each other, with or without a grounding
impedance at its neutral. A current transformer with the star on its first side shows a
current without that of the star, as in Elplek, and the port gives a `TerminatingStarWarning`.
`compare_sld_terminating_star.py` compares 148 voltages and currents with Elplek. In the IEC
60909 faults Elplek gives a star no current at all; the port leaves it out as well, with the
same warning, and `compare_sld_iec_terminating_star.py` compares the four faults.

A current transformer with the secondary side of an autotransformer on its first side gets that
current reversed, also as in Elplek, and the port gives an `AutotransformerCurrentWarning`. The
currents of the autotransformer itself are not reversed.

An autotransformer with a wye tertiary has no V3 there at no load and rated voltages, but
$V_3 \left(\frac{V_2}{V_1} + \frac{V_1 - V_2}{V_2}\right)$, because Elplek's equation has it so.
With a load at the tertiary more power then comes out of the autotransformer than goes in. The
port keeps this and gives a `WyeTertiaryWarning` with the factor. A delta tertiary has V3.

`solve_sld_iec_fault(...)` calculates the IEC 60909 fault at the diagram's short circuit,
or at the bus of the component named with `fault_at`:

```python
from elplek import read_sld, solve_sld_iec_fault

diagram = read_sld("python-port/reference-cases/sld/lf_yd_earthed_fault.sld")
result = solve_sld_iec_fault(diagram, "three_phase", fault_at="B3")
print(abs(result.solution.fault.phase_currents[0]), result.solution.peak_current)
print(result["G1"])
```

`result[label]` has the initial currents of sources, lines, transformers and current
transformers. It finds the voltage levels, the earthing of the generators and the power stations from
the drawing. An open line is closed, as in Elplek, and `compare_sld_iec_open_line.py`
compares this. Unsymmetrical loads, current drains and an open line with an end at earth are
refused. Elplek itself
turns its fault buttons off while a diagram has an unsymmetrical load.

All buses connected without a transformer have one voltage level in Elplek, and so have all the
lines of a "Mutual impedance" and the sides of an autotransformer. A fault on any of them is
calculated with one voltage, that of the first transformer found or, without one, of the first
feeder or generator. With coupled lines of 45, 110 and 20 kV, only the currents on one of the
lines are then right. Elplek says nothing; the port gives the same currents and, when feeders
and generators of the level differ by more than 1 %, a `SourceVoltageWarning` with the voltage
used. A bus that nothing gives a voltage level, such as one with only a motor, has no fault
current in Elplek; the port gives 0 A too, with a `NoVoltageLevelWarning`.

Elplek takes a fault as one on the branch to an auxiliary transformer of a power station only if no
generator of another place comes later in the file. Otherwise the port calculates the same and gives
a `DrawingOrderWarning`.

`python-port/reference-cases/compare_sld_iec60909_fault.py` compares 181 faults with
Elplek; most of the diagrams are the saved one with changes made in the script.
`compare_sld_iec60909_impedances.py` compares 15 faults with impedances, capacitors, isolating
and sequence impedances. `compare_sld_iec60909_auxiliary.py` compares 8 faults at a power station
with an auxiliary transformer, where the result depends on the place of the short circuit in the
drawing. `compare_sld_iec60909_ex3.py` compares the four faults of `ex3.sld`, the IEC 60909 example
that comes with Elplek, at its 51 current transformers.

`solve_sld_dynamic_fault(...)` calculates the dynamic fault in the same way, from the
nominal state or, with `load_flow=`, from a load flow of the diagram:

```python
from elplek import read_sld, solve_sld_dynamic_fault, solve_sld_load_flow

diagram = read_sld("python-port/reference-cases/sld/lf_yd_earthed_fault.sld")
flow = solve_sld_load_flow(diagram)
result = solve_sld_dynamic_fault(diagram, "single_line_to_ground", load_flow=flow)
for time, (a, b, c) in zip(result.times, result.currents("CT1")):
    print(time, abs(a), abs(b), abs(c))
```

Without `times=` the result is at Elplek's 28 times up to 11 s. With `times=[0, 0.1]` it is at
those times; the calculation still steps through Elplek's, so that the values at a time do not
depend on the others. Elplek itself interpolates between its times.

The components that the load flow refuses are refused. Reactances and time constants of
generators and synchronous motors out of order are replaced as in Elplek, with its
warning, except X <= X' (and a generator's X" <= 0 or a motor's Rs <= 0), which are
refused.
`python-port/reference-cases/compare_sld_dynamic_fault.py` compares the faults of
18 saved diagrams with Elplek's exports and result boxes, and
`compare_sld_dynamic_line_fault.py`, `compare_sld_dynamic_connection_fault.py`,
`compare_sld_three_winding_fault.py` and `compare_sld_mutual_fault.py` do so for faults
with a line, with the other transformer connections, with the other transformers and with
lines coupled by mutual impedances. `compare_sld_synchronous_motor_fault.py` adds a
synchronous motor, and `compare_sld_dynamic_ex3.py` compares faults of `ex3.sld`, which comes
with Elplek and has a generator and 26 induction motors. `compare_sld_beispiel.py` compares the
load flow and the IEC 60909 and dynamic faults of `beispiel.sld`, `compare_sld_autotrafo.py` those
of `autotrafo.sld`, and `compare_sld_gpp.py` the faults of `GPP.sld` with four generators, all
also from Elplek. A load scenario is given to the load flow or, without one, as `scenario`.
Where Elplek shows "negative resistance !?" or
"capacitive impedance !?" and goes on, the port gives a `MachineCouplingWarning`.

`solve_sld_initial_state(...)` calculates the network without a fault and without a load
flow, as Elplek's button "Yv=i" does. It is Elplek's only calculation with unsymmetrical
loads:

```python
from elplek import solve_sld_initial_state

state = solve_sld_initial_state(diagram)
print([abs(current) for current in state.currents("T1")])
```

`state.voltages`, `state.sequence_currents` and `state.sequence_voltages` work in the same
way, and `state.neutral_voltage(label)` gives the voltage at the common point of an
unsymmetrical load. With such loads on both sides of a Y-D transformer Elplek's currents are
wrong by a few percent; the port gives the same values with an `UnsymmetricalLoadWarning`.
A load with a negative VA is a constant impedance in all calculations but the load flow. Elplek
calculates these after the message that the "generating PQ bus" cannot be used, and the port gives a
`NegativeLoadWarning`.

`compare_sld_unsymmetrical_load.py` compares 165 voltages and currents with Elplek.

`solve_sld_open_line_fault(diagram, 1)` calculates the same network with phase c open at the
component "Open line fault", and with 2 phases b and c are open:

```python
from elplek import read_sld, solve_sld_open_line_fault

diagram = read_sld("python-port/reference-cases/sld/open_line_load_flow.sld")
fault = solve_sld_open_line_fault(diagram, 2)
print([abs(current) for current in fault.currents("T34")])
```

The result has the same methods for currents and voltages. An end of the open line that is
earthed in the drawing has 1 ohm to earth, or -1 ohm if it is the first end, as in Elplek. `compare_sld_open_line.py`
compares 203 of them with Elplek. With `load_flow=solve_sld_load_flow(diagram)` the fault
starts from that load flow, as with Elplek's "use old initial state";
`compare_sld_open_line_load_flow.py` compares this case.

`sld_relay_activations(result)` gives the time at which the overcurrent relays at each
current transformer act in a dynamic or an IEC 60909 fault, as Elplek shows it beside them:

```python
from elplek import sld_relay_activations

for entry in sld_relay_activations(result):
    print(entry.current_transformer, entry.relay, entry.time_s)
```

It covers the definite time relay and the normal, very, extremely and long time inverse
ones. These are Elplek's rules: an inverse time is where the decaying current meets the
curve, without adding up the current before, and no relay clears the fault.

A PGQ, electromechanical, recloser or user defined relay has an entry for each of its
modules, with the current that it watches as `entry.quantity`: "P" for the largest phase, "G" for the sum of
the phases and "Q" for the negative sequence. The two modules that a recloser or
user defined relay has for each quantity are told apart by `entry.unit`.

A "PGQ" module may have a user defined equation (group 12). The number of its curve picks
it from Elplek's list: the `.equ` files of Elplek's folder, then the new equations of the
file. `sld_relay_activations(result, folder_equations=...)` takes the folder's equations, by
default `InverseEPAC.equ` of Elplek 0.995, and
`elplek.relay_equations.read_relay_equation(path)` reads others.
`elplek.sld_own_equations.with_equation(diagram, place, module, equation)` gives a relay
another one.
`elplek.relay_equations` calculates an equation with the rules of Elplek's parser. A
remainder of a division by zero (`MOD`) stops Elplek's whole calculation, and the port then
raises `SldError`. Elplek keeps the equations of every file it opened until it is closed;
the port's list is that of an Elplek that was just started.

After an IEC 60909 fault the relays get its initial current as a constant one, "Q" is the
negative sequence current and not three times it, and the direction is not examined, so
that a directional relay acts.

After a dynamic fault a directional module does not act if the fault is behind the relay.
`entry.time_s` is then `None` and `entry.reverse` is true, where Elplek shows "R". Elplek
compares the primary voltage with the current that the relay gets, so that the ratio of the
current transformer belongs to the impedance of the line, and a delta turns the direction by 30
degrees. The port does the same. A directional relay without a bus at its connection point
measures zero voltage, and the port gives a `RelayWithoutVoltageWarning`.

A "Summing Current Transformer" gives its relays the sum of its own and other current
transformers' currents, each with a complex coefficient. `result.currents(label)` and
`result[label]` give this sum, too. Elplek reads one identifier of the added current
transformers per 15 characters of the list, as its own identifiers are longer, and the port
does the same: a file with shorter identifiers loses the last ones.

`compare_sld_relays.py`, `compare_sld_combined_relays.py`,
`compare_sld_iec60909_relays.py` and `compare_sld_summing_transformer.py` in
`python-port/reference-cases` compare 62, 215, 184 and 36 times with Elplek, and
`compare_sld_directional_relays.py` compares 84 directions.
`compare_sld_relay_equations.py` compares 18 equations in 48 modules, and
`compare_sld_relay_folder.py` the choice of the equation in 12.

`sld_distance_relays(result)` gives what the "Mho" and the polygonal distance relays
measure in both kinds of faults, and the zone that this is in:

```python
from elplek import sld_distance_relays

for entry in sld_distance_relays(result):
    print(entry.relay, entry.shown.impedances, entry.shown.zone, entry.shown.time_s)
```

The impedances are in primary ohm. `entry.ground` has those of the phases a, b and c and
`entry.phase` those of ab, bc and ca; `entry.shown` is the one of the two that Elplek shows
by itself. For a dynamic fault `time_s` selects another instant. Elplek decides the
direction at zero voltage in one of two ways (`zero_voltage`). Some of its rules depend on
settings that have nothing to do with it, and the port follows them; they are listed in
`python-port/SOURCE_MAP.md`. `compare_sld_distance_relays.py` compares 106 zones and 201
magnitudes and angles of impedances with Elplek.

`sld_distance_characteristics(diagram, "phase")` gives the zones themselves, as circles or
corners in the impedance plane, with the impedance of the line, the load zones and the
out-of-step zones. `zone_at(impedance)` of a relay's characteristic is the zone that an
impedance is in:

```python
from elplek import sld_distance_characteristics

for relay in sld_distance_characteristics(result.data.diagram, "phase"):
    print(relay.relay, [zone.reach for zone in relay.zones], relay.zone_at(0.5 + 1.2j))
```

`python-port/reference-cases/compare_sld_belyaeva_example6.py` compares a calculation with
Elplek that was published in 2009: example 6 of E. N. Belyaeva's book on short-circuit
currents, as shown on the wiki relayprotection.pbworks.com, and the same network calculated
again in Elplek 0.995. The published currents belong to the network with r and x of one line
exchanged; see `python-port/SOURCE_MAP.md`.
`python-port/reference-cases/compare_sld_gai_2021_fig6.py` compares a line-to-earth fault
published with Elplek in 2021 by Gai, Bodunov and Zhiltsov, and the same network in
Elplek 0.995, also with a feeder without impedance, which the dynamic faults take as a
voltage source, as Elplek does.
`python-port/reference-cases/compare_published_networks.py` compares results that are not from
Elplek: the test network of IEC TR 60909-4 and the load flows of nine buses of Anderson and
Fouad and of the IEEE 14-bus system. They also show where [Elplek and the standard differ](validation.md#where-elplek-and-iec-60909-differ).

The format and the checks are in `python-port/SLD_FORMAT.md`.

## Asynchronous-motor steady-state equivalent

`solve_asynchronous_motor_equivalent(...)` ports Elplek's steady-state
induction-machine equivalent calculation from its nameplate data. Positive
output power models a motor; negative output power models an induction generator.
It returns the per-phase impedance in ohms, which can be converted to a shunt
admittance for load-flow modeling. The `Calpos Beispiel` reference case checks
the motor calculation against saved Elplek terminal voltages and powers.

`solve_asynchronous_machine_dynamic_parameters(...)` ports Elplek
`CalcAsmotPar`, the first step of its dynamic short-circuit model for both
motors and induction generators: stator, rotor and mutual inductances, rotor
speed, internal impedance, and prefault internal voltage.
`asynchronous_machine_prefault_rotor_current(...)` ports the prefault rotor
current from `GetAsMotSteadyCurrents`.

`simulate_decoupled_asynchronous_fault(...)` (`elplek.asynchronous_fault`)
calculates the time-domain fault contribution of one induction motor or
generator when the fault decouples it from all other sources, following
Elplek's initial-condition, rotor-frame time-step and current-injection
routines. It matches Elplek CT exports for a motor and an induction generator
within 0.21 A and 0.09 degrees.

`simulate_feeder_coupled_asynchronous_fault(...)` extends this to one induction
machine that shares a bus with one feeder, both feeding the fault through a
common impedance (`make_shared_bus_feeder_coupling(...)`). It adds the feeder
terms of Elplek's rotor-frame step and matches Elplek CT exports for a motor
and an induction generator within 0.01 A and 0.06 degrees at the machine.
`simulate_asynchronous_network_fault(...)` handles several induction machines
coupled to each other and to feeders (`make_shared_bus_asynchronous_network(...)`
for machines and a feeder on one bus); it matches an Elplek case with a motor
and an induction generator at different speeds within 0.011 A and 0.05
degrees. `make_nodal_asynchronous_network(...)` derives the coupling entries
from any faulted nodal network, including transformer magnetizing branches;
it reproduces an Elplek case with the machine behind a Y-D transformer within
0.006 A and 0.044 degrees, a case with machines on both sides of that
transformer within 0.010 A and 0.054 degrees, and a case with two feeders at different internal
voltages within 0.005 A and 0.053 degrees. `simulate_mixed_machine_fault(...)`
(`elplek.mixed_machine_fault`) couples synchronous machines, each with its
four rotor windings, to each other and to the induction machines in the same
step. For a generator and a motor on one bus, for two generators with different
data and internal voltage angles, with and without an induction motor, and for a
generator behind a Y-D transformer it matches Elplek's exports, printed with four
significant digits and 0.1 degrees, nearly within their rounding: 5.8 A in currents
printed to 10 A, and 0.05 degrees.


## Nominal-pi line model

A `Branch` can include its total positive-sequence line charging admittance
using `shunt_admittance`. The nominal-pi model stamps half of that admittance
at each terminal bus. When the branch connects to ground, only the half at the
non-ground terminal contributes to the reduced Y-bus.

```python
from elplek.model import Branch

network.add_branch(Branch(
    from_bus=1,
    to_bus=2,
    resistance=0.02,
    reactance=0.15,
    shunt_admittance=0.0 + 0.04j,  # total Yc for the line
    negative_sequence_shunt_admittance=0.0 + 0.04j,
    zero_sequence_impedance=0.06 + 0.30j,
    zero_sequence_shunt_admittance=0.0 + 0.01j,
    name="line 1-2",
))
```

Negative-sequence line charging falls back to positive sequence when omitted.
If positive-sequence line charging is nonzero, explicitly provide
`zero_sequence_shunt_admittance` before constructing the zero-sequence
matrix. Branch impedance and admittance values must use consistent units or
the same per-unit base as the rest of the network.

## Synchronous-machine parameter conversion

`solve_synchronous_machine_parameters` converts d- and q-axis reactances and
short-circuit time constants into the four rotor-winding inductance sets used
by the Elplek dynamic model. It follows Elplek’s `SolveGenPar` resistance and
mutual-inductance assumptions. This module provides a four-winding rotor-state
trapezoidal step, a one-machine Newton-coupled network step, and a generic
multi-step driver. `make_dynamic_fault_current_solver` adapts a
single-source sequence network to that hook: it solves the fault using all
three sequences and returns the source positive-sequence current in D/Q
coordinates. `initialize_rotor_state` ports Elplek's initial rotor-current
calculation when the initial D/Q voltage corrections are known. Solving those
corrections for a single machine is available with
`solve_initial_rotor_voltage_corrections`, together with
`make_dynamic_fault_positive_sequence_current_solver`. The prefault machine
current must use the same positive-sequence convention, matching Elplek
`ConstrVeq`; phase-A current is used separately for CT comparisons.
`initialize_dynamic_fault_rotor_state` combines these steps and derives the
prefault current from explicit network admittances when it is not provided;
this does not replace a power-flow solution for constant-power loads.
`simulate_coupled_rotor_steps` advances a supplied initial state over
nonuniform time intervals. The single-machine dynamic fault path is compared
with all 28 exported CT1 samples for `Ia`, `Ib`, `Ic`, and `Isum` in the
baseline, T1 R/X doubled, Z1 R/X doubled, and Z1 resistance-only earth faults,
the three phase-current channels for an A-B line-to-line fault, and all phase
and residual channels for an A-B-to-earth fault, plus three phase-current
channels for a three-phase fault, by
`python-port/reference-cases/compare_earth_fault_dynamic.py`. Errors
stay below 1.2 A at CT1, or 1.8 A for the line-to-line-to-earth case, and 0.08
degrees. The same cases are compared at CT7 after applying T1's 11:1 current ratio,
with errors below 13 A and 23 A. The
exported `I1` and
`3I2` columns are not used because they do not equal the symmetrical components
reconstructed from the exported phase currents. Multiple-machine coupling
remains in development.
