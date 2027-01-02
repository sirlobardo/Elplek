"""Compare a published Elplek calculation: example 6 of Belyaeva's book.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_belyaeva_example6.py

E. N. Belyaeva, "Kak rasschitat' tok korotkogo zamykaniya" (1983), example 6 on pages 45 to
47: a 37 kV system with Ik = 9 kA, two 6.3 MVA transformers with uk = 7 % to 10.5 kV, the
cable Z4 (r = 0.225, x = 0.04 ohm), the aluminium line Z5 (r = 0.925, x = 1.12 ohm) to
substation B with a 630 kVA transformer (uk = 5.5 %), and the steel line Z7 (r = 9.3,
x = 2.7 ohm) to substation V with a 160 kVA transformer. The book finds 7550, 2670 and
530 A for three-phase faults at K-1 (10.5 kV of substation A), K-2 (substation B) and K-3
(substation V).

In April 2009 the page "Elplek" of the wiki relayprotection.pbworks.com showed this network
in Elplek and the currents of its result boxes: -j7540.2, 1650.9 - j2171.0 and
484.0 - j203.1 A. The last two are those of the network with r and x of Z5 exchanged
(r = 1.12, x = 0.925 ohm): the impedances behind them are 1.345 + j1.769 and
10.645 + j4.469 ohm. `sld/belyaeva_example6.sld` is that network, with Z5 as in 2009, and
the 160 kVA transformer with uk = 4.5 %, which the book does not give and which changes
nothing here. Elplek 0.995 opened the file and calculated the three faults; the readings
are from its report.

The limits for Elplek 0.995 are half a unit of the last digit written and 0.1 degrees. The
2009 values came from an older version and from parameters typed by hand that the page does
not give (the feeder's value, the transformers' no-load currents), so they are compared
within 0.05 %.
"""

from __future__ import annotations

from cmath import phase
from dataclasses import replace
from math import degrees
from pathlib import Path

from elplek.sld import read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault

HERE = Path(__file__).resolve().parent
DIAGRAM = HERE / "sld" / "belyaeva_example6.sld"
PUBLISHED_LIMIT = 5e-4  # of the current

# fault: Elplek 0.995's size as written and angle, and the 2009 result box (real, imaginary)
READINGS: dict[str, tuple[tuple[str, float], complex]] = {
    "K-1": (("7540.6", -90.0), complex(0, -7540.2)),
    "K-2": (("2726.9", -52.7), complex(1650.9, -2171.0)),
    "K-3": (("524.68", -22.8), complex(484.0, -203.1)),
}


def _shorts(diagram):
    """The short circuits in the order of the file: K-1, K-2 and K-3."""
    return [i for i, c in enumerate(diagram.components) if c.kind == "Short Circuit"]


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value."""
    diagram = read_sld(DIAGRAM)
    places = _shorts(diagram)
    errors = {}
    for active, (name, ((written, angle), published)) in zip(
        places, READINGS.items(), strict=True
    ):
        components = list(diagram.components)
        for place in places:
            components[place] = replace(components[place], in_use=place == active)
        fault = solve_sld_dynamic_fault(
            replace(diagram, components=tuple(components)), "three_phase", times=[0]
        )
        current = fault.fault_currents[0][0]
        decimals = len(written.partition(".")[2])
        errors[f"{name}, Elplek 0.995"] = abs(abs(current) - float(written)), 0.5 * 10.0**-decimals
        difference = (degrees(phase(current)) - angle + 180) % 360 - 180
        errors[f"{name}, Elplek 0.995, angle"] = abs(difference), 0.1
        errors[f"{name}, 2009"] = abs(current - published), PUBLISHED_LIMIT * abs(published)
    return errors


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        unit = "degrees" if name.endswith("angle") else "A"
        print(f"{name}: error {error:.4g} {unit} (limit {allowed:.4g} {unit})")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed


if __name__ == "__main__":
    main()
