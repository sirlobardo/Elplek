"""Every calculation with the diagrams that come with Elplek 0.995.

The tests show which of them the port takes, not that the results are Elplek's.
"""

from __future__ import annotations

from dataclasses import replace
from math import hypot, sqrt
from pathlib import Path
from zipfile import ZipFile

import pytest

from elplek import (
    SldDiagram,
    sld_distance_relays,
    sld_relay_activations,
    solve_sld_dynamic_fault,
    solve_sld_iec_fault,
    solve_sld_load_flow,
    solve_sld_open_line_fault,
)
from elplek.sld import SldError, parse_sld

ARCHIVE = Path(__file__).resolve().parents[1] / "elplek_0995.zip"
FAULTS = ("three_phase", "line_to_line_ab", "single_line_to_ground", "double_line_to_ground_ab")
# the relays and the distance relays with a result
WITH_SHORT_CIRCUIT = {
    "GPP": (8, 0),
    "autotrafo": (0, 0),
    "beispiel": (21, 1),
    "distDemo": (1, 7),
    "ex3": (46, 0),
    "faultest": (4, 0),
    "netdrw": (1, 0),
}


def bundled(name: str) -> SldDiagram:
    with ZipFile(ARCHIVE) as archive:
        return parse_sld(archive.read(f"ELPLEK/{name}.sld").decode("latin-1"))


def test_these_are_all_the_diagrams() -> None:
    with ZipFile(ARCHIVE) as archive:
        names = {Path(name).stem for name in archive.namelist() if name.endswith(".sld")}
    assert names == {*WITH_SHORT_CIRCUIT, "elgerd", "open"}


@pytest.mark.parametrize("calculate", [solve_sld_iec_fault, solve_sld_dynamic_fault])
@pytest.mark.parametrize("name", WITH_SHORT_CIRCUIT)
def test_faults_and_relays(name: str, calculate) -> None:
    diagram = bundled(name)
    for fault_type in FAULTS:
        fault = calculate(diagram, fault_type)
        relays = len(sld_relay_activations(fault)), len(sld_distance_relays(fault))
        assert relays == WITH_SHORT_CIRCUIT[name]


def test_no_short_circuit() -> None:
    with pytest.raises(SldError, match="has 0 short circuits"):
        solve_sld_iec_fault(bundled("elgerd"))


@pytest.mark.parametrize("name", ["GPP", "autotrafo", "beispiel", "elgerd", "ex3"])
def test_load_flow(name: str) -> None:
    solve_sld_load_flow(bundled(name))


@pytest.mark.parametrize(("name", "label"), [("faultest", "G1"), ("netdrw", "S2")])
def test_generator_without_power(name: str, label: str) -> None:
    """Elplek refuses these too: "nonpositive desired power in some generator(s)"."""
    with pytest.raises(SldError, match=f"generator {label} has no positive power"):
        solve_sld_load_flow(bundled(name))


def test_load_flow_without_a_solution() -> None:
    """The load of 100 kVA in distDemo.sld is more than the lines before it can carry."""
    diagram = bundled("distDemo")
    with pytest.raises(ValueError, match="did not converge"):
        solve_sld_load_flow(diagram)
    resistance, reactance = 9, 10  # ohm, of TL1 to TL5 and Z1; the voltage of F1 is fixed
    largest = 1000**2 / 2 / (hypot(resistance, reactance) + 0.8 * resistance + 0.6 * reactance)
    assert largest == pytest.approx(18.76e3, rel=1e-3)

    def with_load(power: float) -> SldDiagram:
        load = diagram.find("Ld1")
        assert load.parameters[0] == 100e3
        changed = replace(load, parameters=(power, *load.parameters[1:]))
        return replace(
            diagram, components=tuple(changed if c is load else c for c in diagram.components)
        )

    solve_sld_load_flow(with_load(0.999 * largest))
    with pytest.raises(ValueError, match="did not converge"):
        solve_sld_load_flow(with_load(1.001 * largest))


@pytest.mark.parametrize("open_lines", [1, 2])
def test_open_line(open_lines: int) -> None:
    """1 ohm in the drawing, 1 milliohm of the feeder and 1 ohm of the earthed end."""
    fault = solve_sld_open_line_fault(bundled("open"), open_lines)
    sizes = [abs(current) for current in fault.currents("F1")]
    expected = [1000 / sqrt(3) / 2.001] * (3 - open_lines) + [0] * open_lines
    assert sizes == pytest.approx(expected, abs=0.05)
