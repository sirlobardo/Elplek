"""Elplek's IEC 60909 faults at all buses, its menu item "Short Circuit all buses".

`solve_sld_iec_all_buses` ports the IEC method of ``TAllShortForm`` (``allshort.pas``):
``SolveNet`` with ``appl_op = 14`` for the three-phase fault (``elplex.pas``) and
``AsymmFaults`` for the others. The network is built once, that of an IEC 60909 fault
(`sld_iec60909`), and a test current of 1000 A at each place in turn gives the
sequence impedances Z1, Z2 and Z0 there. With the fault impedance Zf of the dialog and
E = c Un / sqrt(3) of that place (``VoltageFactor``):

* three-phase: E / (Z1 + Zf) in each phase;
* line-to-line, phases a and b: sqrt(3) E / (Z1 + Z2 + Zf);
* line-to-earth, phase a: 3 E / (Z1 + Z2 + Z0 + 3 Zf);
* line-line-earth, phases a and b, with Zf in the path to earth.

Elplek keeps only the sizes of these currents, and so does the port. The places are the
buses, the voltmeters or both, as chosen in the dialog, and always the short circuits in
use. Elplek neglects those short circuits in the network.

The correction factors of a power station are those of ``FindPowerStations``, which runs
once: a fault is between the generators and the unit transformer only if a short
circuit drawn in the diagram is at the generators' bus, and then for every place.
"""

from __future__ import annotations

from cmath import exp, pi
from dataclasses import dataclass
from math import sqrt

from .elplek_iec60909 import _equipment, iec_voltage_factor
from .sld import SldDiagram, SldError
from .sld_iec60909 import sld_iec_network

_A = exp(2j * pi / 3)
_INJECTED = 1000.0
_FAULTS = (
    "three_phase",
    "line_to_line_ab",
    "single_line_to_ground",
    "double_line_to_ground_ab",
)
_SEQUENCES = {
    "three_phase": ("positive",),
    "line_to_line_ab": ("positive", "negative"),
    "single_line_to_ground": ("positive", "negative", "zero"),
    "double_line_to_ground_ab": ("positive", "negative", "zero"),
}
_PLACES = {"buses": ("bus",), "voltmeters": ("Voltmeter",), "both": ("bus", "Voltmeter")}


@dataclass(frozen=True)
class SldAllBusesFault:
    """The sizes of the phase currents in amperes, by the places of the components in
    ``diagram.components``."""

    diagram: SldDiagram
    fault_type: str
    fault_impedance: complex
    currents: dict[int, tuple[float, float, float]]

    def __getitem__(self, label: str) -> tuple[float, float, float]:
        """The currents at the component with this label."""
        component = self.diagram.find(label)
        return next(
            values
            for place, values in self.currents.items()
            if self.diagram.components[place] is component
        )


def _changes(currents: tuple[complex, complex, complex], z1: complex, z2: complex, z0: complex):
    """Phase voltage changes for phase currents injected at the fault (V = Z I)."""
    a, b, c = currents
    positive = z1 * (a + _A * b + _A**2 * c) / 3
    negative = z2 * (a + _A**2 * b + _A * c) / 3
    zero = z0 * (a + b + c) / 3
    return (
        positive + negative + zero,
        _A**2 * positive + _A * negative + zero,
        _A * positive + _A**2 * negative + zero,
    )


def _fault(
    fault_type: str, voltage: float, z1: complex, z2: complex, z0: complex, zf: complex
) -> tuple[float, float, float]:
    """``AsymmFaults`` and ``SolveNet`` for one place; ``voltage`` is c Un / sqrt(3)."""
    if fault_type == "three_phase":
        size = abs(voltage / (z1 + zf))
        return size, size, size
    if fault_type == "line_to_line_ab":
        drop_a, drop_b, _ = _changes((_INJECTED, -_INJECTED, 0), z1, z2, z0)
        factor = (drop_a - drop_b) / -_INJECTED
        current = complex(1.5 * voltage, 0.5 * sqrt(3) * voltage) / (zf - factor)
        return abs(current), abs(current), 0.0
    if fault_type == "single_line_to_ground":
        drop_a, _, _ = _changes((-_INJECTED, 0, 0), z1, z2, z0)
        current = -voltage / (drop_a / -_INJECTED + zf)
        return abs(current), 0.0, 0.0
    first = _changes((-_INJECTED, 0, 0), z1, z2, z0)
    second = _changes((_INJECTED, -_INJECTED, 0), z1, z2, z0)
    aa = first[0] / -_INJECTED + zf
    ba = first[1] / -_INJECTED + zf
    ab = second[0] / -_INJECTED
    bb = second[1] / -_INJECTED
    va = complex(-voltage, 0)
    vb = complex(0.5 * voltage, sqrt(3) * 0.5 * voltage)
    determinant = aa * bb - ba * ab
    if abs(determinant) <= 1e-5:
        return 0.0, 0.0, 0.0
    in_b = (aa * vb - ba * va) / determinant
    in_a = (bb * va - ab * vb) / determinant - in_b
    return abs(in_a), abs(in_b), 0.0


def solve_sld_iec_all_buses(
    diagram: SldDiagram,
    fault_type: str = "three_phase",
    *,
    fault_impedance: complex = 0j,
    places: str = "buses",
    impedance_correction: bool = True,
    ideal_transformers: bool = False,
) -> SldAllBusesFault:
    """Calculate an IEC 60909 fault at every bus of a diagram, one after another.

    ``fault_type`` is ``three_phase``, ``line_to_line_ab``, ``single_line_to_ground`` or
    ``double_line_to_ground_ab``; Elplek's choice "all" is each of them in turn.
    ``places`` is ``buses``, ``voltmeters`` or ``both``. The other arguments are those of
    `solve_sld_iec_fault`.
    """
    if fault_type not in _FAULTS:
        raise ValueError(f"fault_type must be one of {', '.join(_FAULTS)}")
    if places not in _PLACES:
        raise ValueError(f"places must be one of {', '.join(_PLACES)}")
    kinds = (*_PLACES[places], "Short Circuit")
    components = diagram.components
    found = [i for i, c in enumerate(components) if c.in_use and c.kind in kinds]
    if not found:
        raise SldError("the diagram has no place for a fault")
    drawn = [i for i in found if components[i].kind == "Short Circuit"]
    station_fault, at_auxiliary = None, False
    if drawn:
        first = sld_iec_network(diagram, fault_at=drawn[0])
        station_fault, at_auxiliary = first.fault_bus_id, first.fault_at_auxiliary
    currents: dict[int, tuple[float, float, float]] = {}
    equipment = None
    for place in found:
        data = sld_iec_network(diagram, fault_at=place)
        if equipment is None:
            arguments = data._arguments()
            for name in ("fault_bus_id", "system_voltage", "fault_at_auxiliary"):
                del arguments[name]
            equipment = _equipment(**arguments, ideal_transformers=ideal_transformers)
            if impedance_correction:
                equipment = equipment.corrected(station_fault, at_auxiliary)
        bus = data.fault_bus_id
        if any(
            place == bus and impedance == 0
            for place, impedance in equipment.source_impedances("positive", False)
        ):
            raise SldError(
                f"{components[place].kind} {components[place].label} is at a feeder without "
                "impedance: its current has no limit"
            )
        impedances = [0j, 0j, 0j]
        for position, sequence in enumerate(_SEQUENCES[fault_type]):
            transfer, index, _, _ = equipment.transfer(bus, sequence)
            impedances[position] = complex(transfer[index[bus]])
        voltage = iec_voltage_factor(data.system_voltage) * data.system_voltage / sqrt(3)
        currents[place] = _fault(fault_type, voltage, *impedances, fault_impedance)
    return SldAllBusesFault(diagram, fault_type, fault_impedance, currents)
