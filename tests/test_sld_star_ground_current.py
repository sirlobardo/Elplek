"""A "Ground current trafo" at the earthing of a terminating star.

star_ground_current.sld is iec_terminating_star.sld with CT36 replaced by a wire and the
ground current trafo gct3 and the sum current transformer ST5 of
generator_zero_sequence_zero.sld moved to the earthing of the star at Z1. The values are
those of Elplek 0.9945's report (View > Report, "Ap", "abc", "Ik''") after a line-to-earth
fault, dynamic and IEC 60909; for a sum current transformer it shows the sum of the three
phases.
"""

from __future__ import annotations

import warnings
from pathlib import Path

from elplek.sld import read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
SLD = CASES / "sld" / "star_ground_current.sld"


def _shown(name: str) -> dict[str, complex]:
    """The phase a currents of Elplek's report, and the sums of the sum transformers."""
    lines = (CASES / "exports" / name).read_text(encoding="utf-8").splitlines()
    found = {}
    for line in lines:
        words = line.split()
        if len(words) == 3 and words[0][:2] in ("CT", "ST"):
            found[words[0]] = complex(float(words[1]), float(words[2]))
        elif len(words) == 2 and words[0] != "Real(Ia)":
            found["fault"] = complex(float(words[0]), float(words[1]))
    return found


def _within_the_display(port: complex, shown: complex) -> bool:
    """Four or five significant digits of each part, as the report shows them."""
    return all(abs(p - s) <= max(abs(s) * 5e-4, 0.051)
               for p, s in ((port.real, shown.real), (port.imag, shown.imag)))  # fmt: skip


def test_the_dynamic_fault_gives_the_stars_current() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fault = solve_sld_dynamic_fault(read_sld(SLD), "single_line_to_ground", times=[0.0])
    shown = _shown("star_ground_current_report.txt")
    assert sorted(shown) == ["CT37", "ST5", "fault"]
    assert _within_the_display(fault.fault_currents[0][0], shown["fault"])
    assert _within_the_display(fault.currents("CT37", 0)[0][0], shown["CT37"])
    # 3I0 of the star, which is only a small part of the fault's
    assert _within_the_display(sum(fault.currents("ST5", 0)[0]), shown["ST5"])


def test_the_iec_60909_fault_leaves_the_star_out() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fault = solve_sld_iec_fault(read_sld(SLD), "single_line_to_ground")
    shown = _shown("star_ground_current_iec_report.txt")
    assert _within_the_display(fault["CT37"][0][0], shown["CT37"])
    assert shown["ST5"] == 0
    assert fault["ST5"][0] == (0, 0, 0)
