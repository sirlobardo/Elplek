"""What the panel of the calculators shows, without Qt.

The calculators are those of Elplek: `elplek.impedance_sum`, `elplek.k0_calculator`,
`elplek.capacitor_bank` and `elplek.per_unit`. A row of a result is a name and a value.
"""

from __future__ import annotations

from cmath import phase
from collections.abc import Mapping, Sequence
from math import degrees

from ..capacitor_bank import capacitor_bank
from ..impedance_sum import ImpedanceFraction, ImpedanceSum, impedance_fraction, impedance_sum
from ..per_unit import per_unit_calculator
from ..sld import SldComponent, SldDiagram
from .settings import changed

LINE = "Transmission line/km"
THREE_WINDING = "Three-winding transformer"
EARTHED = "Transformator Y D"  # whose zero sequence impedance is a choice
_SUMMED = (
    LINE, "Transformator", EARTHED, "Transformator D Y", "Transformator D D", THREE_WINDING,
)  # fmt: skip
_OPEN = 0.999e6  # ohm: Elplek's 1e6 ohm for a zero sequence that cannot flow
# what a component can be added with, the usual one first
CHOICES = {
    THREE_WINDING: {"12": "Windings 1-2", "13": "Windings 1-3", "23": "Windings 2-3"},
    EARTHED: {"": "Without Z0", "Z0": "With its Z0"},
}
QUANTITIES = {
    "length": "the length", "R": "R", "X": "X", "Z": "|Z|", "R0": "R0", "X0": "X0",
    "Z0": "|Z0|", "S": "the susceptance",
}  # fmt: skip
CONNECTIONS = {
    "delta": "Delta",
    "wye": "Wye",
    "two_wyes": "Double wye, unearthed",
    "two_earthed_wyes": "Double wye, earthed",
}
OPERATIONS = {
    "k0": "k0 = (Z0 − Z1) / 3·Z1",
    "+": "Z1 + Z0",
    "-": "Z1 − Z0",
    "x": "Z1 · Z0",
    ":": "Z1 / Z0",
    "x*": "Z1 · Z0*",
}
Rows = list[tuple[str, str]]


def value(number: float, unit: str) -> str:
    """With five digits and a suitable prefix, also a small one: 0.0000123 F is 12.3 µF."""
    for factor, prefix in ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ")):
        if abs(number) >= 0.999995 * factor:
            return f"{number / factor:.5g} {prefix}{unit}"
    return f"{number / 1e-9:.5g} n{unit}" if number else f"0 {unit}"


def rectangular(number: complex, unit: str = "Ω") -> str:
    sign = "-" if number.imag < 0 else "+"
    return f"{number.real:.5g} {sign} j{abs(number.imag):.5g} {unit}".rstrip()


def polar(number: complex, unit: str = "Ω") -> str:
    return f"{abs(number):.5g} {unit}".rstrip() + f" ∠ {degrees(phase(number)):.2f}°"


# -- the sum of impedances


def why_not(diagram: SldDiagram, place: int) -> str:
    """Why a component cannot be added to a sum, or nothing."""
    component = diagram.components[place]
    if component.kind not in _SUMMED:
        return "Only transmission lines and transformers have a place in the sum"
    if sum(other.label == component.label for other in diagram.components) > 1:
        return "It needs a label that no other component has"
    return ""


def sum_of(diagram: SldDiagram, chosen: Mapping[str, str]) -> ImpedanceSum:
    """The sum of these labels, each with one of its `CHOICES`, in their order.

    With a transformer among them it is Elplek's "Lines and Transformers": everything is
    referred to the voltage of the first one.
    """
    kinds = {label: diagram.find(label).kind for label in chosen}
    return impedance_sum(
        diagram,
        list(chosen),
        transformers=any(kind != LINE for kind in kinds.values()),
        pairs={k: int(chosen[k] or 12) for k in chosen if kinds[k] == THREE_WINDING},
        finite_zero=[k for k in chosen if kinds[k] == EARTHED and chosen[k]],
    )


def chosen_of(diagram: SldDiagram, options: Mapping) -> dict[str, str] | None:
    """The labels and choices of the command ``impedance-sum``, or none if a sum here cannot be
    the same: with a component twice, or with lines only that are referred to one voltage."""
    labels = options["labels"]
    kinds = {label: diagram.find(label).kind for label in labels}
    if len(kinds) < len(labels) or options["transformers"] and set(kinds.values()) == {LINE}:
        return None
    pairs = dict(text.split("=") for text in options["pair"] or ())
    return {
        label: pairs.get(label, "12") if kind == THREE_WINDING
        else "Z0" if label in (options["finite_zero"] or ()) else ""
        for label, kind in kinds.items()
    }  # fmt: skip


def sum_rows(found: ImpedanceSum) -> Rows:
    rows = [("Z1", rectangular(found.positive)), ("|Z1|", polar(found.positive))]
    if abs(found.zero.imag) >= _OPEN:
        rows.append(("Z0", "∞"))
    else:
        rows += [("Z0", rectangular(found.zero)), ("|Z0|", polar(found.zero))]
        if found.k0:
            rows.append(("k0", polar(found.k0, "")))
    if found.length is not None and found.susceptance is not None:
        rows += [("Susceptance", value(found.susceptance, "S")),
                 ("Length", f"{found.length:.5g} km")]  # fmt: skip
    return rows


def fraction_of(
    diagram: SldDiagram, chosen: Mapping[str, str], quantity: str, fraction: float
) -> ImpedanceFraction:
    """Where this fraction of the sum of lines is reached, from the first line on."""
    if not 0 <= fraction <= 1:
        raise ValueError("The fraction is from 0 to 1")
    return impedance_fraction(diagram, list(chosen), quantity, fraction)


def fraction_rows(found: ImpedanceFraction) -> Rows:
    part = found.partial
    return [
        ("Line", found.label),
        ("s1", f"{found.line_fraction:.5g}"),
        ("Z1 up to there", rectangular(part.positive)),
        ("Z0 up to there", rectangular(part.zero)),
        ("Length up to there", f"{part.length:.5g} km"),
    ]


def put_sum(diagram: SldDiagram, place: int, found: ImpedanceSum) -> SldDiagram:
    """The diagram with the sum as the parameters of this line, Elplek's button "Σ=>"."""
    if found.length is None or found.length <= 0:
        raise ValueError("Only a sum of lines with a length can be put into a line")
    for name, number in found.line_parameters().items():
        diagram = changed(diagram, place, name, repr(number))
    return diagram


# -- the others


def capacitor_rows(**given) -> Rows:
    """The results of `capacitor_bank` in the order of Elplek's window."""
    found = capacitor_bank(**given)
    rows = [
        ("Capacitance of a unit", value(found.capacitance, "F")),
        ("Nominal current of a unit", value(found.nominal_current, "A")),
        ("Voltage across a unit", value(found.capacitor_voltage, "V")
         + f" ({found.capacitor_voltage_percent:.4g} %)"),
        ("Current of a branch", value(found.branch_current, "A")),
        ("Capacitance of a branch", value(found.branch_capacitance, "F")),
        ("Reactance of a branch", value(found.branch_impedance, "Ω")),
        ("Line current of a step", value(found.step_current, "A")),
        ("Reactive power of a step", value(found.step_reactive_power, "var")),
        ("Line current of the bank", value(found.bank_current, "A")),
        ("Reactive power of the bank", value(found.bank_reactive_power, "var")),
    ]  # fmt: skip
    if found.neutral_current is not None and found.overvoltage_percent is not None:
        rows += [("Current between the neutrals", value(found.neutral_current, "A")),
                 ("Voltage across the units left", f"{found.overvoltage_percent:.4g} %")]
    return rows


def per_unit_rows(base_kv: float, base_mva: float, percents: Sequence[float]) -> Rows:
    """The two impedances in ohm, as Elplek's window writes them."""
    found = per_unit_calculator(base_kv, base_mva, *percents)
    rows = [
        ("Za", found.first), ("Zb", found.second), ("Za + Zb", found.total),
        ("Za − Zb", found.difference), ("√(Za² + Zb²)", found.root_of_sum),
        ("√(Za² − Zb²)", found.root_of_difference),
    ]  # fmt: skip
    return [(name, "–" if "*" in text else f"{text.replace('- ', '-')} Ω") for name, text in rows]


def is_line(component: SldComponent) -> bool:
    return component.kind == LINE
