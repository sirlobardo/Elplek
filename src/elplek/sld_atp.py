"""Elplek's export of a diagram as an ATP input file (``*.atp``).

The menu "File", "Export diagram ...", file type "ATP input file" (``AtpFile``, ``atp.pas``)
writes each component's lines from the network solved before, normally with "Yv=i". The port
takes that state from `solve_sld_initial_state`, or from a load flow when one is given, as
Elplek does after the button "Load Flow calculation", and the node numbers from `connect_sld`.
The node of number n is named A n, B n and C n in the three phases, ground has six spaces, and
the numbers are written with the six and ten character formats of ``emtp.pas``.

Ported: feeders, generators, asynchronous machines, transformers of two windings, lines,
loads, unsymmetrical loads, impedances, capacitors, short circuits, open line faults and
terminating stars. Synchronous motors, three-winding transformers and mutual impedances are
refused, and so is a load without voltage or current, for which Elplek would use its nominal
impedance (``NominalLoadPar``). A transformer's tap is its tap parameter (``TrafoTap``), the
value Elplek keeps after a calculation without tap changers. A line's middle node splits it
at its parameter s1, which Elplek's relay coordination calculator changes in memory.

Elplek's own slips are kept: a line's capacitance is its susceptance squared (``LineATP``
reads the susceptance twice), and a D-Y transformer takes the parameters "tap" and "+30?" as
its secondary earthing (``TrafoATP`` reads them with the indices of a Y-Y transformer).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from os import PathLike

import numpy as np

from .delphi_format import general, single
from .elplek_unbalanced_fault import asynchronous_negative_sequence_impedance
from .sld import SldComponent, SldDiagram, SldError, connect_sld
from .sld_initial_state import SldInitialState, solve_sld_initial_state
from .sld_load_flow import SldLoadFlowResult, _fixed_tap, _motor_equivalent
from .synchronous_machine import (
    AxisReactanceData,
    SynchronousMachineParameters,
    solve_synchronous_machine_parameters,
)

TIME_STEP = " 50.0e-6"  # AtpFile: the time step as eight characters
_BLANK = "      "
_BIG = 1.0e6  # BigRes of GeneratorATP
_SQRT3 = math.sqrt(3.0)
_RMIN = 0.0001  # rmin of elplex.pas, CheckImped
_TRANSFORMERS = {
    "Transformator": "YY",
    "Transformator Y D": "YD",
    "Transformator D Y": "DY",
    "Transformator D D": "DD",
}
_REFUSED = ("Synch.Motor", "Three-winding transformer", "Mutual impedance")


_TO_PHASE = complex(math.cos(math.pi / 6), -math.sin(math.pi / 6)) / _SQRT3
_ROTATIONS = (1, complex(-0.5, -_SQRT3 / 2), complex(-0.5, _SQRT3 / 2))


@dataclass(frozen=True)
class _LoadFlowState:
    """A load flow's phase values, in the place of the state of "Yv=i".

    The load flow gives phase to phase voltages with the 30 degrees that Elplek displays;
    the components keep the phase voltages, which are 30 degrees behind.
    """

    result: SldLoadFlowResult

    def voltages(self, label: str, terminal: int = 0) -> tuple[complex, ...]:
        voltage = self.result[label].voltages[terminal] * _TO_PHASE
        return tuple(voltage * turn for turn in _ROTATIONS)

    def currents(self, label: str, terminal: int = 0) -> tuple[complex, ...]:
        current = self.result[label].currents[terminal]
        return tuple(current * turn for turn in _ROTATIONS)

    def internal_voltage(self, label: str) -> complex:
        """The phase voltage behind a generator's or feeder's impedance, of phase a."""
        voltage = self.result[label].internal_voltage
        assert voltage is not None
        return voltage * _TO_PHASE


# --- the formats of emtp.pas -------------------------------------------------------------


def _fixed(value: float, width: int, decimals: int) -> str:
    return f"{value:{width}.{decimals}f}"


def _general(value: float, width: int, precision: int) -> str:
    return general(value, precision).rjust(width)


def _exponent(value: float, width: int, precision: int) -> str:
    """Delphi's ``%e``: a mantissa of at least two digits and an exponent of three."""
    mantissa, power = f"{value:.{max(precision, 2) - 1}E}".split("E")
    return f"{mantissa}E{int(power):+04d}".rjust(width)


def _no_zeroes_exp(value: float) -> str:
    """``NoZeroesExp``: ``%6.1e`` without the zeros of the exponent."""
    line = _exponent(value, 6, 1)
    if len(line) <= 6:
        return line
    mantissa, power = line.split("E")
    return mantissa + "E" + power.replace("0", "")


def _no_dec_point(value: float) -> str:
    """``NoDecPoint``: ``%6.1e`` without its point, each exponent digit one larger."""
    line = _exponent(value, 6, 1)
    if len(line) <= 5:
        return line
    mantissa, power = line.split("E")
    text = mantissa.replace(".", "").replace(",", "") + "E"
    for char in power:
        if "0" < char <= "9":
            text += str(int(char) + 1)
        elif char != "0":
            text += char
    return text


def _add_decimal_point(text: str) -> str:
    """``AddDecimalPoint``: ATP needs a point in each number."""
    if len(text) < 4 or "." in text or "," in text:
        return text
    exponent = next((i for i, c in enumerate(text) if c in "eE"), None)
    if exponent is None:
        line, first = "", False
        for char in text[1:]:
            if char != " ":
                line += char
                first = True
            elif first:
                line += ". "
                first = False
            else:
                line += " "
        return line + "." if first else line
    if text[0] == " ":
        return text[1:exponent] + "." + text[exponent:]
    return text


def _sign(text: str, sign: str) -> str:
    """Put ``sign`` before the first character that is not a space."""
    stripped = text.lstrip(" ")
    return text[: len(text) - len(stripped)] + sign + stripped


def six_char(value: float) -> str:
    """``SixChar``: a positive number in six characters."""
    value = single(value)
    if value <= 0:
        text = "   0.0"
    elif value < 1e-9:
        text = "1.0e-9"
    elif value < 0.001:
        text = _no_zeroes_exp(value)
    elif value < 1.0:
        text = _fixed(value, 6, 4)
    elif value < 1e5:
        text = _general(value, 6, 5)
    elif value < 1e8:
        text = _general(value, 6, 3)
    else:
        text = "1.0e8 "
    return _add_decimal_point(text).replace(",", ".")


def six_neg_char(value: float) -> str:
    """``SixNegChar``: a negative number in six characters."""
    size = abs(single(value))
    if size < 1e-9:
        text = "1.0e-9"
    elif size < 0.01:
        text = _no_dec_point(size)
    elif size < 1.0:
        text = _fixed(size, 5, 3)
    elif size < 1e4:
        text = _general(size, 5, 4)
    elif size < 1e8:
        text = _general(size, 5, 2)
    else:
        text = "1.0e8"
    return _sign(_add_decimal_point(text).replace(",", "."), "-")


def six_signed_char(value: float) -> str:
    """``SixSignedChar``."""
    return six_char(value) if value >= 0 else six_neg_char(value)


def ten_char(value: float) -> str:
    """``TenChar``: a number in ten characters, some of them spaces."""
    value = single(value)
    size = abs(value)
    small = 1e-7
    if size < small:
        text = " 0.0      "
    elif size < 0.0001:
        text = _exponent(size, 11, 5)
        text = text[:8] + text[10:]  # without the zeros of the exponent
    elif size < 1.0:
        text = _fixed(size, 9, 7)
    elif size < 1e5:
        if size == round(size):
            text = _general(size, 7, 6) + ".0"
        else:
            text = "  " + _general(size, 7, 6)
    elif size < 1e8:
        text = "  " + _general(size, 7, 4)
    else:
        text = "1.0e8    "
    text = _add_decimal_point(text).replace(",", ".")
    if size >= small:
        text = _sign(text, "-" if value < 0 else " ")
    return text


def node_names(node: int | None, first: str = "ABC") -> tuple[str, str, str]:
    """``NodeNames`` (and ``NodeNamez`` with "RST"): six characters, ground blank."""
    if not node:
        return _BLANK, _BLANK, _BLANK
    return tuple(f"{letter}{node}".ljust(6) for letter in first)  # type: ignore[return-value]


def _impedance_lines(
    starts: Sequence[str], ends: Sequence[str], first: bool, r: float, x: float, c: float
) -> list[str]:
    """``ImpedanceLines``: R, X and the capacitance in uS of each phase."""
    values = six_signed_char(r) + six_signed_char(x) + (six_char(c) if c > 0 else _BLANK)
    plot = "1" if first else "0"
    return [
        "  " + start + end + " " * 12 + values + " " * 35 + plot
        for start, end in zip(starts, ends, strict=True)
    ]


def _checked(r: float, x: float) -> tuple[float, float, float]:
    """``CheckedImedance``."""
    if r == 0 and x == 0:
        return 0.001, 0.0, 0.0
    return (r, x, 0.0) if x >= 0 else (r, 0.0, -1e6 / x)


def _check_impedance(r: float, x: float) -> complex:
    """``CheckImped``."""
    size = math.hypot(r, x)
    if size > _RMIN:
        return complex(r, x)
    if r > 0 and x > 0:
        return complex(_RMIN * r / size, _RMIN * x / size)
    if x > 0 and r <= 0:
        return complex(0, _RMIN)
    return complex(_RMIN, 0)


# --- the export -------------------------------------------------------------------------


@dataclass
class _Lists:
    impedances: list[str] = field(default_factory=list)
    generators: list[str] = field(default_factory=list)
    faults: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    machines: list[str] = field(default_factory=list)
    tacs: list[str] = field(default_factory=list)
    branch: int = 0
    written_earthings: set[int] = field(default_factory=set)


class _Export:
    def __init__(self, diagram: SldDiagram, state: SldInitialState | _LoadFlowState) -> None:
        self.diagram, self.state = diagram, state
        self.nodes = connect_sld(diagram)
        self.frequency = float(diagram.frequency)
        self.lists = _Lists()
        used = [i for i, c in enumerate(diagram.components) if c.in_use]
        self.stars = [i for i in used if diagram.components[i].kind == "Terminating Star"]
        self.earthings = [
            i for i in used if diagram.components[i].kind == "Grounding Impedance"
        ]
        self.machines = sum(
            diagram.components[i].kind == "Asynchronous Motor or Generator" for i in used
        )
        self.star_of: dict[int, tuple[int, int]] = {}
        for place in used:
            self._find_star(place)

    # node names

    def node(self, place: int, terminal: int) -> int | None:
        nodes = self.nodes[place]
        return nodes[terminal] if terminal < len(nodes) else None

    def _find_star(self, place: int) -> None:
        """``FindStar``: the first of the first three nodes that is a star's node."""
        nodes = self.nodes[place][:3]
        for terminal, node in enumerate(nodes):
            for number, star in enumerate(self.stars):
                if node == self.nodes[star][0]:
                    self.star_of[place] = terminal, number
                    return

    def phase_names(self, place: int, terminal: int) -> tuple[str, str, str]:
        """``PhaseNames``: the three phases share one name at a terminating star."""
        node = self.node(place, terminal)
        if node is None:
            return _BLANK, _BLANK, _BLANK
        star = self.star_of.get(place)
        if terminal > 2 or star is None or star[0] != terminal:
            return node_names(node)
        name = node_names(node)[0]
        if self.earthings:
            neutral = self.nodes[self.stars[star[1]]][2]
            earthing = next(
                (i for i in self.earthings if self.nodes[i][0] == neutral), None
            )
            if earthing is not None:
                r, x = (self._value(self.diagram.components[earthing], k) for k in "RX")
                if r <= 0 and x <= 0:
                    return _BLANK, _BLANK, _BLANK
                if earthing not in self.lists.written_earthings:
                    self.lists.impedances.append(
                        "  " + name + _BLANK * 3 + six_char(r) + six_char(x)
                    )
                    self.lists.written_earthings.add(earthing)
        return name, name, name

    @staticmethod
    def _value(component: SldComponent, name: str) -> float:
        value = component[name]
        if isinstance(value, str):
            raise SldError(f"{component.kind} {component.label}: {name} is not a number")
        return single(value)

    @staticmethod
    def _index(component: SldComponent, index: int) -> float:
        """``GetPar`` with Elplek's index, from 1."""
        values = component.parameters
        value = values[index - 1] if index <= len(values) else 0.0
        return single(value) if not isinstance(value, str) else 0.0

    # the components

    def add(self, place: int) -> None:
        component = self.diagram.components[place]
        kind = component.kind
        if kind == "Impedance":
            self.impedance(place)
        elif kind == "Capacitor":
            self.capacitor(place)
        elif kind == "Feeder":
            self.feeder(place)
        elif kind == "Generator":
            self.generator(place)
        elif kind == "Asynchronous Motor or Generator":
            self.asynchronous_machine(place)
        elif kind in _TRANSFORMERS:
            self.transformer(place, _TRANSFORMERS[kind])
        elif kind == "Load":
            self.load(place)
        elif kind == "Unsymmetrical load":
            self.unsymmetrical_load(place)
        elif kind == "Transmission line/km":
            self.line(place)
        elif kind == "Short Circuit":
            self.fault(place)
        elif kind == "Open line fault":
            self.open_line(place)

    def impedance(self, place: int) -> None:
        component = self.diagram.components[place]
        r, x = self._value(component, "R"), self._value(component, "X")
        x, c = (x, 0.0) if x >= 0 else (0.0, -1e6 / x)
        out = self.lists.impedances
        out.append(f"C  impedance  {component.label}  - - - - - - - - - - - - - ")
        out.append("C <nod1><nod2><ref1><ref2>< R  >< X  >< uS >")
        starts, ends = self.phase_names(place, 0), self.phase_names(place, 1)
        out.extend(_impedance_lines(starts, ends, False, r, x, c))

    def capacitor(self, place: int) -> None:
        component = self.diagram.components[place]
        first = len(self.lists.impedances) <= 1
        capacitance = max(self._value(component, "C"), 0.0)
        parallel = self._value(component, "Np")
        series = self._value(component, "Ns")
        susceptance = 2 * math.pi * self.frequency * capacitance * (
            (parallel if parallel > 0 else 1.0) / (series if series > 0 else 1.0)
        )
        out = self.lists.impedances
        out.append(f"C  capacitor  {component.label}  - - - - - - - - - - - - - ")
        starts, ends = self.phase_names(place, 0), self.phase_names(place, 1)
        out.extend(_impedance_lines(starts, ends, first, 0.0, 0.0, susceptance * 1e6))

    def feeder(self, place: int) -> None:
        component = self.diagram.components[place]
        label = component.label
        names = node_names(self.node(place, 0))
        voltage = self.state.voltages(label)[0]
        current = self.state.currents(label)[0]
        r, x = self._value(component, "R1"), self._value(component, "X1")
        internal = voltage + current * complex(r, x)
        size = single(abs(internal))
        angle = single(math.degrees(math.atan2(internal.imag, internal.real)))
        rg, xg = self._value(component, "Rg"), self._value(component, "Xg")
        r0, x0 = self._value(component, "R0"), self._value(component, "X0")
        rn = (r0 - r) / 3 + rg if r0 > r else rg
        xn = (x0 - x) / 3 + xg if x0 > x else xg
        neutral = node_names(self.node(place, 2))[0] if rn != 0 or xn != 0 else _BLANK
        if x > 0 or r > 0:
            inner = node_names(self.node(place, 1))
            out = self.lists.impedances
            out.append(f"C internal impedance of feeder {label}")
            out.extend(_impedance_lines(inner, names, False, r, x, 0.0))
        else:
            inner = names
        sources = self.lists.sources
        sources.append(f"C  feeder  {label}  - - - - - - - - - - - ")
        for name, shift in zip(inner, (0.0, -120.0, 120.0), strict=True):
            sources.append(
                "14" + name + "  " + ten_char(size) + ten_char(self.frequency)
                + ten_char(angle + shift) + " " * 20 + "  0.0     " + " 32.0     "
            )  # fmt: skip
            sources.append("18" + neutral + "         1.0" + _BLANK * 3)
        if rn != 0 or xn != 0:
            self.lists.impedances.append(
                "  " + neutral + _BLANK * 3 + six_signed_char(rn) + six_signed_char(xn)
            )

    def _earthing_at(self, place: int, point: int) -> SldComponent | None:
        """``FindZg``: the grounding impedance drawn on the point."""
        where = self.diagram.components[place].points[point]
        for index in self.earthings:
            earthing = self.diagram.components[index]
            if earthing.points[0] == where:
                return earthing
        return None

    def generator(self, place: int) -> None:
        component = self.diagram.components[place]
        label = component.label
        voltage = self.state.voltages(label)[0]
        size = single(abs(voltage))
        angle = single(math.degrees(math.atan2(voltage.imag, voltage.real)))
        units = self._value(component, "paral")
        units = units if units > 0 else 1.0
        machine = _generator_parameters(component, units, self.frequency)
        physical = solve_synchronous_machine_parameters(machine.parameters)
        d_axis = physical.d_axis
        leakage = single(
            physical.stator_inductance
            - 1.5 * d_axis.main_to_stator_mutual**2 / d_axis.main_inductance
        )
        leakage = leakage if leakage > 0.0001 else 0.0001
        zero = self._value(component, "X0") / units
        zero = zero if zero > 0 else 0.001
        earthing = self._earthing_at(place, 2)
        if earthing is not None:
            rg, xg = self._value(earthing, "R"), self._value(earthing, "X")
        else:
            rg = xg = _BIG
        names = self.phase_names(place, 0)
        neutral = self.node(place, 2) or 0
        tacs = f"XX{neutral}".ljust(6)
        out = self.lists.generators
        out.append(f"C  synchronous machine {label} - - - - - - - - - - - ")
        out.append("C  .   .   .   . Generator, constant speed assumed")
        out.append(
            "59" + names[0] + "  " + ten_char(size) + ten_char(self.frequency) + ten_char(angle)
        )
        out.append("  " + names[1])
        out.append("  " + names[2])
        out.append("PARAMETER FITTING             3.")
        field_current = 1000.0 / (2.0 * math.pi * self.frequency * d_axis.main_to_stator_mutual)
        out.append(
            " 1 1  1  2        1.        1.        1.        1." + ten_char(field_current)
        )
        out.append("BLANK")
        m = machine
        out.append(
            "C   Ra   ><   XL   ><   Xd   ><   Xq   ><   Xd´  ><   Xq´  >"
            '<   Xd"  ><   Xq"  >'
        )
        out.append(
            ten_char(m.rs) + ten_char(leakage) + ten_char(m.xd) + ten_char(m.xd)
            + ten_char(m.xdd) + ten_char(m.xqd) + ten_char(m.xd2d) + ten_char(m.xq2d)
        )  # fmt: skip
        out.append(
            "C   Td´  ><   Tq´  ><   Td\"  ><   Tq\"  ><   X0   ><   Rg   >"
            "<   Xg   ><   Xcan >"
        )
        out.append(
            ten_char(m.tdd) + ten_char(m.tqd) + ten_char(m.td2d) + ten_char(m.tq2d)
            + ten_char(zero) + ten_char(rg) + ten_char(xg) + ten_char(leakage)
        )  # fmt: skip
        out.append(" 1               1.0      1.E3" + " " * 37 + "50.")
        out.append("BLANK")
        out.extend(["  11", "  21", "  31", "  41", "  51"])
        out.append("BLANK")
        out.append("71" + tacs)
        out.append("  FINISH")
        self.lists.tacs.append(
            "11" + tacs + "          1." + " " * 47 + "-1.      100."
        )

    def asynchronous_machine(self, place: int) -> None:
        component = self.diagram.components[place]
        label = component.label
        omega = 2 * math.pi * self.frequency
        equivalent = _motor_equivalent(component)
        rs, rr = equivalent.stator_resistance, equivalent.rotor_resistance
        x1, x2 = equivalent.stator_reactance, equivalent.rotor_reactance
        x3 = equivalent.magnetizing_reactance
        slip = equivalent.slip
        power = self._value(component, "P")
        current = complex(self.state.currents(label)[0])
        voltage = complex(self.state.voltages(label)[0])
        if abs(current) > 0.1 and abs(voltage) > 0.1:
            apparent = voltage / current
        else:
            apparent = complex(1, 1)
        negative = asynchronous_negative_sequence_impedance(equivalent)
        speed = omega * (1 - slip)
        transient = x1 + x2 * x3 / (x2 + x3)
        names = node_names(self.node(place, 0))
        star = node_names(self.node(place, 2))[0]
        tail = star[1:]

        def named(letter: str) -> str:
            return letter + tail

        inputs = (
            (named("R"), named("S"), named("T")) if self.machines >= 2 else names
        )
        d, e, f, g, h, i, j, k, l_ = (named(c) for c in "DEFGHIJKL")
        w = named("W")
        out = self.lists.machines
        out.append(f"C  asynchronous machine  {label}  - - - - - - - - - - - ")
        out.append(
            " 3 1 1001" + w + "       1" + " " * 40 + ".1" + "    " + ten_char(self.frequency)
        )
        out.append("C Magnetization inductances")
        out.append("    " + ten_char(speed) + "   " + ten_char(x3 / omega) + " 0")
        out.append(" " * 17 + ten_char(x3 / omega) + " 0")
        out.append("C Stator windings")
        stator, rotor = _initial_currents(rr, x2, x3, slip, voltage, current)
        winding = "    " + ten_char(rs) + "    " + ten_char(x1 / omega)
        out.append(" " * 28 + g + star + "      1" + "    " + ten_char(stator[0]))
        out.append(winding + h + star + "      1" + "    " + ten_char(stator[1]))
        out.append(winding + i + star + "      1" + "    " + ten_char(stator[2]))
        out.append("C Rotor windings")
        rotor_line = "    " + ten_char(rr) + "    " + ten_char(x2 / omega) + " " * 18 + "1"
        out.append(rotor_line + "    " + ten_char(rotor[0]))
        out.append(rotor_line + "    " + ten_char(rotor[1]))
        out.append(
            f"C apparent  impedance {ten_char(apparent.real)}  i{ten_char(apparent.imag)}"
        )
        out.append(
            f"C neg.seq.  impedance {ten_char(negative.real)}  i{ten_char(negative.imag)}"
        )
        out.append(f"C transient impedance {ten_char(rs)}  i{ten_char(transient)}")

        impedances = self.lists.impedances
        impedances.append(f"C resistance to ground from as.mot {label}")
        impedances.append("  " + star + _BLANK + "              1.E5" + " " * 47 + "0")
        self.lists.sources.append(f"C speed of as.motor {label}")
        self.lists.sources.append(
            "11" + w + " 0" + ten_char(speed) + " " * 47 + "-1.     1000."
        )
        impedances.append(f"C speed of as.motor {label}")
        impedances.append("  " + w + _BLANK * 5 + " 3.0e5")
        if self.machines >= 2:
            impedances.append("C transmission line separates motor from other motors")
            # jwL = jwC: the surge impedance that disturbs the least
            square = apparent.imag * apparent.imag
            surge = math.sqrt(math.sqrt(square * square + abs(apparent) ** 4) - square)
            xl, yc = surge, 1 / surge
            length = 1.01 * omega * float(TIME_STEP) / math.sqrt(xl * yc)
            values = six_char(xl) + six_char(yc * 1e6) + six_char(length)
            impedances.append(
                "C if time step (dT) is changed, change      <leng> (length of line), 2 times !"
            )
            impedances.append("C                               < X  ><Y/e6><leng>")
            impedances.append(
                "-1" + inputs[0] + names[0] + " " * 18 + values + " 0 1" + " " * 25 + "0"
            )
            impedances.append(
                "-2" + inputs[1] + names[1] + " " * 18 + values + " 0 1" + " " * 25 + "0"
            )
            impedances.append("-3" + inputs[2] + names[2] + " " * 65 + "0")
        switches = self.lists.faults
        switches.append(f"C  switches for the initialization of as.motor {label}")
        switch_time = " 0.5      " if power >= 0 else "-0.5      "
        for name in (d, e, f):
            switches.append("  " + name + _BLANK + " -1.0     " + switch_time + " 1.e6     ")
        for start, end in zip(inputs, (g, h, i), strict=True):
            switches.append("  " + start + end + switch_time + " 1000.0   " + " 1.e6     ")
        for start, end in zip((j, k, l_), (g, h, i), strict=True):
            switches.append("  " + start + end + " -1.0     " + switch_time + " 1.e6     ")
        impedances.append(
            f"C  apparent impedance for the initialization of as.motor {label}"
        )
        impedances.extend(
            _impedance_lines(inputs, (d, e, f), False, apparent.real, apparent.imag, 0.0)
        )
        impedances.append("C  avoid loose ends, apparent impedance to ground")
        impedances.extend(_impedance_lines((d, e, f), (_BLANK,) * 3, False, 1.0e5, 0.0, 0.0))
        size = single(abs(voltage))
        angle = single(math.degrees(math.atan2(voltage.imag, voltage.real)))
        sources = self.lists.sources
        sources.append(f"C  voltage source for the initialization of as.motor  {label}")
        for name, shift in zip((j, k, l_), (0.0, -120.0, 120.0), strict=True):
            sources.append(
                "14" + name + "  " + ten_char(size) + ten_char(self.frequency)
                + ten_char(angle + shift) + " " * 20 + " -1.0     " + " 32.0     "
            )  # fmt: skip

    def transformer(self, place: int, connection: str) -> None:
        component = self.diagram.components[place]
        label = component.label
        omega = 2 * math.pi * self.frequency
        value = self._index
        primary_wye = connection in ("YY", "YD")
        secondary_wye = connection in ("YY", "DY")
        v1n = value(component, 1) / (_SQRT3 if primary_wye else 1.0)
        v2 = value(component, 2) / (_SQRT3 if secondary_wye else 1.0)
        xln = value(component, 3) * (3 if not primary_wye else 1)
        io_n = value(component, 5)
        r1n = value(component, 4) * (3 if not primary_wye else 1)
        tap = single(_fixed_tap(component))
        v1, r1, xl, io = (single(q / (1 + tap)) for q in (v1n, r1n, xln, io_n))
        if xl <= 0:
            x1 = x2 = 0.00001
        elif v1 > 0 and v2 > 0:
            ratio = (v1 / v2) ** 2
            x1, x2 = xl * 0.875, xl * (1 - 0.875) / ratio
        else:
            x1, x2 = xl, 0.00001
        x0, r0 = value(component, 6), value(component, 7)
        rz, xz = (r0 - r1) / 3, (x0 - xl) / 3
        nodes = [self.node(place, i) for i in range(6)]
        pa, pb, pc = node_names(nodes[0])
        sa, sb, sc = node_names(nodes[1])
        if primary_wye:
            r1g, x1g = value(component, 8), value(component, 9)
            primary_neutral = _neutral_name(nodes[4], r1g + rz, x1g + xz)
        else:
            r1g = x1g = 0.0
            primary_neutral = _BLANK
        if secondary_wye:
            r2g, x2g = value(component, 10), value(component, 11)
            if connection == "DY":
                secondary_neutral = _neutral_name(nodes[5], r2g + rz, x2g + xz)
            else:
                secondary_neutral = _neutral_name(nodes[5], r2g, x2g)
        else:
            r2g = x2g = 0.0
            secondary_neutral = _BLANK
        la, lb, lc = node_names(nodes[2])
        if primary_wye:
            primary_ends = (primary_neutral,) * 3
        else:
            primary_ends = (pc, pa, pb) if connection == "DY" else (pb, pc, pa)
        secondary_ends = (secondary_neutral,) * 3 if secondary_wye else (sb, sc, sa)
        flux = v1 / omega
        out = self.lists.impedances
        out.append(f"C Transformer {label}- - - - - - - - - - - - - - ")
        out.append(
            "  TRANSFORMER             " + six_char(io) + six_char(flux) + la + " " * 35 + "0"
        )
        out.append(" " * 10 + six_char(io) + " " * 10 + six_char(flux))
        out.append("            9999")
        out.append(
            " 1" + pa + primary_ends[0] + " " * 12 + six_char(r1) + six_char(x1) + six_char(v1)
        )
        out.append(
            " 2" + sa + secondary_ends[0] + " " * 12 + six_char(0.0) + six_char(x2)
            + six_char(v2)
        )  # fmt: skip
        out.append("  TRANSFORMER " + la + " " * 18 + lb)
        out.append(" 1" + pb + primary_ends[1])
        out.append(" 2" + sb + secondary_ends[1])
        out.append("  TRANSFORMER " + la + " " * 18 + lc)
        out.append(" 1" + pc + primary_ends[2])
        out.append(" 2" + sc + secondary_ends[2])
        if primary_wye and (r1g + rz != 0 or x1g + xz != 0):
            out.append(f"C  prim. earthing impedance of trafo {label}")
            out.append(
                "  " + primary_neutral + _BLANK * 3
                + six_signed_char(r1g + rz) + six_signed_char(x1g + xz)
            )  # fmt: skip
        if connection == "YY" and (r2g != 0 or x2g != 0):
            out.append(f"C  sec. earthing impedance of trafo {label}")
            out.append("  " + secondary_neutral + _BLANK * 3 + six_char(r2g) + six_char(x2g))
        elif connection == "DY" and (r2g + rz != 0 or x2g + xz != 0):
            ratio = (v2 / v1) ** 2 if v1 > 0 and v2 > 0 else 1.0
            out.append(f"C  sec. earthing impedance of trafo {label}")
            out.append(
                "  " + secondary_neutral + _BLANK * 3
                + six_signed_char(r2g + rz * ratio) + six_signed_char(x2g + xz * ratio)
            )  # fmt: skip
        deltas = []
        if connection in ("DY", "DD"):
            deltas.append((pa, pb, pc))
        if connection in ("YD", "DD"):
            deltas.append((sa, sb, sc))
        for winding in deltas:
            if winding[0] != _BLANK:
                plural = "s" if connection == "DD" else ""
                out.append(f"C  large impedances to ground from D-winding{plural} ")
                out.extend("  " + name + _BLANK * 3 + "1.0e+6" for name in winding)

    def load(self, place: int) -> None:
        component = self.diagram.components[place]
        first = len(self.lists.impedances) <= 1
        voltage = complex(self.state.voltages(component.label)[0])
        current = complex(self.state.currents(component.label)[0])
        if voltage != 0 and current != 0:
            impedance = voltage / current
            r = impedance.real if impedance.real >= 0 else 0.001
            x1 = impedance.imag
        else:
            raise SldError(
                f"load {component.label} has no voltage or current: the nominal impedance of "
                "the ATP export (NominalLoadPar) is not ported"
            )
        if x1 >= 0.001:
            x, c = x1, 0.0
        elif x1 < -0.001:
            x, c = 0.0, -1e6 / x1
        else:
            x = c = 0.0
        self.lists.impedances.append(f"C  Load  {component.label}  - - - - - - - - - - - - - ")
        names = node_names(self.node(place, 0))
        neutral = node_names(self.node(place, 2))[0]
        self.lists.impedances.extend(_impedance_lines(names, (neutral,) * 3, first, r, x, c))

    def unsymmetrical_load(self, place: int) -> None:
        component = self.diagram.components[place]
        first = len(self.lists.impedances) <= 1
        phases = [_checked(self._index(component, 2 * i + 1), self._index(component, 2 * i + 2))
                  for i in range(3)]  # fmt: skip
        out = self.lists.impedances
        out.append(f"C  Unsymmetrical Load  {component.label}  - - - - - - - - - - - - - ")
        node = self.node(place, 0)
        names = node_names(node)
        neutral = node_names(node, "RST")[0]
        plot = "1" if first else "0"
        for name, (r, x, c) in zip(names, phases, strict=True):
            values = six_signed_char(r) + six_signed_char(x) + (six_char(c) if c > 0 else _BLANK)
            out.append("  " + name + neutral + " " * 12 + values + " " * 35 + plot)
        out.append(_impedance_lines((neutral,) * 3, (_BLANK,) * 3, False, 1e6, 0.0, 0.0)[0])

    def _line_part(
        self, place: int, r1: float, x1: float, r0: float, x0: float, c: float,
        start: int, end: int,
    ) -> None:  # fmt: skip
        """``WriteATPline``."""
        rii, xii = (r0 + 2 * r1) / 3.0, (x0 + 2 * x1) / 3.0
        rij, xij = (r0 - r1) / 3.0, (x0 - x1) / 3.0
        component = self.diagram.components[place]
        out = self.lists.impedances
        out.append(f"C  transmission line   {component.label} - - - - - - - - - - - - ")
        a, b, c_ = self.phase_names(place, start)
        r, s, t = self.phase_names(place, end)
        self.lists.branch += 1
        if self.lists.branch >= 48:
            # WriteATPline writes the previous text again from here on
            raise SldError("Elplek's ATP export writes at most 16 line sections")
        own = six_char(rii) + six_char(xii) + six_char(c)
        mutual = six_signed_char(rij) + six_signed_char(xij) + _BLANK
        self.lists.branch += 2
        out.append("1 " + a + r + _BLANK * 2 + own)
        out.append("2 " + b + s + _BLANK * 2 + mutual + own)
        out.append("3 " + c_ + t + _BLANK * 2 + mutual + mutual + own)

    def line(self, place: int) -> None:
        component = self.diagram.components[place]
        length = self._value(component, "len")
        parallel = self._value(component, "parall")
        r, x = max(self._value(component, "R"), 0.0), max(self._value(component, "X"), 0.0)
        r0, x0 = self._value(component, "R0"), self._value(component, "X0")
        if parallel > 0:
            r, x, r0, x0 = r / parallel, x / parallel, r0 / parallel, x0 / parallel
        positive = _check_impedance(single(r * length), single(x * length))
        zero = _check_impedance(single(max(r0, 0.0) * length), single(max(x0, 0.0) * length))
        susceptance = self._value(component, "S")
        # LineATP reads the susceptance as the number of parallel lines too
        capacitance = susceptance * susceptance if susceptance > 0 else susceptance
        capacitance = max(capacitance, 0.0) * length * 1e6
        r1, x1, r0_, x0_ = positive.real, positive.imag, zero.real, zero.imag
        if len(self.nodes[place]) == 2:
            self._line_part(place, r1, x1, r0_, x0_, capacitance, 0, 1)
        else:
            s1 = min(max(self._value(component, "s1"), 0.001), 0.999)
            parts = ((s1, 0, 2), (1 - s1, 2, 1))
            for share, start, end in parts:
                self._line_part(
                    place, share * r1, share * x1, share * r0_, share * x0_,
                    share * capacitance, start, end,
                )  # fmt: skip

    def fault(self, place: int) -> None:
        a, b, c = node_names(self.node(place, 0))
        times = " 1.5      " + " 1000.0   " + " 1.e6     "
        out = self.lists.faults
        out.append("C  three phase fault as switches- - - - - - - - - - - - ")
        out.extend("  " + name + _BLANK + times for name in (a, b, c))
        out.append("C  line to earth fault as a switch- - - - - - - - - - - - ")
        out.append("C  " + a + _BLANK + times)
        out.append("C  line to line fault as a switch- - - - - - - - - - - - ")
        out.append("C  " + a + b + times)

    def open_line(self, place: int) -> None:
        starts = node_names(self.node(place, 0))
        ends = node_names(self.node(place, 1))
        opens = (" 1000.0   ", " 1000.0   ", " 1.0      ")
        out = self.lists.faults
        out.append("C  open-line-fault as switches- - - - - - - - - - - - ")
        for start, end, opening in zip(starts, ends, opens, strict=True):
            out.append("  " + start + end + "-1.0      " + opening + " 1.e6     ")


@dataclass(frozen=True)
class _GeneratorData:
    parameters: object
    rs: float
    xd: float
    xdd: float
    xqd: float
    xd2d: float
    xq2d: float
    tdd: float
    tqd: float
    td2d: float
    tq2d: float


def _generator_parameters(
    component: SldComponent, units: float, frequency: float
) -> _GeneratorData:
    """``GetGenPar`` (with ``ReadGenReact``): the values, divided by the parallel units and
    replaced where out of order."""

    def value(name: str) -> float:
        return single(float(component[name]))

    xd2d = max(value('X"') / units, 0.0)
    xdd = value("X'") / units
    xdd = xdd if xdd > xd2d else 1.5 * xd2d
    xd = value("X") / units
    xd = xd if xd > xdd else 1.5 * xdd
    tdd = value("T'")
    tdd = tdd if tdd > 0 else 0.02
    td2d = value('T"')
    td2d = (td2d if td2d > 0 else 0.01) if td2d < tdd else 0.5 * tdd
    xqd = value("Xq'") / units
    xqd = xqd if 0 < xqd < xd else 0.5 * xd
    xq2d = value('Xq"') / units
    xq2d = xq2d if 0 < xq2d < xqd else 0.5 * xqd
    tqd = value("Tq'")
    tqd = tqd if tqd > 0 else tdd
    tq2d = value('Tq"')
    tq2d = tq2d if 0 < tq2d < tqd else 0.5 * tqd
    rs = max(value("Rs") / units, 0.0)
    parameters = SynchronousMachineParameters(
        stator_resistance=rs,
        d_axis=AxisReactanceData(xd, xdd, xd2d, tdd, td2d),
        q_axis=AxisReactanceData(xd, xqd, xq2d, tqd, tq2d),
        frequency_hz=frequency,
    )
    return _GeneratorData(parameters, rs, xd, xdd, xqd, xd2d, xq2d, tdd, tqd, td2d, tq2d)


def _neutral_name(node: int | None, r: float, x: float) -> str:
    """``NeutralName``: XX and the node number, blank when earthed directly."""
    if r == 0 and x == 0:
        return _BLANK
    name = node_names(node)[0]
    return "XX" + name[1:-1] if len(name) > 1 else name


def _initial_currents(
    rr: float, x2: float, x3: float, slip: float, voltage: complex, current: complex
) -> tuple[tuple[float, float, float], tuple[float, float]]:
    """``InitialCurrent``: stator currents of the three phases and the rotor's d and q
    currents of Park's transformation."""
    sqrt2, sqrt3 = 1.414214, 1.732051
    sqrt23 = sqrt2 / sqrt3
    park = np.array(
        [
            [sqrt23, -0.5 * sqrt23, -0.5 * sqrt23],
            [0.0, -0.5 * sqrt2, 0.5 * sqrt2],
            [1 / sqrt3, 1 / sqrt3, 1 / sqrt3],
        ]
    )
    sin_f, cos_f = 0.5 * sqrt3, -0.5
    a = current
    b = complex(a.real * cos_f + a.imag * sin_f, -a.real * sin_f + a.imag * cos_f)
    c = complex(a.real * cos_f - a.imag * sin_f, a.real * sin_f + a.imag * cos_f)
    size = abs(a)
    alpha = math.atan2(a.imag, a.real)
    gamma = math.atan2(voltage.imag, voltage.real)
    rotor_reactance = x2 + x3
    square = rr * rr + slip * slip * rotor_reactance * rotor_reactance
    rotor = size * slip * x3 / math.sqrt(square) if square > 0 else size
    real = rr * math.tan(alpha - gamma) - slip * rotor_reactance
    imaginary = -rr - slip * rotor_reactance * math.sin(alpha - gamma)
    beta = math.atan2(imaginary, real) + gamma
    x, y = rotor * math.cos(beta), rotor * math.sin(beta)
    phases = np.array(
        [
            complex(x, y),
            complex(x * cos_f + y * sin_f, -x * sin_f + y * cos_f),
            complex(x * cos_f - y * sin_f, x * sin_f + y * cos_f),
        ]
    )
    transformed = park @ phases
    return (-a.real, -b.real, -c.real), (transformed[0].real, transformed[1].real)


def format_atp(
    diagram: SldDiagram,
    *,
    scenario: str | None = None,
    load_flow: SldLoadFlowResult | None = None,
) -> str:
    """The text of Elplek's ATP file of ``diagram``, lines ending in CR LF.

    The voltages and currents are those of "Yv=i", or of ``load_flow``, a load flow of the
    same diagram, as Elplek writes them after one.
    """
    for component in diagram.components:
        if component.in_use and component.kind in _REFUSED:
            raise SldError(
                f"the ATP export of {component.kind} {component.label} is not ported"
            )
    state: SldInitialState | _LoadFlowState
    if load_flow is None:
        state = solve_sld_initial_state(diagram, scenario=scenario)
    else:
        state = _LoadFlowState(load_flow)
    export = _Export(diagram, state)
    for place, component in enumerate(diagram.components):
        if component.in_use:
            export.add(place)
    lists = export.lists
    title = f"C Title: {diagram.title}"
    title = title[:66].ljust(66)
    lines = [
        "BEGIN NEW DATA CASE",
        "C --------------------------------------------------------",
        title,
        "C --------------------------------------------------------",
    ]
    machines = export.machines
    if machines > 3:
        lines.append(
            f"ABSOLUTE U.M. DIMENSIONS, {5 * machines}, {machines}, {6 * machines}, "
            f"{20 + machines},"
        )
    frequency = "  " + six_char(diagram.frequency)
    lines += [
        "ALLOW EVEN PLOT FREQUENCY",
        "C NOTE: if dT is changed, change length of line of each induction motor !",
        "C  dT  >< Tmax >< Xopt >< Copt >",
        TIME_STEP + "    3.00" + frequency + frequency,
        "C out:h>< plot:h",
        "      10       5       1       1       1       0       0       1       0",
        "C        1         2         3         4         5         6         7         8",
        "C 345678901234567890123456789012345678901234567890123456789012345678901234567890",
    ]
    if lists.tacs:
        lines += ["C  TACS for the voltage of synchronous generators", "TACS HYBRID", "/TACS"]
        lines += lists.tacs + ["BLANK TACS"]
    lines += ["C impedances - - - - - - - - - - - - - - - - - - - - -", "/BRANCH"]
    lines += lists.impedances + ["BLANK BRANCH", "/SWITCH"]
    if lists.faults:
        lines += ["C <node><node>< tclose >< topen  >"] + lists.faults
    lines += [
        "BLANK SWITCH",
        "C   Sources ",
        "/SOURCE",
        "C < n 1><>< Ampl.  >< Freq.  ><Phase/T0><   A1   ><   T1   >< TSTART >< TSTOP  >",
    ]
    lines += lists.sources + lists.generators
    if lists.machines:
        lines += [
            "C universal machines (induction motors) - - - - - -",
            "19 UM",
            "00            0",
            "BLANK general UM specification",
        ]
        lines += lists.machines + ["BLANK UM"]
    lines += [
        "BLANK SOURCE",
        "/OUTPUT",
        "C voltage saved in following nodes",
        "C node1 node2 node3 etc.  six charaters/node ",
        "BLANK OUTPUT",
        "BEGIN NEW DATA CASE",
        "BLANK",
    ]
    return "".join(line + "\r\n" for line in lines)


def write_atp(
    diagram: SldDiagram,
    path: str | PathLike[str],
    *,
    scenario: str | None = None,
    load_flow: SldLoadFlowResult | None = None,
) -> None:
    """Write Elplek's ATP file of ``diagram``, in Latin-1 as Elplek does."""
    text = format_atp(diagram, scenario=scenario, load_flow=load_flow)
    with open(path, "w", encoding="latin-1", newline="") as stream:
        stream.write(text)


__all__ = [
    "TIME_STEP",
    "format_atp",
    "node_names",
    "six_char",
    "six_neg_char",
    "six_signed_char",
    "ten_char",
    "write_atp",
]
