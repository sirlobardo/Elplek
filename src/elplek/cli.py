"""A command line for Elplek's diagrams (``.sld`` files).

    pyplek info network.sld
    pyplek fault network.sld --type le --ct
    pyplek iec network.sld --type 3ph --at B2
    pyplek load-flow network.sld --tap-changers
    pyplek fault network.sld --type le --set F1.X1=0.45 --set T1.Rg1=10
    pyplek relays network.sld --type ll
    pyplek distance network.sld --type le
    pyplek export network.sld --atp network.atp
    pyplek z012 network.sld
    pyplek matrices network.sld --matrix zbus --sequence positive
    pyplek all-buses network.sld --method superposition --type le
    pyplek initial-state network.sld
    pyplek open-line network.sld --phases 2
    pyplek coordination network.sld --reference CT7 --measurement CT8 --setting 100
    pyplek impedance-sum network.sld TL1 TL2
    pyplek k0 network.sld TL1
    pyplek complex div 0.1+0.4j 2@30
    pyplek write network.sld copy.sld
    pyplek capacitor --reactive-power 300000
    pyplek per-unit --base-kv 20 --base-mva 100 --first 8
    pyplek feeder --voltage 13800 --power 500e6 --x-r 10
    pyplek transformer --voltage 13800 --power 1e6 --z 5 --x-r 6
    pyplek bench diagrams/ --calc fault,iec --repeat 10
    pyplek check -k relay

Currents are in amperes and voltages in volts, written as magnitude and angle in degrees,
or as real and imaginary parts with ``--csv``. Warnings of the calculation go to the error
stream; a diagram that the port refuses ends the command with status 1.
"""

from __future__ import annotations

import argparse
import csv
import sys
import warnings
from cmath import phase
from collections import Counter
from collections.abc import Iterable, Sequence
from math import degrees, isfinite
from pathlib import Path

from .bench import CALCULATIONS, benchmark
from .capacitor_bank import CONNECTIONS, capacitor_bank
from .check import FAILED, check
from .impedance_sum import impedance_sum
from .k0_calculator import CalculatorNumber, calculate, line_k0
from .nameplate import feeder_impedances, transformer_impedances
from .per_unit import per_unit_calculator
from .sld import SldDiagram, SldError, read_sld
from .sld_all_buses import (
    solve_sld_sequence_impedances_all_buses,
    solve_sld_superposition_all_buses,
)
from .sld_atp import write_atp
from .sld_bus_matrices import SEQUENCES, rectangular, sld_bus_matrices
from .sld_distance_relays import sld_distance_relays
from .sld_dynamic_fault import SldDynamicFault, solve_sld_dynamic_fault
from .sld_emtp import write_emtp
from .sld_iec60909 import solve_sld_iec_fault
from .sld_iec_all_buses import solve_sld_iec_all_buses
from .sld_initial_state import solve_sld_initial_state
from .sld_load_flow import solve_sld_load_flow
from .sld_open_line import solve_sld_open_line_fault
from .sld_relay_between_buses import (
    sld_relay_coordination_between_buses_fault_impedance,
    solve_sld_relay_coordination_between_buses,
)
from .sld_relay_coordination import (
    CURRENTS,
    sld_relay_coordination_fault_impedance,
    solve_sld_relay_coordination,
)
from .sld_relays import DirectionalityNotInUseWarning, sld_relay_activations
from .sld_results_export import write_currents_with_time, write_impedances_with_time
from .sld_sequence_impedances import solve_sld_sequence_impedances
from .sld_summing import SUMMING_TRANSFORMER
from .sld_write import write_sld
from .sld_warnings import LATER_THAN_DIRECTIONALITY, sld_warning_kinds
from .version import installed_version

FAULT_TYPES = {
    "3ph": "three_phase",
    "ll": "line_to_line_ab",
    "le": "single_line_to_ground",
    "lle": "double_line_to_ground_ab",
}
OLD_STATES = {
    "load-flow": ("load_flow", False),
    "output-voltages": ("output_voltages", False),
    "load-flow-taps": ("load_flow", True),
    "output-voltages-taps": ("output_voltages", True),
}
# the names of OLD_STATES for the relay coordination calculator
_COORDINATION_STATES = {
    "load-flow": "load_flow",
    "output-voltages": "output_voltages",
    "load-flow-taps": "load_flow_with_tap_changers",
    "output-voltages-taps": "output_voltages_with_tap_changers",
}
_MEASURING = ("Current Transformer", "Sum Current Transformer", SUMMING_TRANSFORMER)
_PHASES = ("a", "b", "c")
_NOISE = 1e-6  # A or V, rounding errors of a value that is zero


class _Output:
    """Rows as an aligned table or as CSV."""

    def __init__(self, as_csv: bool) -> None:
        self.as_csv = as_csv
        self.rows: list[list[str]] = []

    def value(self, number: complex | None, unit: str = "") -> list[str]:
        if number is None:  # no value, as an impedance without voltage and current
            return ["", ""]
        if abs(number) < _NOISE:
            number = 0j
        if self.as_csv:
            return [f"{number.real:.6g}", f"{number.imag:.6g}"]
        return [f"{abs(number):.6g}{unit}", f"{degrees(phase(number)):.2f} deg"]

    def header(self, *names: str, complex_names: Sequence[str] = ()) -> None:
        columns = list(names)
        for name in complex_names:
            columns += [f"{name} re", f"{name} im"] if self.as_csv else [f"|{name}|", "angle"]
        self.rows.append(columns)

    def add(
        self, *cells: object, values: Iterable[complex | None] = (), unit: str = ""
    ) -> None:
        row = [str(cell) for cell in cells]
        for number in values:
            row += self.value(number, unit)
        self.rows.append(row)

    def write(self, stream) -> None:
        if self.as_csv:
            csv.writer(stream, lineterminator="\n").writerows(self.rows)
        else:
            widths = [max(len(row[i]) for row in self.rows if i < len(row))
                      for i in range(max(map(len, self.rows), default=0))]  # fmt: skip
            for row in self.rows:
                stream.write("  ".join(c.rjust(w) for c, w in zip(row, widths)).rstrip() + "\n")
        self.rows = []


def _diagram(arguments: argparse.Namespace) -> SldDiagram:
    """The diagram, with Elplek's warnings about its parameters."""
    diagram = read_sld(arguments.file)
    if arguments.set:
        from .gui.edit import set_value  # it needs nothing of the window

        try:
            for text in arguments.set:
                diagram = set_value(diagram, text)
        except ValueError as error:
            raise ValueError(f"--set {error}") from None
    for kind, line in sld_warning_kinds(diagram):
        warnings.warn(_ParameterWarning(line, kind), stacklevel=1)
    return diagram


class _ParameterWarning(UserWarning):
    """A line of Elplek's "Warnings" box about a parameter, with its kind."""

    def __init__(self, line: str, kind: str) -> None:
        super().__init__(line)
        self.kind = kind


def _in_elpleks_order(caught: Sequence[warnings.WarningMessage]) -> list[str]:
    """The messages once each, the directionality warning moved where ``ShowWarnings``
    puts it: before the parameter warnings Asm, RX0, T3w and TIo, which the port gives
    when it reads the diagram."""
    directional = [w for w in caught if w.category is DirectionalityNotInUseWarning]
    others = [w for w in caught if w.category is not DirectionalityNotInUseWarning]
    later = [
        i
        for i, w in enumerate(others)
        if isinstance(w.message, _ParameterWarning)
        and w.message.kind in LATER_THAN_DIRECTIONALITY
    ]
    place = later[0] if later else len(others)
    ordered = others[:place] + directional + others[place:]
    return list(dict.fromkeys(str(w.message) for w in ordered))


def _real(text: str) -> float:
    """A number of an option, which is not nan nor inf."""
    if not isfinite(value := float(text)):
        raise ValueError(f"{text!r} is not a number that can be calculated with")
    return value


def _reals(text: str) -> list[float]:
    """One number, or several with commas between them."""
    return [_real(part) for part in text.split(",")]


_reals.__name__ = "number"  # for argparse's messages


def _rectangular(text: str) -> complex:
    value = complex(text)
    if not (isfinite(value.real) and isfinite(value.imag)):
        raise ValueError(f"{text!r} is not a number that can be calculated with")
    return value


# what argparse calls them: "invalid float value"
_real.__name__, _rectangular.__name__ = "float", "complex"


def _times(text: str | None) -> list[float] | None:
    if text is None:
        return None
    return [float(value) for value in text.split(",") if value.strip()]


def _old_state(arguments: argparse.Namespace, diagram: SldDiagram):
    """The load flow of "use old initial state", or None."""
    if not arguments.old_state:
        return None
    calculation, taps = OLD_STATES[arguments.old_state]
    return solve_sld_load_flow(
        diagram, calculation=calculation, tap_changers=taps, scenario=arguments.scenario
    )


def _dynamic(arguments: argparse.Namespace, diagram: SldDiagram) -> SldDynamicFault:
    load_flow = _old_state(arguments, diagram)
    return solve_sld_dynamic_fault(
        diagram,
        FAULT_TYPES[arguments.type],
        load_flow=load_flow,
        fault_at=arguments.at,
        scenario=arguments.scenario,
        times=_times(arguments.times),
    )


def _transformers(diagram: SldDiagram) -> list[tuple[int, str]]:
    """The places of the current transformers, as labels may repeat, and their labels."""
    return [
        (place, c.label)
        for place, c in enumerate(diagram.components)
        if c.kind in _MEASURING and c.in_use and c.label
    ]


def _info(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    print(f"title: {diagram.title}")
    print(f"version: {diagram.version:g}, frequency: {diagram.frequency:g} Hz")
    from .gui.separate import overlaps  # it needs nothing of the window

    if pairs := len(overlaps(diagram)):
        print(f"pairs of components on top of each other: {pairs} (see write --separate)")
    from .gui.problems import drawing_errors, loose_ends, no_source, unsupplied

    if loose := len(loose_ends(diagram.components)):  # it can be meant
        print(f"ends that are not connected: {loose}")
    if apart := unsupplied(diagram, breakers=False):
        print(f"warning: {no_source(diagram, apart)}")
    for line in drawing_errors(diagram):
        print(f"warning: {line}")
    out.header("kind", "count", "labels")
    counts = Counter(c.kind for c in diagram.components)
    for kind, count in sorted(counts.items()):
        labels = [c.label for c in diagram.components if c.kind == kind and c.label]
        out.add(kind or "(wire)", count, " ".join(labels))
    out.write(sys.stdout)


def _tell_of_no_earth(
    arguments: argparse.Namespace, diagram: SldDiagram, currents: Sequence[complex]
) -> None:
    from .gui.problems import no_earth  # it needs nothing of the window

    if arguments.type in ("le", "lle"):
        for line in no_earth(diagram, arguments.at, currents):
            warnings.warn(line, stacklevel=1)


def _tell_of_no_earth_at(
    arguments: argparse.Namespace, diagram: SldDiagram, currents: dict[int, Sequence[complex]]
) -> None:
    from .gui.problems import no_earth_at
    from .gui.study import to_earth

    # an impedance of the fault may be the reason for a small current too
    if arguments.type in ("le", "lle") and not arguments.fault_impedance:
        sizes = to_earth(diagram, arguments.method, arguments.type, currents)
        for line in no_earth_at(diagram, sizes):
            warnings.warn(line, stacklevel=1)


def _fault(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    fault = _dynamic(arguments, diagram)
    _tell_of_no_earth(arguments, diagram, fault.fault_currents[0])
    out.header("t (s)", "place", complex_names=[f"I{p}" for p in _PHASES])
    transformers = _transformers(diagram) if arguments.ct else []
    for index, time in enumerate(fault.times):
        out.add(f"{time:g}", "fault", values=fault.fault_currents[index], unit=" A")
        for place, label in transformers:
            out.add(f"{time:g}", label, values=fault.currents(place)[index], unit=" A")
    out.write(sys.stdout)
    if arguments.save_currents:
        write_currents_with_time(fault, arguments.save_currents)
    if arguments.save_impedances:
        write_impedances_with_time(fault, arguments.save_impedances, button=arguments.button)


def _iec(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    fault = solve_sld_iec_fault(
        diagram,
        FAULT_TYPES[arguments.type],
        fault_at=arguments.at,
        impedance_correction=not arguments.no_correction,
        ideal_transformers=arguments.ideal_transformers,
    )
    solution = fault.solution
    _tell_of_no_earth(arguments, diagram, solution.fault.phase_currents)
    out.header("place", complex_names=[f"I{p}" for p in _PHASES])
    out.add("fault", values=solution.fault.phase_currents, unit=" A")
    for place, label in _transformers(diagram) if arguments.ct else []:
        out.add(label, values=fault[place][0], unit=" A")
    out.write(sys.stdout)
    print(f"ip: {solution.peak_current:.6g} A (kappa {solution.peak_factor:.4g})")
    if arguments.type == "3ph":  # Elplek calculates it for this fault only
        print(f"Ib: {solution.breaking_current:.6g} A")


def _load_flow(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    result = solve_sld_load_flow(
        diagram,
        tap_changers=arguments.tap_changers,
        calculation="output_voltages" if arguments.output_voltages else "load_flow",
        scenario=arguments.scenario,
    )
    out.header("component", "kind", "terminal", complex_names=["V", "I"])
    for component, state in zip(diagram.components, result.states):
        if state is None or not component.label:
            continue
        for terminal, (voltage, current) in enumerate(zip(state.voltages, state.currents)):
            out.add(component.label, component.kind, terminal, values=(voltage, current))
    out.write(sys.stdout)


def _relays(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    if arguments.iec:
        fault = solve_sld_iec_fault(diagram, FAULT_TYPES[arguments.type], fault_at=arguments.at)
    else:
        fault = _dynamic(arguments, diagram)
    out.header("CT", "relays", "module", "t (s)", "acting", "reverse")
    for activation in sld_relay_activations(fault):
        module = activation.quantity or ""
        if module and activation.unit != 1:
            module += str(activation.unit)
        time = "" if activation.time_s is None else f"{activation.time_s:.4g}"
        out.add(
            activation.current_transformer,
            " ".join(activation.relays),
            module,
            time,
            activation.relay or "",
            "yes" if activation.reverse else "",
        )
    out.write(sys.stdout)


def _distance(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    if arguments.iec:
        fault = solve_sld_iec_fault(diagram, FAULT_TYPES[arguments.type], fault_at=arguments.at)
    else:
        fault = _dynamic(arguments, diagram)
    relays = sld_distance_relays(
        fault, time_s=arguments.at_time, zero_voltage=arguments.zero_voltage
    )
    out.header("relay", "CT", "function", "zone", "t (s)",
               complex_names=["Z1", "Z2", "Z3"])  # fmt: skip
    for relay in relays:
        for function in ("ground", "phase") if arguments.both else (relay.function,):
            shown = relay.ground if function == "ground" else relay.phase
            out.add(
                relay.relay,
                relay.current_transformer,
                function,
                "" if shown.zone is None else shown.zone,
                "" if shown.time_s is None else f"{shown.time_s:.4g}",
                values=shown.impedances,
                unit=" ohm",
            )
    out.write(sys.stdout)


def _or_none(value):
    """The value of a call, or None where the component has no such value."""
    try:
        return value()
    except KeyError:
        return None


def _steady(diagram: SldDiagram, state, out: _Output) -> None:
    """The phase voltages and currents of every component that has them, by terminal."""
    out.header("component", "terminal", "phase", complex_names=["V", "I"])
    for place, component in enumerate(diagram.components):
        if not component.label:
            continue
        for terminal in range(len(component.points)):
            voltages = _or_none(lambda: state.voltages(place, terminal))
            currents = _or_none(lambda: state.currents(place, terminal))
            if voltages is None and currents is None:
                continue
            for index, name in enumerate(_PHASES):
                out.add(
                    component.label, terminal, name,
                    values=(None if voltages is None else voltages[index],
                            None if currents is None else currents[index]),
                )  # fmt: skip
    out.write(sys.stdout)


def _initial_state(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    _steady(diagram, solve_sld_initial_state(diagram, scenario=arguments.scenario), out)


def _open_line(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    state = solve_sld_open_line_fault(
        diagram,
        arguments.phases,
        scenario=arguments.scenario,
        load_flow=_old_state(arguments, diagram),
    )
    _steady(diagram, state, out)


def _number(value: float | None, digits: int = 6) -> str:
    return "" if value is None else f"{value:.{digits}g}"


def _coordination(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    common = {
        "fault_type": FAULT_TYPES[arguments.type],
        "current": arguments.current,
        "scenario": arguments.scenario,
        "old_initial_state": _COORDINATION_STATES.get(arguments.old_state or ""),
    }
    relays = (diagram, arguments.reference, arguments.measurement, arguments.setting)
    between = {}
    if arguments.between:
        between = {"forbidden": tuple(arguments.forbidden or ())}
        relays += tuple(arguments.between)
    out.header("quantity", "value")
    if arguments.multi_z:
        if between:
            search = sld_relay_coordination_between_buses_fault_impedance(
                *relays, **common, **between
            )
        else:
            search = sld_relay_coordination_fault_impedance(*relays, **common)
        out.add("position", _number(search.position))
        out.add("multiplier", _number(search.multiplier))
        impedance = search.fault_impedance
        out.add("fault impedance (ohm)", "" if impedance is None else
                f"{impedance.real:.6g}{impedance.imag:+.6g}j")  # fmt: skip
        out.add("Elplek's text", search.text or "")
        out.add("reference current (A)", _number(search.reference_current))
        out.add("measured current (A)", _number(search.measured_current))
        out.write(sys.stdout)
        return
    common["fault_impedance"] = arguments.fault_impedance
    if between:
        result = solve_sld_relay_coordination_between_buses(*relays, **common, **between)
        out.add("lines", " ".join(
            line.label + (" (reversed)" if line.reversed else "") for line in result.lines
        ))  # fmt: skip
        line = result.line
        out.add("faulted line", "" if line is None else result.lines[line].label)
    else:
        result = solve_sld_relay_coordination(*relays, **common)
        out.add("reversed", "yes" if result.reversed else "")
    out.add("position", _number(result.position))
    out.add("reference current (A)", _number(result.reference_current))
    out.add("measured current (A)", _number(result.measured_current))
    out.add("converged", "yes" if result.converged else "no")
    out.add("message", result.message)
    if between and result.warning:
        out.add("warning", result.warning)
    out.write(sys.stdout)


def _impedance_sum(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    pairs = {}
    for text in arguments.pair or ():
        label, _, pair = text.partition("=")
        pairs[label] = int(pair)
    result = impedance_sum(
        diagram,
        arguments.labels,
        transformers=arguments.transformers,
        pairs=pairs,
        finite_zero=arguments.finite_zero or (),
    )
    out.header("quantity", complex_names=["value"])
    out.add("Z1", values=[result.positive], unit=" ohm")
    out.add("Z0", values=[result.zero], unit=" ohm")
    out.write(sys.stdout)
    if result.length is not None:
        print(f"length: {result.length:.6g} km, susceptance: {result.susceptance:.6g} S")


def _k0(arguments: argparse.Namespace, out: _Output) -> None:
    result = line_k0(_diagram(arguments), arguments.line)
    out.header("number", "real", "imaginary", "magnitude", "angle (deg)")
    for name, number in (("A = Z1", result.a), ("B = Z0", result.b), ("k0", result.k0)):
        out.add(name, number.real, number.imaginary, number.magnitude, number.angle)
    out.write(sys.stdout)
    print(f"length: {result.length:g} km")


# the names of the buttons of the calculator of complex numbers on the command line
_BUTTONS = {
    "add": "+",
    "sub": "-",
    "mul": "x",
    "div": ":",
    "mulconj": "x*",
    "k0": "k0",
    "add-result": "+R",
    "mulconj-result": "x*+R",
}


def _calculator_number(text: str) -> CalculatorNumber:
    """R+Xj as the real and imaginary parts, or MAG@DEG as magnitude and angle."""
    text = text.removeprefix("(").removesuffix(")")
    try:
        if "@" in text:
            magnitude, _, degrees = text.partition("@")
            return CalculatorNumber.polar(_real(magnitude), _real(degrees))
        value = _rectangular(text.replace(" ", ""))
    except ValueError:
        raise ValueError(f"{text!r} is not R+Xj nor MAG@DEG") from None
    return CalculatorNumber.rectangular(value.real, value.imag)


def _complex(arguments: argparse.Namespace, out: _Output) -> None:
    operation, numbers = arguments.operation, arguments.numbers
    needed = 1 if operation in ("sqrt", "conj", "neg") else 2
    if len(numbers) != needed:
        raise ValueError(f"{operation} needs {needed} number{'s' * (needed > 1)}")
    a = _calculator_number(numbers[0])
    rows = [("A", a)]
    if operation == "scale":
        b = None
        numbers = [numbers[0], numbers[1].removeprefix("(").removesuffix(")")]
        result = a.scaled(_real(numbers[1]))
        rows.append(("factor", None))
    elif operation == "conj":
        result = a.conjugate()
    elif operation == "neg":
        result = a.negated()
    elif operation == "sqrt":
        result = calculate("sqrt", a, a, a)
    else:
        b = _calculator_number(numbers[1])
        rows.append(("B", b))
        before = None
        if operation.endswith("-result"):
            if arguments.result is None:
                raise ValueError(f"{operation} needs --result")
            before = _calculator_number(arguments.result)
            rows.append(("R", before))
        result = calculate(_BUTTONS[operation], a, b, before)
    out.header("number", "real", "imaginary", "magnitude", "angle (deg)")
    for name, number in (*rows, ("result", result)):
        if number is None:
            out.add(name, numbers[1], "", "", "")
        else:
            out.add(name, number.real, number.imaginary, number.magnitude, number.angle)
    out.write(sys.stdout)


def _write(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    if arguments.separate:
        from .gui.draw import shown_in_elplek  # these need nothing of the window
        from .gui.separate import overlaps, separate

        before = len(overlaps(diagram))
        found = separate(diagram) if before else None
        if found is not None and found.moves:
            diagram = shown_in_elplek(found.diagram)
        left = 0 if found is None else found.left
        print(
            f"{arguments.target.name}: pairs of components on top of each other: "
            f"{before} before, {left} now"
        )
    write_sld(diagram, arguments.target)


def _fields(result: object, out: _Output) -> None:
    """The fields of a calculator's result, one a row."""
    out.header("quantity", "value")
    for name, value in vars(result).items():
        shown = "" if value is None else f"{value:.6g}" if isinstance(value, float) else value
        out.add(name.replace("_", " "), shown)
    out.write(sys.stdout)


def _capacitor(arguments: argparse.Namespace, out: _Output) -> None:
    _fields(capacitor_bank(
        voltage=arguments.voltage,
        reactive_power=arguments.reactive_power,
        parallel=arguments.parallel,
        series=arguments.series,
        steps=arguments.steps,
        line_voltage=arguments.line_voltage,
        connection=arguments.connection,
        frequency=arguments.frequency,
        faulted=arguments.faulted,
    ), out)  # fmt: skip


def _per_unit(arguments: argparse.Namespace, out: _Output) -> None:
    _fields(per_unit_calculator(
        arguments.base_kv, arguments.base_mva, arguments.first, arguments.second
    ), out)  # fmt: skip


def _feeder(arguments: argparse.Namespace, out: _Output) -> None:
    base_kv, base_mva = arguments.base_kv, arguments.base_mva
    if base_kv is not None and base_mva is None:
        raise ValueError("--base-kv needs --base-mva")
    if any(base is not None and base <= 0 for base in (base_kv, base_mva)):
        raise ValueError("the bases must be above 0")
    found = feeder_impedances(
        arguments.voltage, arguments.x_r, current=arguments.current, power=arguments.power,
        one_phase_current=arguments.current_1ph, one_phase_power=arguments.power_1ph,
        x0_r0=arguments.x0_r0, rg=arguments.rg, xg=arguments.xg,
    )  # fmt: skip
    if base_mva is None:
        out.header("quantity", "ohm")
    else:
        out.header("quantity", "ohm", "pu")
        base = (arguments.voltage if base_kv is None else base_kv * 1e3) ** 2 / (base_mva * 1e6)
    for name, value in found.items():
        shown = [f"{value:.6g}"] if base_mva is None else [f"{value:.6g}", f"{value / base:.6g}"]
        out.add(name, *shown)
    out.write(sys.stdout)


def _transformer(arguments: argparse.Namespace, out: _Output) -> None:
    found = transformer_impedances(
        arguments.voltage, arguments.power, arguments.z, x_r=arguments.x_r, r=arguments.r,
        z0=arguments.z0, x0_r0=arguments.x0_r0,
    )  # fmt: skip
    out.header("quantity", "value", "unit")
    for name, value in found.items():
        out.add(name, f"{value + 0.0:.6g}", "Z0/Z1" if name.startswith("Z0_") else "ohm")
    out.write(sys.stdout)


def _bench(arguments: argparse.Namespace, out: _Output) -> None:
    names = [name.strip() for name in arguments.calc.split(",") if name.strip()]
    results = benchmark(
        arguments.paths,
        names,
        fault_type=FAULT_TYPES[arguments.type],
        repeat=arguments.repeat,
        warmup=arguments.warmup,
    )
    if not results:
        raise ValueError("no .sld file found")
    out.header("file", "calculation", "runs", "median (ms)", "fastest (ms)",
               "slowest (ms)", "refused")  # fmt: skip
    for result in results:
        times = [result.median, result.fastest, result.slowest]
        out.add(
            result.path.name, result.calculation, len(result.times),
            *("" if value is None else f"{1000 * value:.3f}" for value in times),
            result.error,
        )  # fmt: skip
    out.write(sys.stdout)
    if not arguments.csv:
        timed = [r for r in results if r.times and r.calculation != "read"]
        refused = sum(1 for r in results if r.error)
        total = sum(r.median for r in timed if r.median is not None)
        print(f"{len(timed)} calculations timed, {refused} refused; "
              f"sum of the medians {1000 * total:.1f} ms")  # fmt: skip


def _check(arguments: argparse.Namespace, out: _Output) -> int:
    results = check(arguments.folder, arguments.k or (), jobs=arguments.jobs,
                    timeout=arguments.timeout)  # fmt: skip
    if not results:
        raise ValueError("no comparator has these names")
    out.header("comparator", "status", "seconds", "last line")
    for result in results:
        line = result.line if arguments.csv else result.line[:70]
        out.add(result.name, result.status, f"{result.seconds:.2f}", line)
    out.write(sys.stdout)
    failed = [r for r in results if r.status == FAILED]
    if arguments.verbose:
        for result in failed:
            print(f"\n== {result.name}\n{result.output.rstrip()}")
    if not arguments.csv:
        print(f"{len(results) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


def _z012(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    result = solve_sld_sequence_impedances(
        diagram, fault_at=arguments.at, scenario=arguments.scenario
    )
    out.header("impedance", complex_names=["Z"])
    for name in ("positive", "negative", "zero", "thevenin", "transient",
                 "transient_negative"):  # fmt: skip
        out.add(name, values=[getattr(result, name)], unit=" ohm")
    out.write(sys.stdout)


def _matrices(arguments: argparse.Namespace, out: _Output) -> None:
    """Ybus and Zbus as tables, or with ``--csv`` with a line for each element."""
    found = sld_bus_matrices(_diagram(arguments), scenario=arguments.scenario)
    units = {"ybus": "S", "zbus": "ohm"}
    if arguments.base_mva is not None:
        found = found.per_unit(arguments.base_mva * 1e6)
        units = {"ybus": "pu", "zbus": "pu"}
    names = [name.replace("…", "...") for name in found.names]
    sequences = [arguments.sequence] if arguments.sequence else SEQUENCES
    chosen = [arguments.matrix] if arguments.matrix else units
    if arguments.csv:
        out.header("sequence", "matrix", "unit", "row", "column", "re", "im")
    for sequence in sequences:
        for kind in chosen:
            matrix = (found.admittance if kind == "ybus" else found.impedance)[sequence]
            if arguments.csv:
                for row, line in zip(names, matrix):
                    for column, value in zip(names, line):
                        parts = (value.real, value.imag) if isfinite(abs(value)) else ("inf", "")
                        cells = [f"{part:.10g}" if part not in ("inf", "") else part
                                 for part in parts]  # fmt: skip
                        out.add(sequence, kind, units[kind], row, column, *cells)
                continue
            print(f"{kind.capitalize()}, {sequence} sequence ({units[kind]})")
            out.header("", *names)
            for row, line in zip(names, matrix):
                out.add(row, *(rectangular(value) for value in line))
            out.write(sys.stdout)
            for row in found.infinite[sequence] if kind == "ybus" else ():
                print(f"{names[row]}: a source without impedance, which is not in this matrix")
            print()
    if arguments.csv:
        out.write(sys.stdout)


def _place(diagram: SldDiagram, place: int) -> str:
    component = diagram.components[place]
    return component.label or f"{component.kind or 'component'} #{place}"


def _all_buses(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    method, places = arguments.method, arguments.places
    if method != "superposition" and arguments.old_state and method != "z012":
        raise ValueError("--old-state needs the method superposition or z012")
    if method == "iec":
        fault = solve_sld_iec_all_buses(
            diagram,
            FAULT_TYPES[arguments.type],
            fault_impedance=arguments.fault_impedance,
            places=places,
            impedance_correction=not arguments.no_correction,
            ideal_transformers=arguments.ideal_transformers,
        )
        _tell_of_no_earth_at(arguments, diagram, fault.currents)
        out.header("place", *(f"|I{p}| (A)" for p in _PHASES))
        for place, currents in fault.currents.items():
            out.add(_place(diagram, place), *(f"{value:.6g}" for value in currents))
        out.write(sys.stdout)
        return
    load_flow = _old_state(arguments, diagram)
    if method == "z012":
        result = solve_sld_sequence_impedances_all_buses(
            diagram, places=places, load_flow=load_flow, scenario=arguments.scenario
        )
        names, unit = ["Z1", "Z2", "Z0"], " ohm"
    else:
        result = solve_sld_superposition_all_buses(
            diagram,
            FAULT_TYPES[arguments.type],
            fault_impedance=arguments.fault_impedance,
            places=places,
            load_flow=load_flow,
            scenario=arguments.scenario,
        )
        names, unit = [f"I{p}" for p in _PHASES], " A"
        _tell_of_no_earth_at(arguments, diagram, result.values)
    out.header("place", complex_names=names)
    for place, values in result.values.items():
        out.add(_place(diagram, place), values=values, unit=unit)
    out.write(sys.stdout)


def _export(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    if not (arguments.atp or arguments.emtp):
        raise SystemExit("export needs --atp or --emtp")
    if arguments.atp:
        write_atp(diagram, arguments.atp, scenario=arguments.scenario)
    if arguments.emtp:
        write_emtp(diagram, arguments.emtp, scenario=arguments.scenario)


_REPORTS = ("dynamic", "iec", "load-flow", "initial-state", "z012", "parameters", "calculation",
            "iec-calculation")


def _report(arguments: argparse.Namespace, out: _Output) -> None:
    # these do not need the packages of the window
    from .gui.report import marked, parameter_report, results_report
    from .gui.study import Study, run_study

    diagram, target = _diagram(arguments), arguments.output
    if target is not None and target.suffix.lower() not in (".txt", ".html"):
        raise SystemExit("--output needs a name that ends with .txt or .html")
    if arguments.of in ("calculation", "iec-calculation"):
        from .gui.calculation_report import calculation_report

        method = "dynamic" if arguments.of == "calculation" else "iec"
        study = Study(method, arguments.type, arguments.at, scenario=arguments.scenario,
                      impedance_correction=not arguments.no_correction)  # fmt: skip
        report = calculation_report(diagram, study, arguments.file.name, arguments.comments)
        _write_report(report, target)
        return
    places = marked(diagram) if arguments.marked else None
    if places == ():
        raise SystemExit("no component of the diagram is marked for the report")
    common = {"places": places, "file": arguments.file.name, "comments": arguments.comments}
    if arguments.of == "parameters":
        report = parameter_report(diagram, all_groups=not arguments.group_in_use,
                                  meanings=arguments.explain, zeros=arguments.zeros,
                                  **common)  # fmt: skip
    else:
        study = Study(arguments.of, arguments.type, arguments.at,
                      tap_changers=arguments.tap_changers, scenario=arguments.scenario,
                      impedance_correction=not arguments.no_correction)  # fmt: skip
        result = run_study(diagram, study)
        times = [frame.time for frame in result.frames]
        step = 0
        if arguments.time is not None:
            if arguments.time not in times:
                known = ", ".join(f"{time:g}" for time in times if time is not None)
                raise SystemExit(f"--time must be one of {known}" if known
                                 else "this calculation has no times")  # fmt: skip
            step = times.index(arguments.time)
        report = results_report(diagram, result, study, step=step, **common)
    _write_report(report, target)


def _write_report(report, target: Path | None) -> None:
    from .gui.report import as_html, as_text

    if target is not None:
        text = as_html(report) if target.suffix.lower() == ".html" else as_text(report)
        target.write_text(text, encoding="utf-8")
        return
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # for the angles, also into a file
    sys.stdout.write(as_text(report))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pyplek", description="Calculate Elplek diagrams (.sld files)."
    )
    parser.add_argument("--version", action="version", version=f"pyplek {installed_version()}")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, function, text: str, file: bool = True) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=text, description=text)
        if file:
            sub.add_argument("file", type=Path, help="the diagram, an Elplek .sld file")
            sub.add_argument("--set", action="append", default=[], metavar="LABEL.PARAMETER=VALUE",
                             help="calculate with another value of a parameter; the file stays as "
                                  "it is. Can be repeated; in_use=0 leaves the component out")
        sub.add_argument("--csv", action="store_true", help="write CSV with real/imaginary")
        sub.set_defaults(function=function)
        return sub

    def fault_options(sub: argparse.ArgumentParser, dynamic: bool = True) -> None:
        sub.add_argument("--type", choices=FAULT_TYPES, default="3ph",
                         help="3ph, ll (a-b), le (a to earth) or lle (a-b to earth)")
        sub.add_argument("--at", metavar="LABEL",
                         help="the fault on the bus of this component, not at the short circuit")
        if dynamic:
            sub.add_argument("--scenario", choices=("A", "B", "C"), help="load scenario")
            sub.add_argument("--old-state", choices=OLD_STATES,
                             help="start from this calculation (\"use old initial state\")")
            sub.add_argument("--times", metavar="T1,T2,...",
                             help="instants in seconds; Elplek's by default")  # fmt: skip

    command("info", _info, "show the components of a diagram")
    sub = command("fault", _fault, "dynamic fault, as Elplek's DYN calculation")
    fault_options(sub)
    sub.add_argument("--ct", action="store_true", help="also the current transformers")
    sub.add_argument("--save-currents", type=Path, metavar="FILE",
                     help="write Elplek's \"Save Currents with Time\" file")  # fmt: skip
    sub.add_argument("--save-impedances", type=Path, metavar="FILE",
                     help="write Elplek's \"Save Impedances with Time\" file")  # fmt: skip
    sub.add_argument("--button", choices=("auto", "phase", "grnd"), default="auto",
                     help="for --save-impedances: Elplek's button auto-phase-grnd")  # fmt: skip
    sub = command("iec", _iec, "IEC 60909 fault, as Elplek's IEC calculation")
    fault_options(sub, dynamic=False)
    sub.add_argument("--ct", action="store_true", help="also the current transformers")
    sub.add_argument("--no-correction", action="store_true",
                     help="without \"IEC impedance correction\"")  # fmt: skip
    sub.add_argument("--ideal-transformers", action="store_true",
                     help="Elplek's \"ideal transformer\" button")  # fmt: skip
    sub = command("load-flow", _load_flow, "load flow of the diagram")
    sub.add_argument("--tap-changers", action="store_true", help="with tap changers")
    sub.add_argument("--output-voltages", action="store_true",
                     help="\"Solve net with given generator OUTPUT voltage\"")  # fmt: skip
    sub.add_argument("--scenario", choices=("A", "B", "C"), help="load scenario")
    sub = command("relays", _relays, "when the overcurrent relays act")
    fault_options(sub)
    sub.add_argument("--iec", action="store_true", help="with the IEC 60909 fault")
    sub = command("distance", _distance, "what the distance relays measure, and their zone")
    fault_options(sub)
    sub.add_argument("--iec", action="store_true", help="with the IEC 60909 fault")
    sub.add_argument("--at-time", type=_real, default=0.0, metavar="T",
                     help="Elplek's \"show at time\", in seconds of the dynamic fault")  # fmt: skip
    sub.add_argument("--zero-voltage", choices=("sequence", "phase"), default="sequence",
                     help="direction at zero voltage: Elplek's \"+-\" or phase button")  # fmt: skip
    sub.add_argument("--both", action="store_true",
                     help="ground and phase impedances, not only those Elplek shows")  # fmt: skip
    sub = command("initial-state", _initial_state,
                  "the network without a fault, Elplek's button Yv=i")  # fmt: skip
    sub.add_argument("--scenario", choices=("A", "B", "C"), help="load scenario")
    sub = command("open-line", _open_line, "one or two open phases at the \"Open line fault\"")
    sub.add_argument("--phases", type=int, choices=(1, 2), default=1,
                     help="1: phase c open, 2: phases b and c open")  # fmt: skip
    sub.add_argument("--scenario", choices=("A", "B", "C"), help="load scenario")
    sub.add_argument("--old-state", choices=OLD_STATES,
                     help="start from this calculation (\"use old initial state\")")
    sub = command("coordination", _coordination,
                  "Elplek's relay coordination calculator, \"calculate 2\" or \"calculate 1\"")
    sub.add_argument("--reference", required=True, metavar="CT",
                     help="the current transformer whose relay has the setting (zone C-D)")
    sub.add_argument("--measurement", required=True, metavar="CT",
                     help="the current transformer whose current is calculated (zone A-B)")
    sub.add_argument("--setting", required=True, type=_real, metavar="A",
                     help="the setting of the reference relay, in amperes")
    sub.add_argument("--type", choices=FAULT_TYPES, default="3ph",
                     help="3ph, ll (a-b), le (a to earth) or lle (a-b to earth)")
    sub.add_argument("--current", choices=CURRENTS, default="positive",
                     help="the sequence or phase current that is compared")
    sub.add_argument("--fault-impedance", type=_rectangular, default=0j, metavar="R+Xj",
                     help="impedance of the fault in ohm, for example 0.5+1j")
    sub.add_argument("--multi-z", action="store_true",
                     help="the button \"multi Z\": the fault impedance for the end of the zone")
    sub.add_argument("--between", nargs=2, metavar=("UP", "DOWN"),
                     help="\"calculate 1\": the fault somewhere between these two buses")
    sub.add_argument("--forbidden", nargs="+", metavar="BUS",
                     help="with --between: buses the path must not pass")
    sub.add_argument("--scenario", choices=("A", "B", "C"), help="load scenario")
    sub.add_argument("--old-state", choices=OLD_STATES,
                     help="start from this calculation (\"use old initial state\")")
    sub = command("impedance-sum", _impedance_sum,
                  "Elplek's impedance sum of lines, or of lines and transformers")
    sub.add_argument("labels", nargs="+", metavar="LABEL", help="in the order they are added")
    sub.add_argument("--transformers", action="store_true", help="lines and transformers")
    sub.add_argument("--pair", nargs="+", metavar="LABEL=12",
                     help="the windings 12, 13 or 23 of a three-winding transformer")
    sub.add_argument("--finite-zero", nargs="+", metavar="LABEL",
                     help="Y-D transformers whose given Z0 is chosen")
    sub = command("k0", _k0, "Elplek's k0 calculator for one line of the diagram")
    sub.add_argument("line", metavar="LABEL", help="the line")
    sub = command("complex", _complex,
                  "the calculator of complex numbers of Elplek's k0 calculator", file=False)
    sub.add_argument("operation", choices=(*_BUTTONS, "sqrt", "conj", "neg", "scale"),
                     help="A+B, A-B, A B, A/B, A B*, k0 = (B-A)/3A, R+A+B, R+A B*, "
                          "the square root, the conjugate or the negative of A, "
                          "or A times a real factor")  # fmt: skip
    sub.add_argument("numbers", nargs="+", metavar="NUMBER",
                     help="A, and B or the factor: R+Xj, or MAG@DEG in degrees")
    sub.add_argument("--result", metavar="NUMBER",
                     help="the window's result R, for add-result and mulconj-result")
    sub = command("report", _report, "Elplek's report of the results, or of the parameters")
    sub.add_argument("--of", choices=_REPORTS, default="dynamic",
                     help="a calculation, the parameters of the components, or a fault step "
                          "by step: \"calculation\" with DYN, or \"iec-calculation\"")
    fault_options(sub, dynamic=False)
    sub.add_argument("--time", type=_real, metavar="S",
                     help="one of the times of a dynamic fault, in seconds")
    sub.add_argument("--scenario", choices=("A", "B", "C"), help="load scenario")
    sub.add_argument("--tap-changers", action="store_true", help="load flow with tap changers")
    sub.add_argument("--no-correction", action="store_true",
                     help="without the impedance correction of IEC 60909")
    sub.add_argument("--marked", action="store_true",
                     help="only the components that are marked for the reports (Elplek's filter)")
    sub.add_argument("--comments", default="", metavar="TEXT", help="a comment for the report")
    sub.add_argument("--group-in-use", action="store_true",
                     help="parameters: only the group of settings that each relay uses")
    sub.add_argument("--explain", action="store_true", help="parameters: what each one is")
    sub.add_argument("--zeros", action="store_true", help="parameters: also those that are zero")
    sub.add_argument("--output", type=Path, metavar="FILE",
                     help="write a .txt or .html file, not on the screen")
    sub = command("write", _write, "write the diagram as Elplek 0.995 saves it")
    sub.add_argument("target", type=Path, metavar="TARGET", help="the new .sld file")
    sub.add_argument("--separate", action="store_true",
                     help="take components apart that are drawn on top of each other")
    sub = command("capacitor", _capacitor, "Elplek's shunt capacitor calculator", file=False)
    sub.add_argument("--voltage", type=_real, default=7620.0,
                     help="nominal voltage of one capacitor (V)")
    sub.add_argument("--reactive-power", type=_real, default=200000.0,
                     help="nominal reactive power of one capacitor (var)")
    sub.add_argument("--parallel", type=_real, default=2.0, help="capacitors in parallel")
    sub.add_argument("--series", type=_real, default=4.0, help="capacitors in series")
    sub.add_argument("--steps", type=_real, default=1.0, help="steps of the bank")
    sub.add_argument("--line-voltage", type=_real, default=44000.0, help="line voltage (V)")
    sub.add_argument("--connection", choices=CONNECTIONS, default="wye")
    sub.add_argument("--frequency", type=_real, default=50.0)
    sub.add_argument("--faulted", type=_real, default=0.0,
                     help="faulted capacitors, for two_wyes")
    sub = command("per-unit", _per_unit, "Elplek's per unit calculator", file=False)
    sub.add_argument("--base-kv", type=_real, required=True)
    sub.add_argument("--base-mva", type=_real, required=True)
    sub.add_argument("--first", type=_real, required=True, help="first impedance in %%")
    sub.add_argument("--second", type=_real, default=1.0, help="second impedance in %%")
    sub = command("feeder", _feeder, "the impedances of a feeder from its short-circuit data",
                  file=False)  # fmt: skip
    sub.add_argument("--voltage", type=_real, required=True, help="phase to phase (V)")
    given = sub.add_mutually_exclusive_group(required=True)
    given.add_argument("--current", type=_real, help="three-phase short-circuit current (A)")
    given.add_argument("--power", type=_real, help="three-phase short-circuit power (VA)")
    sub.add_argument("--x-r", type=_real, required=True, help="X1/R1")
    given = sub.add_mutually_exclusive_group()
    given.add_argument("--current-1ph", type=_real, help="one-phase short-circuit current (A)")
    given.add_argument("--power-1ph", type=_real,
                       help="one-phase short-circuit power (VA), sqrt(3) times voltage and current")
    sub.add_argument("--x0-r0", type=_real, help="X0/R0, for the one-phase short circuit")
    sub.add_argument("--rg", type=_real, default=0.0, help="earthing resistance (ohm)")
    sub.add_argument("--xg", type=_real, default=0.0, help="earthing reactance (ohm)")
    sub.add_argument("--base-mva", type=_real, help="also in per unit of this power")
    sub.add_argument("--base-kv", type=_real, help="base voltage; that of the feeder by default")
    sub = command("transformer", _transformer,
                  "the impedances of a transformer from its nameplate in percent",
                  file=False)  # fmt: skip
    sub.add_argument("--voltage", type=_reals, required=True, metavar="V1[,V2,V3]",
                     help="V1 for two windings, or the three voltages of three windings (V)")
    three = "; with three windings one for each of the pairs 1-2,1-3,2-3"
    sub.add_argument("--power", type=_reals, required=True, metavar="VA[,VA,VA]",
                     help=f"the power that the percentages belong to (VA){three}")
    sub.add_argument("--z", type=_reals, required=True, metavar="Z[,Z,Z]",
                     help=f"impedance in %%{three}")
    given = sub.add_mutually_exclusive_group(required=True)
    given.add_argument("--x-r", type=_reals, metavar="X/R[,X/R,X/R]", help=f"X/R{three}")
    given.add_argument("--r", type=_reals, metavar="R[,R,R]", help=f"resistance in %%{three}")
    sub.add_argument("--z0", type=_reals, metavar="Z0[,Z0,Z0]",
                     help=f"zero sequence impedance in %%{three}")
    sub.add_argument("--x0-r0", type=_real, help="X0/R0, for the Z0 of two windings")
    sub = command("bench", _bench, "time the calculations on diagrams, in one process",
                  file=False)  # fmt: skip
    sub.add_argument("paths", nargs="+", type=Path, metavar="PATH",
                     help="diagrams, or folders whose .sld files are taken")
    sub.add_argument("--calc", default=",".join(CALCULATIONS), metavar="NAME,...",
                     help=f"the calculations, of {', '.join(CALCULATIONS)}; all by default")
    sub.add_argument("--type", choices=FAULT_TYPES, default="3ph",
                     help="the fault of the calculations that have one")
    sub.add_argument("--repeat", type=int, default=5, help="timed runs of each")
    sub.add_argument("--warmup", type=int, default=1, help="untimed runs before them")
    sub = command("check", _check, "compare the port with Elplek's results (reference-cases)",
                  file=False)  # fmt: skip
    sub.add_argument("folder", nargs="?", type=Path,
                     help="the reference-cases folder; that of this checkout by default")
    sub.add_argument("-k", nargs="+", metavar="TEXT",
                     help="only the comparators whose names have one of these texts")
    sub.add_argument("--jobs", type=int, help="comparators at a time; processors by default")
    sub.add_argument("--timeout", type=_real, default=600.0,
                     help="seconds a comparator may take")
    sub.add_argument("--verbose", action="store_true",
                     help="also the whole output of the comparators that fail")
    sub = command("z012", _z012, "sequence impedances at the fault, Elplek's button Z012")
    sub.add_argument("--at", metavar="LABEL",
                     help="the fault on the bus of this component, not at the short circuit")
    sub.add_argument("--scenario", choices=("A", "B", "C"), help="load scenario")
    sub = command("matrices", _matrices, "the bus matrices Ybus and Zbus of the sequences")
    sub.add_argument("--matrix", choices=("ybus", "zbus"), help="only this one")
    sub.add_argument("--sequence", choices=SEQUENCES, help="only this one")
    sub.add_argument("--base-mva", type=_real, metavar="MVA",
                     help="in per unit of this power and of the nominal voltages")
    sub.add_argument("--scenario", choices=("A", "B", "C"), help="load scenario")
    sub = command("all-buses", _all_buses, "a fault at every bus, \"Short Circuit all buses\"")
    sub.add_argument("--method", choices=("iec", "superposition", "z012"), default="iec",
                     help="IEC 60909, superposition, or the sequence impedances")
    sub.add_argument("--type", choices=FAULT_TYPES, default="3ph",
                     help="3ph, ll (a-b), le (a to earth) or lle (a-b to earth)")
    sub.add_argument("--fault-impedance", type=_rectangular, default=0j, metavar="R+Xj",
                     help="impedance of the fault in ohm, for example 0.5+1j")
    sub.add_argument("--places", choices=("buses", "voltmeters", "both"), default="buses",
                     help="where the faults are")
    sub.add_argument("--no-correction", action="store_true",
                     help="IEC: without \"IEC impedance correction\"")
    sub.add_argument("--ideal-transformers", action="store_true",
                     help="IEC: Elplek's \"ideal transformer\" button")
    sub.add_argument("--scenario", choices=("A", "B", "C"), help="load scenario")
    sub.add_argument("--old-state", choices=OLD_STATES,
                     help="superposition or z012: start from this calculation")
    sub = command("export", _export, "write the ATP or EMTP input file")
    sub.add_argument("--atp", type=Path, metavar="FILE")
    sub.add_argument("--emtp", type=Path, metavar="FILE")
    sub.add_argument("--scenario", choices=("A", "B", "C"), help="load scenario")
    return parser


def commands() -> dict[str, tuple[str, bool]]:
    """The commands with what they do and whether they take a diagram."""
    (found,) = (a for a in _parser()._actions if isinstance(a, argparse._SubParsersAction))
    return {
        name: (sub.description or "", any(a.dest == "file" for a in sub._actions))
        for name, sub in found.choices.items()
    }


def parse(argv: Sequence[str]) -> argparse.Namespace:
    """The options of a command, which ends the program when they are wrong."""
    return _parser().parse_args(_negative_numbers(argv))


def _negative_numbers(argv: Sequence[str]) -> list[str]:
    """For ``complex``: -4+1j in parentheses, which argparse of Python 3.10 to 3.12 would
    take for an option."""
    argv = list(argv)
    if argv[:1] != ["complex"]:
        return argv
    return [f"({word})" if word[:1] == "-" and word[1:2] in "0123456789." and word[1:]
            else word for word in argv]  # fmt: skip


def main(argv: Sequence[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    arguments = parse(argv)
    out = _Output(arguments.csv)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            status = arguments.function(arguments, out)
        except (
            SldError, ValueError, KeyError, OSError, OverflowError, NotImplementedError
        ) as error:  # fmt: skip
            text = error.args[0] if isinstance(error, KeyError) and error.args else error
            if isinstance(error, OverflowError):
                # as Elplek's "Floating point overflow"
                text = f"a value of the diagram is too large to calculate with ({error})"
            print(f"pyplek: {text}", file=sys.stderr)
            return 1
        finally:
            for message in _in_elpleks_order(caught):
                print(f"warning: {message}", file=sys.stderr)
    return status or 0


if __name__ == "__main__":
    sys.exit(main())
