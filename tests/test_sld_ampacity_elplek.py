"""The ampacity limits A1 to A4 that Elplek shows at ten components, in five calculations.

ampacity_limits.sld was written by the port: a line, a transformer of each connection, one
with its first terminal at the load, a three-winding transformer, a generator and a capacitor,
some of them parallel. Each limit is 0.3 % above or below the current of one of four
calculations. At DD the limits are not in rising order, YD has no A4, and A1 of T2 is negative.
The port's limits were written down first; then Elplek 0.9945 was read, in its diagram.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from elplek.gui.study import Study, run_study
from elplek.sld import read_sld

SLD = Path(__file__).parents[1] / "python-port/reference-cases/sld/ampacity_limits.sld"
LABELS = ("T1", "T2", "YY", "YD", "DY", "DD", "DU", "W3", "G", "C")
ELPLEK = {  # 0: Elplek shows nothing
    "load flow": (Study("load-flow"), (3, 4, 3, 3, 3, 4, 3, 4, 1, 3)),
    "output voltages": (
        Study("load-flow", output_voltages=True),
        (3, 3, 2, 3, 2, 3, 3, 3, 0, 3),
    ),
    "Yv=i": (Study("initial-state"), (2, 0, 2, 1, 2, 1, 3, 1, 1, 0)),
    "one open line": (Study("open-line", open_phases=1), (2, 3, 2, 3, 2, 3, 1, 3, 3, 2)),
    "two open lines": (Study("open-line", open_phases=2), (1, 0, 1, 0, 1, 0, 1, 0, 3, 3)),
}


@pytest.mark.parametrize("calculation", ELPLEK)
def test_the_limits_are_those_of_elplek(calculation: str) -> None:
    study, shown = ELPLEK[calculation]
    diagram = read_sld(SLD)
    pieces = run_study(diagram, study).frames[0].pieces
    found = dict.fromkeys(LABELS, 0)
    for place, parts in pieces.items():
        if "I > A" in parts[-1][0]:
            found[diagram.components[place].label] = int(parts[-1][0][-1])
    assert found == dict(zip(LABELS, shown, strict=True))
