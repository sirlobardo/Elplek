"""Start a dynamic three-phase fault from a solved load flow.

Elplek's "use old initial state" option starts a fault from the results of the
last load flow (or output-voltage) calculation, saved per component by
``CopyPosSeqResults`` in ``elplex.pas``. The fault network then has

* feeders and generators as their internal voltages from the load flow, behind
  their own impedances (``Feedmat``, ``Genmat``, ``GetGenPar``);
* each load as the constant impedance V/I of the load flow (``LoadImped``),
  not the impedance at its nominal voltage;
* transformers at the load flow's taps (``Trafoimp``), that is, the network
  the load flow was solved with;
* generator rotors starting from the load-flow current (``PutLDCurrVolt``);
* asynchronous machines starting from the load-flow voltage and current
  (``CalcAsmotPar``), with the slip of their nameplate equivalent.

The load flow itself has each asynchronous machine as the constant impedance
of that equivalent (``ASMotmat``, ``Zapp``), so the caller's network holds it
as a shunt.

Without that option Elplek solves the network with nominal sources and
nominal load impedances instead. Units are the caller's, as long as voltages,
currents and impedances agree; the machine equations need phase voltages and
time in seconds, and asynchronous machines ohms, volts and amperes.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import pi

import numpy as np

from .asynchronous_fault import (
    NodalAsynchronousMachine,
    NodalAsynchronousNetwork,
    NodalFeeder,
    make_decoupled_asynchronous_machine,
    make_nodal_asynchronous_network,
    solve_with_feeders,
)
from .asynchronous_motor import (
    AsynchronousMotorEquivalent,
    solve_asynchronous_machine_dynamic_parameters,
)
from .elplek_load_flow import ElplekGenerator, ElplekLoad, ElplekLoadFlowResult
from .mixed_machine_fault import MixedMachineFault, SynchronousSource
from .model import Network
from .synchronous_machine import (
    SynchronousMachineParameters,
    solve_synchronous_machine_parameters,
)
from .ybus import build_ybus

_BOLTED_FAULT_RATIO = 1e9
"""Admittance of a bolted fault relative to the largest network admittance."""


@dataclass(frozen=True, slots=True)
class PrefaultAsynchronousMachine:
    """An asynchronous machine at ``bus_id``, in the units of that bus.

    The load flow's network must already hold ``1 / equivalent.impedance`` as
    a shunt at the bus.
    """

    bus_id: int
    equivalent: AsynchronousMotorEquivalent


@dataclass(frozen=True, slots=True)
class LoadFlowPrefaultState:
    """Linear network that reproduces a load flow.

    ``node_admittance`` holds the network and the loads, ordered as
    ``Network.bus_index``, without the sources. ``sources`` lists the feeders
    in the order of ``feeder_impedances`` and then the generators, and
    ``source_currents`` their prefault currents, positive out of the source.
    ``asynchronous`` lists the asynchronous machines, whose steady-state
    impedances are part of ``node_admittance``, and ``asynchronous_voltages``
    their prefault terminal voltages.
    """

    bus_index: dict[int, int]
    node_admittance: np.ndarray
    sources: tuple[NodalFeeder, ...]
    source_currents: tuple[complex, ...]
    feeder_count: int
    asynchronous: tuple[PrefaultAsynchronousMachine, ...] = ()
    asynchronous_voltages: tuple[complex, ...] = ()

    def bus_voltages(self) -> dict[int, complex]:
        """Solve the linear network; this returns the load-flow voltages."""
        return self.solve()[0]

    def solve(self) -> tuple[dict[int, complex], tuple[complex, ...]]:
        """The bus voltages and the currents out of the sources, also those without impedance."""
        voltages, currents = solve_with_feeders(self.node_admittance, self.sources)
        return (
            {bus_id: complex(voltages[i]) for bus_id, i in self.bus_index.items()},
            tuple(complex(current) for current in currents),
        )


def load_flow_prefault_state(
    network: Network,
    flow: ElplekLoadFlowResult,
    *,
    feeder_impedances: Mapping[int, complex],
    generators: Sequence[ElplekGenerator] = (),
    loads: Sequence[ElplekLoad] = (),
    asynchronous: Sequence[PrefaultAsynchronousMachine] = (),
) -> LoadFlowPrefaultState:
    """Turn a load flow into the state a fault starts from.

    ``network``, ``generators`` and ``loads`` are those of the load flow.
    ``feeder_impedances`` gives the internal impedance of the feeder at each
    slack bus; the load flow itself has the feeder's terminal as slack.
    ``asynchronous`` names the machines whose impedances ``network`` already
    holds as shunts; the fault replaces these by the dynamic machines.
    """
    index = network.bus_index
    if set(feeder_impedances) != set(flow.slack_powers):
        raise ValueError("feeder_impedances must name exactly the load flow's slack buses")
    if len(generators) != len(flow.generator_currents):
        raise ValueError("generators do not match the load flow")
    if len(loads) != len(flow.load_currents):
        raise ValueError("loads do not match the load flow")
    for item in asynchronous:
        if item.bus_id not in index:
            raise ValueError(f"Unknown asynchronous machine bus id: {item.bus_id}")

    admittance = build_ybus(network).astype(np.complex128)
    for load, current in zip(loads, flow.load_currents, strict=True):
        voltage = flow.bus_voltages[load.bus_id]
        if voltage == 0:
            raise ValueError("A load has no load-flow voltage")
        node = index[load.bus_id]
        admittance[node, node] += current / voltage

    sources, currents = [], []
    for bus_id, impedance in feeder_impedances.items():
        if complex(impedance) == 0:
            raise ValueError("Feeder impedance must be nonzero")
        voltage = flow.bus_voltages[bus_id]
        current = (flow.slack_powers[bus_id] / voltage).conjugate()
        sources.append(NodalFeeder(index[bus_id], impedance, voltage + impedance * current))
        currents.append(current)
    for generator, internal, current in zip(
        generators, flow.generator_internal_voltages, flow.generator_currents, strict=True
    ):
        sources.append(NodalFeeder(index[generator.bus_id], generator.impedance, internal))
        currents.append(current)
    return LoadFlowPrefaultState(
        bus_index=dict(index),
        node_admittance=admittance,
        sources=tuple(sources),
        source_currents=tuple(currents),
        feeder_count=len(feeder_impedances),
        asynchronous=tuple(asynchronous),
        asynchronous_voltages=tuple(flow.bus_voltages[item.bus_id] for item in asynchronous),
    )


def load_flow_fault_network(
    state: LoadFlowPrefaultState,
    fault_bus_id: int,
    *,
    frequency_hz: float,
    fault_impedance: complex = 0j,
) -> NodalAsynchronousNetwork:
    """Build the faulted network with the asynchronous machines of ``state``.

    Generators are constant voltages here; use `load_flow_three_phase_fault`
    for their dynamics. Without generators, pass ``.network`` to
    ``simulate_asynchronous_network_fault``.
    """
    if fault_bus_id not in state.bus_index:
        raise ValueError(f"Unknown fault bus id: {fault_bus_id}")
    admittance = state.node_admittance.copy()
    if fault_impedance:
        fault_admittance = 1 / complex(fault_impedance)
    else:
        largest = max(
            [np.abs(admittance).max()]
            + [1 / abs(source.impedance) for source in state.sources if source.impedance]
        )
        fault_admittance = _BOLTED_FAULT_RATIO * largest
    machines = []
    for item, voltage in zip(state.asynchronous, state.asynchronous_voltages, strict=True):
        node = state.bus_index[item.bus_id]
        steady = 1 / item.equivalent.impedance
        admittance[node, node] -= steady
        parameters = solve_asynchronous_machine_dynamic_parameters(
            item.equivalent,
            frequency_hz=frequency_hz,
            terminal_voltage=voltage,
            terminal_current=voltage * steady,
        )
        machines.append(
            NodalAsynchronousMachine(
                node,
                make_decoupled_asynchronous_machine(
                    item.equivalent, parameters, frequency_hz=frequency_hz
                ),
            )
        )
    node = state.bus_index[fault_bus_id]
    admittance[node, node] += fault_admittance
    return make_nodal_asynchronous_network(
        admittance, machines, state.sources, network_angular_frequency=2 * pi * frequency_hz
    )


def load_flow_three_phase_fault(
    state: LoadFlowPrefaultState,
    fault_bus_id: int,
    machines: Sequence[SynchronousMachineParameters],
    *,
    fault_impedance: complex = 0j,
    frequency_hz: float | None = None,
) -> MixedMachineFault:
    """Build the dynamic fault that starts from ``state``.

    ``machines`` gives the generators' dynamic data in the order of the load
    flow's generators, in the units of the bus each one is connected to. In the
    result the feeders are the first voltage sources, followed by the
    generators, and the asynchronous machines keep the order of ``state``; see
    ``simulate_mixed_machine_fault``. ``frequency_hz`` is needed only without
    generators.
    """
    generators = state.sources[state.feeder_count :]
    if len(machines) != len(generators):
        raise ValueError("One set of machine data is required for each generator")
    for source, machine in zip(generators, machines, strict=True):
        expected = complex(machine.stator_resistance, machine.d_axis.synchronous_reactance)
        if abs(source.impedance - expected) > 1e-6 * abs(expected):
            raise ValueError("A generator's load-flow impedance must be its Rs + j*Xd")
    frequencies = {machine.frequency_hz for machine in machines}
    if frequency_hz is not None:
        frequencies.add(frequency_hz)
    if len(frequencies) != 1:
        raise ValueError(
            "Machines must share the network frequency, which is required without machines"
        )

    nodal = load_flow_fault_network(
        state,
        fault_bus_id,
        frequency_hz=frequencies.pop(),
        fault_impedance=fault_impedance,
    )
    return MixedMachineFault(
        nodal.network,
        tuple(
            SynchronousSource(
                index=state.feeder_count + i,
                machine=machine,
                physical=solve_synchronous_machine_parameters(machine),
                reference_voltage=source.voltage,
                prefault_current=state.source_currents[state.feeder_count + i],
            )
            for i, (source, machine) in enumerate(zip(generators, machines, strict=True))
        ),
    )
