"""The calculation of a fault step by step: equations, the values in them, and results."""

from __future__ import annotations

from cmath import phase
from datetime import datetime
from math import degrees, floor, isfinite, log10

from ..sld import SldDiagram
from ..sld_bus_matrices import rectangular
from ..sld_fault_steps import ComponentImpedance, SldFaultSteps, sld_fault_steps
from ..sld_iec_steps import IecFactor, IecImpedance, SldIecFaultSteps, sld_iec_fault_steps
from ..sld_load_flow import _value
from .language import tr
from .report import Formula, Fraction, Report, Table, _facts, _heading, _name, _written
from .study import _FAULT_TYPES, ALL_BUSES, FAULT_NAMES, Study

SHOWN = {"3ph": 1, "ll": 2, "le": 3, "lle": 3}  # the sequences that each fault has
_LINE = "Transmission line/km"
_ASYNCHRONOUS = "Asynchronous Motor or Generator"
_SYNCHRONOUS = ("Generator", "Synch.Motor")
_LARGEST = 6  # buses, up to which Ybus is in the report
_FAR = 1e-4  # of the current, from which the two calculations differ
_UNEARTHED = 1e5  # ohm, a zero sequence impedance that no network with an earthed neutral has
_FACTORS = {  # how the correction factors of IEC 60909 follow from c and x
    "KG": (("K_G =", Fraction("U_n", "U_r"), "·", Fraction("c", "1 + x · sin φ")),
           "Of generators and synchronous motors, with their subtransient reactance x"),
    "KT": (("K_T = 0.95 ·", Fraction("c", "1 + 0.6 · x")),
           "Of transformers, with their short-circuit reactance x"),
    "KS": (("K_S = r² ·", Fraction("c", "1 + x · sin φ")),
           "Of power stations, for the generators and the unit transformer. Here x is the "
           "difference between their reactances, and r the ratio of the system voltage to that "
           "of the rated voltages"),
    "KTA": (("K_T =", Fraction("c", "1 − x · sin φ")),
            "Of a unit transformer, for a fault at the auxiliary transformer"),
    "1": (("K_T = 1",), "Of a unit transformer, for a fault at its generators"),
}  # fmt: skip


def has_calculation(study: Study | None) -> bool:
    return (
        study is not None
        and study.is_fault
        and study.fault in SHOWN
        and study.fault_at != ALL_BUSES
    )


def _plain(value: float, unit: str) -> str:
    """Five digits without a prefix, because the values go into the equations as they are."""
    if value < 1e-4:
        return f"0 {unit}"
    return f"{value:.{max(0, 4 - floor(log10(value)))}f} {unit}"


def _polar(value: complex, unit: str) -> str:
    angle = degrees(phase(value)) if abs(value) >= 1e-4 else 0.0
    return f"{_plain(abs(value), unit)} ∠ {angle:.2f}°"


def _ohm(value: complex | None) -> str:
    if value is None:
        return ""
    return f"{rectangular(value)} Ω" if isfinite(abs(value)) else "∞"


def _side_name(diagram: SldDiagram, place: int, sides: tuple[int, ...] | None) -> str:
    component = diagram.components[place]
    name = _name(component)
    if sides and component.kind != _LINE:
        name += f" ({sides[0]}–{sides[1]})"
    return name


def _component_tables(steps: SldFaultSteps, title: str, count: int) -> list[Table]:
    def line(one: ComponentImpedance) -> tuple[str, ...]:
        name = _side_name(steps.diagram, one.place, one.sides)
        values = (one.positive, one.negative, one.zero)
        return name, *(_ohm(value) for value in values[:count])

    columns = ("Component", *("Z1", "Z2", "Z0")[:count])
    columns = tuple(map(tr, columns))
    remarks = (
        "Sources, loads, machines and terminating stars, between their bus and earth. Machines "
        "have their subtransient reactance",
        "Lines, transformers and other components between two buses. A transformer has the "
        "impedance at the first side while the second one is short-circuited",
    )
    tables = []
    for between, remark in enumerate(remarks):
        rows = tuple(line(one) for one in steps.components if bool(one.sides) == bool(between))
        if rows:
            tables.append(Table(title, columns, rows, tr(remark)))
    return tables


def calculation_report(
    diagram: SldDiagram,
    study: Study,
    file: str = "",
    comments: str = "",
    now: datetime | None = None,
) -> Report:
    """How the current of a fault is calculated, and with DYN the voltages at the buses."""
    if study.fault not in SHOWN:
        raise ValueError(f"the fault must be one of {', '.join(SHOWN)}")
    if study.fault_at == ALL_BUSES:
        raise ValueError("the calculation is shown for a fault at one place")
    if study.method == "iec":
        return _iec_report(diagram, study, _facts(diagram, file, comments, now))
    steps = sld_fault_steps(diagram, _FAULT_TYPES[study.fault], fault_at=study.fault_at,
                            scenario=study.scenario)  # fmt: skip
    count, row, names = SHOWN[study.fault], steps.row, steps.matrices.names
    sequences = ("positive", "negative", "zero")[:count]
    z = steps.impedances[:count]
    v = steps.before[row]
    found: list[Table | Formula] = []

    title = "1. " + tr("Impedances of the components")
    found += _component_tables(steps, title, count)

    title = "2. " + tr("Impedances of the network at the fault")
    found.append(Formula(title, ("Z_bus = Y_bus⁻¹",), tr(
        "The admittances of the components give the bus admittance matrix of each sequence, and "
        "its inverse is the bus impedance matrix. The impedance at the fault is on its diagonal"
    )))  # fmt: skip
    if len(names) <= _LARGEST:
        for name in sequences:
            matrix = steps.matrices.admittance[name]
            found.append(Table(title, ("", *names), tuple(
                (names[i], *(rectangular(value) for value in line))
                for i, line in enumerate(matrix)
            ), f"Ybus (S), {tr(name.capitalize() + ' sequence').lower()}"))  # fmt: skip
    heads = [f"Z{n}" for n in (1, 2, 0)[:count]]
    columns = [steps.matrices.impedance[name][:, row] for name in sequences]
    found.append(Table(title, (_heading("bus"), *heads), tuple(
        (name, *(_ohm(complex(column[i])) for column in columns)) for i, name in enumerate(names)
    ), tr(f"The column of Zbus for a fault at {names[row]}")))  # fmt: skip
    for n, value in zip((1, 2, 0), z):
        text = _ohm(value)
        if isfinite(abs(value)):
            text += f" = {_polar(value, 'Ω')}"
        found.append(Formula(title, (f"Z_{n} = {text}",)))

    title = "3. " + tr("Voltage before the fault")
    found.append(Formula(title, (f"V = {_polar(v, 'V')}",), tr(
        f"Between phase {steps.reference} and earth at {names[row]}, in the network without a fault"
    )))  # fmt: skip
    if steps.reference == "c":
        found.append(Formula(title, ("a = 1 ∠ 120°",), tr(
            "The fault is between the phases a and b. Phase c has no fault, and the symmetrical "
            "components are those of it. In the equations a turns a value by 120°"
        )))  # fmt: skip

    title = "4. " + tr("Current of the fault")
    found += _currents(steps, v, title, study.fault)

    if steps.phase_voltages is not None:
        title = "5. " + tr("Voltages during the fault")
        found += _voltages(steps, title, count)

    title = f"{6 if steps.phase_voltages is not None else 5}. " + tr("Check")
    found += _check(steps, title)
    facts = _facts(diagram, file, comments, now)
    facts.insert(1, ("Study", tr(f"{FAULT_NAMES[study.fault]} fault")))
    facts.insert(2, ("Place", names[row]))
    if study.scenario:
        facts.insert(3, ("Load scenario", study.scenario))
    messages = (tr("Values are per phase, and voltages are to earth"),)
    return Report(tr("Calculation of the fault"), _written(facts), messages, tuple(found))


def _currents(
    steps: SldFaultSteps | SldIecFaultSteps, v: complex, title: str, fault: str
) -> list[Table | Formula]:
    z1, z2, z0 = steps.impedances
    one, two, zero = steps.sequence_currents
    a, b, _ = steps.phase_currents
    earthed = isfinite(abs(z0))
    found: list[Table | Formula] = []

    def add(*parts: str | Fraction, remark: str = "") -> None:
        found.append(Formula(title, parts, tr(remark)))

    def divided(name: str, total: complex) -> None:
        add(f"{name} =", Fraction(_polar(v, "V"), _polar(total, "Ω")), f"= {_polar(one, 'A')}")

    if fault == "3ph":
        add("I_a =", Fraction("V", "Z_1"), "=", Fraction(_polar(v, "V"), _polar(z1, "Ω")),
            f"= {_polar(one, 'A')}",
            remark="The three phases are alike, so there is only the positive sequence")  # fmt: skip
        return found
    if fault == "le":
        if not earthed:
            add("I_a = 3 · I_1 = 0 A", remark="The zero sequence has no way to earth. Its impedance "
                "is infinite, and no current flows")  # fmt: skip
            return found
        total = z1 + z2 + z0
        add("I_1 = I_2 = I_0 =", Fraction("V", "Z_1 + Z_2 + Z_0"),
            remark="The three sequence networks are in series")  # fmt: skip
        add(f"Z_1 + Z_2 + Z_0 = {_ohm(total)} = {_polar(total, 'Ω')}")
        divided("I_1", total)
        add(f"I_a = 3 · I_1 = {_polar(a, 'A')}")
        return found
    if fault == "ll" or not earthed:
        total = z1 + z2
        remark = "The positive and the negative sequence network are in parallel"
        if fault == "lle":
            remark = ("The zero sequence has no way to earth. Its impedance is infinite, and the "
                      "currents are those of a fault without earth")  # fmt: skip
        add("I_1 = − I_2 =", Fraction("V", "Z_1 + Z_2"), remark=remark)
        add(f"Z_1 + Z_2 = {_ohm(total)} = {_polar(total, 'Ω')}")
        divided("I_1", total)
        add(f"I_a = (a² − a) · I_1 = − j√3 · I_1 = {_polar(a, 'A')}")
        add(f"I_b = − I_a = {_polar(b, 'A')}")
        return found
    both = z2 * z0 / (z2 + z0)
    add("Z_p =", Fraction("Z_2 · Z_0", "Z_2 + Z_0"), f"= {_ohm(both)}",
        remark="The three sequence networks are in parallel. Zp is that of the negative and the "
        "zero sequence together")  # fmt: skip
    add("I_1 =", Fraction("V", "Z_1 + Z_p"))
    add(f"Z_1 + Z_p = {_ohm(z1 + both)} = {_polar(z1 + both, 'Ω')}")
    divided("I_1", z1 + both)
    add("I_2 = − I_1 ·", Fraction("Z_0", "Z_2 + Z_0"), f"= {_polar(two, 'A')}")
    add("I_0 = − I_1 ·", Fraction("Z_2", "Z_2 + Z_0"), f"= {_polar(zero, 'A')}")
    add(f"I_a = I_0 + a² · I_1 + a · I_2 = {_polar(a, 'A')}")
    add(f"I_b = I_0 + a · I_1 + a² · I_2 = {_polar(b, 'A')}")
    add(f"I_a + I_b = 3 · I_0 = {_polar(3 * zero, 'A')}", remark="The current to earth")
    return found


def _voltages(steps: SldFaultSteps, title: str, count: int) -> list[Table | Formula]:
    found: list[Table | Formula] = [Formula(
        title, ("V_i1 = V_i − Z_ik1 · I_1",),
        tr("At bus i for a fault at bus k. V is the voltage before the fault, and Z an element of "
           "the column of Zbus above"),
    )]  # fmt: skip
    if count > 1:
        found.append(Formula(title, ("V_i2 = − Z_ik2 · I_2",)))
        if count > 2:
            found.append(Formula(title, ("V_i0 = − Z_ik0 · I_0",)))
        remark = tr("The phases follow from the sequences, with a = 1 ∠ 120°")
        zero = "V_0 + " if count > 2 else ""
        sums = "V_1 + V_2", "a² · V_1 + a · V_2", "a · V_1 + a² · V_2"
        names = "abc" if steps.reference == "a" else "cab"
        for name, text in sorted(zip(names, sums)):
            found.append(Formula(title, (f"V_{name} = {zero}{text}",), remark))
            remark = ""
    lines = []
    for name, before, phases in zip(steps.matrices.names, steps.before, steps.phase_voltages):
        values = phases if count > 1 else phases[:1]
        lines.append((name, _polar(before, "V"), *(_polar(value, "V") for value in values)))
    heads = ("Va", "Vb", "Vc") if count > 1 else ("Va",)
    before = tr(f"Before the fault, phase {steps.reference}")
    found.append(Table(title, (_heading("bus"), before, *heads), tuple(lines)))
    return found


def _check(steps: SldFaultSteps, title: str) -> list[Table | Formula]:
    names = ("Ia", "Ib") if steps.reference == "c" else ("Ia",)
    pairs = [(abs(steps.phase_currents[n]), abs(steps.dynamic[n])) for n in range(len(names))]
    rows = (
        (tr("This calculation"), *(_plain(here, "A") for here, _ in pairs)),
        (tr("Dynamic fault at 0 s"), *(_plain(dynamic, "A") for _, dynamic in pairs)),
    )
    remark = tr("The dynamic fault of the program is calculated in another way")
    if any(abs(here - dynamic) > max(_FAR * dynamic, 0.01) for here, dynamic in pairs):
        share = max(100 * abs(here - dynamic) / max(dynamic, here, 1e-9) for here, dynamic in pairs)
        remark += ". " + tr(f"The difference is {share:.2g} %")
        if any(c.in_use and c.kind in _SYNCHRONOUS and _value(c, 'Xq"') != _value(c, 'X"')
               for c in steps.diagram.components):  # fmt: skip
            remark += ". " + tr("The dynamic fault also has the reactances Xq″ of synchronous "
                                "machines, which are not in the matrices")  # fmt: skip
        kinds = {c.kind for c in steps.diagram.components if c.in_use}
        if _ASYNCHRONOUS in kinds and kinds & set(_SYNCHRONOUS):
            remark += ". " + tr("It also has the effect of synchronous and asynchronous machines "
                                "on each other in the simplified way of Elplek")  # fmt: skip
    return [Table(title, (tr("Calculation"), *names), rows, remark)]


def _iec_report(diagram: SldDiagram, study: Study, facts: list[tuple[str, str]]) -> Report:
    steps = sld_iec_fault_steps(diagram, _FAULT_TYPES[study.fault], fault_at=study.fault_at,
                                impedance_correction=study.impedance_correction)  # fmt: skip
    count, solution = SHOWN[study.fault], steps.solution
    if not steps.level:
        raise ValueError("nothing gives the faulted bus a system voltage")
    found: list[Table | Formula] = []
    number = 0

    def section(text: str) -> str:
        nonlocal number
        number += 1
        return f"{number}. " + tr(text)

    title = section("Voltage at the fault")
    found.append(Formula(title, (
        "V =", Fraction("c · U_n", "√3"), "=",
        Fraction(f"{steps.c:g} · {_plain(steps.level, 'V')}", "√3"),
        f"= {_plain(abs(steps.voltage), 'V')}",
    ), tr("Un is the system voltage of the place, and c its voltage factor. All other sources "
          "are 0, and there is no load flow")))  # fmt: skip
    if steps.reference == "c":
        found.append(Formula(title, (f"V_c = {_polar(steps.voltage, 'V')}",), tr(
            "The fault is between the phases a and b. Phase c has no fault, and the symmetrical "
            "components are those of it. In the equations a turns a value by 120°"
        )))  # fmt: skip
        found.append(Formula(title, ("a = 1 ∠ 120°",)))

    if steps.factors:
        found += _factor_tables(steps, section("Correction factors"))
    found += _iec_components(steps, section("Impedances of the components"), count)

    title = section("Impedances of the network at the fault")
    remark = tr("The elements on the diagonal of the inverse of the bus admittance matrix")
    for n, value in zip((1, 2, 0)[:count], steps.impedances):
        found.append(Formula(title, (f"Z_{n} = {_ohm(value)} = {_polar(value, 'Ω')}",), remark))
        remark = ""
    if count == 3 and abs(steps.impedances[2]) > _UNEARTHED:
        found[-1] = Formula(title, found[-1].parts, tr(
            "No neutral is earthed here. The impedance comes from the small conductances to earth "
            "that the calculation adds"
        ))  # fmt: skip

    title = section("Initial current")
    found += _currents(steps, steps.voltage, title, study.fault)
    initial = abs(solution.fault.phase_currents[0])
    found.append(Formula(title, (f"I″_k = {_plain(initial, 'A')}",), tr("The size of Ia")))

    found += _peak(steps, section("Peak current"))
    found += _breaking(steps, section("Breaking current"))

    facts.insert(1, ("Study", tr(f"{FAULT_NAMES[study.fault]} fault")))
    facts.insert(2, ("Method", "IEC 60909"))
    facts.insert(3, ("Place", _name(diagram.components[steps.fault_place])))
    messages = [tr("The calculation is Elplek's one of IEC 60909. It does not follow the text of the "
                   "standard in everything")]  # fmt: skip
    if not study.impedance_correction:
        messages.append(tr("Without the correction factors of the impedances"))
    return Report(tr("Calculation of the fault"), _written(facts), tuple(messages), tuple(found))


def _factor_tables(steps: SldIecFaultSteps, title: str) -> list[Table | Formula]:
    used = {one.name for one in steps.factors}
    found: list[Table | Formula] = [
        Formula(title, parts, tr(remark))
        for name, (parts, remark) in _FACTORS.items() if name in used
    ]  # fmt: skip

    def number(value: float | None) -> str:
        return "" if value is None else f"{value:.5g}"

    def line(one: IecFactor) -> tuple[str, ...]:
        symbol = {"KTA": "KT", "1": "KT"}.get(one.name, one.name)
        values = one.c, one.x, one.sine, one.ratio, one.value
        name = _side_name(steps.diagram, one.place, one.sides)
        return name, symbol, *(number(value) for value in values)

    columns = (tr("Component"), "K", "c", "x", "sin φ", tr("Un/Ur or r"), tr("Value"))
    found.append(Table(title, columns, tuple(line(one) for one in steps.factors)))
    return found


def _iec_components(steps: SldIecFaultSteps, title: str, count: int) -> list[Table | Formula]:
    def line(one: IecImpedance) -> tuple[str, ...]:
        values = (one.given, one.positive, one.negative, one.zero)
        name = _side_name(steps.diagram, one.place, one.sides)
        return name, *(_ohm(value) for value in values[: count + 1])

    columns = (tr("Component"), tr("Z1 without factor"), *("Z1", "Z2", "Z0")[:count])
    remarks = (
        "Sources and machines, between their bus and earth. The factor of a feeder is c of its "
        "nominal voltage. Induction motors have the impedance of their starting current",
        "Lines, transformers and other components between two buses. A transformer has the "
        "impedance at the first side while the second one is short-circuited",
    )
    found: list[Table | Formula] = []
    for between, remark in enumerate(remarks):
        rows = tuple(line(one) for one in steps.components if bool(one.sides) == bool(between))
        if rows:
            found.append(Table(title, columns, rows, tr(remark)))
    if steps.left_out:
        names = ", ".join(_name(steps.diagram.components[place]) for place in steps.left_out)
        found.append(Formula(title, (names,), tr(
            "Also in the network, but with more than one impedance and so not in the tables"
        )))  # fmt: skip
    return found


def _peak(steps: SldIecFaultSteps, title: str) -> list[Table | Formula]:
    z, solution = steps.peak_impedance, steps.solution
    ratio = 0.4 * abs(z.real / z.imag)
    return [
        Formula(title, (f"Z_c = {_ohm(z)}",), tr(
            "The positive sequence impedance at the fault in the same network at 20 Hz. Generators "
            "and synchronous motors have a larger resistance in it")),
        Formula(title, (Fraction("R", "X"), "=", Fraction("20 Hz", "50 Hz"), "·",
                        Fraction("R_c", "X_c"), f"= {ratio:.5g}")),
        Formula(title, (f"κ = 1.02 + 0.98 · e^(−3 · R/X) = {solution.peak_factor:.5g}",)),
        Formula(title, (f"i_p = κ · √2 · I″_k = {_plain(solution.peak_current, 'A')}",)),
    ]  # fmt: skip


def _breaking(steps: SldIecFaultSteps, title: str) -> list[Table | Formula]:
    current = _plain(steps.solution.breaking_current, "A")
    if steps.fault_type != "three_phase":
        remark = tr("The breaking current of an unbalanced fault is the initial one")
        return [Formula(title, (f"I_b(0.1 s) = I″_k = {current}",), remark)]
    if not steps.breaking:
        return [Formula(title, (f"I_b(0.1 s) = I″_k = {current}",),
                        tr("There is no machine whose current decays"))]  # fmt: skip
    found: list[Table | Formula] = [
        Formula(title, ("μ = 0.62 + 0.72 · e^(−0.32 · I/I_r)",), tr(
            "For 0.1 s, with the initial current I of each machine and its rated current Ir. It is 1 "
            "if I is not above twice Ir")),
    ]  # fmt: skip
    if any(part.q != 1 for _, part in steps.breaking):
        found.append(Formula(title, ("q = 0.57 + 0.12 · ln(P/p)",), tr(
            "Of induction motors, between 0 and 1. P/p is the power in MW per pair of poles. "
            "Other machines have 1"
        )))  # fmt: skip
    found.append(Table(title, (tr("Component"), "I", "Ir", "I/Ir", "μ", "q", "X"), tuple(
        (_name(steps.diagram.components[place]), _polar(part.current, "A"),
         _plain(part.nominal, "A"), f"{part.ratio:.4g}", f"{part.mu:.4g}", f"{part.q:.4g}",
         _plain(part.reactance, "Ω"))
        for place, part in steps.breaking
    ), tr("The current of each machine is turned back by the phase shift of the transformers up to the fault")))  # fmt: skip
    lost = sum((1 - part.mu * part.q) * 1j * part.reactance * part.current**2
               for _, part in steps.breaking) / abs(steps.voltage)  # fmt: skip
    found.append(Formula(title, ("ΔI = Σ", Fraction("j X · I", "V"), "· (1 − μ · q) · I",
                                 f"= {_polar(lost, 'A')}")))  # fmt: skip
    found.append(Formula(title, (f"I_b(0.1 s) = | I_a − ΔI | = {current}",)))
    return found
