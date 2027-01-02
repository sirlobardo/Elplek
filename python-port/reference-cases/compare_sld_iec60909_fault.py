"""Compare IEC 60909 faults calculated from a diagram with Elplek's values.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_iec60909_fault.py

The values are those of `compare_iec60909_fault.py`, which gives the networks by
hand. Here the input is ``lf_yd_earthed_fault.sld``, read with `read_sld`.

Elplek's diagram was edited on the screen for those readings and not saved, so
there is no file for each case. `drawing` makes the same changes to the diagram
read: parameters, components not in use, other components in place of T1 and of
the motor, and the line TL1. Only the place of the added symbols is ours. A
few cases are the saved diagram with nothing changed but the place of the short
circuit; they are named "saved diagram".

The faults on lines with mutual impedances have a diagram of their own, with the
components drawn in one of the four directions in turn. The limits are those of the
other comparison.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import compare_iec60909_fault as readings  # noqa: E402
from elplek.elplek_iec60909 import IecFeeder  # noqa: E402
from elplek.sld import SldComponent, SldDiagram, read_sld  # noqa: E402
from elplek.sld_iec60909 import solve_sld_iec_fault  # noqa: E402
from elplek.sld_symbols import SLD_PARAMETERS, SLD_SYMBOLS  # noqa: E402

B3, B1, LINE, TERTIARY = readings.B3, readings.B1, readings.LINE, readings.TERTIARY
SAVED = read_sld(HERE / "sld" / "lf_yd_earthed_fault.sld")

# Connection points on the drawing
T1_PRIMARY = (368, 240)
T1_SECONDARY = (368, 272)
MOTOR = (368, 384)
B1_LEFT = (368, 320)
B3_RIGHT = (448, 144)
TERTIARY_POINT = (384, 256)
SHORT_CIRCUIT = {B3: (416, 144), B1: (432, 320), TERTIARY: TERTIARY_POINT}

YD = {
    "V1": 20000, "V2": 6000, "X": 2, "R": 0.2, "Io1": 1, "X0": 1.6, "R0": 0.3,
    "Rg1": 0.5, "Xg1": 0.5, "VAn": 25e6,
}  # fmt: skip
_B1_SIDE = {"Rg2": 0.05, "Xg2": 0.05}
CONNECTIONS = {
    "Y-D": ("TrafoYD_d", YD),
    "D-Y": ("TrafoDY_d", {**YD, **_B1_SIDE}),
    "D-Y +30": ("TrafoDY_d", {**YD, **_B1_SIDE, "+30?": 1}),
    "Y-Y": ("trafoyy_d", {**YD, **_B1_SIDE}),
    "D-D": ("TrafoDD_d", YD),
}
THREE_WINDING = {
    "V1": 20000, "V2": 6000, "V3": 10000, "X1": 2, "X3": 3, "X2": 0.2, "R1": 0.1, "R2": 0.012,
    "R3": 0.03, "VA": 25e6, "Z0_12": 0.8, "Z0_13": 0.9, "Z0_23": 0.85, "R1g": 0.5, "X1g": 0.5,
    "R2g": 0.05, "X2g": 0.05, "R3g": 0.1, "X3g": 0.2,
}  # fmt: skip
THREE_WINDINGS = {
    "Y-Y-Y": {"type": 1},
    "Y-Y-D": {"type": 2},
    "Y-Y-D +30": {"type": 2, "phase": 1},
}
SYNCHRONOUS_MOTOR = {
    "Vn": 6300, "VAn": 3e6, "Rs": 0.03, "Xd": 20, "X'": 4, 'X"': 2, "Xq'": 5, 'Xq"': 2.6,
}  # fmt: skip
TERTIARY_MOTOR = {
    "Vn": 10000, "VAn": 4e6, "Rs": 0.05, "Xd": 50, "X'": 10, 'X"': 5, "Xq'": 12, 'Xq"': 6,
}  # fmt: skip
AUTOTRANSFORMER = {
    "V1": 20000, "V2": 6000, "X1": 2, "R1": 0.2, "Rg": 0.5, "Xg": 0.5, "V3": 10000,
    "X2": 0.3, "R2": 0.03, "X3": 1, "R3": 0.1,
}  # fmt: skip
LINE_DATA = {"R": 0.1, "S": 1e-3, "X": 0.35, "len": 5, "R0": 0.25, "X0": 1.2}


def _changed(component: SldComponent, **parameters: float) -> SldComponent:
    values = list(component.parameters)
    names = SLD_PARAMETERS[component.kind][0]
    for name, value in parameters.items():
        values[names.index(name)] = float(value)
    return replace(component, parameters=tuple(values))


def _drawn(symbol: str, label: str, point: tuple[int, int], parameters: dict) -> SldComponent:
    """A component with Elplek's default values and its first terminal at a point."""
    shape = SLD_SYMBOLS[f"{symbol}_img"]
    component = replace(
        SAVED.find("T1"),
        symbol=f"{symbol}_img",
        kind=shape.kind,
        status=shape.kind,
        label=label,
        left=0,
        top=0,
        width=shape.width,
        height=shape.height,
        parameters=SLD_PARAMETERS[shape.kind][1],
    )
    x, y = component.points[0]
    component = replace(component, left=point[0] - x, top=point[1] - y)
    assert component.points[0] == point
    return _changed(component, **parameters)


def _wire(start: tuple[int, int], end: tuple[int, int]) -> SldComponent:
    symbol = "wirev_a" if start[0] == end[0] else "wireh_a"
    wire = _drawn(symbol, "", start, {})
    length = max(end[0] - start[0], end[1] - start[1])
    wire = replace(wire, **{"height" if symbol == "wirev_a" else "width": length})
    assert wire.points == (start, end)
    return wire


def drawing(
    *,
    short_circuit: tuple[int, int],
    unused: tuple[str, ...] = ("Ld2",),
    instead: dict[str, SldComponent] | None = None,
    added: tuple[SldComponent, ...] = (),
    **parameters: dict[str, float],
) -> SldDiagram:
    """The saved diagram with the short circuit moved and these changes."""
    components = []
    for component in SAVED.components:
        label = component.label
        if component.kind == "Short Circuit":
            x, y = component.points[0]
            component = replace(
                component,
                left=component.left + short_circuit[0] - x,
                top=component.top + short_circuit[1] - y,
            )
        elif instead and label in instead:
            component = instead[label]
        elif label in unused:
            component = replace(component, in_use=False)
        if label and label in parameters:
            component = _changed(component, **parameters[label])
        components.append(component)
    return replace(SAVED, components=(*components, *added))


@dataclass(frozen=True)
class Case:
    """``bus``, ``phases`` and ``scale`` as for `readings.box_errors`."""

    diagram: SldDiagram
    fault_type: str
    bus: int
    phases: dict[str, dict[str, float]]
    options: dict[str, bool] = field(default_factory=dict)
    scale: float = 1.0

    def errors(self) -> dict[str, tuple[float, float]]:
        result = solve_sld_iec_fault(self.diagram, self.fault_type, **self.options)
        return readings.box_errors(result.solution, self.bus, self.phases, self.scale)


def _three_winding(connection: str, **parameters: float) -> dict[str, SldComponent]:
    """T14 in place of T1; `TERTIARY_SIDE` connects its other windings."""
    values = {**THREE_WINDING, **THREE_WINDINGS[connection], **parameters}
    return {"T1": _drawn("Trafo3w_d", "T14", T1_PRIMARY, values)}


TERTIARY_SIDE = (
    _wire((352, 256), (352, 320)),
    _wire((352, 320), B1_LEFT),
    _drawn("Moto_d", "MS2", TERTIARY_POINT, TERTIARY_MOTOR),
)


COUPLED_PLACES = {
    readings.F9_BUS: "F9's bus",
    readings.MIDDLE_1: "line 1",
    readings.MIDDLE_2: "line 2",
}


def coupled(count: int, third: bool, bus: int, direction: str) -> SldDiagram:
    """F8 and F9 with two or three lines between them, drawn like `mutual8`."""
    values = {"p1": count, "p90": 0.3}
    for pair, (length, impedance) in enumerate(readings.MUTUAL_DATA):
        data = (length, impedance.real, impedance.imag)
        values |= {f"p{2 + 3 * pair + i}": value for i, value in enumerate(data)}
    for line, (length, impedance, zero, susceptance) in enumerate(readings.COUPLED_LINES):
        data = (length, impedance.real, impedance.imag, zero.real, zero.imag, susceptance)
        values |= {f"p{91 + 7 * line + i}": value for i, value in enumerate(data)}
    lines = _drawn(f"mutual8_{direction}", "MU1", (320, 320), values)

    def point(line: int, place: int) -> tuple[int, int]:
        """``place`` is 0 for the upstream end, 1 for the downstream one, 2 for the middle."""
        return lines.points[5 * line + place]

    def bar(place: int, last: int) -> SldComponent:
        return _wire(point(0, place), point(last, place))

    def feeder(label: str, at: tuple[int, int], data: IecFeeder) -> SldComponent:
        impedances = (("1", data.impedance), ("2", data.negative), ("0", data.zero))
        parameters = {"Vpp": data.nominal_voltage}
        for name, value in impedances:
            parameters |= {f"R{name}": value.real, f"X{name}": value.imag}
        return _drawn("feeder_d", label, at, parameters)

    first, second = readings.COUPLED_FEEDERS
    place = {
        readings.F9_BUS: point(0, 1),
        readings.MIDDLE_1: point(0, 2),
        readings.MIDDLE_2: point(1, 2),
    }[bus]
    return replace(
        SAVED,
        components=(
            _drawn("Short_d", "", place, {}),
            lines,
            bar(0, count - 1),
            bar(1, count - 1 if third else 1),
            feeder("F8", point(0, 0), first),
            feeder("F9", point(0, 1), second),
        ),
    )


def _place(bus: int) -> str:
    return {B3: "B3", B1: "B1", LINE: "the line", TERTIARY: "the tertiary"}[bus]


def cases() -> Iterator[tuple[str, Case]]:
    for (power, correction, bus, fault_type), phases in readings.READINGS.items():
        options = {"impedance_correction": correction}
        diagram = drawing(short_circuit=SHORT_CIRCUIT[bus], unused=(), T1={"VAn": power})
        name = "saved diagram" if power == 1 else f"{power:g} VA"
        yield (
            f"{name}, correction {correction}, {fault_type} on {_place(bus)}",
            Case(diagram, fault_type, bus, phases, options),
        )

    station = {"unused": ("Ld2", "Asm1")}
    for (voltage, bus, fault_type), phases in readings.STATION_READINGS.items():
        diagram = drawing(
            short_circuit=SHORT_CIRCUIT[bus], T1={"VAn": 25e6, "Vs1": voltage or 0}, **station
        )
        yield (
            f"power station, Vs1 {voltage}, {fault_type} on {_place(bus)}",
            Case(diagram, fault_type, bus, phases),
        )

    for (parallel, position, fault_type), phases in readings.LINE_READINGS.items():
        line = _drawn(
            "Trline_r", "TL1", B3_RIGHT, {**LINE_DATA, "s1": position, "parall": parallel}
        )
        (x1, y1), (x2, _) = line.points
        diagram = drawing(
            short_circuit=((x1 + x2) // 2 if position < 1 else x2, y1),
            T1={"VAn": 25e6},
            added=(line,),
            **station,
        )
        yield (
            f"{parallel} line(s), {fault_type} at {position:.0%}",
            Case(diagram, fault_type, LINE, phases),
        )

    def transformer(connection: str, **parameters: float) -> dict[str, SldComponent]:
        symbol, values = CONNECTIONS[connection]
        names = SLD_PARAMETERS[SLD_SYMBOLS[f"{symbol}_img"].kind][0]
        values = {name: value for name, value in values.items() if name in names}
        return {"T1": _drawn(symbol, "T1", T1_PRIMARY, {**values, **parameters})}

    for (connection, bus, fault_type), phases in readings.CONNECTION_READINGS.items():
        diagram = drawing(short_circuit=SHORT_CIRCUIT[bus], instead=transformer(connection))
        yield (
            f"{connection}, {fault_type} on {_place(bus)}",
            Case(diagram, fault_type, bus, phases),
        )

    motor = {"Asm1": _drawn("Moto_d", "MS1", MOTOR, SYNCHRONOUS_MOTOR)}
    for (correction, bus, fault_type), phases in readings.SYNCHRONOUS_READINGS.items():
        diagram = drawing(
            short_circuit=SHORT_CIRCUIT[bus], instead={**transformer("D-D"), **motor}
        )
        yield (
            f"synchronous motor, correction {correction}, {fault_type} on {_place(bus)}",
            Case(diagram, fault_type, bus, phases, {"impedance_correction": correction}),
        )

    for key, phases in readings.THREE_WINDING_READINGS.items():
        connection, correction, bus, fault_type = key
        diagram = drawing(
            short_circuit=SHORT_CIRCUIT[bus],
            instead={**_three_winding(connection), **motor},
            added=TERTIARY_SIDE,
        )
        yield (
            f"{connection}, correction {correction}, {fault_type} on {_place(bus)}",
            Case(diagram, fault_type, bus, phases, {"impedance_correction": correction}),
        )

    for key, phases in readings.LOW_VOLTAGE_READINGS.items():
        connection, voltage, power, induction, correction, bus, fault_type = key
        t14 = _three_winding(
            connection, V2=voltage, V3=100, X1=24, X3=30, X2=0.004 if voltage == 400 else 0.025,
            R1=2, R2=0.001, R3=0.0002, VA=1e6,
        )  # fmt: skip
        changes = {"G1": {"Vn": voltage, "VAn": power}}
        if induction is None:
            low = _changed(motor["Asm1"], Vn=voltage, VAn=5e4)
            t14["Asm1"] = low
        else:
            changes["Asm1"] = {"Vn": induction, "Pn": 5e4}
        second = _changed(TERTIARY_SIDE[2], Vn=100, VAn=1000)
        diagram = drawing(
            short_circuit=SHORT_CIRCUIT[bus],
            instead=t14,
            added=(*TERTIARY_SIDE[:2], second),
            **changes,
        )
        name = f"{voltage} V, {connection}, G1 {power:g} VA, motor {induction}"
        yield (
            f"{name}, correction {correction}, {fault_type} on {_place(bus)}",
            Case(diagram, fault_type, bus, phases, {"impedance_correction": correction}),
        )

    for key, phases in readings.PARALLEL_READINGS.items():
        connection, generators, transformers, no_load, in_station, bus, fault_type = key
        diagram = drawing(
            short_circuit=SHORT_CIRCUIT[bus],
            instead=transformer(connection, Io1=no_load, parall=transformers),
            G1={"paral": generators},
            **(station if in_station else {}),
        )
        yield (
            f"{generators} G1, {transformers} {connection} T1, Io1 {no_load} A, "
            f"station {in_station}, {fault_type} on {_place(bus)}",
            Case(
                diagram,
                fault_type,
                bus,
                phases,
                scale=0.05 if connection == "Y-Y" or no_load == 50 else transformers,
            ),
        )

    two = {"G1": {"paral": 2}}
    for (tertiary, bus, fault_type), phases in readings.AUTOTRANSFORMER_READINGS.items():
        unit = _drawn(
            "Autotrafo_a", "AT1", T1_PRIMARY, {**AUTOTRANSFORMER, "D": int(tertiary == "D")}
        )
        assert unit.points[:3] == (T1_PRIMARY, T1_SECONDARY, TERTIARY_POINT)
        diagram = drawing(
            short_circuit=SHORT_CIRCUIT[bus], instead={"T1": unit}, added=TERTIARY_SIDE[2:], **two
        )
        yield (
            f"autotransformer, {tertiary} tertiary, {fault_type} on {_place(bus)}",
            Case(diagram, fault_type, bus, phases, scale=0.05),
        )

    for (kind, bus, fault_type), phases in readings.IDEAL_READINGS.items():
        options, added = {"ideal_transformers": True}, ()
        if kind.startswith("1:1"):
            values = {"+30?": int(kind.endswith("+30")), "grnd": int("earthed" in kind)}
            unit = {"T1": _drawn("YDideal_a", "YD1", T1_PRIMARY, values)}
            options, added = {}, (_wire((368, 256), T1_SECONDARY),)
        elif kind in THREE_WINDINGS:
            unit, added = _three_winding(kind), TERTIARY_SIDE
        else:
            unit = transformer(kind)
        diagram = drawing(short_circuit=SHORT_CIRCUIT[bus], instead=unit, added=added, **two)
        yield (
            f"ideal {kind}, {fault_type} on {_place(bus)}",
            Case(diagram, fault_type, bus, phases, options, scale=0.005),
        )

    for number, (key, phases) in enumerate(readings.COUPLED_READINGS.items()):
        count, third, bus, fault_type = key
        direction = "drul"[number % 4]
        yield (
            f"{count} coupled lines ({direction}){'' if third else ', line 3 open'}, "
            f"{fault_type} on {COUPLED_PLACES[bus]}",
            Case(coupled(count, third, bus, direction), fault_type, bus, phases, scale=0.005),
        )


CASES = dict(cases())


def main() -> None:
    count = 0
    for name, case in CASES.items():
        errors = case.errors()
        count += len(errors)
        worst = max(errors, key=lambda box: errors[box][0] / errors[box][1])
        error, limit = errors[worst]
        print(f"{name}: worst {worst}, error {error:.4g} A (limit {limit:.4g})")
        for box, (error, limit) in errors.items():
            assert error <= limit, (name, box, error, limit)
    print(f"{len(CASES)} faults, {count} values")


if __name__ == "__main__":
    main()
