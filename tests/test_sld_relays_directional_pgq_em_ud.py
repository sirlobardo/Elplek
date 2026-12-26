"""Directional modules of PGQ, electromechanical and user defined relays.

relays_directional_pgq_em_ud.sld is the network of the combined relay comparisons with a
PGQ relay at CT36, a user defined relay UD at CT37 and an electromechanical relay EM at CT38,
each connected by wires to a bus for its voltage. Every module is directional and has a
definite time above 10 A, 0.1 s for the first module and 0.1 s more for each next one.
These relays keep the impedance and the angle of the line in other places of their settings
than the recloser relay.

The settings were chosen with the port, 0.5 degrees or 1 % on both sides of where its
direction changes: the angle of a three-phase fault (-18.72 degrees at CT36, -20.59 at CT37
and -14.05 at CT38) and the negative sequence impedance (16.26 ohm at 45 degrees at CT36,
13.98 ohm at -45 and 20.22 ohm at -135 degrees at CT37, and 15.84 ohm at 135 degrees at
CT38, where the module G gets no current). The file was written by the port and read by
Elplek 0.9945, with every parameter group alike. The times are those of the box that a click
on each relay opens, after the dynamic faults, and "R" where it says that the fault is
behind.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_relays import sld_relay_activations

SLD = (
    Path(__file__).resolve().parents[1]
    / "python-port"
    / "reference-cases"
    / "sld"
    / "relays_directional_pgq_em_ud.sld"
)

# the modules in the order of the file: P, G and Q, two of each for UD
SHOWN = {
    "three_phase": {
        "PGQ": [0.1, None, None],
        "UD": ["R", 0.2, None, None, None, None],
        "EM": ["R", None, None],
    },
    "line_to_line_ab": {
        "PGQ": [0.1, None, 0.3],
        "UD": ["R", "R", None, None, "R", 0.6],
        "EM": [0.1, None, "R"],
    },
    "single_line_to_ground": {
        "PGQ": [0.1, "R", 0.3],
        "UD": ["R", "R", "R", 0.4, "R", 0.6],
        "EM": [0.1, None, "R"],
    },
    "double_line_to_ground_ab": {
        "PGQ": [0.1, "R", 0.3],
        "UD": ["R", "R", "R", 0.4, "R", 0.6],
        "EM": [0.1, None, "R"],
    },
}


@pytest.mark.parametrize("fault_type", sorted(SHOWN))
def test_the_directional_modules_reproduce_elplek(fault_type: str) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        activations = sld_relay_activations(solve_sld_dynamic_fault(read_sld(SLD), fault_type))
    found: dict[str, list[object]] = {}
    for activation in activations:
        if activation.quantity:
            time = activation.time_s
            found.setdefault(activation.relays[0], []).append(
                "R" if activation.reverse else None if time is None else round(time, 2)
            )
    assert found == SHOWN[fault_type]


def test_each_module_has_its_own_line_settings() -> None:
    # Elplek's window shows those of the first module in every column, but keeps the others
    em = read_sld(SLD).find("EM")
    assert em.parameters[60:66] == (0.01, 16.0, 15.68, -13.55, 135.0, 135.0)
