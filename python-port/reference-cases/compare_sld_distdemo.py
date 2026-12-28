"""Compare the distance relays of Elplek's own example ``distDemo.sld`` with Elplek 0.995.

The diagram comes with Elplek (``elplek_0995.zip``): a 1000 V line with seven distance
relays, five "Mho" and two polygonal ones, and the short circuit at its end. Elplek
0.9945 showed beside each relay the impedance of its first phase (or of ab), its angle
and the zone with its time, with the button "auto" and the initial state that it had
after "load flow did not converge". The values were read from the screen with three
digits and one decimal of a degree.

zm3 measures the current of the load Ld2 alone, about 8 mA beside the fault's kA. Elplek
shows 7.46E4 ohm at 36.8 degrees after a three-phase fault and 7.47E4 ohm after a
line-to-line one; the port gives 74627 ohm at 36.87 degrees after both. Its current is the
feeder's 39.24 A less TL2's 39.23 A, and Elplek takes TL2's from its voltages in 32 bits,
in steps of 0.02 mA or 0.3 % of 8 mA. zm3 of the dynamic faults is compared within 0.2 % and
0.1 degree.
"""

from __future__ import annotations

from cmath import phase
from math import degrees, floor, log10
from pathlib import Path
from zipfile import ZipFile

from elplek import sld_distance_relays, solve_sld_dynamic_fault, solve_sld_iec_fault
from elplek.sld import SldDiagram, parse_sld

ARCHIVE = Path(__file__).resolve().parents[2] / "elplek_0995.zip"
NEARLY_NO_CURRENT = "zm3"

# label: |Z| in ohm, angle in degrees, zone and its time, or None outside the zones
_THREE_PHASE = {
    "zm1": (14.6, 47.3, None),
    "zm3": (7.46e4, 36.8, None),
    "pd2": (7.75, 59.9, None),
    "zm6": (2.55, 42.1, (4, 1.0)),
    "zm7": (2.55, 42.1, (2, 2.0)),
    "zm4": (1.28, 38.7, (1, 0.3)),
    "zm5": (1.28, -141.3, (1, 0.0)),
}
READINGS = {
    ("dynamic", "three_phase"): _THREE_PHASE,
    ("dynamic", "line_to_line_ab"): {**_THREE_PHASE, "zm3": (7.47e4, 36.8, None)},
    ("dynamic", "single_line_to_ground"): {
        "zm1": (8.01, 47.7, None),
        "zm3": (7.44e4, 36.9, None),
        "pd2": (4.10, 58.6, (1, 0.0)),
        "zm6": (1.48, 22.6, None),
        "zm7": (1.36, 42.6, (1, 0.0)),
        "zm4": (0.427, 38.7, (2, 0.2)),
        "zm5": (0.640, -141.3, (1, 0.0)),
    },
    ("iec", "three_phase"): {
        "zm1": (14.7, 47.2, None),
        "zm3": (1e6, 0.0, None),  # no current
        "pd2": (7.89, 59.5, None),
        "zm6": (2.69, 42.0, (4, 1.0)),
        "zm7": (2.69, 42.0, (2, 2.0)),
        "zm4": (1.28, 38.7, (1, 0.3)),
        "zm5": (1.28, -141.3, (1, 0.0)),
    },
    ("iec", "single_line_to_ground"): {
        "zm1": (6.77, 46.4, None),
        "zm3": (1e6, 0.0, None),
        "pd2": (3.52, 55.4, (1, 0.0)),
        "zm6": (1.48, 17.0, None),
        "zm7": (1.35, 42.0, (1, 0.0)),
        "zm4": (0.427, 38.7, (2, 0.2)),
        "zm5": (0.640, -141.3, (1, 0.0)),
    },
}


def diagram() -> SldDiagram:
    with ZipFile(ARCHIVE) as archive:
        return parse_sld(archive.read("ELPLEK/distDemo.sld").decode("latin-1"))


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value: half a unit of the last digit shown; a zone or a
    time that differs has an infinite error."""
    network = diagram()
    errors = {}
    for (calculation, fault_type), readings in READINGS.items():
        solve = solve_sld_dynamic_fault if calculation == "dynamic" else solve_sld_iec_fault
        relays = {relay.relay: relay.shown for relay in sld_distance_relays(
            solve(network, fault_type))}  # fmt: skip
        for label, (magnitude, angle, zone) in readings.items():
            shown = relays[label]
            impedance = shown.impedances[0]
            key = f"{calculation}, {fault_type}, {label}"
            limit, angle_limit = 10 ** (floor(log10(magnitude)) - 2) / 2, 0.05
            if label == NEARLY_NO_CURRENT and calculation == "dynamic":
                limit, angle_limit = 0.002 * magnitude, 0.1
            errors[f"{key}, |Z|"] = abs(abs(impedance) - magnitude), limit
            errors[f"{key}, angle"] = abs(degrees(phase(impedance)) - angle), angle_limit
            found = None if shown.zone is None else (shown.zone, shown.time_s)
            errors[f"{key}, zone"] = (0.0 if found == zone else float("inf")), 0.0
    return errors


def main() -> None:
    errors = compare()
    for name, (error, limit) in errors.items():
        if limit:
            print(f"{name}: error {error:.4g} (limit {limit:.4g})")
    failed = [name for name, (error, limit) in errors.items() if not error <= limit]
    assert not failed, failed
    print(f"{len(errors)} values of 7 relays in {len(READINGS)} calculations agree")


if __name__ == "__main__":
    main()
