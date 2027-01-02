"""Elplek's warnings about parameters it replaces (``ShowWarnings`` in ``imagopas.pas``).

Elplek keeps the label of each component with a doubtful parameter and lists them, one
line for each kind of warning, in the "Warnings" box after a calculation:

- ``XXd_warn``: X'' < 0 (a synchronous motor: X'' < 314.159e-6), X' <= X'' or X <= X' of
  a generator or synchronous motor (``ReadGenReact``, ``ReadSMotReact``), and Xq' or Xq''
  out of order in a generator (``GetGenPar``);
- ``XXq_warn``: Xq' or Xq'' out of order in a synchronous motor (``ReadSMotqPar``);
- ``Tdg_warn``: T' <= 0, or T'' not between 0 and T' in a generator;
- ``Tqg_warn``: Tq' <= 0, or Tq'' not between 0 and Tq' in a generator;
- ``Tqm_warn``: the same for Tq' and Tq'' of a synchronous motor;
- ``Asm_warn``: the equivalent circuit of an asynchronous machine that cannot reach its
  locked-rotor current, solved with the smallest reactance instead (``SolveAll``);
- ``RX0_warn``: R0 > 0 with R <= 0, or X0 > 0 with X <= 0, in a two-winding transformer
  (``R0X0Warning``, earth faults);
- ``T3w_warn``: the largest leakage reactance of a three-winding transformer is not
  smaller than the sum of the other two (``CheckW3Imped``);
- ``TIo_warn``: a no-load current below 0.4 % of the nominal one, or below 1 A, raised
  to it (``CheckMagnetizingCurrent``).

A generator gets only one of its first three time and reactance warnings, in the order
Tdg, XXd, Tqg, and a synchronous motor XXq or else Tqm, as in Elplek. The port checks
all components at once, with the values of the file; Elplek sets each warning in the
calculation that reads the value, so an earth-fault warning, for instance, shows only
after an earth fault, and its T3w limit is given after the IEC correction in an IEC
calculation. Elplek keeps only the last three-winding transformer; the port lists each.

The phase shift (``Trf_warn``) and the autotransformer (``AtV_warn``) warnings are not
here: the port refuses those diagrams with an error. Neither are the slip, efficiency,
power factor and locked-rotor current that Elplek replaces silently in ``AsMotPar``: the
port refuses them too. The directionality warning of an IEC 60909 relay calculation is a
`DirectionalityNotInUseWarning` of `elplek.sld_relays.sld_relay_activations`; Elplek lists
it after Tqm and before the kinds in `LATER_THAN_DIRECTIONALITY`, as the command line does.
"""

from __future__ import annotations

from math import sqrt

from .delphi_format import single
from .elplek_iec60909 import largest_leakage
from .asynchronous_motor import AsynchronousMotorError
from .sld import SldComponent, SldDiagram

__all__ = ["LATER_THAN_DIRECTIONALITY", "sld_warning_kinds", "sld_warnings"]

# ``ShowWarnings`` lists dir_warn after XXd, XXq, Tdg, Tqg, Tqm and Trf, before these
LATER_THAN_DIRECTIONALITY = frozenset({"Asm", "RX0", "T3w", "TIo"})

_MAGNETIZING_FRACTION = 0.004  # ``frac`` of ``CheckMagnetizingCurrent``
_SMALLEST_INDUCTANCE = 1e-6  # ``Lmin``
_OMEGA_NOMINAL = 314.159  # ``omega_nom``
_SMALLEST_TIME_CONSTANT = 0.01  # ``Tmin``
_WITH_ZERO_SEQUENCE = ("Transformator", "Transformator Y D", "Transformator D Y")
_TWO_WINDING = (*_WITH_ZERO_SEQUENCE, "Transformator D D")
_THREE_WINDING = "Three-winding transformer"
_INDUCTION_MACHINE = "Asynchronous Motor or Generator"


def _value(component: SldComponent, name: str) -> float:
    value = component[name]
    return single(float(value)) if not isinstance(value, str) else 0.0


def _units(component: SldComponent, name: str) -> float:
    count = _value(component, name)
    return count if count > 0 else 1.0


def _ordered_reactances(subtransient: float, transient: float, steady: float,
                        smallest: float) -> tuple[float, bool]:  # fmt: skip
    """X, as checked, and whether X'', X' and X needed a replacement."""
    wrong = subtransient < smallest
    subtransient = max(subtransient, smallest)
    if transient <= subtransient:
        transient, wrong = 1.5 * subtransient, True
    if steady <= transient:
        steady, wrong = 1.5 * transient, True
    return steady, wrong


def _quadrature_wrong(component: SldComponent, steady: float, units: float) -> bool:
    """Whether Xq' and Xq'' are not 0 < Xq'' < Xq' < X."""
    wrong = False
    limit = steady
    for name in ("Xq'", 'Xq"'):
        value = _value(component, name) / units
        if 0 < value < limit:
            limit = value
        else:
            limit, wrong = 0.5 * limit, True
    return wrong


def _times_wrong(component: SldComponent, transient: float, first: str, second: str) -> bool:
    """Whether the time constant ``first`` is not positive, or ``second`` is not between
    0 and it; ``transient`` replaces a wrong ``first``."""
    wrong = False
    value = _value(component, first)
    if value > 0:
        transient = value
    else:
        wrong = True
    value = _value(component, second)
    return wrong or not 0 < value < transient


def _generator(component: SldComponent) -> str | None:
    """``ReadGenReact`` and ``GetGenPar``."""
    units = _units(component, "paral")
    steady, reactances = _ordered_reactances(
        _value(component, 'X"') / units, _value(component, "X'") / units,
        _value(component, "X") / units, 0.0,
    )  # fmt: skip
    transient = _value(component, "T'")
    direct = transient <= 0
    transient = transient if transient > 0 else 2 * _SMALLEST_TIME_CONSTANT
    subtransient = _value(component, 'T"')
    direct = direct or not 0 < subtransient < transient
    if direct:
        return "Tdg"
    if reactances or _quadrature_wrong(component, steady, units):
        return "XXd"
    if _times_wrong(component, transient, "Tq'", 'Tq"'):
        return "Tqg"
    return None


def _synchronous_motor(component: SldComponent) -> list[str]:
    """``ReadSMotReact``, ``GetSMotPar`` and ``ReadSMotqPar``."""
    smallest = _OMEGA_NOMINAL * _SMALLEST_INDUCTANCE  # 50 Hz also at 60 Hz
    steady, reactances = _ordered_reactances(
        _value(component, 'X"'), _value(component, "X'"), _value(component, "Xd"), smallest
    )
    found = ["XXd"] if reactances else []
    transient = max(_value(component, "T'"), _SMALLEST_TIME_CONSTANT)
    if _quadrature_wrong(component, steady, 1.0):
        found.append("XXq")
    elif _times_wrong(component, transient, "Tq'", 'Tq"'):
        found.append("Tqm")
    return found


def _magnetizing_too_small(component: SldComponent) -> bool:
    """``CheckMagnetizingCurrent``, at the fixed tap, as the load flow of the port takes
    it; a negative no-load current is taken without the check."""
    given = _value(component, "Io1")
    if given <= 0:
        return False
    from .sld_load_flow import _fixed_tap

    units = _units(component, "parall")
    scale = 1 + _fixed_tap(component)
    primary_voltage = max(_value(component, "V1"), 1.0) / scale
    nominal_power = _value(component, "VAn")
    if primary_voltage > 99 and nominal_power > 99:
        smallest = _MAGNETIZING_FRACTION * nominal_power / (sqrt(3) * primary_voltage)
    else:
        smallest = 1.0
    return given * units / scale < smallest


def _equivalent_not_solved(component: SldComponent) -> bool:
    """The warning of ``SolveAll``; a machine that the port refuses gets none."""
    from .sld_load_flow import _motor_equivalent

    try:
        return _motor_equivalent(component).used_locked_rotor_fallback
    except (AsynchronousMotorError, ValueError):
        return False


def _zero_sequence_without_positive(component: SldComponent) -> bool:
    """``R0X0Warning``."""
    resistance, reactance = _value(component, "R"), _value(component, "X")
    return (resistance <= 0 < _value(component, "R0")) or (
        reactance <= 0 < _value(component, "X0")
    )


def _three_winding(component: SldComponent) -> str | None:
    """The warning of ``CheckW3Imped``: the reactance and its largest allowed value."""
    v1, v2 = (max(_value(component, name), 1.0) for name in ("V1", "V2"))
    x12, x13, x23 = (_value(component, name) for name in ("X1", "X3", "X2"))
    place, largest, rest = largest_leakage(x12, x13, x23, v1 / v2)
    if largest < rest or largest <= 0:
        return None
    name, given = {1: ("12", x12), 2: ("23", x23), 3: ("13", x13)}[place]
    # Elplek's limit of X13, q31 (V1/V3)^2 sum/largest, is X13 sum/largest.
    return f"3w Transformer {component.label}: X{name} >= {given * rest / largest:8.3f}"


def sld_warnings(diagram: SldDiagram) -> tuple[str, ...]:
    """The lines of Elplek's "Warnings" box for the parameters of ``diagram``, empty
    when there is nothing to warn about."""
    return tuple(line for _, line in sld_warning_kinds(diagram))


def sld_warning_kinds(diagram: SldDiagram) -> tuple[tuple[str, str], ...]:
    """The lines of `sld_warnings`, each with its kind ("XXd", ..., "T3w", "TIo")."""
    labels: dict[str, list[str]] = {}
    three_winding: list[str] = []

    def add(kind: str, component: SldComponent) -> None:
        found = labels.setdefault(kind, [])
        if component.label not in found:
            found.append(component.label)

    for component in diagram.components:
        if component.kind == "Generator":
            kind = _generator(component)
            if kind:
                add(kind, component)
        elif component.kind == "Synch.Motor":
            for kind in _synchronous_motor(component):
                add(kind, component)
        elif component.kind == _INDUCTION_MACHINE:
            if _equivalent_not_solved(component):
                add("Asm", component)
        elif component.kind in _TWO_WINDING:
            if component.kind in _WITH_ZERO_SEQUENCE and _zero_sequence_without_positive(
                component
            ):
                add("RX0", component)
            if _magnetizing_too_small(component):
                add("TIo", component)
        elif component.kind == _THREE_WINDING:
            warning = _three_winding(component)
            if warning:
                three_winding.append(warning)

    def joined(kind: str) -> str:
        return ",".join(labels[kind])

    lines: list[tuple[str, str]] = []
    texts = {
        "XXd": " : X, X', or X\" not correct, default values used !",
        "XXq": ":  Xq' or Xq\" not correct",
        "Tdg": ":  d-axis time constants not correct",
        "Tqg": ":  q-axis time constants not correct",
        "Tqm": ":  Tq' or Tq\" not correct",
        "Asm": " : cannot solve parameters of equiv.circuit. Default values used. Change eff, "
        "IsIn, or ...",
        "RX0": " : R0 or X0 > 0, while R1 or X1 = 0. Set R1 or X1 to > 0",
    }
    for kind, text in texts.items():
        if kind in labels:
            lines.append((kind, joined(kind) + text))
    lines.extend(("T3w", line) for line in three_winding)
    if "TIo" in labels:
        lines.append(("TIo", joined("TIo") + ": Small magnetization current. Default used. "
                      "See parameter Hint"))  # fmt: skip
    return tuple(lines)
