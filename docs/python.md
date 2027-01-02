# Using it from Python

Each calculation of the command line is a function that takes a diagram read by
`read_sld`. The example below uses a diagram of the repository.

```python
from elplek.sld import read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_relays import sld_relay_activations
from elplek.sld_warnings import sld_warnings

diagram = read_sld("python-port/reference-cases/sld/relay_coordination.sld")
for line in sld_warnings(diagram):  # Elplek's "Warnings" box
    print("warning:", line)

# Load flow: voltages (phase to phase) and currents of each component, by terminal
flow = solve_sld_load_flow(diagram)
g1 = flow["G1"]
print(abs(g1.voltages[0]), "V", g1.powers[0] / 1e6, "MVA")

# IEC 60909 fault on bus B2
iec = solve_sld_iec_fault(diagram, "three_phase", fault_at="B2")
print([abs(i) for i in iec.solution.fault.phase_currents])  # Ik'' of phases a, b, c
print(iec.solution.peak_current, iec.solution.breaking_current)  # Ip and Ib

# Dynamic line-to-earth fault from the load flow ("use old initial state")
fault = solve_sld_dynamic_fault(diagram, "single_line_to_ground", load_flow=flow)
for time, currents in zip(fault.times, fault.currents("CT7")):
    print(f"{time:.3f} s", [abs(i) for i in currents])

# When the overcurrent relays act
for row in sld_relay_activations(fault):
    if row.time_s is not None:
        print(row.current_transformer, row.relay, row.time_s)
```

The fault types are `"three_phase"`, `"line_to_line_ab"`, `"single_line_to_ground"`
and `"double_line_to_ground_ab"`. Currents are complex amperes; voltages are complex
volts. Without `fault_at` a fault is at the diagram's short circuit in use.

## Main entry points

| Calculation | Function |
|---|---|
| Read and write diagrams | `elplek.sld.read_sld`, `elplek.sld_write.write_sld` |
| Elplek's warnings | `elplek.sld_warnings.sld_warnings` |
| Load flow | `elplek.sld_load_flow.solve_sld_load_flow` |
| Network without a fault | `elplek.sld_initial_state.solve_sld_initial_state` |
| Dynamic fault | `elplek.sld_dynamic_fault.solve_sld_dynamic_fault` |
| IEC 60909 fault | `elplek.sld_iec60909.solve_sld_iec_fault` |
| Sequence impedances ("Z012") | `elplek.sld_sequence_impedances.solve_sld_sequence_impedances` |
| A fault step by step | `elplek.sld_fault_steps.sld_fault_steps` |
| An IEC 60909 fault step by step | `elplek.sld_iec_steps.sld_iec_fault_steps` |
| Bus matrices Ybus and Zbus | `elplek.sld_bus_matrices.sld_bus_matrices` |
| Short circuit at all buses | `elplek.sld_iec_all_buses.solve_sld_iec_all_buses`, `elplek.sld_all_buses.solve_sld_superposition_all_buses`, `elplek.sld_all_buses.solve_sld_sequence_impedances_all_buses` |
| Open lines | `elplek.sld_open_line.solve_sld_open_line_fault` |
| Overcurrent relays | `elplek.sld_relays.sld_relay_activations` |
| Their time-current curves | `elplek.sld_relay_characteristics.sld_relay_characteristics` |
| What transformers and lines withstand, and how motors start | `elplek.sld_equipment_curves.sld_equipment_curves` |
| The ampacity limit that a current exceeds | `elplek.sld_ampacity.exceeded_ampacity` |
| Curves of fuses, and those in a CSV file | `elplek.fuse_curves.fuse_curves`, `elplek.fuse_curves.read_curve_table` |
| Nominal voltage levels | `elplek.sld_voltage_levels.sld_voltage_levels` |
| Current of a current transformer in a load flow | `elplek.sld_load_flow_currents.sld_load_flow_current` |
| Distance relays | `elplek.sld_distance_relays.sld_distance_relays` |
| Several of them in one R-X diagram | `elplek.sld_distance_coordination.sld_distance_paths` |
| Their zones in the R-X diagram | `elplek.sld_distance_relays.sld_distance_characteristics` |
| Relay coordination | `elplek.sld_relay_coordination.solve_sld_relay_coordination`, `elplek.sld_relay_between_buses.solve_sld_relay_coordination_between_buses` |
| Parameter groups of relays, and the breakers that choose them | `elplek.sld_relay_groups.sld_relay_parameter_groups`, `elplek.sld_relay_groups.with_relay_conditions` |
| Points and lines in the R-X diagram of a relay | `elplek.sld_distance_markers.distance_markers`, `elplek.sld_distance_markers.with_distance_markers` |
| Relays that are saved to be shown together | `elplek.sld_saved_graphs.saved_graphs`, `elplek.sld_saved_graphs.with_saved_graph` |
| Own equations of relays | `elplek.sld_own_equations.with_equation` |
| Free drawings | `elplek.sld_drawings.drawings`, `elplek.sld_drawings.with_drawings` |
| Notes of relays; those of the diagram are `SldDiagram.notes` | `elplek.sld_notes.relay_note`, `elplek.sld_notes.with_relay_note` |
| ATP and EMTP files | `elplek.sld_atp.write_atp`, `elplek.sld_emtp.write_emtp` |
| "Save Currents with Time" | `elplek.sld_results_export.write_currents_with_time` |
| Calculators | `elplek.capacitor_bank`, `elplek.impedance_sum`, `elplek.k0_calculator`, `elplek.per_unit` |

Their arguments are in the [API reference](reference/index.md). The lower-level modules,
networks built in code rather than read from a diagram, are described in
[Calculations](calculations.md).
