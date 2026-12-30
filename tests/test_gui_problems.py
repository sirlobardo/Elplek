"""What is not connected, and the components that a message is about."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QUrl  # noqa: E402

from elplek import impedance_forms  # noqa: E402
from elplek.gui import bases, draw  # noqa: E402
from elplek.cli import main  # noqa: E402
from elplek.gui.coordination import Coordination  # noqa: E402
from elplek.gui.edit import change_breaker, change_parameter, change_use  # noqa: E402
from elplek.gui.insert import insert  # noqa: E402
from elplek.gui.problems import (  # noqa: E402
    bridged, drawing_errors, explain, loose_ends, named, no_earth, no_source, unsupplied,
)  # fmt: skip
from elplek.gui.study import ALL_BUSES, Study, run_study  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import SldDiagram, read_sld  # noqa: E402
from elplek.sld_write import write_sld  # noqa: E402

FILES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
FIRST_NETWORK = Path(__file__).parents[1] / "docs" / "first-network.sld"


def _place(diagram: SldDiagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def _labels(diagram: SldDiagram, places) -> list[str]:
    return [diagram.components[i].label for i in places if diagram.components[i].label]


@pytest.fixture
def diagram() -> SldDiagram:
    return read_sld(FILES / "lf_load_scaling.sld")


def _apart(diagram: SldDiagram) -> SldDiagram:
    """T1 put elsewhere without its wires, and with it what it feeds without a source."""
    return draw.move(diagram, [_place(diagram, "T1")], 160, 0)


def test_loose_ends_are_found(diagram) -> None:
    ends = loose_ends(diagram.components)
    assert (528, 240) not in ends
    apart = set(loose_ends(_apart(diagram).components)) - set(ends)
    assert {(528, 240), (528, 272)} <= apart
    drawn = draw.add_line(draw.new_diagram(), "bus", [(96, 160), (320, 160)])
    drawn = draw.add_line(drawn, "wire", [(160, 160), (160, 240)])
    assert loose_ends(drawn.components) == [(160, 240)]
    drawn = draw.add_line(drawn, "wire", [(112, 224), (208, 224)])  # goes on behind it
    assert (160, 240) not in loose_ends(drawn.components)


def test_what_has_no_source_is_found(diagram) -> None:
    assert not unsupplied(diagram)
    apart = _apart(diagram)
    assert _labels(apart, unsupplied(apart)) == ["T1", "CT1", "Ld2"]
    text = no_source(apart, unsupplied(apart))
    assert text == "No feeder or generator is connected to T1, CT1 and Ld2"
    assert [name.place for name in named(apart, text)] == [
        _place(apart, label) for label in ("T1", "CT1", "Ld2")
    ]


def test_an_open_breaker_is_not_a_mistake() -> None:
    diagram = read_sld(FILES / "dynamic_unsupplied_loads.sld")
    assert "L2" in _labels(diagram, unsupplied(diagram))
    assert not unsupplied(diagram, breakers=False)


@pytest.mark.parametrize("name", ["earth_fault_z2", "lf_yd_earthed_fault",
                                  "iec_four_coupled_lines", "z012_synchronous_motor"])  # fmt: skip
def test_neutrals_and_coupled_lines_belong_to_the_network(name) -> None:
    assert not unsupplied(read_sld(FILES / f"{name}.sld"))


def test_a_study_tells_what_it_leaves_out(diagram) -> None:
    assert not run_study(diagram, Study("load-flow")).messages
    components = list(diagram.components)
    place = _place(diagram, "CT1")
    components[place] = replace(components[place], in_use=False)
    try:
        messages = run_study(
            replace(diagram, components=tuple(components)), Study("load-flow")
        ).messages
    except ValueError as error:
        messages = explain(replace(diagram, components=tuple(components)), str(error)).lines
    assert "No feeder or generator is connected to Ld2" in messages


def test_errors_are_explained(diagram) -> None:
    problem = explain(diagram, "transformer T1: the voltage V1 must be above 0")
    assert problem.places == (_place(diagram, "T1"),)
    assert not explain(diagram, "the load flow needs a feeder").places
    apart = _apart(diagram)
    problem = explain(apart, "Singular matrix")
    assert _labels(apart, problem.places) == ["T1", "CT1", "Ld2"]
    assert problem.lines[0] == "The equations of the network have no solution"
    assert "orange rings" in problem.lines[-1]
    fault = explain(apart, "Unknown fault bus id: 12")
    assert fault.lines[0].startswith("The fault is at a part")
    names = named(apart, "generator P: the voltage of Ld1 is wrong")
    assert not names  # what follows a colon has the names of parameters


def _network() -> SldDiagram:
    """A 20 kV feeder, a line and a load."""
    drawn = draw.add(draw.new_diagram(), "feeder_d_img", 160, 160)
    drawn = draw.add_line(drawn, "bus", [(144, 160), (480, 160)])
    drawn = draw.add(drawn, "Load_d_img", 192, 160)
    values = ((0, "Vpp", 20000), (2, "VA", 1e6), (2, "Vn", 20000))
    for place, name, value in values:
        drawn = change_parameter(drawn, place, name, str(value))
    return drawn


def test_a_line_that_is_bridged() -> None:
    diagram = read_sld(FILES / "relay_coordination.sld")
    assert not bridged(diagram) and not drawing_errors(diagram)
    place = next(i for i, c in enumerate(diagram.components)
                 if c.kind == "Transmission line/km" and c.in_use)  # fmt: skip
    line = diagram.components[place]
    (x, y), (to_x, to_y) = line.points[:2]
    joined = draw.add_line(diagram, "wire", [(x, y), (to_x, to_y)])
    assert bridged(joined) == (place,)
    message, = drawing_errors(joined)
    assert message.startswith(f"Both ends of {line.label} are at the same point of the network")
    assert [name.place for name in named(joined, message)] == [place]
    off = list(joined.components)
    off[place] = replace(line, in_use=False)
    assert not bridged(replace(joined, components=tuple(off)))


@pytest.mark.parametrize(("value", "wrong"), [
    ("20000", False), ("11547", False), ("34641", False), ("20", True), ("230000", True),
])  # fmt: skip
def test_a_voltage_far_from_that_of_the_network(value, wrong) -> None:
    """Neither the voltage from phase to earth nor sqrt(3) times it is a typing error."""
    diagram = change_parameter(_network(), 2, "Vn", value)
    found = drawing_errors(diagram)
    assert bool(found) is wrong
    assert not drawing_errors(diagram, loads=False)
    if wrong:
        assert found == [f"The voltage Vn of {diagram.components[2].label} is {value} V, "
                         "but the network has 20000 V there"]  # fmt: skip
    # the voltage of a load without power means nothing
    (only,) = drawing_errors(change_parameter(diagram, 2, "VA", "0"))
    assert only == f"The power VA of {diagram.components[2].label} is zero"


@pytest.mark.parametrize(("name", "kind", "parameter", "factor", "text"), [
    ("relay_coordination.sld", "Transmission line/km", "X", 10, "is it that of the whole line?"),
    ("relay_coordination.sld", "Transmission line/km", "X", 0.001, "less than any real line"),
    ("relay_coordination.sld", "Transmission line/km", "X", -1, "less than any real line"),
    ("relay_coordination.sld", "Transmission line/km", "S", 1e6, "S/km, more than any real line"),
    ("relay_coordination.sld", "Transmission line/km", "len", 0, "is 0 km"),
    ("iec_auxiliary_transformers.sld", "Transformator Y D", "X", 1000, "check X, V1 and VAn"),
    ("iec_auxiliary_transformers.sld", "Transformator Y D", "VAn", 0.001, "check X, V1 and VAn"),
    ("iec_auxiliary_transformers.sld", "Generator", 'X"', 0.001, 'check X", Vn and VAn'),
    ("dynamic_two_synchronous_motors.sld", "Synch.Motor", 'X"', 1000, 'check X", Vn and VAn'),
])  # fmt: skip
def test_values_far_from_real_ones(name, kind, parameter, factor, text) -> None:
    diagram = read_sld(FILES / name)
    place = next(i for i, c in enumerate(diagram.components) if c.kind == kind and c.in_use)
    value = float(diagram.components[place][parameter]) * factor
    message, = drawing_errors(change_parameter(diagram, place, parameter, f"{value:.6g}"))
    assert text in message
    assert [one.place for one in named(diagram, message)] == [place]


@pytest.mark.parametrize(("name", "kind", "parameter", "value", "text"), [
    ("eight_coupled_lines.sld", "Mutual impedance", "p93", 100, "The reactance of line 1 of MU1"),
    ("lf_transformer_connections.sld", "Load", "pf", -0.8, "supplies active power, as its pf"),
    ("lf_transformer_connections.sld", "Load", "VA", 0, "is zero"),
    ("relay_coordination.sld", "Transmission line/km", "R0", 0.001, "check R0 and X0"),
    ("relay_coordination.sld", "Transmission line/km", "X0", 0.001, "check R0 and X0"),
    ("relay_coordination.sld", "Transmission line/km", "len", 1500, "1500 km: is it in metres?"),
    ("relay_coordination.sld", "Transmission line/km", "R", 80, "The resistance of"),
    ("relay_coordination.sld", "Asynchronous Motor or Generator", "Pn", 500, "in kilowatts?"),
    ("relay_coordination.sld", "Asynchronous Motor or Generator", "Pn", 5e9, "5000 MW: Pn is in"),
    ("iec_auxiliary_transformers.sld", "Transformator Y D", "R", 500, "check R, V1 and VAn"),
    ("iec_auxiliary_transformers.sld", "Transformator Y D", "Io1", 5000, "Io1 is in amperes"),
    ("iec_auxiliary_transformers.sld", "Transformator Y D", "parall", 1000, "check parall"),
    ("lf_transformer_connections.sld", "Capacitor", "C", 20, "20 F: is it in microfarads?"),
    ("eight_coupled_lines.sld", "Mutual impedance", "p103", 0.1, "susceptance of line 2 of MU1"),
    ("eight_coupled_lines.sld", "Mutual impedance", "p4", 300, "of lines 1 and 2 of MU1"),
    ("iec_three_winding_system_voltages.sld", "Three-winding transformer", "X2", 880, "X2, V2 and"),
    ("iec_three_winding_system_voltages.sld", "Three-winding transformer", "X3", 0.1, "and VA"),
    ("iec_three_winding_system_voltages.sld", "Feeder", "X1", -4, "X1 of F1 is negative"),
    ("iec_three_winding_system_voltages.sld", "Feeder", "X1", 4000, "check Vpp, R1 and X1"),
])  # fmt: skip
def test_values_of_sources_and_of_components_with_more_ends(
    name, kind, parameter, value, text
) -> None:
    diagram = read_sld(FILES / name)
    place = next(i for i, c in enumerate(diagram.components) if c.kind == kind and c.in_use)
    message, = drawing_errors(change_parameter(diagram, place, parameter, str(value)))
    assert text in message
    assert [one.place for one in named(diagram, message)] == [place]


def test_a_capacitive_load_is_no_slip() -> None:
    diagram = read_sld(FILES / "lf_transformer_connections.sld")
    place = next(i for i, c in enumerate(diagram.components) if c.kind == "Load" and c.in_use)
    power = float(diagram.components[place]["VA"])
    supplies = change_parameter(diagram, place, "pf", "-0.8")
    assert not drawing_errors(supplies, loads=False)  # IEC 60909 does not use it
    assert not drawing_errors(change_parameter(supplies, place, "VA", str(-power)))
    # a negative VA alone stands for power that is supplied, as in Elplek's elgerd.sld
    assert not drawing_errors(change_parameter(diagram, place, "VA", str(-power)))


def test_an_infinite_bus_and_a_feeder_in_per_unit_are_no_slips() -> None:
    diagram = read_sld(FILES / "iec_three_winding_system_voltages.sld")
    place = next(i for i, c in enumerate(diagram.components) if c.kind == "Feeder")
    infinite = change_parameter(change_parameter(diagram, place, "R1", "0"), place, "X1", "0")
    assert drawing_errors(infinite) == []


def test_a_new_feeder_with_only_its_three_phase_fault() -> None:
    diagram = draw.add(draw.new_diagram(), "feeder_d_img", 160, 160)
    for name, value in (("Vpp", "69000"), ("S3ph", "1000e6"), ("X1/R1", "10")):
        rows = bases.table_in(diagram, (0,), bases.PHYSICAL, None, impedance_forms.FAULT).rows
        key = next(row.keys[0] for row in rows if row.name == name)
        diagram = bases.change_in(
            diagram, (0,), key, value, bases.PHYSICAL, None, impedance_forms.FAULT
        )
    message, = drawing_errors(diagram)
    assert message.startswith("The zero-sequence reactance X0 of ")
    assert "is 4347 times its positive-sequence impedance: check R0 and X0" in message
    assert [one.place for one in named(diagram, message)] == [0]
    assert drawing_errors(change_parameter(diagram, 0, "X0", "14")) == []


def test_how_large_the_zero_sequence_of_a_feeder_may_be() -> None:
    diagram = read_sld(FILES / "iec_three_winding_system_voltages.sld")
    place = next(i for i, c in enumerate(diagram.components) if c.kind == "Feeder")
    feeder = diagram.components[place]
    positive = abs(complex(float(feeder["R1"]), float(feeder["X1"])))

    def messages(x0: float, **others: str) -> list[str]:
        changed = change_parameter(diagram, place, "X0", str(x0))
        for name, value in others.items():
            changed = change_parameter(changed, place, name, value)
        return drawing_errors(changed)

    assert messages(99 * positive) == []  # earthed through a reactance
    assert "X0 of F1 is 101 times" in messages(101 * positive)[0]
    assert messages(1e6) == []  # not earthed, on purpose
    assert messages(101 * positive, Xg="1e6") == []


_NO_EARTH = "The fault has less than 1 A to earth: no neutral is earthed in its part of the network"


@pytest.mark.parametrize("method", ["dynamic", "iec"])
@pytest.mark.parametrize("fault", ["le", "lle"])
def test_a_neutral_of_which_only_one_value_was_set(method, fault) -> None:
    diagram = read_sld(FIRST_NETWORK)
    study = Study(method, fault, "B3")
    assert _NO_EARTH not in run_study(diagram, study).messages
    half = change_parameter(diagram, _place(diagram, "T1"), "Xg2", "1e6")
    messages = run_study(half, study).messages
    line = "The neutral of T1 is not earthed: Xg2 is 1000000 Ω, although Rg2 is 0 Ω"
    assert messages[:2] == (_NO_EARTH, line)
    assert _labels(half, [one.place for one in named(half, line)]) == ["T1"]
    assert _NO_EARTH not in run_study(half, replace(study, fault="3ph")).messages
    assert _NO_EARTH not in run_study(half, replace(study, fault_at="B1")).messages
    both = change_parameter(half, _place(diagram, "T1"), "Rg2", "1e6")  # on purpose
    messages = run_study(both, study).messages
    assert _NO_EARTH in messages and not any("The neutral of" in line for line in messages)


def test_only_the_neutrals_on_the_side_of_the_fault_are_told_of() -> None:
    diagram = read_sld(FIRST_NETWORK)
    for label, name in (("T1", "Xg2"), ("F1", "Rg")):
        diagram = change_parameter(diagram, _place(diagram, label), name, "1e6")
    for bus, source in (("B1", "F1"), ("B2", "T1"), ("B3", "T1")):
        lines = no_earth(diagram, bus, (0, 0, 0))
        assert len(lines) == 2 and f"The neutral of {source} is" in lines[1]
    assert no_earth(diagram, "B1", (3, 0, 0)) == []
    assert no_earth(diagram, None, (0, 0, 0)) == [_NO_EARTH]  # no short circuit is drawn


@pytest.mark.parametrize("symbol", ["Switch_d_img", "symbolv_a_img", "CurrTrafo_d_img"])
def test_a_wire_below_a_breaker_or_current_transformer(symbol) -> None:
    diagram = read_sld(FIRST_NETWORK)
    for add, told in ((draw.add, True), (insert, False)):
        drawn = add(diagram, symbol, 240, 256)
        place = len(drawn.components) - 1
        if drawn.components[place].kind != "Current Transformer":
            drawn = change_breaker(drawn, place, False)
        messages = drawing_errors(drawn)
        label = drawn.components[place].label
        line = f"A wire goes on below {label} and joins both ends: delete it there"
        assert messages == ([line] if told else [])
        if told:
            assert [one.place for one in named(drawn, line)] == [place]
            unused = change_use(drawn, place, False)
            assert drawing_errors(unused) == []
            branch = draw.add_line(drawn, "wire", [(240, 272), (320, 272)])
            assert line in drawing_errors(branch)


def test_another_way_around_a_breaker_is_no_slip() -> None:
    diagram = insert(read_sld(FIRST_NETWORK), "Switch_d_img", 240, 256)
    around = [(240, 256), (208, 256), (208, 288), (240, 288)]
    assert drawing_errors(draw.add_line(diagram, "wire", around)) == []


def test_a_neutral_behind_an_open_breaker_is_not_told_of() -> None:
    diagram = read_sld(FIRST_NETWORK)
    diagram = change_parameter(diagram, _place(diagram, "T1"), "Xg2", "1e6")
    between = ((240, 256), (240, 288))  # the wire from B2 to TL1
    kept = tuple(c for c in diagram.components if c.points != between)
    assert len(kept) == len(diagram.components) - 1
    diagram = draw.add(replace(diagram, components=kept), "Switch_d_img", 240, 256)
    place = next(i for i, c in enumerate(diagram.components) if c.kind == "Breaker")
    assert diagram.components[place].points == between
    assert len(no_earth(diagram, "B3", (0, 0, 0))) == 2
    assert no_earth(change_breaker(diagram, place, False), "B3", (0, 0, 0)) == [_NO_EARTH]


@pytest.mark.parametrize("method", ["iec", "dynamic"])
@pytest.mark.parametrize("fault", ["le", "lle"])
def test_the_buses_without_an_earthed_neutral(method, fault) -> None:
    diagram = read_sld(FIRST_NETWORK)
    study = Study(method, fault, fault_at=ALL_BUSES)
    line = ("A fault to earth has less than 1 A at B2 and B3: no neutral is earthed in that part of "
            "the network")  # fmt: skip
    assert line not in run_study(diagram, study).messages
    half = change_parameter(diagram, _place(diagram, "T1"), "Xg2", "1e6")
    messages = run_study(half, study).messages
    assert line in messages and sum("The neutral of T1 is" in one for one in messages) == 1
    assert _labels(half, [one.place for one in named(half, line)]) == ["B2", "B3"]
    assert line not in run_study(half, replace(study, fault="ll")).messages


def test_the_command_for_every_bus_tells_of_it_too(capsys) -> None:
    for method in ("iec", "superposition"):
        arguments = ["all-buses", str(FIRST_NETWORK), "--type", "lle", "--method", method]
        for change, told in (([], False), (["--set", "T1.Rg2=1e6"], True),
                             (["--set", "T1.Rg2=1e6", "--fault-impedance", "5"], False)):  # fmt: skip
            assert main([*arguments, *change]) == 0
            assert ("less than 1 A at B2 and B3" in capsys.readouterr().err) is told


def test_the_commands_tell_of_a_fault_without_an_earth(capsys) -> None:
    for command in ("fault", "iec"):
        arguments = [command, str(FIRST_NETWORK), "--type", "le", "--at", "B3"]
        assert main(arguments) == 0
        assert "neutral" not in capsys.readouterr().err
        assert main([*arguments, "--set", "T1.Rg2=1e6"]) == 0
        error = capsys.readouterr().err
        assert f"warning: {_NO_EARTH}" in error and "Rg2 is 1000000" in error


def _slip(diagram: SldDiagram, label: str) -> tuple[SldDiagram, list[str]]:
    """The diagram with a component moved away from all others, and the new messages."""
    place = _place(diagram, label)
    moved = draw.move(diagram, [place], 3000, 3000)
    return moved, [m for m in drawing_errors(moved) if m not in drawing_errors(diagram)]


@pytest.mark.parametrize("label", ["F1", "G1"])
def test_a_source_that_is_connected_to_nothing(label) -> None:
    moved, messages = _slip(read_sld(FILES / "relay_coordination.sld"), label)
    assert messages == [f"No other equipment is connected to {label}"]
    assert _labels(moved, [one.place for one in named(moved, messages[0])]) == [label]


def test_a_source_alone_can_be_a_whole_network() -> None:
    diagram = read_sld(FILES / "relay_coordination.sld")
    feeder = diagram.components[_place(diagram, "F1")]
    assert drawing_errors(replace(diagram, components=(feeder,))) == []


@pytest.mark.parametrize("label", ["q3", "d1", "zm11"])
def test_a_relay_without_a_current_transformer(label) -> None:
    _, messages = _slip(read_sld(FILES / "relay_coordination.sld"), label)
    assert messages == [f"No current transformer is at the place of {label}"]


@pytest.mark.parametrize("label", ["F1", "T1", "TL1", "Asm1", "Ld1"])
def test_a_component_on_top_of_the_same_one(label) -> None:
    diagram = read_sld(FILES / "relay_coordination.sld")
    twin = replace(diagram.components[_place(diagram, label)], label="twin")
    message, = drawing_errors(replace(diagram, components=(*diagram.components, twin)))
    assert message.startswith("twin: exactly on top of another component")


@pytest.mark.parametrize(("label", "study", "text"), [
    ("F1", Study("load-flow"), "the load flow needs a feeder"),
    ("", Study("dynamic", "3ph"), "The diagram has no short circuit in use"),
])  # fmt: skip
def test_what_is_missing_may_be_out_of_use(label, study, text) -> None:
    diagram = read_sld(FILES / "coordination_ground_current.sld")
    kind = "Feeder" if label else "Short Circuit"
    place = next(i for i, c in enumerate(diagram.components) if c.kind == kind)
    unused = change_use(diagram, place, False)
    with pytest.raises(ValueError) as error:
        run_study(unused, study)
    problem = explain(unused, str(error.value))
    assert problem.lines[0].startswith(text)
    assert problem.lines[1].startswith("Not in use: ")
    assert problem.places == (place,)


def test_the_command_line_tells_what_is_not_connected(tmp_path, capsys) -> None:
    diagram = read_sld(FILES / "coordination_ground_current.sld")
    moved = draw.move(diagram, [_place(diagram, "Ld2")], 3000, 3000)
    write_sld(moved, tmp_path / "slip.sld")
    assert main(["info", str(tmp_path / "slip.sld")]) == 0
    text = capsys.readouterr().out
    assert "ends that are not connected: " in text
    assert "warning: No feeder or generator is connected to Ld2" in text


def _far(messages) -> list[str]:
    return [line for line in messages if "far from the nominal" in line]


def _with_large_load(name: str) -> tuple[SldDiagram, SldDiagram]:
    diagram = read_sld(FILES / name)
    place = next(i for i, c in enumerate(diagram.components) if c.kind == "Load" and c.in_use)
    power = 1000 * float(diagram.components[place]["VA"])
    return diagram, change_parameter(diagram, place, "VA", f"{power:.6g}")


@pytest.mark.parametrize("study", [Study("initial-state"), Study("dynamic", "3ph", "B2")])
def test_a_load_that_no_network_can_feed(study) -> None:
    diagram, slip = _with_large_load("coordination_ground_current.sld")
    assert _far(run_study(diagram, study).messages) == []
    message, = _far(run_study(slip, study).messages)
    assert _labels(diagram, [one.place for one in named(diagram, message)]) == ["B2", "B3"]


def test_why_a_load_flow_has_no_solution() -> None:
    _, slip = _with_large_load("coordination_ground_current.sld")
    with pytest.raises(ValueError, match="did not converge") as error:
        run_study(slip, Study("load-flow"))
    lines = explain(slip, str(error.value)).lines
    assert "did not converge" in lines[0]
    assert len(_far(lines)) == 1


def test_a_feeder_with_the_voltage_of_another_level() -> None:
    diagram = read_sld(FILES / "lf_transformer_connections.sld")
    place = next(i for i, c in enumerate(diagram.components) if c.kind == "Feeder")
    voltage = 0.6 * float(diagram.components[place]["Vpp"])
    slip = change_parameter(diagram, place, "Vpp", f"{voltage:.6g}")
    assert len(_far(run_study(slip, Study("load-flow")).messages)) == 1


def test_buses_behind_an_open_breaker_have_no_voltage() -> None:
    diagram = read_sld(FILES / "iec_auxiliary_breakers.sld")
    messages = run_study(diagram, Study("load-flow")).messages
    assert _far(messages) == []


def test_a_line_of_one_kilometre_may_have_total_values() -> None:
    diagram = read_sld(FILES / "relay_coordination.sld")
    place = next(i for i, c in enumerate(diagram.components)
                 if c.kind == "Transmission line/km" and c.in_use)  # fmt: skip
    total = change_parameter(change_parameter(diagram, place, "len", "1"), place, "X", "25")
    total = change_parameter(total, place, "X0", "75")
    assert drawing_errors(total) == []


def test_messages_of_slips_in_a_study(tmp_path, capsys) -> None:
    diagram = change_parameter(_network(), 2, "Vn", "2000")
    text = "but the network has 20000 V there"
    assert any(text in line for line in run_study(diagram, Study("initial-state")).messages)
    write_sld(diagram, tmp_path / "slip.sld")
    assert main(["info", str(tmp_path / "slip.sld")]) == 0
    assert text in capsys.readouterr().out


def test_messages_of_slips_in_a_coordination() -> None:
    """They come after the result, which they may explain."""
    diagram = read_sld(FILES / "relay_coordination.sld")
    first, second = [c.label for c in diagram.components if "Current Transformer" in c.kind][:2]
    study = Study("coordination", coordination=Coordination(first, second, 1000.0))
    before = run_study(diagram, study)
    place = next(i for i, c in enumerate(diagram.components) if c.kind == "Load" and c.in_use)
    slip = change_parameter(change_parameter(diagram, place, "VA", "1"), place, "Vn", "1")
    result = run_study(slip, study)
    assert drawing_errors(slip) and not drawing_errors(diagram)
    assert result.messages[-1:] == tuple(drawing_errors(slip))
    assert not any("the network has" in line for line in (*before.messages, *result.summary))


def test_no_false_alarm_in_the_reference_diagrams() -> None:
    # G2 has X" = 0.11 ohm at 20 kV and 5 MVA, which its load flow does not use
    # and W3 has X3 = 0.5 ohm at 45 kV and 20 MVA, which has nothing to do with its ampacity
    made_up = {"negative_loads.sld": ["LG supplies active power,"],
               "lf_feeder_bus_generator.sld": ['The reactance X" of G2 is'],
               "ampacity_limits.sld": ["The reactance X3 of W3 is"],
               # there on purpose: relays that only conduct, and a generator without a load
               "iec_auxiliary_breakers.sld": ["No current transformer is"],
               "lf_parallel_tap_limits.sld": ["No other equipment is con"]}  # fmt: skip
    for path in sorted(FILES.glob("*.sld")):
        found = [line[:25] for line in drawing_errors(read_sld(path))]
        assert found == made_up.get(path.name, []), path.name


@pytest.fixture
def window():
    make_application([])
    window = MainWindow()
    window.resize(1200, 800)
    window.show()
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def test_the_window_shows_where_the_problem_is(window) -> None:
    window.open_file(FILES / "lf_load_scaling.sld")
    before = window.view._loose
    window.run_load_flow()
    assert window.result is not None and not window.view._marked
    window.view.select([_place(window.diagram, "T1")])
    window._move(160, 0, True)
    place = _place(window.diagram, "T1")
    assert window.result is not None and place in window.view._marked  # the rest has results
    assert window.view._loose != before
    assert "T1, CT1 and Ld2" in window.messages.toPlainText()
    assert "T1, CT1 and Ld2" in window.statusBar().currentMessage()
    window.view.select([])
    window.messages.anchorClicked.emit(QUrl(str(place)))
    assert window.view.selected_places() == [place]
    text = window.messages.toPlainText()
    window.set_theme("dark")
    window.set_theme("light")
    assert window.messages.toPlainText() == text
    window.view.grab()  # the marks are drawn
    window.changes.undo()
    assert window.result is not None and not window.view._marked
    window._show_error("generator T1 has no positive power P", window.study)
    assert window.view._marked == (place,)
    assert window.statusBar().currentMessage().startswith("Not calculated: generator T1")
    window.clear_results()
    assert not window.view._marked
    window.loose_action.trigger()
    assert not window.view.loose_shown
    other = MainWindow()
    assert not other.view.loose_shown  # it is remembered
    other.close()
