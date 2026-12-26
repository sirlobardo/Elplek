"""Distance relays beside open breakers, against Elplek 0.9945.

In distance_open_breakers.sld the relays ZB2 and ZM2 are at a bus without supply, behind the
open breaker Q2. The relay ZB1 has supply. The Y-Y transformer T3 ends at the open breaker Q3
beside the Y-D transformer TU, and comes before it in the file: Elplek takes the voltage and
the phase before an IEC 60909 fault at ZB1 from T3, through the open breaker.

`exports/distance_open_breakers_reports.txt` has the reports of the four IEC 60909 faults and
the four dynamic ones, at their first instant. The values that the port gives for the
impedances shown on the screen were written down before Elplek was read. The last four reports
are of dynamic faults at D2, the bus without supply, after moving the fault symbol there.
"""

from __future__ import annotations

import re
import sys
from cmath import phase
from dataclasses import replace
from math import degrees
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_distance_relays import _clocks, sld_distance_relays
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(CASES))
from compare_sld_iec60909_fault import _changed, _drawn  # noqa: E402

FAULTS = (
    "three_phase",
    "line_to_line_ab",
    "single_line_to_ground",
    "double_line_to_ground_ab",
)
SOLVE = {"iec": solve_sld_iec_fault, "dynamic": solve_sld_dynamic_fault}
UNKNOWN = "--?--"
RELATIVE = 5e-5  # two IEC values differ by 4e-5 and 1.2e-5 beyond half a unit


def _reports() -> dict[str, str]:
    # Git may check the file out with CRLF
    path = CASES / "exports" / "distance_open_breakers_reports.txt"
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (.+)\n", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


REPORTED = _reports()


@pytest.fixture(scope="module")
def diagram():
    return read_sld(CASES / "sld" / "distance_open_breakers.sld")


def _half_unit(shown: str) -> float:
    decimals = len(shown.partition(".")[2]) if "E" not in shown else 0
    return 0.5 * 10.0**-decimals


def _assert_shown(measured, words):
    """``words``: three magnitudes and angles, the zone and its time."""
    for value, size, angle in zip(measured.impedances, words[0:6:2], words[1:6:2], strict=True):
        if size == UNKNOWN:
            assert value is None
            continue
        limit = _half_unit(size) + RELATIVE * abs(value)
        assert abs(value) == pytest.approx(float(size), abs=limit)
        assert degrees(phase(value)) == pytest.approx(float(angle), abs=0.0501)
    if words[6:] in ([], ["------"]):
        assert (measured.zone, measured.time_s) == (None, None)
    else:
        assert measured.zone == int(words[6][0])
        assert measured.time_s == pytest.approx(float(words[7].rstrip("s")))


def _assert_relays_shown(result, report):
    relays = {relay.relay: relay for relay in sld_distance_relays(result)}
    ground, between = report.split("impedance of distance relays")[1:]
    for name, text in (("ground", ground), ("phase", between)):
        rows = [line.split() for line in text.splitlines() if line.startswith("Z")]
        assert [row[0] for row in rows] == list(relays) == ["ZB2", "ZM2", "ZB1"]
        for row in rows:
            _assert_shown(getattr(relays[row[0]], name), row[2:])  # row[1] is the direction


@pytest.mark.parametrize("fault_type", FAULTS)
@pytest.mark.parametrize("method", SOLVE)
def test_the_relays_show_what_elplek_shows(diagram, method, fault_type):
    result = SOLVE[method](diagram, fault_type)
    _assert_relays_shown(result, REPORTED[f"{method} {fault_type}"])


@pytest.mark.parametrize("fault_type", FAULTS)
def test_a_dynamic_fault_at_a_bus_without_supply(diagram, fault_type):
    """It has no current, and the rest of the network stays as it was before the fault."""
    fault = next(c for c in diagram.components if c.kind == "Short Circuit")
    moved = replace(fault, left=fault.left + 240, top=fault.top + 192)  # from B3 to D2
    components = tuple(moved if c is fault else c for c in diagram.components)
    result = solve_sld_dynamic_fault(replace(diagram, components=components), fault_type)
    assert max(abs(i) for row in result.fault_currents for i in row) < 1e-6
    report = REPORTED[f"dynamic D2 {fault_type}"]
    rows = [line.split() for line in report.splitlines() if re.match(r"C[TBLM]", line)]
    currents = {row[0]: row[1:] for row in rows if len(row) == 7}
    assert list(currents) == ["CT", "CB1", "CL1", "CM1", "CB2", "CL2", "CM2"]
    for label, words in currents.items():
        shown = [complex(float(a), float(b)) for a, b in zip(words[::2], words[1::2], strict=True)]
        assert list(result.currents(label)[0]) == pytest.approx(shown, rel=5e-4, abs=1e-6)
    _assert_relays_shown(result, report)


def test_the_order_of_the_file_chooses_the_transformer(diagram):
    """With T3 at the end, TU gives the phase at ZB1: 30 degrees less in this fault."""
    first, *others = diagram.components
    assert first.label == "T3"
    moved = replace(diagram, components=(*others, first))
    before, after = (
        sld_distance_relays(solve_sld_iec_fault(drawing))[-1].phase.impedances[0]
        for drawing in (diagram, moved)
    )
    assert degrees(phase(before)) == pytest.approx(-37.3, abs=0.05)
    assert degrees(phase(after)) == pytest.approx(-91.3, abs=0.5)


def test_a_relay_beyond_an_open_breaker_with_its_own_source(diagram):
    """It has its voltage, but no current from the fault."""
    source = _drawn("feeder_d", "F2", (640, 336), {})
    source = _changed(source, Vpp=10500, R1=0.01, X1=0.1, R0=0.01, X0=0.1, R2=0.01, X2=0.1)
    joined = replace(diagram, components=(*diagram.components, source))
    relay = sld_distance_relays(solve_sld_iec_fault(joined))[0]
    assert relay.relay == "ZB2"
    assert relay.phase.impedances == (1e6, 1e6, 1e6)


def test_lags_of_buses():
    # transformers 0, 1 and 4; a wire of buses 2 and 3; 5 is a network of its own
    buses = {0: (1, 2), 1: (4, 3), 2: (2, 3), 4: (6, 7), 5: (4, 5)}
    lags = {0: (0, 1), 1: (0, 11), 4: (0, 5)}
    assert _clocks(buses, lags) == {1: 0, 2: 1, 3: 1, 4: -10, 5: -10, 6: 0, 7: 5}
    # an earthed end counts for nothing, and the first lag of a bus stays
    assert _clocks({0: (0, 1), 1: (1, 2), 2: (1, 2)}, {0: (0, 1), 1: (0, 3), 2: (0, 1)})[2] == 4
