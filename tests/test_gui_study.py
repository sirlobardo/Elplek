"""The drawings and the studies of the graphical interface, which need no Qt."""

from __future__ import annotations

from math import dist
from pathlib import Path

import pytest

from elplek.gui.layout import free_place
from elplek.gui.study import Study, quantity, run_study
from elplek.gui.symbols import bounds, drawing
from elplek.sld import SldComponent, SldError, read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_symbols import SLD_PARAMETERS, SLD_SYMBOLS

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
_ONE = ("Ground", "Generator", "Synch.Motor", "Asynchronous Motor or Generator", "Load",
        "Load (current drain)", "Unsymmetrical load", "Feeder", "Short Circuit",
        "Terminating Star", "Grounding Impedance", "Voltmeter", "Ground current trafo",
        "Mho distance relay", "Polygonal distance relay", "PGQ Overcurrent relay",
        "Electromechanical relay", "Recloser relay", "User defined relay")  # fmt: skip
_THREE = ("Three-winding transformer", "Autotrafo")


def _component(symbol: str) -> SldComponent:
    shape = SLD_SYMBOLS[symbol]
    return SldComponent(
        symbol=symbol, kind=shape.kind, status=shape.kind, identifier="", label="X1",
        descriptions=(), comments=(), left=160 - shape.snap[0], top=160 - shape.snap[1],
        width=shape.width, height=shape.height, color=1, label_position=(0, 0),
        parameters=tuple(SLD_PARAMETERS[shape.kind][1]), reference_voltage=1.0,
        reference_power=1.0, extra_parameter=0, in_use=True, sections=(),
    )  # fmt: skip


def _distance(point, shape) -> float:
    """From a point to a horizontal or vertical part of a shape, or to its corners."""
    distances = [max(dist(point, p) - shape.size, 0) for p in shape.points]
    for (x1, y1), (x2, y2) in zip(shape.points, shape.points[1:]):
        if x1 == x2 and min(y1, y2) <= point[1] <= max(y1, y2):
            distances.append(abs(point[0] - x1))
        if y1 == y2 and min(x1, x2) <= point[0] <= max(x1, x2):
            distances.append(abs(point[1] - y1))
    return min(distances)


@pytest.mark.parametrize("symbol", [s for s in SLD_SYMBOLS if s not in ("mutual_a_img",)])
def test_drawings_reach_their_connection_points(symbol: str) -> None:
    component = _component(symbol)
    shapes = drawing(component)
    if component.kind == "Text":
        assert shapes  # it can be seen and selected, also without a text
        return
    if component.kind == "Mutual impedance":
        points = [p for i, p in enumerate(component.points) if i % 5 < 2]
    else:
        count = 1 if component.kind in _ONE else 3 if component.kind in _THREE else 2
        points = component.points[:count]
    for point in points:
        assert min(_distance(point, s) for s in shapes if s.kind != "text") < 0.01, point


@pytest.mark.parametrize(
    ("symbol", "expected"),
    [("PGQrelay_u_img", "GPQ"), ("PGQrelay_l_img", "GPQ"), ("Moto_u_img", "MS"),
     ("Asmot_l_img", "MAS")],
)  # fmt: skip
def test_texts_are_read_in_order_in_every_direction(symbol: str, expected: str) -> None:
    texts = [s for s in drawing(_component(symbol)) if s.kind == "text"]
    ordered = sorted(texts, key=lambda s: (s.points[0][1], s.points[0][0]))
    assert "".join(s.text for s in ordered) == expected


def test_a_text_moves_to_the_nearest_free_place() -> None:
    box = (0.0, 0.0, 20.0, 10.0)
    assert free_place(box, []) == box
    assert free_place(box, [((30.0, 0.0, 40.0, 10.0), 1.0)]) == box
    assert free_place(box, [((-50.0, 6.0, 70.0, 12.0), 1.0)]) == (0.0, -4.0, 20.0, 6.0)
    everywhere = ((-200.0, -200.0, 200.0, 200.0), 1.0)
    assert free_place(box, [everywhere]) == box


def test_labels_that_share_a_position_go_to_their_components() -> None:
    from elplek.gui.layout import label_places

    components = read_sld(CASES / "relays_last_cases.sld").components
    assert len({c.label_position for c in components if c.label}) == 1
    for component, (x, y) in zip(components, label_places(components)):
        if not component.label:
            continue
        assert abs(x - component.left) <= 40, component.label
        assert abs(y - component.top) <= 40, component.label

    components = read_sld(CASES / "relay_coordination.sld").components
    for component, place in zip(components, label_places(components)):
        if component.label:
            assert place == component.label_position


@pytest.mark.parametrize("method", ["load-flow", "initial-state"])
def test_a_sum_current_transformer_has_its_sum_without_a_fault(method) -> None:
    diagram = read_sld(CASES / "relays_at_sum_transformers.sld")
    kinds = {c.label: c.kind for c in diagram.components if c.in_use}
    frame = run_study(diagram, Study(method)).frames[0]
    summed = [r for r in frame.rows if kinds.get(r[0]) == "Sum Current Transformer"]
    others = [r for r in frame.rows if kinds.get(r[0]) == "Current Transformer"]
    column = frame.columns.index("Sum")
    assert summed and others
    assert all(row[column] == "0 A ∠ 0.0°" for row in summed)
    assert all(row[column] == "" for row in others)


def test_all_reference_diagrams_can_be_drawn() -> None:
    files = sorted(CASES.glob("*.sld"))
    assert files
    for file in files:
        diagram = read_sld(file)
        for component in diagram.components:
            left, top, right, bottom = bounds(drawing(component))
            assert right > left and bottom > top, (file.name, component.label)


def test_an_overcurrent_relay_beside_a_bus_does_not_touch_it() -> None:
    from elplek.gui.layout import obstacles
    from elplek.gui.symbols import drawings

    components = read_sld(CASES / "relay_coordination.sld").components
    shapes = {c.label: s for c, s in zip(components, drawings(components)) if c.label}
    buses = [box for c in components if c.kind == "bus" for box in obstacles(drawing(c))]
    relays = [c.label for c in components if c.kind == "relay"]
    assert {"d12", "d13"} <= set(relays)
    for relay in relays:
        for left, top, right, bottom in obstacles(shapes[relay]):
            for bus in buses:
                apart = max(bus[0] - right, left - bus[2], bus[1] - bottom, top - bus[3])
                assert apart > 1.9, relay
    # and it is about as large as the combined ones
    (x, y), _, (right, bottom), *_ = next(s for s in shapes["d12"] if len(s.points) == 5).points
    (x1, y1), _, (x2, y2), *_ = next(s for s in shapes["q3"] if len(s.points) == 5).points
    assert right - x == x2 - x1 and abs((bottom - y) - (y2 - y1)) <= 1
    # but the line of a current transformer above a relay reaches its box
    box = next(s for s in shapes["d12"] if len(s.points) == 5)
    line = shapes["d12"][-1]
    assert line.points[1][1] == min(y for _, y in box.points)
    assert line.points[0] in [point for s in shapes["CT13"] for point in s.points]
    assert len(shapes["d13"]) == len(shapes["d12"]) - 1


def test_the_line_of_a_current_transformer_reaches_a_combined_relay_below() -> None:
    from elplek.gui.symbols import drawings

    components = read_sld(CASES / "relay_parameter_groups_recloser.sld").components
    shapes = {c.label: s for c, s in zip(components, drawings(components)) if c.label}
    for transformer, relay in (("CT37", "RC"), ("CT38", "UD")):
        line = shapes[relay][-1]
        assert line.points[0] in [point for s in shapes[transformer] for point in s.points]
        box = [shape for shape in shapes[relay] if len(shape.points) == 5]
        assert line.points[1][1] == min(y for shape in box for _, y in shape.points)


def test_the_tick_of_a_combined_relay_is_where_it_gets_its_current() -> None:
    from elplek.gui.symbols import _RELAYS, drawings
    from elplek.sld_relays import _current_point
    from elplek.sld_symbols import SLD_SYMBOLS

    symbols = [name for name, symbol in SLD_SYMBOLS.items() if symbol.kind in _RELAYS]
    assert len(symbols) == 24
    for symbol in symbols:
        relay = _component(symbol)
        tick, *others = drawing(relay)
        assert tick.points[0] == _current_point(relay), symbol
        box = next(s for s in reversed(others) if s.kind == "line" and len(s.points) == 5)
        assert tick.points[1][0] == min(x for x, _ in box.points), symbol
        assert min(y for _, y in box.points) <= tick.points[1][1]
        assert tick.points[1][1] <= max(y for _, y in box.points)

    # beside its current transformer it continues the line of that
    components = read_sld(CASES / "distance_open_breakers.sld").components
    shapes = {c.label: s for c, s in zip(components, drawings(components)) if c.label}
    for transformer, relay in (("CB1", "ZB1"), ("CB2", "ZB2"), ("CM2", "ZM2")):
        tick = shapes[relay][0]
        assert tick.role == "measure"
        assert tick.points[0] in [point for s in shapes[transformer] for point in s.points]
    alone = [c for c in components if c.label != "CB1"]
    shapes = {c.label: s for c, s in zip(alone, drawings(alone)) if c.label}
    assert shapes["ZB1"][0].role == "main"


def test_open_and_closed_breakers_differ() -> None:
    from dataclasses import replace

    for symbol, closed, opened in (
        ("Switch_d_img", "wire", "Breaker"),
        ("symbolv_a_img", "breaker-2", "open"),
    ):
        component = _component(symbol)
        assert drawing(replace(component, status=closed)) != drawing(
            replace(component, status=opened)
        )


@pytest.mark.parametrize(
    ("symbol", "contact", "blade"),
    [("Switch_d_img", (16, 8), (8, 11)), ("Switch_u_img", (16, 24), (8, 21)),
     ("Switch_r_img", (8, 16), (11, 8)), ("Switch_l_img", (24, 16), (21, 8))],
)  # fmt: skip
def test_the_contact_of_a_breaker_is_where_elplek_has_it(symbol, contact, blade) -> None:
    lines = [s.points for s in drawing(_component(symbol)) if s.kind == "line"]
    crossed = [((a[0] + b[0]) / 2 - 160, (a[1] + b[1]) / 2 - 160) for a, b in lines[2:4]]
    assert crossed == [contact, contact]
    assert (lines[4][-1][0] - 160, lines[4][-1][1] - 160) == blade


def test_the_tertiary_winding_shows_its_connection() -> None:
    from dataclasses import replace

    from elplek.gui.symbols import _connections

    place = SLD_PARAMETERS["Three-winding transformer"][0].index("type")
    for symbol, kind, expected in (
        ("Trafo3w_d_img", 1.0, "YYY"),
        ("Trafo3w_d_img", 2.0, "YYD"),
        ("Trafo3c_d_img", 2.0, "YDY"),
    ):
        component = _component(symbol)
        values = list(component.parameters)
        values[place] = kind
        assert _connections(replace(component, parameters=tuple(values))) == expected
    assert _connections(_component("TrafoDY_r_img")) == "DY"
    assert _connections(_component("trafoyy_d_img")) == "YY"


def test_quantities_have_four_digits_and_a_prefix() -> None:
    assert quantity(12345, "A") == "12.35 kA"
    assert quantity(999.99, "A") == "1 kA"
    assert quantity(-2.5e6, "W") == "-2.5 MW"
    assert quantity(4.9e-6, "A") == "0 A"


def _values(result, label: str, frame: int = 0) -> dict[str, str]:
    shown = result.frames[frame]
    row = next(row for row in shown.rows if row[0] == label)
    assert len(row) == len(shown.columns)
    return dict(zip(shown.columns, row))


def test_dynamic_fault_shows_the_results_of_the_port() -> None:
    diagram = read_sld(CASES / "relays_last_cases.sld")
    result = run_study(diagram, Study("dynamic", "lle"))
    fault = solve_sld_dynamic_fault(diagram, "double_line_to_ground_ab")
    assert [frame.time for frame in result.frames] == list(fault.times)
    for step in (0, 10):
        shown = _values(result, "Fault", step)["Ia"]
        assert shown.startswith(quantity(abs(fault.fault_currents[step][0]), "A") + " ∠")
    notes = result.frames[0].notes
    kinds = {diagram.components[index].kind for index in notes}
    assert "Short Circuit" in kinds and "Current Transformer" in kinds
    assert any(text.startswith("tP ") and text.endswith(" s") for text in notes.values())


def _elplek_times(name: str) -> dict[str, list[str]]:
    text = (CASES.parent / "exports" / "relays_last_cases_times.txt").read_text(encoding="utf-8")
    body = text.split(f"== {name}\n")[1].split("==")[0]
    return {label: times for label, *times in map(str.split, filter(None, body.splitlines()))}


@pytest.mark.parametrize("triple", [False, True])
def test_relays_show_the_time_of_each_module_as_elplek(triple: bool) -> None:
    diagram = read_sld(CASES / "relays_last_cases.sld")
    study = Study("dynamic", "ll", three_times_negative=triple)
    frame = run_study(diagram, study).frames[0]
    name = f"dynamic, line_to_line_ab, {'3*I2' if triple else 'I2'}"
    assert [c for c in frame.columns if c[0] == "t"][:2] == ["tP", "tP (2)"]
    for label, times in _elplek_times(name).items():
        place = next(i for i, c in enumerate(diagram.components) if c.label == label)
        note = frame.notes.get(place, "")
        shown = {}
        for line in note.splitlines():
            module, values = line.removesuffix(" s").split(" ", 1)
            shown[module] = [value.replace("–", "-") for value in values.split(" · ")]
        units = 2 if len(times) == 6 else 1
        for number, module in enumerate(("tP", "tG", "tQ")):
            expected = times[number * units : (number + 1) * units]
            values = (shown.get(module, []) + ["-", "-"])[:units]
            for read, value in zip(expected, values):
                if read == "-" or value == "-":
                    assert read in (value, "?"), (label, module)
                elif read != "?":
                    assert abs(float(value) - float(read)) < 0.0101, (label, module)


def test_the_module_that_acts_first_is_marked() -> None:
    diagram = read_sld(CASES / "relays_last_cases.sld")
    frame = run_study(diagram, Study("dynamic", "ll", three_times_negative=False)).frames[0]
    marked = [
        (diagram.components[index].label, text)
        for index, pieces in frame.pieces.items()
        for text, module in pieces
        if module == "first"
    ]
    assert marked == [("PG4", "1.06")]  # as on Elplek's screen
    for index, pieces in frame.pieces.items():
        assert "".join(text for text, _ in pieces) == frame.notes[index]


def test_iec_fault_at_a_bus_shows_the_results_of_the_port() -> None:
    diagram = read_sld(CASES / "relay_coordination.sld")
    result = run_study(diagram, Study("iec", "3ph", "B2"))
    solution = solve_sld_iec_fault(diagram, "three_phase", fault_at="B2").solution
    values = _values(result, "Fault")
    assert values["Peak ip"] == quantity(solution.peak_current, "A")
    assert values["Breaking Ib"] == quantity(solution.breaking_current, "A")
    place = next(i for i, c in enumerate(diagram.components) if c.label == "B2")
    current = max(abs(value) for value in solution.fault.phase_currents)
    assert result.frames[0].notes[place] == f"I″ {quantity(current, 'A')}"


def test_load_flow_shows_the_voltages_of_the_buses() -> None:
    diagram = read_sld(CASES / "relay_coordination.sld")
    result = run_study(diagram, Study("load-flow"))
    flow = solve_sld_load_flow(diagram)
    place = next(i for i, c in enumerate(diagram.components) if c.label == "B2")
    voltage = 3**0.5 * abs(flow.load_flow.bus_voltages[flow.data.nodes[place][0]])
    assert result.frames[0].notes[place] == quantity(voltage, "V")
    assert result.frames[0].columns == ("Component", "U", "I", "P", "Q")
    assert _values(result, "B2")["U"].startswith(quantity(voltage, "V"))
    assert _values(result, "T1 (2)")["P"] == quantity(flow["T1"].powers[1].real, "W")
    assert result.place is None


def test_a_sum_current_transformer_shows_the_sum() -> None:
    for file in sorted(CASES.glob("relays*.sld")):
        diagram = read_sld(file)
        sums = [i for i, c in enumerate(diagram.components)
                if c.kind == "Sum Current Transformer" and c.in_use and c.label]  # fmt: skip
        if sums and any(c.kind == "Short Circuit" and c.in_use for c in diagram.components):
            break
    else:
        pytest.fail("no diagram with a sum current transformer")
    result = run_study(diagram, Study("iec", "3ph"))
    assert result.frames[0].notes[sums[0]] == "Σ 0 A"
    assert _values(result, diagram.components[sums[0]].label)["Sum"].startswith("0 A")


def test_a_refused_study_gives_the_error_of_the_port() -> None:
    with pytest.raises(SldError, match="no positive power P"):
        run_study(read_sld(CASES / "relays_last_cases.sld"), Study("load-flow"))
