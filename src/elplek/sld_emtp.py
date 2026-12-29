"""Elplek's export of a diagram as an EMTP input file (``*.dat``).

The menu "File", "Export diagram ...", file type "EMTP" (``EmtpFile``, ``emtp.pas``) writes
the components' lines much as the ATP export (`sld_atp`) does, with the same node names and
numbers, but other cards: a line is one pi section from end to end, a transformer is three
single-phase transformers of coupled coils (``Trafoimp``), and the machines are the
synchronous and induction machines of EMTP (cards 50).

From the network solved before, normally with "Yv=i", come the internal voltage of a
feeder and the impedance of a load (voltage / current). A generator has its internal voltage
(``GetGenPar``), which in "Yv=i" is its given voltage behind its impedance: the port writes
the parameters Vn / sqrt(3) and fi. After a load flow, given as ``load_flow``, the values are
the load flow's, and a generator has its internal voltage from it.

Elplek writes nothing for three-winding transformers and mutual impedances (``NoProc``), and
the network of the file lacks them. **The port writes both**, with the values of the ATP export
and the cards that Elplek has for the coupled coils of a transformer and for a capacitor.
Elplek's slip in a synchronous motor is kept: its X0 is its efficiency, as in the ATP export.

**The secondary earthing of a D-Y transformer is not in Elplek's file** (``TrafoEMTP`` tests for
"YY" twice). The port writes it, with the zero sequence impedance, as in the ATP export.
**It divides the zero sequence and earthing impedances by the parallel units** of a transformer
too, which Elplek forgets. **A line has its capacitance**, as in the ATP export; Elplek squares
the susceptance.
"""

from __future__ import annotations

import math
from os import PathLike

import numpy as np

from .delphi_format import general, single
from .sld import SldComponent, SldDiagram, SldError
from .sld_atp import (
    _BIG,
    _BLANK,
    _SYNCHRONOUS_MOTOR,
    _THREE_WINDING,
    _TRANSFORMERS,
    _add_decimal_point,
    _check_impedance,
    _checked,
    _Export,
    _LoadFlowState,
    _MUTUAL,
    _MUTUAL_NODES,
    _exponent,
    _fixed,
    _impedance_lines,
    _sign,
    delta_wye_earthing,
    node_names,
    six_char,
    six_signed_char,
    ten_char,
)
from .sld_initial_state import SldInitialState, solve_sld_initial_state
from .sld_load_flow import SldLoadFlowResult, _fixed_tap, _motor_equivalent

_SQRT3 = math.sqrt(3.0)
_LMIN = 1.0e-6  # Lmin of elplex.pas
_MAGNETIZING_FRACTION = 0.004  # CheckMagnetizingCurrent


def fifteen_char(value: float) -> str:
    """``FifteenChar``: a number in fifteen characters, some of them spaces."""
    value = single(value)
    size = abs(value)
    small = 1e-7
    if size < small:
        text = " 0.0           "
    elif size < 0.1:
        text = _exponent(size, 10, 8)
    elif size < 1.0:
        text = "    " + _fixed(size, 10, 8)
    elif size < 1e5:
        if size == round(size):
            text = "     " + general(size, 6).rjust(7) + ".0"
        else:
            text = "   " + general(size, 9).rjust(11)
    elif size < 1e8:
        text = "  " + general(size, 9).rjust(12)
    else:
        text = "  1.0e8       "
    text = _add_decimal_point(text).replace(",", ".")
    if size > small:
        text = _sign(text, "-" if value < 0 else " ")
    return text


def _coupled_coils(
    component: SldComponent, connection: str, omega: float
) -> tuple[float, float, float, float, float]:
    """``Trafoimp`` for the EMTP file: R1 and the reactances X11, X12 and X22 of the coupled
    coils, and the leakage reactance XL, all in single precision as Elplek keeps them."""
    value = _Export._value
    primary_nominal = max(value(component, "V1"), 1.0)
    secondary = value(component, "V2")
    leakage_nominal = value(component, "X")
    given = value(component, "Io1")
    check = given > 0
    no_load_nominal = abs(given)
    resistance_nominal = value(component, "R")
    units = value(component, "parall")
    if units > 0:
        leakage_nominal = single(leakage_nominal / units)
        no_load_nominal = single(no_load_nominal * units)
        resistance_nominal = single(resistance_nominal / units)
    tap = single(_fixed_tap(component))
    primary = single(primary_nominal / (1 + tap))
    resistance = single(resistance_nominal / (1 + tap))
    leakage = single(leakage_nominal / (1 + tap))
    no_load = single(no_load_nominal / (1 + tap))
    delta_primary = connection in ("DY", "DD")
    emtp_resistance = single(3 * resistance_nominal) if delta_primary else resistance
    primary = primary if primary > 0 else 1.0
    secondary = secondary if secondary > 0 else 1.0
    if check:
        power = value(component, "VAn")
        if primary > 99 and power > 99:
            smallest = single(_MAGNETIZING_FRACTION * single(power / (primary * _SQRT3)))
        else:
            smallest = 1.0
        no_load = no_load if no_load >= smallest else smallest
    emtp_resistance = max(emtp_resistance, 0.0)
    open_circuit = single(0.57735 * primary / no_load)
    if open_circuit <= emtp_resistance:
        open_circuit = 2 * emtp_resistance
    primary_raw = single(math.sqrt(open_circuit**2 - emtp_resistance**2) / omega)
    secondary_raw = single(secondary * secondary * primary_raw / (primary * primary))
    l11 = single(3 * primary_raw) if delta_primary else primary_raw
    l22 = single(3 * secondary_raw) if connection in ("YD", "DD") else secondary_raw
    if connection in ("YY", "YD"):
        half = single(leakage / (2.0 * _SQRT3 * omega))
    else:
        half = single(leakage * _SQRT3 / (2.0 * omega))
    half = single(half * _SQRT3)
    if half >= l11:
        half = 0.5 * l11
    l12 = single((l11 - half) * math.sqrt(l22 / l11))
    l11, l22 = max(l11, _LMIN), max(l22, _LMIN)
    l12 = min(l12, single(math.sqrt(l11 * l22)))
    l12 = max(l12, 0.0)
    x11, x22, x12 = (single(omega * inductance) for inductance in (l11, l22, l12))
    if leakage <= 0:
        x12 = single(x12 * 0.9999)
    return resistance, x11, x12, x22, leakage


class _EmtpExport(_Export):
    def add(self, place: int) -> None:
        component = self.diagram.components[place]
        kind = component.kind
        if kind == "Impedance":
            self.impedance(place)
        elif kind == "Capacitor":
            self.capacitor(place)
        elif kind == "Feeder":
            self.feeder(place)
        elif kind in ("Generator", _SYNCHRONOUS_MOTOR):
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
        elif kind == _THREE_WINDING:
            self.three_winding(place)
        elif kind == _MUTUAL:
            self.mutual_lines(place)
        elif kind == "Short Circuit":
            self.fault(place)
        elif kind == "Open line fault":
            self.open_line(place)

    def _first(self) -> bool:
        return len(self.lists.impedances) <= 1

    def impedance(self, place: int) -> None:
        component = self.diagram.components[place]
        first = self._first()
        r, x = self._value(component, "R"), self._value(component, "X")
        x, c = (x, 0.0) if x >= 0 else (0.0, -1e6 / x)
        self.lists.impedances.append(f"*  impedance  {component.label}  - - - - - - - - - - - - - ")
        starts, ends = self.phase_names(place, 0), self.phase_names(place, 1)
        self.lists.impedances.extend(_impedance_lines(starts, ends, first, r, x, c))

    def capacitor(self, place: int) -> None:
        component = self.diagram.components[place]
        first = self._first()
        capacitance = max(self._value(component, "C"), 0.0)
        parallel = self._value(component, "Np")
        series = self._value(component, "Ns")
        susceptance = 2 * math.pi * self.frequency * capacitance * (
            (parallel if parallel > 0 else 1.0) / (series if series > 0 else 1.0)
        )
        self.lists.impedances.append(f"*  capacitor  {component.label}  - - - - - - - - - - - - - ")
        starts, ends = self.phase_names(place, 0), self.phase_names(place, 1)
        self.lists.impedances.extend(
            _impedance_lines(starts, ends, first, 0.0, 0.0, susceptance * 1e6)
        )

    def load(self, place: int) -> None:
        component = self.diagram.components[place]
        first = self._first()
        impedance = self._load_impedance(component)
        r = impedance.real
        x, c = (impedance.imag, 0.0) if impedance.imag >= 0 else (0.0, -1e6 / impedance.imag)
        self.lists.impedances.append(f"*  Load  {component.label}  - - - - - - - - - - - - - ")
        names = node_names(self.node(place, 0))
        neutral = node_names(self.node(place, 2))[0]
        self.lists.impedances.extend(_impedance_lines(names, (neutral,) * 3, first, r, x, c))

    def unsymmetrical_load(self, place: int) -> None:
        component = self.diagram.components[place]
        first = self._first()
        phases = [
            _checked(self._index(component, 2 * i + 1), self._index(component, 2 * i + 2))
            for i in range(3)
        ]
        out = self.lists.impedances
        out.append(f"*  Unsymmetrical Load  {component.label}  - - - - - - - - - - - - - ")
        node = self.node(place, 0)
        neutral = node_names(node, "RST")[0]
        plot = "1" if first else "0"
        for name, (r, x, c) in zip(node_names(node), phases, strict=True):
            values = six_signed_char(r) + six_signed_char(x) + (six_char(c) if c > 0 else _BLANK)
            out.append("  " + name + neutral + " " * 12 + values + " " * 35 + plot)

    def line(self, place: int) -> None:
        """``LineEMTP``: one section between the first two nodes."""
        component = self.diagram.components[place]
        length = self._value(component, "len")
        parallel = self._value(component, "parall")
        r, x = max(self._value(component, "R"), 0.0), max(self._value(component, "X"), 0.0)
        r0, x0 = self._value(component, "R0"), self._value(component, "X0")
        if parallel > 0:
            r, x, r0, x0 = r / parallel, x / parallel, r0 / parallel, x0 / parallel
        positive = _check_impedance(single(r * length), single(x * length))
        zero = _check_impedance(single(max(r0, 0.0) * length), single(max(x0, 0.0) * length))
        # LineEMTP reads the susceptance as the number of parallel lines too, and squares it
        capacitance = self._value(component, "S") * (parallel if parallel > 0 else 1.0)
        c = max(capacitance, 0.0) * length * 1e6
        rii = (zero.real + 2 * positive.real) / 3.0
        xii = (zero.imag + 2 * positive.imag) / 3.0
        rij = (zero.real - positive.real) / 3.0
        xij = (zero.imag - positive.imag) / 3.0
        out = self.lists.impedances
        out.append(f"*  transmission line   {component.label} - - - - - - - - - - - - ")
        a, b, c_ = self.phase_names(place, 0)
        r_, s, t = self.phase_names(place, 1)
        self.lists.branch += 1
        if self.lists.branch >= 48:
            # LineEMTP adds empty lines from here on
            raise SldError("Elplek's EMTP export writes at most 16 lines")
        self.lists.branch += 2
        own = six_char(rii) + six_char(xii) + six_char(c)
        mutual = six_signed_char(rij) + six_signed_char(xij) + _BLANK
        out.append(" 1" + a + r_ + _BLANK * 2 + own)
        out.append(" 2" + b + s + _BLANK * 2 + mutual + own)
        out.append(" 3" + c_ + t + _BLANK * 2 + mutual + mutual + own)

    def _coupled_branches(self, ends, impedance: np.ndarray) -> None:
        """Coupled R and X, as the coils of ``TrafoEMTP``: the cards 51, 52 and so on have one
        element of the lower triangle each, and blank names for the rest of a row."""
        for row, (start, end) in enumerate(ends):
            names = f"{51 + row}{start}{end}"
            for z in impedance[row, : row + 1]:
                self.lists.impedances.append(
                    names.ljust(26) + fifteen_char(z.real) + "  " + fifteen_char(z.imag) + "  "
                )
                names = ""

    def mutual_lines(self, place: int) -> None:
        """Lines with mutual impedances, for which Elplek writes nothing (``NoProc``).

        Each of the two parts is one circuit of all phases. The capacitance is to earth, as
        that of ``CapacitorEMTP``: half of it at the middle and the rest at the ends.
        """
        label = self.diagram.components[place].label
        first = self._first()
        middle = self._middle(self.diagram.components[place])
        impedance, susceptance = self._coupled_phases(place, self._coupling(place))
        names = [
            [name for line in range(len(impedance) // 3)
             for name in self.phase_names(place, _MUTUAL_NODES * line + node)]
            for node in range(3)
        ]  # fmt: skip
        out = self.lists.impedances
        for share, start, end in ((middle, 0, 2), (1 - middle, 2, 1)):
            out.append(f"*  coupled transmission lines   {label} - - - - - - - - - - ")
            self._coupled_branches(zip(names[start], names[end], strict=True), share * impedance)
        out.append(f"*  capacitance of the lines   {label} - - - - - - - - - - ")
        for node, share in ((0, middle), (2, 1.0), (1, 1 - middle)):
            for name, b in zip(names[node], susceptance, strict=True):
                if b > 0:  # a card without values would earth the node
                    out += _impedance_lines((name,), (_BLANK,), first, 0.0, 0.0, share * b / 2)

    def three_winding(self, place: int) -> None:
        """A transformer with three windings, for which Elplek writes nothing (``NoProc``).

        Three coupled coils for each phase, with the values of the ATP export.
        """
        label = self.diagram.components[place].label
        first = self._first()
        windings, no_load, neutrals, earthings, common = self._three_winding_data(place)
        turns = np.array([v for _, _, v in windings]) / windings[0][2]
        impedance = 1j * windings[0][2] / no_load * np.outer(turns, turns)
        impedance += np.diag([complex(r, x) for r, x, _ in windings])
        terminals = [node_names(self.node(place, i)) for i in range(3)]
        ends = self._three_winding_ends(place, neutrals)
        out = self.lists.impedances
        out.append(f"*  Transformer  {label} - - - - - - - - - - ")
        joint = neutrals[-1]
        to_joint = [
            (neutral, joint, z) for neutral, z in zip(neutrals[:-1], earthings, strict=True)
        ]
        for start, end, z in (*to_joint, (joint, _BLANK, common)):
            if z != 0:
                out += _impedance_lines((start,), (end,), first, z.real, z.imag, 0.0)
        for phase in range(3):
            self._coupled_branches(
                [(terminals[i][phase], ends[i][phase]) for i in range(3)], impedance
            )
        if len(earthings) == 2:  # the delta has no other path to earth
            out += _impedance_lines(terminals[2][:1], (_BLANK,), first, 1e6, 0.0, 0.0)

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
        if x > 0 or r > 0:
            inner = node_names(self.node(place, 1))
            first = self._first()
            self.lists.impedances.extend(_impedance_lines(inner, names, first, r, x, 0.0))
        else:
            inner = names
        out = self.lists.sources
        out.append(
            "* node  V ampl.     freq.     phase     ph=degr.  not used  Tstart    Tstop"
        )
        out.append(f"*  feeder  {label}  - - - - - - - - - - - ")
        for name, shift in zip(inner, (0.0, -120.0, 120.0), strict=True):
            out.append(
                "14" + name + "  " + ten_char(size) + ten_char(self.frequency)
                + ten_char(angle + shift) + " " * 20 + " 0.0      " + " 32.0     "
            )  # fmt: skip

    def generator(self, place: int) -> None:
        component = self.diagram.components[place]
        label = component.label
        m, zero = self._synchronous_machine(component)
        motor = component.kind == _SYNCHRONOUS_MOTOR
        # GetGenPar and SMotRes: Vpp = sqrt(3) |Vint|, written as Vpp / sqrt(3)
        if motor:
            behind = complex(self._value(component, "Rs"), self._value(component, "Xd"))
            internal = complex(self.state.voltages(label)[0]) - behind * complex(
                self.state.currents(label)[0]
            )
            phase_voltage = single(abs(internal))
            angle = single(math.degrees(math.atan2(internal.imag, internal.real)))
        elif isinstance(self.state, _LoadFlowState):
            internal = self.state.internal_voltage(label)
            phase_voltage = single(abs(internal))
            angle = single(math.degrees(math.atan2(internal.imag, internal.real)))
        else:
            phase_voltage = single(self._value(component, "Vn") / _SQRT3)
            angle = self._value(component, "fi")
        earthing = self._earthing_at(place, 2)
        if earthing is not None:
            rg, xg = self._value(earthing, "R"), self._value(earthing, "X")
        else:
            rg = xg = _BIG
        out = self.lists.generators
        out.append(f"*  synchronous machine {label} - - - - - - - - - - - ")
        a, b, c = self.phase_names(place, 0)
        star = node_names(self.node(place, 2))[0] if rg > 0 or xg > 0 else _BLANK
        if motor:
            out.append("*  .   . Synchronous motor, constant speed assumed")
        else:
            out.append("*  .   .   .   . Generator, constant speed assumed")
        out.append(
            "50" + a + star + ten_char(self.frequency) + ten_char(phase_voltage)
            + ten_char(angle) + " 0.001    "
        )  # fmt: skip
        out.append("  " + b + star + " 1.0      " + " 1.0      ")
        out.append("  " + c + star + ten_char(m.rs) + ten_char(m.xd))
        out.append('* Ra      Xl        Xd        Xq        X\'d       X\'q       X"d       X"q')
        out.append(
            ten_char(m.rs) + " 0.001    " + ten_char(m.xd) + ten_char(m.xd) + ten_char(m.xdd)
            + ten_char(m.xqd) + ten_char(m.xd2d) + ten_char(m.xq2d)
        )  # fmt: skip
        out.append("* -T'd    -T'q      -T\"d      -T\"q      Xo        Ifo       Re        Xc")
        out.append(
            ten_char(-m.tdd) + ten_char(-m.tqd) + ten_char(-m.td2d) + ten_char(-m.tq2d)
            + ten_char(zero) + " 0        " * 3
        )  # fmt: skip
        out.append("11000000000000")
        out.append("00002000000000000000")
        out.append("$  blank line to terminate data for this generator")
        if rg > 0 or xg > 0:
            self.lists.impedances.append(
                f"*   earthing impedance of generator {label} - - - - - - - "
            )
            self.lists.impedances.append("  " + star + _BLANK * 3 + six_char(rg) + six_char(xg))

    def asynchronous_machine(self, place: int) -> None:
        component = self.diagram.components[place]
        equivalent = _motor_equivalent(component)
        # AsMotPar and AsMotLoad give singles, and the sums are singles too
        rs, rr, x1, x2, x3, slip = (
            single(value)
            for value in (
                equivalent.stator_resistance,
                equivalent.rotor_resistance,
                equivalent.stator_reactance,
                equivalent.rotor_reactance,
                equivalent.magnetizing_reactance,
                equivalent.slip,
            )
        )
        a, b, c = node_names(self.node(place, 0))
        star = node_names(self.node(place, 2))[0]
        out = self.lists.generators
        out.append(f"*  asynchronous machine  {component.label}  - - - - - - - - - - - ")
        out.append("*  .   .   .   . Asynchronous motor")
        out.append("50" + a + star + ten_char(self.frequency))
        out.append("  " + b + star + " 1.0      " + " 1.0      " + " " * 39 + "+1")
        out.append("  " + c + star)
        own = single(x1 + x3)
        axis = (
            ten_char(own) + ten_char(x3) + " 0        " + " 0        " + ten_char(own)
            + " 3.0      " + ten_char(rr) + " 0        "
        )  # fmt: skip
        out.extend([axis, axis])
        out.append(ten_char(rs) + " 0.001    " + " 0.001    ")
        out.append(" 1")
        out.append("    2    0 1    1   " + ten_char(single(100 * slip)) + " 1")
        out.append("            1.0" + " " * 15 + "1.0e+6         " + " " * 30 + "1  1 ")
        rotor = single(x2 + x3)
        transient = single(x1 + x2 * x3 / rotor if rotor > 0 else x1 + 10)
        out.append(f"*   subtransient impedance  {ten_char(rs)} +j{ten_char(transient)}")
        out.append("$  end of induction motor data")

    def transformer(self, place: int, connection: str) -> None:
        component = self.diagram.components[place]
        omega = single(2 * math.pi * self.frequency)
        first = self._first()
        a, b, c = self.phase_names(place, 0)
        r, s, t = self.phase_names(place, 1)
        r1, x11, x12, x22, leakage = _coupled_coils(component, connection, omega)
        value = self._index
        out = self.lists.impedances
        out.append(f"*  Transformer  {component.label} - - - - - - - - - - ")
        primary_neutral = secondary_neutral = _BLANK
        # TrafoEMTP divides R and X by the units, but not what is between the neutral and earth
        units = max(_Export._value(component, "parall"), 1.0)
        blanks = (_BLANK,) * 3
        if connection in ("YY", "YD"):
            r1g, x1g, x0, r0 = (value(component, i) / units for i in (8, 9, 6, 7))
            if r1g > 0 or x1g > 0 or r0 > 0 or x0 > 0:
                primary_neutral = node_names(self.node(place, 4))[0]
                rn = r1g + (r0 - r1) / 3
                xn = x1g + (x0 - leakage) / 3
                out.append(_impedance_lines((primary_neutral,) * 3, blanks, first, rn, xn, 0)[0])
        if connection == "YY":
            r2g, x2g = value(component, 10) / units, value(component, 11) / units
            if x2g > 0 or r2g > 0:
                secondary_neutral = node_names(self.node(place, 5))[0]
                out.append(
                    _impedance_lines((secondary_neutral,) * 3, blanks, first, r2g, x2g, 0)[0]
                )
        elif connection == "DY":
            tap = _fixed_tap(component)
            v1 = max(value(component, 1), 1.0) / (1 + tap)
            r2g, x2g = delta_wye_earthing(component, v1, value(component, 2) / _SQRT3, tap, units)
            if r2g != 0 or x2g != 0:
                secondary_neutral = node_names(self.node(place, 5))[0]
                out.append(
                    _impedance_lines((secondary_neutral,) * 3, blanks, first, r2g, x2g, 0)[0]
                )
        if connection in ("YY", "YD"):
            primary = [(a, primary_neutral), (b, primary_neutral), (c, primary_neutral)]
        elif connection == "DY":
            primary = [(a, c), (b, a), (c, b)]
        else:
            primary = [(a, b), (b, c), (c, a)]
        if connection in ("YY", "DY"):
            secondary = [(r, secondary_neutral), (s, secondary_neutral), (t, secondary_neutral)]
        else:
            secondary = [(r, s), (s, t), (t, r)]
        resistance = single(3 * r1) if connection in ("DD", "DY") else r1
        for (p1, p2), (s1, s2) in zip(primary, secondary, strict=True):
            out.append(
                "51" + p1 + p2 + _BLANK * 2 + fifteen_char(resistance) + "  "
                + fifteen_char(x11) + "  "
            )  # fmt: skip
            out.append("52" + s1 + s2 + _BLANK * 2 + " " * 17 + fifteen_char(x12) + "  ")
            out.append("  " + _BLANK * 4 + fifteen_char(0.0) + "  " + fifteen_char(x22) + "  ")
        if connection in ("DY", "DD"):
            out.append(_impedance_lines((a,) * 3, blanks, first, 1e6, 0, 0)[0])
        if connection in ("YD", "DD"):
            out.append(_impedance_lines((r,) * 3, blanks, first, 1e6, 0, 0)[0])

    def fault(self, place: int) -> None:
        a, b, c = node_names(self.node(place, 0))
        times = " 1.0      " + " 1000.0   " + " 1        " + " " * 10 + " 0        "
        tail = " " * 15 + "1"
        out = self.lists.faults
        out.append("*  three phase fault as switches- - - - - - - - - - - - ")
        out.extend("  " + name + _BLANK + times + tail for name in (a, b, c))
        out.append("*  line to earth fault as a switch- - - - - - - - - - - - ")
        out.append("*  " + a + _BLANK + times + tail)
        out.append("*  line to line fault as a switch- - - - - - - - - - - - ")
        out.append("*  " + a + b + times + tail)

    def open_line(self, place: int) -> None:
        starts = node_names(self.node(place, 0))
        ends = node_names(self.node(place, 1))
        closes = (" 1000.0   ", " 1000.0   ", " 1.0      ")
        rest = " 1        " + " " * 10 + " 0        " + " " * 15 + "1"
        out = self.lists.faults
        out.append("*  three phase fault as switches- - - - - - - - - - - - ")
        for start, end, opening in zip(starts, ends, closes, strict=True):
            out.append("  " + start + end + "-1.0      " + opening + rest)


def format_emtp(
    diagram: SldDiagram,
    *,
    scenario: str | None = None,
    load_flow: SldLoadFlowResult | None = None,
) -> str:
    """The text of Elplek's EMTP file of ``diagram``, lines ending in CR LF.

    The state is that of "Yv=i", or of ``load_flow``, a load flow of the same diagram;
    ``scenario`` as in `format_atp`.
    """
    state: SldInitialState | _LoadFlowState
    if load_flow is None:
        state = solve_sld_initial_state(diagram, scenario=scenario)
    else:
        state = _LoadFlowState(load_flow)
    export = _EmtpExport(diagram, state, scenario)
    for place, component in enumerate(diagram.components):
        if component.in_use:
            export.add(place)
    lists = export.lists
    title = f"Title: {diagram.title}"[:66].ljust(66)
    frequency = six_char(diagram.frequency)
    lines = [
        title + " 0" + frequency + frequency,
        "* step    max.time  out'h plot'h",
        "50.0e-6   2.00      10    5",
        "* impedances",
    ]
    if len(lists.impedances) > 1:
        lines += lists.impedances
    lines.append("$  end of branch data ")
    if len(lists.faults) > 1:
        lines.append(
            "* node  node  tclose    topen     curr.marg empty     R on                     o"
        )
        lines += lists.faults
    lines += ["$ end of switch data", "*   Sources "]
    if len(lists.sources) > 1:
        lines += lists.sources
    if len(lists.generators) > 1:
        lines += lists.generators
    lines += [
        "$ end of machine data - - - - - - - - - - - - ",
        "* voltage saved in following nodes",
        "* node1 node2 node3 etc.  six charaters/node ",
        "  ",
        "$ end of voltage output",
        "$ end of data",
    ]
    return "".join(line + "\r\n" for line in lines)


def write_emtp(
    diagram: SldDiagram,
    path: str | PathLike[str],
    *,
    scenario: str | None = None,
    load_flow: SldLoadFlowResult | None = None,
) -> None:
    """Write Elplek's EMTP file of ``diagram``, in Latin-1 as Elplek does."""
    text = format_emtp(diagram, scenario=scenario, load_flow=load_flow)
    with open(path, "w", encoding="latin-1", newline="") as stream:
        stream.write(text)


__all__ = ["fifteen_char", "format_emtp", "write_emtp"]
