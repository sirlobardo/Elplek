"""Compare the automatic change of the parameter groups of relays with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_relay_groups.py

`sld/relay_parameter_groups.sld` has the feeder, the current transformers and the short
circuit of `sld/relay_equations.sld`, with PGQ relays R1 to R6 whose module P acts after a
definite time above 100 A: 0.5 s in the relay's settings and g + 0.25 s in its group g, so
that the time tells the group in use. Breaker BR1 is open and BR2 closed, connected to
nothing. All relays but R4 are in automatic mode, and the lines of the file that begin with
``]`` give the conditions: R1 the group 2 with BR1 open, R2 none, R3 the group 2 with BR1
and BR2 open and the group 3 with BR1 open and BR2 closed, R4 the group 2 with BR1 open (not
used, in manual mode), R5 the group 2 with BR1 open, the group it has already, and R6 an
inactive condition in the group 1 and the group 2 with BR1 closed OR BR2 closed.

The file was written for this comparison and opened in Elplek, which changed the groups
while reading it, and Elplek calculated a dynamic three-phase fault and wrote the times
with two decimals.

Two more files were written by the port (`format_sld`) from the drawings of other
comparisons, with the breakers BR1 open and BR2 closed beside them:

* `sld/relay_parameter_groups_distance.sld` is the network of
  `compare_sld_distance_relays.py` with the short circuit in the middle of line 2. Its "Mho"
  relay is in automatic mode in the group 1, with small zones, and the group 2 with BR1
  open has the settings of that comparison. Its polygonal relay is in automatic mode in
  the group 3, with zones a tenth as large, and has no conditions: the group 1 has the
  settings of that comparison. Without a change the "Mho" relay would have no zone and the
  polygonal one the zone 2 in a three-phase fault, and neither a zone in a line-to-earth
  one. Elplek shows the impedance with three digits, its angle with one decimal, and the
  zone with its time, of the phase A.
* `sld/relay_parameter_groups_recloser.sld` is the network of
  `compare_sld_combined_relays.py`. The recloser relay RC at CT37 has a module P that acts
  after a definite time above 100 A: 0.5 s in the group 1, which it is in, 2.25 s in the
  group 2 with BR1 closed OR BR2 open, and 3.25 s in the group 3 with BR1 open and BR2
  closed. The user defined relay UD at CT38 has a module P with Is = 60 A and the curve
  ``FAST`` in the group 1, which it is in, and ``BENT`` in the group 2 with BR1 open; it
  would act after 0.011 s without the change.

Elplek calculated a dynamic three-phase and line-to-earth fault on each. On the second file,
with "Parameters changed automatically" ticked, BR1 was then closed on the screen, and after
that BR1 opened again and BR2 opened, and the faults calculated again each time.
"""

from __future__ import annotations

from cmath import phase
from dataclasses import replace
from math import degrees, floor, log10
from pathlib import Path

from elplek import read_sld, sld_relay_activations, solve_sld_dynamic_fault
from elplek.sld_distance_relays import sld_distance_relays

FILE = Path(__file__).resolve().parent / "sld" / "relay_parameter_groups.sld"
DISTANCE = FILE.with_name("relay_parameter_groups_distance.sld")
RECLOSER = FILE.with_name("relay_parameter_groups_recloser.sld")
THREE_PHASE, EARTH = "three_phase", "single_line_to_ground"
# The times of the modules P, as Elplek wrote them
ELPLEK = {"R1": 2.25, "R2": 1.25, "R3": 3.25, "R4": 0.50, "R5": 0.50, "R6": 2.25}
# |Z| in ohm, its angle in degrees, the zone and its time, of the phase A
ELPLEK_DISTANCE = {
    (THREE_PHASE, "polygonal"): (1.8, 69.4, 3, 0.3),
    (THREE_PHASE, "Mho"): (9.33, -104.0, 2, 0.2),
    (EARTH, "polygonal"): (2.13, 72.5, 1, 1.1),
    (EARTH, "Mho"): (17.3, -93.1, 1, 1.1),
}
ELPLEK_RECLOSER = {
    (THREE_PHASE, "RC"): 3.25, (THREE_PHASE, "UD"): 4.82,
    (EARTH, "RC"): 3.25, (EARTH, "UD"): 0.68,
}  # fmt: skip
# after BR1 and BR2 were set closed (True) or open on the screen
ELPLEK_SWITCHED = {
    (True, True, THREE_PHASE): {"RC": 2.25, "UD": 0.01},
    (True, True, EARTH): {"RC": 2.25, "UD": 0.02},
    (False, False, THREE_PHASE): {"RC": 2.25, "UD": 4.82},
    (False, False, EARTH): {"RC": 2.25, "UD": 0.68},
}


def compare() -> dict[str, tuple[float | None, float]]:
    """The port's and Elplek's time of each relay."""
    fault = solve_sld_dynamic_fault(read_sld(FILE), "three_phase")
    times = {
        a.relays[0]: round(a.time_s, 2) for a in sld_relay_activations(fault) if a.time_s
    }
    return {label: (times.get(label), elplek) for label, elplek in ELPLEK.items()}


def _shown(value: float) -> float:
    """Three digits, as Elplek writes an impedance."""
    return round(value, 2 - floor(log10(abs(value))))


def compare_distance() -> dict[tuple[str, str], tuple[tuple, tuple]]:
    """The port's and Elplek's reading of each distance relay, by fault."""
    results = {}
    for fault_type in (THREE_PHASE, EARTH):
        fault = solve_sld_dynamic_fault(read_sld(DISTANCE), fault_type)
        for relay in sld_distance_relays(fault):
            measured = relay.ground if fault_type == EARTH else relay.phase
            impedance = measured.impedances[0]
            port = (
                _shown(abs(impedance)), round(degrees(phase(impedance)), 1),
                measured.zone, measured.time_s,
            )  # fmt: skip
            results[fault_type, relay.relay] = (port, ELPLEK_DISTANCE[fault_type, relay.relay])
    return results


def compare_recloser() -> dict[tuple[str, str], tuple[float | None, float]]:
    """The port's and Elplek's time of the module P of each relay, by fault."""
    results = {}
    for fault_type in (THREE_PHASE, EARTH):
        fault = solve_sld_dynamic_fault(read_sld(RECLOSER), fault_type)
        times = {
            a.relays[0]: round(a.time_s, 2)
            for a in sld_relay_activations(fault)
            if a.quantity == "P" and a.time_s
        }
        for key, elplek in ELPLEK_RECLOSER.items():
            if key[0] == fault_type:
                results[key] = (times.get(key[1]), elplek)
    return results


def _times(diagram, fault_type: str) -> dict[str, float]:
    fault = solve_sld_dynamic_fault(diagram, fault_type)
    return {
        a.relays[0]: round(a.time_s, 2)
        for a in sld_relay_activations(fault)
        if a.quantity == "P" and a.time_s
    }


def compare_switched() -> dict[tuple[bool, bool, str], tuple[dict, dict]]:
    """The times after the breakers were switched on the screen, the port's and Elplek's."""
    diagram = read_sld(RECLOSER)
    results = {}
    for key, elplek in ELPLEK_SWITCHED.items():
        closed = dict(zip(("BR1", "BR2"), key[:2], strict=True))
        switched = replace(diagram, components=tuple(
            replace(c, status="wire" if closed[c.label] else "Breaker")
            if c.label in closed else c
            for c in diagram.components
        ))  # fmt: skip
        results[key] = (_times(switched, key[2]), elplek)
    return results


def main() -> None:
    results = {**compare(), **compare_distance(), **compare_recloser(), **compare_switched()}
    different = {name: pair for name, pair in results.items() if pair[0] != pair[1]}
    assert not different, different
    print(f"{len(results)} readings agree with Elplek")


if __name__ == "__main__":
    main()
