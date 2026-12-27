"""IEC 60909 faults beside a generator and its transformer, with one more component there.

iec_station_neighbours.sld has seven separate networks: a feeder at 110 kV, a transformer to
the bus of a 10.5 kV generator, and one more component on that bus. In the first the
transformer has three windings and is the only one; in the others the component is an
autotransformer, a pair of coupled lines, a capacitor, a sequence impedance, a line, and a
three-winding auxiliary transformer. The port wrote the file and its currents were written down;
then Elplek 0.9945 opened it and calculated "Short Circuit all buses" with IEC and all types,
once with the option "3w trafo impedances checked" off and once with it on.

`exports/iec_station_neighbours_reports.txt` has both reports. Three things need a note:

- Elplek 0.9945 has another autotransformer when nothing is connected to the tertiary, see
  test_sld_iec_autotransformer_open_tertiary.py. The second network is compared with that one.
- The earth faults on two buses of the three-winding auxiliary transformer differ by up to 3 %.
  Elplek solves in single precision, and "Three-winding transformers" of SOURCE_MAP.md tells
  why that matters there and nowhere else.
- Only the seventh network is a power station. Taking the others for one as well would change
  their currents by much more than the differences left.
"""

from __future__ import annotations

import dataclasses
import warnings
from pathlib import Path

import pytest
from test_sld_iec_autotransformer_open_tertiary import _old_equations

from elplek.elplek_iec60909 import IecAutotransformer, _Equipment
from elplek.sld import read_sld
from elplek.sld_iec_all_buses import solve_sld_iec_all_buses

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_station_neighbours.sld"
REPORTS = CASES / "exports" / "iec_station_neighbours_reports.txt"
FAULTS = {
    "Three phase fault": "three_phase",
    "Line to line fault": "line_to_line_ab",
    "Line to earth fault": "single_line_to_ground",
    "Line to line to earth fault": "double_line_to_ground_ab",
}
BUSES = {*(f"{side}{n}" for side in "HL" for n in range(1, 8)), "E1", "E2", "E3", "E5", "E6",
         "E7", "D7"}  # fmt: skip
EARTH_FAULTS = ("single_line_to_ground", "double_line_to_ground_ab")
ROUNDED = {(bus, fault) for bus in ("L7", "E7") for fault in EARTH_FAULTS}
RELATIVE = 1e-4
ABSOLUTE = 0.004  # 0.238 A where the port has 0.241 A, an earth fault without earthed source


def _reports() -> dict[tuple[str, str], dict[str, list[str]]]:
    """The three currents of every bus, by option and fault type."""
    result: dict[tuple[str, str], dict[str, list[str]]] = {}
    option = ""
    rows: dict[str, list[str]] = {}
    for line in REPORTS.read_text(encoding="utf-8").splitlines():
        if line.startswith("=="):
            option = line.split()[-1]
        elif line.strip() in FAULTS:
            rows = result[option, FAULTS[line.strip()]] = {}
        elif (words := line.split()) and words[0] in BUSES:
            rows[words[0]] = words[1:]
    return result


REPORTED = _reports()


def _half_unit(shown: str) -> float:
    return 10.0 ** -len(shown.partition(".")[2]) / 2


@pytest.fixture(scope="module")
def diagrams():
    diagram = read_sld(DIAGRAM)
    return {
        option: dataclasses.replace(diagram, checked_three_winding_impedances=option == "on")
        for option in ("off", "on")
    }


def _currents(diagram, fault_type):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = solve_sld_iec_all_buses(diagram, fault_type)
    return {diagram.components[place].label: row for place, row in result.currents.items()}


def test_the_reports_are_those_expected():
    assert sorted(REPORTED) == sorted((o, f) for o in ("off", "on") for f in FAULTS.values())
    for rows in REPORTED.values():
        assert set(rows) == BUSES
        assert all(len(row) == 3 for row in rows.values())


@pytest.mark.parametrize("key", sorted(REPORTED), ids=" ".join)
def test_currents_reproduce_elplek(diagrams, key, monkeypatch):
    monkeypatch.setattr(IecAutotransformer, "equations", _old_equations)
    option, fault_type = key
    mine = _currents(diagrams[option], fault_type)
    for bus, shown in REPORTED[key].items():
        relative = 0.031 if (bus, fault_type) in ROUNDED else RELATIVE
        for value, digits in zip(mine[bus], shown, strict=True):
            limit = _half_unit(digits) + relative * value + ABSOLUTE
            assert abs(value - float(digits)) <= limit, bus


def test_only_the_seventh_network_is_a_power_station(diagrams, monkeypatch):
    """With the others taken for one too, no three-phase current at the generators agrees."""
    shown = REPORTED["off", "three_phase"]
    original = _Equipment.power_stations
    found = []

    def every_station(self):
        found.append(len(original(self)))
        bare = dataclasses.replace(
            self, autotransformers=(), coupled_lines=(), impedances=(), lines=(), load_buses=(),
            other_buses=(),
        )  # fmt: skip
        return original(bare)

    monkeypatch.setattr(_Equipment, "power_stations", every_station)
    mine = _currents(diagrams["off"], "three_phase")
    assert set(found) == {1}
    for bus in ("L3", "L4", "L5", "L6"):
        assert abs(mine[bus][0] / float(shown[bus][0]) - 1) > 0.02, bus


def test_the_option_changes_the_three_winding_auxiliary_transformer(diagrams):
    """Its reactances are out of order, so that the wrong option would not agree."""
    off, on = (REPORTED[option, "three_phase"] for option in ("off", "on"))
    assert abs(float(off["D7"][0]) / float(on["D7"][0]) - 1) > 10 * RELATIVE
    assert off["L1"] == on["L1"]
