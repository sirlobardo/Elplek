"""IEC 60909 faults with a 1:1 ideal transformer on a power station's bus, with Elplek.

iec_ideal_transformer_ends_station.sld is iec_synchronous_motor_ends_station.sld with, in
place of the motor, the component "Ideal 1:1 YD transformer" ("+30?" = 5) and a generator of
40 MVA behind it on a bus BC. The port wrote it, and Elplek 0.9945 opened it and calculated,
with the button "IEC 60909", six faults with the button "ideal transformer" up and four with
it down; the short circuit was dragged on the screen and the file was not saved.

The component is not a transformer to ``FindPowerStations``: it ends station B, and GB1 and TB
have Kg and KT of their own. Were it not counted, CTB's current would change by 216 A in the
three-phase fault on the 110 kV bus. Station A keeps KS, also with the button down.

`exports/iec_ideal_transformer_ends_station_reports.txt` has Elplek's reports, copied from its
report window. The port's values for nine faults were written down before they were read. They
agree within half a unit of the last digit shown and 5.4e-5 of the largest current in the row
(at most 1.5 A, in a current of 97 kA); the limit is that of iec_synchronous_motor_ends_station.sld.

The tenth, a line-to-earth fault on the 110 kV bus with the button down, was read without a
prediction because the port refuses it: two ideal wyes, both solidly earthed, are in parallel
there, and nothing says how they share the zero-sequence current. Elplek gives all of it to
TA. The port reproduces Elplek's report when TB's neutral has a resistance.
"""

from __future__ import annotations

import dataclasses
import re
import warnings
from pathlib import Path

import pytest

from elplek import elplek_iec60909
from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_ideal_transformer_ends_station.sld"
REPORTS = CASES / "exports" / "iec_ideal_transformer_ends_station_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "single_line_to_ground": "single_line_to_ground",
    "line_to_line": "line_to_line_ab",
}
CURRENT_TRANSFORMERS = ("CTA", "CTB", "CTC")
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")
RELATIVE = 1e-4
UNDETERMINED = ("B3", "single_line_to_ground", "down")


def _reports() -> dict[tuple[str, str, str], str]:
    # Git may check the file out with CRLF
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== fault on (\w+): (\w+), button (\w+)\n", text, flags=re.MULTILINE)
    return {tuple(parts[n : n + 3]): parts[n + 3] for n in range(1, len(parts), 4)}


REPORTED = _reports()
PREDICTED = sorted(set(REPORTED) - {UNDETERMINED})


def _rows(report: str) -> dict[str, list[str]]:
    """The six numbers of the fault current and of each current transformer."""
    lines = report.splitlines()
    first = next(n for n, line in enumerate(lines) if "of the short circuit(s)" in line)
    rows = {"fault": lines[first + 2].split()}
    for line in lines:
        words = line.split()
        if len(words) == 8 and words[0] in CURRENT_TRANSFORMERS:
            rows[words[0]] = words[1:7]
    return rows


def _half_unit(shown: str) -> float:
    match = NUMBER.match(shown)
    assert match, shown
    return 10.0 ** (int(match.group(3) or 0) - len(match.group(2) or "")) / 2


def _shown(report: str, label: str) -> str:
    return re.search(rf"{label} =\s*(\S+)", report).group(1)


def _fault(diagram, key):
    bus, name, button = key
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return solve_sld_iec_fault(
            diagram, FAULT_TYPES[name], fault_at=bus, ideal_transformers=button == "down"
        )


def _peak_agrees(value: float, shown: str) -> bool:
    return abs(value - float(shown)) <= _half_unit(shown) + RELATIVE * value


@pytest.fixture(scope="module")
def diagram():
    return read_sld(DIAGRAM)


def test_the_reports_are_those_expected():
    assert sorted(REPORTED) == sorted(
        [
            ("B3", "three_phase", "up"),
            ("B3", "single_line_to_ground", "up"),
            ("BB", "three_phase", "up"),
            ("BB", "single_line_to_ground", "up"),
            ("BC", "three_phase", "up"),
            ("BC", "line_to_line", "up"),
            ("BB", "three_phase", "down"),
            ("BA", "line_to_line", "down"),
            ("B3", "three_phase", "down"),
            ("B3", "single_line_to_ground", "down"),
        ]
    )


def _assert_agrees(fault, report):
    solution = fault.solution
    mine = {"fault": solution.fault.phase_currents}
    mine.update({label: fault[label][0] for label in CURRENT_TRANSFORMERS})
    rows = _rows(report)
    assert sorted(rows) == sorted(mine)
    for label, shown in rows.items():
        largest = max(abs(current) for current in mine[label])
        parts = [part for current in mine[label] for part in (current.real, current.imag)]
        for part, digits in zip(parts, shown, strict=True):
            limit = _half_unit(digits) + RELATIVE * largest
            assert abs(part - float(digits)) <= limit, (label, part, digits)
    assert _peak_agrees(solution.peak_current, _shown(report, "Ip"))
    assert _peak_agrees(solution.breaking_current, _shown(report, "Ib"))


@pytest.mark.parametrize("key", PREDICTED, ids=lambda key: " ".join(key))
def test_a_fault_reproduces_elplek(diagram, key):
    _assert_agrees(_fault(diagram, key), REPORTED[key])


def test_parallel_ideal_wyes_without_neutral_impedance_are_refused(diagram):
    with pytest.raises(ValueError, match="Singular zero-sequence network"):
        _fault(diagram, UNDETERMINED)


def test_elplek_gives_the_zero_sequence_current_to_one_of_the_ideal_wyes(diagram):
    tb = diagram.find("TB")
    values = list(tb.parameters)
    values[SLD_PARAMETERS[tb.kind][0].index("Rg1")] = 1.0
    changed = dataclasses.replace(tb, parameters=tuple(values))
    components = tuple(changed if item is tb else item for item in diagram.components)
    fault = _fault(dataclasses.replace(diagram, components=components), UNDETERMINED)
    _assert_agrees(fault, REPORTED[UNDETERMINED])


# With the button down a fault on a generator's bus does not tell: only KT would change there,
# and TB has no impedance to correct.
@pytest.mark.parametrize(
    "key",
    [key for key in PREDICTED if key[0] == "B3" or key[2] == "up"],
    ids=lambda key: " ".join(key),
)
def test_a_station_kept_despite_the_ideal_transformer_fails(diagram, monkeypatch, key):
    stations = elplek_iec60909._Equipment.power_stations
    monkeypatch.setattr(
        elplek_iec60909._Equipment,
        "power_stations",
        lambda equipment: stations(dataclasses.replace(equipment, ideal_units=())),
    )
    with pytest.raises(AssertionError):
        _assert_agrees(_fault(diagram, key), REPORTED[key])
