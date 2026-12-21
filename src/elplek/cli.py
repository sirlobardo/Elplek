"""A command line for Elplek's diagrams (``.sld`` files).

    pyplek info network.sld
    pyplek fault network.sld --type le --ct
    pyplek iec network.sld --type 3ph --at B2
    pyplek load-flow network.sld --tap-changers
    pyplek relays network.sld --type ll
    pyplek distance network.sld --type le
    pyplek export network.sld --atp network.atp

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
from math import degrees
from pathlib import Path

from .sld import SldDiagram, SldError, read_sld
from .sld_atp import write_atp
from .sld_distance_relays import sld_distance_relays
from .sld_dynamic_fault import SldDynamicFault, solve_sld_dynamic_fault
from .sld_emtp import write_emtp
from .sld_iec60909 import solve_sld_iec_fault
from .sld_load_flow import solve_sld_load_flow
from .sld_relays import DirectionalityNotInUseWarning, sld_relay_activations
from .sld_results_export import write_currents_with_time
from .sld_summing import SUMMING_TRANSFORMER
from .sld_warnings import LATER_THAN_DIRECTIONALITY, sld_warning_kinds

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


def _times(text: str | None) -> list[float] | None:
    if text is None:
        return None
    return [float(value) for value in text.split(",") if value.strip()]


def _dynamic(arguments: argparse.Namespace, diagram: SldDiagram) -> SldDynamicFault:
    load_flow = None
    if arguments.old_state:
        calculation, taps = OLD_STATES[arguments.old_state]
        load_flow = solve_sld_load_flow(
            diagram, calculation=calculation, tap_changers=taps, scenario=arguments.scenario
        )
    return solve_sld_dynamic_fault(
        diagram,
        FAULT_TYPES[arguments.type],
        load_flow=load_flow,
        fault_at=arguments.at,
        scenario=arguments.scenario,
        times=_times(arguments.times),
    )


def _transformers(diagram: SldDiagram) -> list[str]:
    return [c.label for c in diagram.components if c.kind in _MEASURING and c.in_use and c.label]


def _info(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    print(f"title: {diagram.title}")
    print(f"version: {diagram.version:g}, frequency: {diagram.frequency:g} Hz")
    out.header("kind", "count", "labels")
    counts = Counter(c.kind for c in diagram.components)
    for kind, count in sorted(counts.items()):
        labels = [c.label for c in diagram.components if c.kind == kind and c.label]
        out.add(kind or "(wire)", count, " ".join(labels))
    out.write(sys.stdout)


def _fault(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    fault = _dynamic(arguments, diagram)
    out.header("t (s)", "place", complex_names=[f"I{p}" for p in _PHASES])
    labels = _transformers(diagram) if arguments.ct else []
    for index, time in enumerate(fault.times):
        out.add(f"{time:g}", "fault", values=fault.fault_currents[index], unit=" A")
        for label in labels:
            out.add(f"{time:g}", label, values=fault.currents(label)[index], unit=" A")
    out.write(sys.stdout)
    if arguments.save_currents:
        write_currents_with_time(fault, arguments.save_currents)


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
    out.header("place", complex_names=[f"I{p}" for p in _PHASES])
    out.add("fault", values=solution.fault.phase_currents, unit=" A")
    for label in _transformers(diagram) if arguments.ct else []:
        out.add(label, values=fault[label][0], unit=" A")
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


def _export(arguments: argparse.Namespace, out: _Output) -> None:
    diagram = _diagram(arguments)
    if not (arguments.atp or arguments.emtp):
        raise SystemExit("export needs --atp or --emtp")
    if arguments.atp:
        write_atp(diagram, arguments.atp, scenario=arguments.scenario)
    if arguments.emtp:
        write_emtp(diagram, arguments.emtp, scenario=arguments.scenario)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pyplek", description="Calculate Elplek diagrams (.sld files)."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, function, text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=text, description=text)
        sub.add_argument("file", type=Path, help="the diagram, an Elplek .sld file")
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
    sub.add_argument("--at-time", type=float, default=0.0, metavar="T",
                     help="Elplek's \"show at time\", in seconds of the dynamic fault")  # fmt: skip
    sub.add_argument("--zero-voltage", choices=("sequence", "phase"), default="sequence",
                     help="direction at zero voltage: Elplek's \"+-\" or phase button")  # fmt: skip
    sub.add_argument("--both", action="store_true",
                     help="ground and phase impedances, not only those Elplek shows")  # fmt: skip
    sub = command("export", _export, "write the ATP or EMTP input file")
    sub.add_argument("--atp", type=Path, metavar="FILE")
    sub.add_argument("--emtp", type=Path, metavar="FILE")
    sub.add_argument("--scenario", choices=("A", "B", "C"), help="load scenario")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    out = _Output(arguments.csv)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            arguments.function(arguments, out)
        except (SldError, ValueError, KeyError, OSError) as error:
            text = error.args[0] if isinstance(error, KeyError) and error.args else error
            print(f"pyplek: {text}", file=sys.stderr)
            return 1
        finally:
            for message in _in_elpleks_order(caught):
                print(f"warning: {message}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
