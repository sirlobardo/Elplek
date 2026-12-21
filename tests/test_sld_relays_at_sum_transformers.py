"""Directional recloser relays at a summing and at a sum current transformer.

relays_at_sum_transformers.sld is the network of the distance relay comparisons with CT37
replaced by the summing current transformer SCT1, which adds CT36 and CT38 to its own
current. The recloser relay R1 is chained behind a simple relay at SCT1, and R2 is at the
sum current transformer ST1 between the feeder and the bus; each of their six modules is
directional. The file was written by the port and read by Elplek 0.9945.

Its identifiers are shorter than Elplek's own, so that Elplek adds only CT36 to SCT1: it
reads one identifier per 15 characters of the list. The current of SCT1 is that of its
report (View > Report, "Ap", "abc", "Ik''") after a dynamic three-phase fault. The times are
those that Elplek writes beside the relays after the dynamic faults, and "R" where it writes
that the fault is behind; R2 only acts behind, as a sum current transformer gives no negative
sequence current.

The settings of R1 in the file were chosen for the sum with CT38, and with Elplek's current
none of its pairs was near a boundary. On the screen R1 then got new line impedances and
angles ("paste parameters from Windows clipboard", not saved): each pair lies 0.5 degrees
or 1 % on both sides of where the port's direction changes with the sum that Elplek forms.

The distance relays were read afterwards, with R1 not in use, from the three lines beside
them: |Z|, its angle and the zone with its time, of the function that "auto" shows. The
simple relay covers the first line of the polygonal relay; its |Z| is that of the box that
opens with its window, read only after the three-phase fault.
"""

from __future__ import annotations

import warnings
from cmath import phase
from dataclasses import replace
from math import degrees
from pathlib import Path

import pytest

from elplek.sld import SldDiagram, read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_distance_relays import sld_distance_relays
from elplek.sld_relays import sld_relay_activations

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
SLD = CASES / "sld" / "relays_at_sum_transformers.sld"

# the modules in the order of the file: two P, two G and two Q
SHOWN = {
    "three_phase": {
        "R1": [0.1, 0.2, None, None, None, None],
        "R2": [None] * 6,
    },
    "line_to_line_ab": {
        "R1": [0.1, 0.2, None, None, 0.5, 0.6],
        "R2": [None, None, None, None, "R", 0.6],
    },
    "single_line_to_ground": {
        "R1": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
        "R2": ["R", 0.2, "R", 0.4, "R", 0.6],
    },
    "double_line_to_ground_ab": {
        "R1": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
        "R2": ["R", 0.2, "R", 0.4, "R", 0.6],
    },
}


# R1 after the paste: the line impedances and angles of its six modules
PASTED = ((0.0099, 0.0099, 10.72, 10.93, 7.17, 7.31), (-23.13, -22.13, 45, 45, 135, 135))
SHOWN_PASTED = {
    "three_phase": [0.1, "R", None, None, None, None],
    "line_to_line_ab": [0.1, 0.2, None, None, "R", 0.6],
    "single_line_to_ground": [0.1, 0.2, "R", 0.4, "R", 0.6],
    "double_line_to_ground_ab": [0.1, 0.2, "R", 0.4, "R", 0.6],
}
_LINE_IMPEDANCES = 114  # then the six angles

# |Z| in ohm (None where it was covered), its angle in degrees, the zone and its time
DISTANCE = {
    "three_phase": {"polygonal": (0.92, -112.6, 4, 0.4), "Mho": (9.33, -104.0, 2, 0.2)},
    "line_to_line_ab": {"polygonal": (None, -112.6, 4, 0.4), "Mho": (9.09, -105.2, 2, 0.2)},
    "single_line_to_ground": {
        "polygonal": (None, -123.7, 3, 1.3),
        "Mho": (17.3, -93.1, 1, 1.1),
    },
    "double_line_to_ground_ab": {
        "polygonal": (None, -112.6, 4, 0.4),
        "Mho": (9.15, -104.9, 2, 0.2),
    },
}


def _pasted(diagram: SldDiagram) -> SldDiagram:
    relay = diagram.find("R1")
    parameters = list(relay.parameters)
    parameters[_LINE_IMPEDANCES : _LINE_IMPEDANCES + 12] = [*PASTED[0], *PASTED[1]]
    components = tuple(
        replace(c, parameters=tuple(parameters)) if c is relay else c
        for c in diagram.components
    )
    return replace(diagram, components=components)


def _fault(fault_type: str, pasted: bool = False):
    diagram = read_sld(SLD)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return solve_sld_dynamic_fault(_pasted(diagram) if pasted else diagram, fault_type)


def _times(fault) -> dict[str, list[object]]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        activations = sld_relay_activations(fault)
    found: dict[str, list[object]] = {}
    for activation in activations:
        if activation.quantity:
            time = activation.time_s
            found.setdefault(activation.relays[0], []).append(
                "R" if activation.reverse else None if time is None else round(time, 2)
            )
    return found


def test_the_summing_transformer_adds_only_the_first_identifier() -> None:
    lines = (CASES / "exports" / "relays_at_sum_transformers_report.txt").read_text(
        encoding="utf-8"
    ).splitlines()
    shown = {}
    for line in lines:
        words = line.split()
        if len(words) == 4 and words[0][:2] in ("CT", "SC"):
            shown[words[0]] = complex(float(words[1]), float(words[2]))
    assert sorted(shown) == ["CT36", "CT38", "SCT1"]
    fault = _fault("three_phase")
    for label, value in shown.items():
        port = fault.currents(label, 0)[0][0]
        assert port.real == pytest.approx(value.real, abs=max(abs(value.real) * 5e-4, 0.051))
        assert port.imag == pytest.approx(value.imag, abs=max(abs(value.imag) * 5e-4, 0.051))


@pytest.mark.parametrize("fault_type", sorted(SHOWN))
def test_the_directional_modules_reproduce_elplek(fault_type: str) -> None:
    assert _times(_fault(fault_type)) == SHOWN[fault_type]


def test_the_pasted_settings_are_those_of_the_file_order() -> None:
    relay = _pasted(read_sld(SLD)).find("R1")
    assert relay.parameters[_LINE_IMPEDANCES - 6 : _LINE_IMPEDANCES] == (1.0,) * 6
    assert relay.parameters[_LINE_IMPEDANCES + 12 : _LINE_IMPEDANCES + 18] == (0.0,) * 6


@pytest.mark.parametrize("fault_type", sorted(SHOWN_PASTED))
def test_the_boundaries_at_the_summing_transformer_reproduce_elplek(fault_type: str) -> None:
    assert _times(_fault(fault_type, pasted=True))["R1"] == SHOWN_PASTED[fault_type]


@pytest.mark.parametrize("fault_type", sorted(DISTANCE))
def test_the_distance_relays_reproduce_elplek(fault_type: str) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        relays = sld_distance_relays(_fault(fault_type))
    assert {relay.relay for relay in relays} == set(DISTANCE[fault_type])
    for relay in relays:
        size, angle, zone, time = DISTANCE[fault_type][relay.relay]
        shown = relay.shown
        impedance = shown.impedances[0]
        assert impedance is not None
        if size is not None:  # half a unit of the last digit shown
            decimals = len(str(size).split(".")[1])
            assert abs(impedance) == pytest.approx(size, abs=0.5 * 10**-decimals)
        assert degrees(phase(impedance)) == pytest.approx(angle, abs=0.05)
        assert (shown.zone, shown.time_s) == (zone, pytest.approx(time))
