from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

import pytest

from elplek.sld import (
    SldDiagram,
    SldError,
    _updated_parameters,
    connect_sld,
    parse_sld,
    read_sld,
    sld_fault_position,
)
from elplek.sld_symbols import SLD_PARAMETERS

ROOT = Path(__file__).resolve().parents[1]
REFERENCE_CASES = ROOT / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import calpos_beispiel_load_flow as calpos  # noqa: E402
import compare_sld_fault_position as positions  # noqa: E402


def bundled(name: str) -> SldDiagram:
    """A sample file of Elplek 0.995."""
    with ZipFile(ROOT / "elplek_0995.zip") as archive:
        return parse_sld(archive.read(f"ELPLEK/{name}").decode("latin-1"))


def terminals(diagram: SldDiagram) -> dict[str, tuple[int | None, ...]]:
    nodes = connect_sld(diagram)
    return {c.label: entry for c, entry in zip(diagram.components, nodes, strict=True) if c.label}


def component(
    symbol: str,
    left: int,
    top: int,
    width: int = 0,
    height: int = 0,
    *,
    parameters: str | None = None,
    label: str = "X",
    status: str = "",
    last: str = "1  1  0  0",
) -> str:
    count = len(parameters.split()) if parameters else 0
    lines = [";", f"{symbol}_img_m", f"{left} {top} {width} {height} 1", str(count)]
    if parameters:
        lines.append(parameters)
    return "\n".join([*lines, f"{label};;;;;;;;;;;;", "0 0", f"{status};1", last, "2", ""])


def diagram(*components: str, version: str = "0.95") -> SldDiagram:
    return parse_sld(f"?\nversion {version}\n" + "".join(components) + "!\ntest\n#\n 50.0\n")


def test_every_reference_diagram_is_read() -> None:
    paths = sorted((REFERENCE_CASES / "sld").glob("*.sld"))
    assert len(paths) == 88
    for path in paths:
        result = read_sld(path)
        # the files of the relay equations, of the generator without a zero sequence
        # impedance, of the star with a gct, of the transformer connections and of the
        # exports were written for Elplek 0.995 and read by it
        written = path.name.startswith(
            (
                "relay",
                "ampacity_limits",
                "negative_loads",
                "coordination_ground",
                "coupled_lines_two_voltages",
                "distance_open_breakers",
                "distance_voltage_before",
                "impedance_sum_loops",
                "open_line_generators_star",
                "drawn_new_components",
                "dynamic_separate_parts",
                "dynamic_two_synchronous_motors",
                "dynamic_unsupplied_loads",
                "eight_coupled_lines",
                "generator_zero_sequence",
                "star_ground",
                "dynamic_transformer_loops",
                "iec_station_neighbours",
                "iec_station_rings",
                "lf_tap_limit_release",
                "lf_transformer_connections",
                "lf_parallel_tap_limits",
                "export_",
                "unsymmetrical_load_machines",
                "iec_power_stations",
                "iec_three_winding_system_voltages",
                "iec_large_synchronous_motor",
                "iec_synchronous_motor_ends_station",
                "iec_ideal_transformer_ends_station",
                "iec_power_station_connections",
                "iec_ideal_parallel_transformers",
                "iec_auxiliary_breakers",
                "iec_negative_no_load_current",
                "iec_auxiliary_transformers",
                "iec_transformer_shifts",
                "iec_synchronous_motor_system_voltages",
                "iec_three_winding_earthed_delta",
                "iec_autotransformer_open_tertiary",
                "iec_three_winding_low_voltage_primary",
                "iec_four_coupled_lines",
                "iec_negative_mutual_impedance",
                "iec_coupled_voltage_levels",
                "iec_low_voltage_side",
                "lf_delta_wye_earthed_generator",
            )
        )
        saved = 0.9945 if path.name == "coordination_lists.sld" else 0.9932
        assert result.version == (0.995 if written else saved)
        assert result.frequency == 50
        assert {line for _, line in result.ignored_lines} <= {"0"}, path.name
        connect_sld(result)


@pytest.mark.parametrize(
    ("name", "version", "count"),
    [
        ("GPP.sld", 0.66, 56),
        ("autotrafo.sld", 0.994, 7),
        ("beispiel.sld", 0.977, 108),
        ("distDemo.sld", 0.9878, 40),
        ("elgerd.sld", 0.937, 29),
        ("ex3.sld", 0.9892, 192),
        ("faultest.sld", 0.9932, 22),
        ("netdrw.sld", 0.884, 66),
        ("open.sld", 0.9934, 7),
    ],
)
def test_every_bundled_diagram_is_read(name: str, version: float, count: int) -> None:
    result = bundled(name)
    assert (result.version, len(result.components)) == (version, count)
    assert result.ignored_lines == ()
    connect_sld(result)


def test_fault_positions_match_elplek_exports() -> None:
    references = positions.reference_positions()
    assert len(references) == 20
    for export, (name, expected) in references.items():
        result = read_sld(REFERENCE_CASES / "sld" / f"{name}.sld")
        assert sld_fault_position(result) == expected, export


def test_calpos_network_matches_the_transcribed_one() -> None:
    """Same connections and data as the case checked against Elplek's boxes."""
    result = bundled("beispiel.sld")
    nodes = terminals(result)
    numbered = [number for number in calpos.V_BASE_LL if number < 10]
    bus = {nodes[f"B{number}"][0]: number for number in numbered}
    # The transcription numbers the machine buses differently: use their machines.
    bus |= {nodes[name][0]: number for name, number, *_ in calpos.MOTOR_DATA}
    bus[nodes["G1"][0]] = 13
    assert len(bus) == len(calpos.V_BASE_LL)
    assert bus[nodes["F1"][0]] == 1
    assert bus[nodes["Ld1"][0]] == 7
    for name, first, second, *values in calpos.LINE_DATA:
        line = result.find(name)
        assert {bus[node] for node in nodes[name]} == {first, second}
        assert [line[key] for key in ("R", "S", "X", "len", "R0", "X0")] == values
    for name, primary, secondary, resistance, reactance, wye_delta in calpos.TRANSFORMER_DATA:
        transformer = result.find(name)
        assert (bus[nodes[name][0]], bus[nodes[name][1]]) == (primary, secondary)
        assert (transformer["R"], transformer["X"]) == (resistance, reactance)
        assert (transformer.kind == "Transformator Y D") == wye_delta
        if wye_delta:
            assert transformer["+30?"] == 0
    for name, _, *values in calpos.MOTOR_DATA:
        motor = result.find(name)
        assert [motor[key] for key in ("Vn", "Pn", "sn", "pf", "eff", "IsIn", "P")] == values


def test_two_generators_and_tapped_transformer_connections() -> None:
    """The network that ``compare_load_flow_tap_prefault_fault.py`` solves."""
    result = read_sld(REFERENCE_CASES / "sld" / "lf_tap_prefault_fault.sld")
    nodes = terminals(result)
    b3 = nodes["B3"][0]
    assert all(nodes[name][0] == b3 for name in ("F1", "T1", "T2", "Ld1", "G2"))
    assert nodes["T1"][1] == nodes["Ld2"][0]
    assert nodes["T2"][1] == nodes["G1"][0]
    assert len({b3, nodes["T1"][1], nodes["T2"][1]}) == 3
    generator = result.find("G1")
    assert (generator["Vn"], generator["Rs"], generator["X"]) == (6000, 0.002, 1)


def test_earthing_impedances_reach_the_neutral_points_of_generators() -> None:
    result = bundled("GPP.sld")
    nodes = connect_sld(result)
    neutrals = {
        entry[2] for c, entry in zip(result.components, nodes, strict=True) if c.kind == "Generator"
    }
    earthed = {
        entry[0]
        for c, entry in zip(result.components, nodes, strict=True)
        if c.kind == "Grounding Impedance"
    }
    assert len(neutrals) == 4
    assert earthed == neutrals


def test_load_multiplier_and_scenarios() -> None:
    result = read_sld(REFERENCE_CASES / "sld" / "lf_load_scaling.sld")
    assert result.load_multiplier != 1
    assert result.scenarios[0] == "use load parameters"
    assert len(result.scenarios) == 4
    assert all(len(c.sections) == 3 for c in result.components if c.kind == "Load")


def test_parameters_not_in_an_old_file_have_elplek_defaults() -> None:
    load = diagram(component("Load_d", 0, 0, parameters="2E6  6000  0,8")).components[0]
    assert load.parameters == (2e6, 6000, 0.8, 1)
    with pytest.raises(KeyError, match="no parameter"):
        load["R1"]


@pytest.mark.parametrize("version", ["0.9691", "0.9692", "0.9696"])
def test_transformer_parameters_of_old_files(version: str) -> None:
    if version == "0.9696":
        text = "20  6  2  0.1  0.3  4  0.2  7  8  9  10  0.5"
    elif version == "0.9692":
        text = "20  6  2  0.1  0.3  2  7  8  9  10  0.5"
    else:
        text = "20  6  2  0.3  0.1  2  7  8  9  10  0.5"
    unit = diagram(component("trafoyy_d", 0, 0, parameters=text), version=version).components[0]
    names = ("V1", "V2", "X", "R", "Io1", "X0", "R0", "Rg1", "Xg1", "Rg2", "Xg2", "tap", "fx")
    assert [unit[name] for name in names] == [20, 6, 2, 0.1, 0.3, 4, 0.2, 7, 8, 9, 10, 0.5, 0]


@pytest.mark.parametrize(
    ("kind", "version", "count", "expected"),
    [
        ("Mho distance relay", 9867, 21,
         [1, 2, 3, 4, 5, 6, 7, 0, 8, 9, 10, 11, 0, 12, 13, 14, 15, 0, 16, 17, 18, 19, 0, 20, 21]),
        ("Mho distance relay", 9868, 25, list(range(1, 26))),
        ("Polygonal distance relay", 9850, 30,
         [1, 2, 3, 4, 0, 0, 0, *range(5, 13), 0, 0, *range(13, 17), 0, *range(17, 25), 0, 0,
          *range(25, 29), 0, 29, 30]),
        ("Polygonal distance relay", 9868, 31,
         [1, 2, 3, 4, 5, 0, 0, *range(6, 14), 0, 0, *range(14, 18), 0, *range(18, 26), 0, 0,
          *range(26, 30), 0, 30, 31]),
        ("Polygonal distance relay", 9870, 38, [1, 2, 3, 4, 5, 0, *range(6, 39)]),
        ("Polygonal distance relay", 9871, 39, list(range(1, 40))),
        ("PGQ Overcurrent relay", 9611, 68,
         [*range(1, 13), 0, 0, 0, *range(13, 16), *[0] * 6, *range(16, 31), *[0] * 12,
          *range(31, 69)]),
        ("Electromechanical relay", 9710, 80,
         [*range(1, 13), 0, 0, 0, *range(13, 16), *[0] * 6, *range(16, 81)]),
        ("Electromechanical relay", 9711, 89, list(range(1, 90))),
        ("Recloser relay", 9611, 150, [*range(1, 73), *[0] * 24, *range(73, 151)]),
        ("Recloser relay", 9612, 174, list(range(1, 175))),
        ("User defined relay", 9611, 1596, [*range(1, 73), *[0] * 24, *range(73, 1597)]),
        ("User defined relay", 9611, 1620, list(range(1, 1621))),
    ],
)  # fmt: skip
def test_relays_of_old_files(
    kind: str, version: int, count: int, expected: list[int]
) -> None:
    """Elplek adds zeros for what the relays got later, such as a fifth zone."""
    values = [float(number) for number in range(1, count + 1)]
    updated = _updated_parameters(kind, values, version)
    assert list(updated[: len(expected)]) == expected
    assert len(updated) == len(SLD_PARAMETERS[kind][1])


def test_old_zero_ratio_and_feeder_negative_sequence() -> None:
    result = diagram(
        component("TrafoYD_d", 0, 0, parameters="20  6  2  0.3  0.1  0  7  8"),
        component("feeder_d", 0, 0, parameters="20  0.5  5  0  0  0  1  2"),
        version="0.9",
    )
    assert (result.components[0]["X0"], result.components[0]["R0"]) == (2, 0.1)
    assert (result.components[1]["R2"], result.components[1]["X2"]) == (0.5, 5)


def test_wires_that_cross_are_connected_but_a_bridge_is_not() -> None:
    loads = [
        component("Load_d", 0, 160, parameters="1 1 1", label="below"),
        component("feeder_r", 0 - 20, 80, parameters="1 1 1 0 0 0 1 1", label="left"),
    ]
    vertical = component("wirev_a", 12, 0, 8, 160, label="", status="wire")
    crossing = component("wireh_a", 0, 92, 96, 8, label="", status="wire")
    nodes = terminals(diagram(*loads, vertical, crossing))
    assert nodes["below"][0] == nodes["left"][0]
    bridge = component("wireb_a", 0, 92, label="", status="wire")
    right = component("Load_r", 32, 80, parameters="1 1 1", label="right")
    nodes = terminals(diagram(*loads, vertical, bridge, right))
    assert nodes["left"][0] == nodes["right"][0]
    assert nodes["below"][0] != nodes["left"][0]


@pytest.mark.parametrize(
    ("status", "last", "connected"),
    [("wire", "1 1 0 0", True), ("Breaker", "1 1 0 0", False), ("wire", "1 1 0 1", False)],
)
def test_breaker_connects_only_closed_and_in_use(status: str, last: str, connected: bool) -> None:
    nodes = terminals(
        diagram(
            component("feeder_d", 0 - 13, 0 - 20, parameters="1 1 1 0 0 0 1 1", label="F"),
            component("Switch_d", 8 - 16, 0, label="S", status=status, last=last),
            component("Load_d", 0 - 16, 32, parameters="1 1 1", label="Ld"),
        )
    )
    assert (nodes["S"][0], nodes["S"][1]) != (None, None) or last.endswith("1")
    assert (nodes["F"][0] == nodes["Ld"][0]) is connected


def test_line_has_a_third_node_when_its_middle_is_used() -> None:
    line = component("Trline_d", -8, 0, parameters="1 0 1 1 1 1", label="TL", status="")
    assert len(terminals(diagram(line))["TL"]) == 2
    load = component("Load_d", -16, 16, parameters="1 1 1", label="Ld")
    nodes = terminals(diagram(line, load))
    assert nodes["TL"][2] == nodes["Ld"][0]
    wire = component("wireh_a", 0, 12, 48, 8, label="", status="wire")
    load = component("Load_d", 32, 16, parameters="1 1 1", label="Ld")
    nodes = terminals(diagram(line, load, wire))
    assert nodes["TL"][2] == nodes["Ld"][0]


def test_ground_is_node_zero() -> None:
    result = bundled("open.sld")
    nodes = connect_sld(result)
    entries = dict(zip((c.kind for c in result.components), nodes, strict=True))
    assert entries["Ground"] == (0,)
    load = component("Load_d", 0, 0, parameters="1 1 1", label="Ld")
    ground = component("ground_a", 6, 0, label="")
    assert terminals(diagram(load, ground))["Ld"][0] == 0


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "ends after line 3"),
        (component("nothing_d", 0, 0), "not a component"),
        (component("Load_d", 0, 0, parameters="1 x 1"), "'x' is not a number"),
        (component("Load_d", 0, 0, parameters="1 1 1").replace("\n3\n", "\n4\n"), "4 parameters"),
    ],
)
def test_errors_are_not_hidden(text: str, message: str) -> None:
    with pytest.raises(SldError, match=message):
        parse_sld("?\nversion 0.95\n" + (text or ";\n"))


def coupled(direction: str, lines: float = 2) -> str:
    parameters = " ".join(str(value) for value in (lines, *[0] * 145))
    return component(
        f"mutual8_{direction}", 0, 0, parameters=parameters, status="Mutual impedance"
    )


@pytest.mark.parametrize(
    ("direction", "first", "second"),
    [
        ("r", ((0, 0), (32, 0), (16, 0)), ((0, 32), (32, 32), (16, 32))),
        ("l", ((32, 0), (0, 0), (16, 0)), ((32, 32), (0, 32), (16, 32))),
        ("d", ((0, 0), (0, 32), (0, 16)), ((32, 0), (32, 32), (32, 16))),
        ("u", ((0, 32), (0, 0), (0, 16)), ((32, 32), (32, 0), (32, 16))),
    ],
)
def test_ends_and_middle_of_coupled_lines(direction: str, first: tuple, second: tuple) -> None:
    (lines,) = diagram(coupled(direction)).components
    left, top = (min(point[i] for point in lines.points[:3]) for i in (0, 1))
    places = [(x - left, y - top) for x, y in lines.points]
    assert len(places) == 10
    assert tuple(places[0:3]) == first
    assert tuple(places[5:8]) == second


@pytest.mark.parametrize(("lines", "count"), [(0, 2), (2, 2), (3, 3), (8, 8), (9, 8)])
def test_each_coupled_line_has_five_nodes(lines: int, count: int) -> None:
    (nodes,) = connect_sld(diagram(coupled("r", lines)))
    assert len(nodes) == 5 * count
    assert len(set(nodes)) == 5 * count


def test_old_symbol_of_mutual_impedances_is_refused() -> None:
    symbol = component("mutual_a", 0, 0, status="Mutual impedance")
    with pytest.raises(NotImplementedError, match="old symbol"):
        connect_sld(diagram(symbol))


def test_short_circuits_are_numbered_last() -> None:
    """``FaultLast``: the short circuit at the middle of TL1 comes after T4 and T5, as in
    the node names of Elplek 0.995's ATP export of this diagram."""
    diagram = read_sld(REFERENCE_CASES / "sld" / "relay_coordination.sld")
    nodes = dict(zip((c.label for c in diagram.components), connect_sld(diagram)))
    assert nodes["T4"] == (13, 29, 38, 39, 40, 41)
    assert nodes["T5"] == (13, 32, 42, 43, 44, 45)
    assert nodes["TL1"] == (5, 1, 46)


def test_the_nodes_are_found_once_for_each_diagram() -> None:
    diagram = read_sld(REFERENCE_CASES / "sld" / "relay_coordination.sld")
    assert connect_sld(diagram) is connect_sld(diagram)
    components = tuple(replace(c, in_use=c.label != "CT1") for c in diagram.components)
    changed = replace(diagram, components=components)
    assert connect_sld(changed) != connect_sld(diagram)
    assert connect_sld(changed) == connect_sld(replace(changed))
