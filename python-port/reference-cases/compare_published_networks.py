"""Compare two networks of the literature, whose published results are not from Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_published_networks.py

`published/iec_tr_60909_4.sld` is the test network of IEC TR 60909-4 for programs that
calculate short circuits: 380, 110, 30 and 10 kV, two power stations, a generator, three
motors and four three-winding transformers. The technical report itself was not read. Data and
results are those of pandapower's test of its IEC 60909 calculation
(`pandapower/test/shortcircuit/test_iec60909_4.py`, University of Kassel and Fraunhofer IEE).

`published/wscc_9_bus.sld` is the network of nine buses in P. M. Anderson and A. A. Fouad,
"Power System Control and Stability": its load flow, with the data as in MATPOWER's
`case9.m` and the loads of the book. The voltages are those of the book's figure. Its
transformers are Y-D here, which turns the high-voltage side by 30 degrees; that is taken off.
They have a no-load current of 1.01 A, just above the least that Elplek takes (0.4 %); the book's
have none.

Neither diagram was opened in Elplek. Elplek's rules, which the port follows, are not those of
the standard in three places, which show here:

* Elplek relates all three reactances of a three-winding transformer to the primary power, and
  X23 to the voltage of side 1. The standard takes the rated power of each pair of windings. The
  tertiary of T3 and T4 has 50 of 350 MVA, and the current at B8 is 14 % larger.
* Elplek has one factor for power stations, KS. The standard has KSO for a transformer without an
  on-load tap changer, with the range pG of the generator's voltage. G2 has 7.5 %, and the
  current at HG2 is 3.4 % smaller.
* Elplek keeps the 50 Hz reactance of induction motors in the 20 Hz network of the peak current. Ip
  is 1.5 % smaller at B7, the bus of the motors, and 0.9 % larger at B6, a line away.

With the factors of the standard Ik'' agrees within 0.05 % at all ten buses, see
`tests/test_published_networks.py`.
"""

from __future__ import annotations

from cmath import phase
from math import degrees, sqrt
from pathlib import Path

from elplek.sld import SldDiagram, read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_load_flow import solve_sld_load_flow

PUBLISHED = Path(__file__).resolve().parent / "published"
IEC, NINE_BUSES = PUBLISHED / "iec_tr_60909_4.sld", PUBLISHED / "wscc_9_bus.sld"

BUSES = ("B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "HG1", "HG2")
# in kA; Ip is that of method c, Ib that at 0.1 s
INITIAL = (40.6447, 31.7831, 19.6730, 16.2277, 33.1894, 37.5629, 25.5895, 13.5778, 52.4438, 80.5720)
PEAK = (100.5677, 80.6079, 45.8111, 36.8427, 83.4033, 98.1434, 51.6899, 36.9227)
BREAKING = (40.645, 31.570, 19.388, 16.017, 32.795, 34.028, 23.212, 13.578, 42.3867, 68.4172)
LINE_TO_LINE = (35.1994, 27.5249, 17.0373, 14.0536, 28.7429, 32.5304, 22.1611, 11.7586, 45.4177,
                69.7774)  # fmt: skip
OTHER_RULES = {"B8": 0.14, "HG2": 0.035}  # see above
INITIAL_LIMIT, PEAK_LIMIT, BREAKING_LIMIT = 4e-3, 1.6e-2, 5e-3

# per unit, and degrees from B1
VOLTAGES = {
    "B1": (1.04, 0.0), "B2": (1.025, 9.3), "B3": (1.025, 4.7), "B4": (1.026, -2.2),
    "B5": (0.996, -4.0), "B6": (1.013, -3.7), "B7": (1.026, 3.7), "B8": (1.016, 0.7),
    "B9": (1.032, 2.0),
}  # fmt: skip
RATED = {"B1": 16.5e3, "B2": 18e3, "B3": 13.8e3}


def currents(diagram: SldDiagram, bus: str) -> tuple[float, float, float, float]:
    """Ik'', Ip and Ib of a three-phase fault and Ik'' between two lines, in kA."""
    three = solve_sld_iec_fault(diagram, "three_phase", fault_at=bus).solution
    two = solve_sld_iec_fault(diagram, "line_to_line_ab", fault_at=bus).solution
    values = (
        max(map(abs, three.fault.phase_currents)), three.peak_current, three.breaking_current,
        max(map(abs, two.fault.phase_currents)),
    )  # fmt: skip
    return tuple(value / 1000 for value in values)


def compare_iec() -> dict[str, tuple[float, float]]:
    """Relative error and limit of every current."""
    diagram, errors = read_sld(IEC), {}
    for place, bus in enumerate(BUSES):
        initial, peak, breaking, two = currents(diagram, bus)
        other = OTHER_RULES.get(bus, 0)
        errors[f"{bus}, Ik''"] = abs(initial / INITIAL[place] - 1), other or INITIAL_LIMIT
        errors[f"{bus}, Ik'' of two lines"] = (
            abs(two / LINE_TO_LINE[place] - 1), other or INITIAL_LIMIT
        )  # fmt: skip
        errors[f"{bus}, Ib"] = abs(breaking / BREAKING[place] - 1), other or BREAKING_LIMIT
        if place < len(PEAK):
            errors[f"{bus}, Ip"] = abs(peak / PEAK[place] - 1), other or PEAK_LIMIT
    return errors


def compare_load_flow() -> dict[str, tuple[float, float]]:
    """Error and limit of every voltage: one unit of the last digit that is published for its
    size, because of the no-load currents, and half a unit for its angle."""
    diagram, errors = read_sld(NINE_BUSES), {}
    result = solve_sld_load_flow(diagram)
    voltages = {
        component.label: result.load_flow.bus_voltages[result.data.nodes[place][0]]
        for place, component in enumerate(diagram.components) if component.kind == "bus"
    }  # fmt: skip
    for bus, (size, angle) in VOLTAGES.items():
        turned = degrees(phase(voltages[bus] / voltages["B1"])) - (0 if bus in RATED else 30)
        errors[f"{bus}, voltage"] = (
            abs(abs(voltages[bus]) * sqrt(3) / RATED.get(bus, 230e3) - size), 1e-3
        )  # fmt: skip
        errors[f"{bus}, angle"] = abs(turned - angle), 0.0501
    return errors


def main() -> None:
    errors = compare_iec() | compare_load_flow()
    for name, (error, allowed) in errors.items():
        print(f"{name}: error {error:.3g} (limit {allowed:.3g})")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed


if __name__ == "__main__":
    main()
