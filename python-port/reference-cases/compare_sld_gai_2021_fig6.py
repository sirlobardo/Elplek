"""Compare a published Elplek calculation: fig. 6 of Gai, Bodunov and Zhiltsov (2021).

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_gai_2021_fig6.py

O. Gai, V. Bodunov and A. Zhiltsov, "Features of asymmetric short circuit currents
calculation in the Elplek software product", Energetika i avtomatika No. 4 (2021),
DOI 10.31548/energiya2021.04.113. A 158 kV feeder supplies two lines of 47 km
(r = 0.118, x = 0.42, r0 = 0.268, x0 = 1.47 ohm/km), each ending at a three-winding
transformer of 63 MVA, Y-Y-D, with uk 10.5 % (1-2), 18 % (1-3) and 6 % (2-3) and
285 kW of losses, which the article splits as 0.896 ohm at 158 kV in each winding.
A line-to-earth fault is at the 158 kV terminal of T3. Fig. 6 shows Elplek's result box,
654.7 - j3427.4 A with a feeder of j1 ohm in the three sequences, and 694.9 - j3522.2 A
with a feeder without impedance.

The article gives no secondary voltages; `sld/gai_2021_fig6.sld` takes 38.5 and 11 kV.
Elplek wants R2 and R3 of a three-winding transformer in ohm at the voltage of their own
winding, so the file has 0.896 ohm referred to them. The feeder has j1 ohm. Elplek 0.995
opened the file and gave 3489.1 A at -79.2 degrees in its report. With the feeder's
impedances set to 0 on the screen, it gave 3589.8 A at -78.8 degrees. A feeder without
impedance is a voltage source, as in `Feedmat`, with 0.0001 ohm in the zero sequence.

The limits for Elplek 0.995 are half a unit of the last digit written and 0.1 degrees. The
published values came from another version and inputs the article does not all give: they
lie 0.27 and 0.29 A from Elplek 0.995's sizes. They are compared within 0.05 %.
"""

from __future__ import annotations

import sys
from cmath import phase
from dataclasses import replace
from math import degrees
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_iec60909_fault import _changed  # noqa: E402
from elplek.sld import SldDiagram, read_sld  # noqa: E402
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault  # noqa: E402

HERE = Path(__file__).resolve().parent
DIAGRAM = HERE / "sld" / "gai_2021_fig6.sld"
PUBLISHED_LIMIT = 5e-4  # of the current

# feeder: Elplek 0.995's size as written and angle in degrees, and the published box
READINGS = {
    "j1 ohm": (("3489.1", -79.2), complex(654.7, -3427.4)),
    "without impedance": (("3589.8", -78.8), complex(694.9, -3522.2)),
}


def without_impedance(diagram: SldDiagram) -> SldDiagram:
    """The feeder with R and X set to 0 in the three sequences, as on Elplek's screen."""
    zero = dict.fromkeys(("R1", "X1", "R0", "X0", "R2", "X2"), 0)
    components = tuple(
        _changed(c, **zero) if c.kind == "Feeder" else c for c in diagram.components
    )
    return replace(diagram, components=components)


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value."""
    diagram = read_sld(DIAGRAM)
    errors = {}
    for name, ((written, angle), published) in READINGS.items():
        network = diagram if name == "j1 ohm" else without_impedance(diagram)
        fault = solve_sld_dynamic_fault(network, "single_line_to_ground", times=[0])
        current = fault.fault_currents[0][0]
        decimals = len(written.partition(".")[2])
        difference = (degrees(phase(current)) - angle + 180) % 360 - 180
        errors[f"{name}, Elplek 0.995"] = abs(abs(current) - float(written)), 0.5 * 10.0**-decimals
        errors[f"{name}, Elplek 0.995, angle"] = abs(difference), 0.1
        errors[f"{name}, published"] = abs(current - published), PUBLISHED_LIMIT * abs(published)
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
