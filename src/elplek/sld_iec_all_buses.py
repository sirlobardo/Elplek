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

from dataclasses import dataclass
from math import sqrt

from .elplek_iec60909 import _equipment, iec_voltage_factor
from .sld import SldDiagram, SldError
from .sld_all_buses import FAULTS as _FAULTS
from .sld_all_buses import fault_currents, places_of_faults
from .sld_iec60909 import sld_iec_network

_SEQUENCES = {
    "three_phase": ("positive",),
    "line_to_line_ab": ("positive", "negative"),
    "single_line_to_ground": ("positive", "negative", "zero"),
    "double_line_to_ground_ab": ("positive", "negative", "zero"),
}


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


def _fault(
    fault_type: str, voltage: float, z1: complex, z2: complex, z0: complex, zf: complex
) -> tuple[float, float, float]:
    """``AsymmFaults`` and ``SolveNet`` for one place; ``voltage`` is c Un / sqrt(3)."""
    a, b, c = fault_currents(fault_type, voltage, z1, z2, z0, zf)
    return abs(a), abs(b), abs(c)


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
    components = diagram.components
    found = places_of_faults(diagram, places)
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
        if bus not in equipment.buses:
            raise SldError(f"nothing in use is connected to {components[place].label}")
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
