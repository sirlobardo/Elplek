"""The calculation of a fault step by step: equations, the values in them, and results."""

from __future__ import annotations

from cmath import phase
from datetime import datetime
from math import degrees, floor, isfinite, log10

from ..sld import SldDiagram
from ..sld_bus_matrices import rectangular
from ..sld_fault_steps import ComponentImpedance, SldFaultSteps, sld_fault_steps
from ..sld_load_flow import _value
from .language import tr
from .report import Formula, Fraction, Report, Table, _facts, _heading, _name, _written
from .study import _FAULT_TYPES, ALL_BUSES, FAULT_NAMES, Study

SHOWN = ("3ph", "le")
_LINE = "Transmission line/km"
_SYNCHRONOUS = ("Generator", "Synch.Motor")
_LARGEST = 6  # buses, up to which Ybus is in the report
_FAR = 1e-4  # of the current, from which the two calculations differ


def has_calculation(study: Study | None) -> bool:
    return (
        study is not None
        and study.method == "dynamic"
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


def _component_tables(steps: SldFaultSteps, title: str) -> list[Table]:
    def line(one: ComponentImpedance) -> tuple[str, ...]:
        name = _name(steps.diagram.components[one.place])
        if len(one.sides) == 2 and steps.diagram.components[one.place].kind != _LINE:
            name += f" ({one.sides[0]}–{one.sides[1]})"
        values = (one.positive, one.negative, one.zero)
        return name, *(_ohm(value) for value in values[: 3 if earth else 1])

    earth = steps.fault_type != "three_phase"
    columns = ("Component", *(("Z1", "Z2", "Z0") if earth else ("Z1",)))
    columns = tuple(map(tr, columns))
    remarks = (
        "Sources, loads and machines, between their bus and earth. Machines have their "
        "subtransient reactance",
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
    """How the current of a fault and the voltages at the buses are calculated."""
    if study.fault not in SHOWN:
        raise ValueError("the calculation is only shown for three-phase and line-to-earth faults")
    if study.fault_at == ALL_BUSES:
        raise ValueError("the calculation is shown for a fault at one place")
    steps = sld_fault_steps(diagram, _FAULT_TYPES[study.fault], fault_at=study.fault_at,
                            scenario=study.scenario)  # fmt: skip
    earth, row, names = study.fault == "le", steps.row, steps.matrices.names
    sequences = ("positive", "negative", "zero")[: 3 if earth else 1]
    z = [steps.impedances[n] for n in range(3 if earth else 1)]
    v = steps.before[row]
    found: list[Table | Formula] = []

    title = "1. " + tr("Impedances of the components")
    found += _component_tables(steps, title)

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
    heads = [f"Z{n}" for n in ((1, 2, 0) if earth else (1,))]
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
        f"Between phase a and earth at {names[row]}, in the network without a fault"
    )))  # fmt: skip

    title = "4. " + tr("Current of the fault")
    current = steps.sequence_currents[0]
    if not earth:
        found.append(Formula(title, (
            "I_a =", Fraction("V", "Z_1"), "=",
            Fraction(_polar(v, "V"), _polar(z[0], "Ω")), f"= {_polar(current, 'A')}",
        ), tr("The three phases are alike, so there is only the positive sequence")))  # fmt: skip
    elif steps.phase_voltages is None:
        found.append(Formula(title, ("I_a = 3 · I_1 = 0 A",), tr(
            "The zero sequence has no way to earth. Its impedance is infinite, and no current flows"
        )))  # fmt: skip
    else:
        total = sum(z)
        found.append(Formula(
            title, ("I_1 = I_2 = I_0 =", Fraction("V", "Z_1 + Z_2 + Z_0")),
            tr("The three sequence networks are in series"),
        ))  # fmt: skip
        found.append(Formula(title, (
            f"Z_1 + Z_2 + Z_0 = {_ohm(total)} = {_polar(total, 'Ω')}",
        )))  # fmt: skip
        found.append(Formula(title, (
            "I_1 =", Fraction(_polar(v, "V"), _polar(total, "Ω")), f"= {_polar(current, 'A')}",
        )))  # fmt: skip
        found.append(Formula(title, (f"I_a = 3 · I_1 = {_polar(steps.phase_currents[0], 'A')}",)))

    if steps.phase_voltages is not None:
        title = "5. " + tr("Voltages during the fault")
        found += _voltages(steps, title, earth)

    title = f"{6 if steps.phase_voltages is not None else 5}. " + tr("Check")
    found += _check(steps, title)
    facts = _facts(diagram, file, comments, now)
    facts.insert(1, ("Study", tr(f"{FAULT_NAMES[study.fault]} fault")))
    facts.insert(2, ("Place", names[row]))
    if study.scenario:
        facts.insert(3, ("Load scenario", study.scenario))
    messages = (tr("Values are per phase, and voltages are to earth"),)
    return Report(tr("Calculation of the fault"), _written(facts), messages, tuple(found))


def _voltages(steps: SldFaultSteps, title: str, earth: bool) -> list[Table | Formula]:
    found: list[Table | Formula] = [Formula(
        title, ("V_i1 = V_i − Z_ik1 · I_1",),
        tr("At bus i for a fault at bus k. V is the voltage before the fault, and Z an element of "
           "the column of Zbus above"),
    )]  # fmt: skip
    if earth:
        found.append(Formula(title, ("V_i2 = − Z_ik2 · I_2",)))
        found.append(Formula(title, ("V_i0 = − Z_ik0 · I_0",)))
        remark = tr("The phases follow from the sequences, with a = 1 ∠ 120°")
        found.append(Formula(title, ("V_a = V_0 + V_1 + V_2",), remark))
        found.append(Formula(title, ("V_b = V_0 + a² · V_1 + a · V_2",)))
        found.append(Formula(title, ("V_c = V_0 + a · V_1 + a² · V_2",)))
    lines = []
    for name, before, phases in zip(steps.matrices.names, steps.before, steps.phase_voltages):
        values = phases if earth else phases[:1]
        lines.append((name, _polar(before, "V"), *(_polar(value, "V") for value in values)))
    heads = ("Va", "Vb", "Vc") if earth else ("Va",)
    found.append(Table(title, (_heading("bus"), tr("Before the fault"), *heads), tuple(lines)))
    return found


def _check(steps: SldFaultSteps, title: str) -> list[Table | Formula]:
    here, dynamic = abs(steps.phase_currents[0]), abs(steps.dynamic[0])
    rows = (
        (tr("This calculation"), _plain(here, "A")),
        (tr("Dynamic fault at 0 s"), _plain(dynamic, "A")),
    )
    remark = tr("The dynamic fault of the program is calculated in another way")
    if abs(here - dynamic) > max(_FAR * dynamic, 0.01):
        share = 100 * abs(here - dynamic) / max(dynamic, here)
        remark += ". " + tr(f"The difference is {share:.2g} %")
        if any(c.in_use and c.kind in _SYNCHRONOUS and _value(c, 'Xq"') != _value(c, 'X"')
               for c in steps.diagram.components):  # fmt: skip
            remark += ". " + tr("The dynamic fault also has the reactances Xq″ of synchronous "
                                "machines, which are not in the matrices")  # fmt: skip
    return [Table(title, (tr("Calculation"), "Ia"), rows, remark)]
