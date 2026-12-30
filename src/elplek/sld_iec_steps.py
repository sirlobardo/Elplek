"""The steps of Elplek's IEC 60909 calculation of a fault, to follow them by hand.

These are the values that `solve_sld_iec_fault` has on its way: the correction factors, the
corrected impedances, those of the network at the fault, the peak factor and what each machine
takes from the breaking current. The method is Elplek's, see `elplek.elplek_iec60909`, and not a
reading of the standard.

As in `elplek.sld_fault_steps`, a fault between two phases is between a and b, and its symmetrical
components are those of phase c.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from math import sqrt

from .elplek_iec60909 import (
    BreakingPart,
    ElplekIecFault,
    _breaking_parts,
    _Equipment,
    _equipment,
    iec_voltage_factor,
)
from .sld import SldDiagram
from .sld_fault_steps import _A, FAULTS, Three, _between, _currents, _inverse, _phases
from .sld_iec60909 import SldIecNetwork, solve_sld_iec_fault

_SEQUENCES = ("positive", "negative", "zero")
_SOURCES = ("feeders", "generators", "motors", "synchronous_motors")
_LEFT_OUT = ("autotransformers", "coupled_lines", "ideal_units")


@dataclass(frozen=True)
class IecFactor:
    """The correction factor of a component, by its ``place`` in the diagram.

    ``name`` tells the equation, in which ``c`` is the voltage factor, ``x`` the reactance per unit,
    ``sine`` that of the power factor and ``ratio`` one of voltages:

    * ``KG``: ratio * c / (1 + x * sine);
    * ``KT``: 0.95 * c / (1 + 0.6 * x), for the ``sides`` of a three-winding transformer;
    * ``KS``, of a power station: ratio**2 * c / (1 + x * sine), where x is the difference between
      the generator's and the transformer's;
    * ``KTA``, of a unit transformer with the fault at an auxiliary one: c / (1 - x * sine);
    * ``1``: a unit transformer with the fault at the generators has no correction.
    """

    place: int
    name: str
    value: float
    c: float | None = None
    x: float | None = None
    sine: float | None = None
    ratio: float | None = None
    sides: tuple[int, int] | None = None


@dataclass(frozen=True)
class IecImpedance:
    """The impedances in ohm of a component; ``given`` is Z1 without the correction factor.

    ``sides`` is as in `elplek.sld_fault_steps.ComponentImpedance`.
    """

    place: int
    sides: tuple[int, ...]
    given: complex
    positive: complex
    negative: complex
    zero: complex


@dataclass(frozen=True)
class SldIecFaultSteps:
    """The values of each step, in V, A and ohm, per phase.

    ``level`` is the system voltage Un of the faulted bus, ``c`` its voltage factor and ``voltage``
    that of the source at the fault, in the ``reference`` phase. ``impedances`` are Z1, Z2 and Z0
    at the fault and ``peak_impedance`` is Z1 in the network of 20 Hz. ``left_out`` are the places
    of components that are in the network but have no line in ``components``. ``breaking`` has the
    machines of a three-phase fault, with their places.
    """

    diagram: SldDiagram
    fault_type: str
    fault_place: int
    level: float
    c: float
    reference: str
    voltage: complex
    factors: tuple[IecFactor, ...]
    components: tuple[IecImpedance, ...]
    left_out: tuple[int, ...]
    impedances: Three
    peak_impedance: complex
    sequence_currents: Three
    phase_currents: Three
    breaking: tuple[tuple[int, BreakingPart], ...]
    solution: ElplekIecFault


def _factors(equipment: _Equipment, data: SldIecNetwork) -> Iterator[IecFactor]:
    places = data.places
    stations = equipment.power_stations()
    at_generator = any(item.bus_id == data.fault_bus_id for item in equipment.generators)
    units = {position: members for _, position, members in stations}
    unit_of = {i: position for _, position, members in stations for i in members}

    def station(place: int, transformer, members: list[int], value: float) -> IecFactor:
        generators = [equipment.generators[i] for i in members]
        first = generators[0]
        difference = first.per_unit_reactance / len(members) - transformer.per_unit_reactance
        c, sine = transformer.voltage_factor, first.reactive_factor
        x = abs(difference)
        return IecFactor(place, "KS", value, c, x, sine, sqrt(value * (1 + x * sine) / c))

    for i, (item, value) in enumerate(zip(equipment.generators, equipment.generator_factors)):
        place = places["generators"][i]
        if i in unit_of and not at_generator:
            position = unit_of[i]
            yield station(place, equipment.single_transformers[position], units[position], value)
            continue
        voltage = item.network_voltage
        yield IecFactor(place, "KG", value, iec_voltage_factor(voltage), item.per_unit_reactance,
                        item.reactive_factor, voltage / item.nominal_voltage)  # fmt: skip
    for i, item in enumerate(equipment.synchronous_motors):
        yield IecFactor(
            places["synchronous_motors"][i], "KG", equipment.synchronous_motor_factors[i],
            iec_voltage_factor(item.nominal_voltage),
            item.subtransient_reactance * item.nominal_power / item.nominal_voltage**2, 0.6,
            item.system_voltage / item.nominal_voltage,
        )  # fmt: skip
    for i, (item, value) in enumerate(zip(equipment.transformers, equipment.transformer_factors)):
        place, x = places["transformers"][i], item.per_unit_reactance
        if i not in units:
            yield IecFactor(place, "KT", value, item.voltage_factor, x)
        elif not at_generator:
            yield station(place, item, units[i], value)
        elif data.fault_at_auxiliary:
            sine = equipment.generators[units[i][0]].reactive_factor
            yield IecFactor(place, "KTA", value, item.voltage_factor, x, sine)
        else:
            yield IecFactor(place, "1", value)
    for i, item in enumerate(equipment.three_windings):
        voltage = min(item.primary_system_voltage or item.voltages[0], item.voltages[1])
        base = item.voltages[0] ** 2 / item.nominal_power
        for sides, x, value in zip(((1, 2), (1, 3), (2, 3)), item.reactances,
                                   equipment.three_winding_factors[i]):  # fmt: skip
            yield IecFactor(places["three_winding_transformers"][i], "KT", value,
                            iec_voltage_factor(voltage), x / base, sides=sides)  # fmt: skip


def _components(
    given: _Equipment, equipment: _Equipment, places: dict[str, tuple[int, ...]]
) -> Iterator[IecImpedance]:
    def ohm(value: complex | None) -> complex:
        return complex(float("inf")) if value is None else complex(value)

    # what the feeders have before their voltage factor
    own = [item.impedance for item in given.feeders]
    own += [value for _, value in given.source_impedances("positive", False)][len(own) :]
    found = [equipment.source_impedances(name, False) for name in _SEQUENCES]
    origin = [place for name in _SOURCES for place in places[name]]
    for i, place in enumerate(origin):
        yield IecImpedance(place, (), ohm(own[i]), *(ohm(values[i][1]) for values in found))
    units = [
        (place, item, before, after)
        for name, items, befores, afters in (
            ("transformers", equipment.transformers, given.transformer_factors,
             equipment.transformer_factors),
            ("three_winding_transformers", equipment.three_windings,
             given.three_winding_factors, equipment.three_winding_factors),
        )
        for place, item, before, after in zip(places[name], items, befores, afters)
    ]  # fmt: skip
    for place, item, before, after in units:
        matrices = [item.admittance("positive", before, False, False)]
        matrices += [item.admittance(name, after, False, False) for name in _SEQUENCES]
        size = len(matrices[0])
        for first in range(size):
            for second in range(size):
                if first != second:
                    values = [_between(matrix, first, second) for matrix in matrices]
                    yield IecImpedance(place, (first + 1, second + 1), *values)
    for place, item in zip(places["lines"], equipment.lines):
        series = complex(item.impedance)
        yield IecImpedance(place, (1, 2), series, series, series, complex(item.zero))
    for place, item in zip(places["impedances"], equipment.impedances):
        values = [_inverse(item.admittance(name)) for name in _SEQUENCES]
        sides = (1, 2) if item.from_bus and item.to_bus else ()
        yield IecImpedance(place, sides, values[0], *values)


def sld_iec_fault_steps(
    diagram: SldDiagram,
    fault_type: str = "three_phase",
    *,
    fault_at: str | None = None,
    impedance_correction: bool = True,
) -> SldIecFaultSteps:
    """The values of a fault, step by step. The arguments are as in `solve_sld_iec_fault`."""
    if fault_type not in FAULTS:
        raise ValueError(f"fault_type must be one of {', '.join(FAULTS)}")
    fault = solve_sld_iec_fault(
        diagram, fault_type, fault_at=fault_at, impedance_correction=impedance_correction
    )
    data = fault.data
    arguments = data._arguments()
    bus, level = arguments.pop("fault_bus_id"), arguments.pop("system_voltage")
    at_auxiliary = arguments.pop("fault_at_auxiliary")
    given = equipment = _equipment(**arguments)
    factors: tuple[IecFactor, ...] = ()
    if impedance_correction:
        equipment = given.corrected(bus, at_auxiliary)
        factors = tuple(_factors(equipment, data))

    def at_fault(sequence: str, peak: bool = False) -> complex:
        transfer, index, _, _ = equipment.transfer(bus, sequence, peak=peak)
        return complex(transfer[index[bus]])

    c = iec_voltage_factor(level)
    size = c * level / sqrt(3)
    reference = FAULTS[fault_type]
    voltage = size * (_A if reference == "c" else 1)
    z1, z2, z0 = (at_fault(name) for name in _SEQUENCES)
    currents = _currents(fault_type, voltage, z1, z2, z0)
    machines = [place for name in _SOURCES[1:] for place in data.places[name]]
    parts = ()
    if fault_type == "three_phase" and level:
        parts = tuple(zip(machines, _breaking_parts(equipment, bus, size)[1], strict=True))
    return SldIecFaultSteps(
        diagram, fault_type, data.places["fault"][0], level, c, reference, voltage, factors,
        tuple(sorted(_components(given, equipment, data.places),
                     key=lambda one: (one.place, one.sides))),
        tuple(sorted({place for name in _LEFT_OUT for place in data.places[name]})),
        (z1, z2, z0), at_fault("positive", True), currents, _phases(currents, reference),
        parts, fault.solution,
    )  # fmt: skip
