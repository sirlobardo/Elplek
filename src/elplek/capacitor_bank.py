"""Elplek's shunt capacitor calculator.

This is the window "Shunt Capacitor Calculator" of the menu "Advanced" (``TCapForm``,
``capcalc.pas``). A bank has ``steps`` equal stages; each stage has three branches of
``series`` groups in series, each group of ``parallel`` equal capacitors. The branches are
connected in delta, in a wye, or in two wyes, with their neutrals connected or each
earthed. In two connected wyes ``faulted`` capacitors of one group of one branch are out,
which gives a current between the neutrals and an overvoltage
(``CalculateButClick``).
"""

from __future__ import annotations

from dataclasses import dataclass
from math import pi, sqrt

from .sld import SldDiagram

CONNECTIONS = ("delta", "wye", "two_wyes", "two_earthed_wyes")


@dataclass(frozen=True)
class CapacitorBank:
    """The results of the window, in its order, in F, A, V, ohm, VA and percent.

    ``neutral_current`` and ``overvoltage_percent`` are those of two connected wyes with
    faulted capacitors; Elplek shows none (``- - -``) otherwise, and here they are None.
    """

    capacitance: float
    nominal_current: float
    capacitor_voltage: float
    capacitor_voltage_percent: float
    branch_current: float
    branch_capacitance: float
    branch_impedance: float
    step_current: float
    step_reactive_power: float
    bank_current: float
    bank_reactive_power: float
    neutral_current: float | None
    overvoltage_percent: float | None


def capacitor_bank(
    *,
    voltage: float = 7620.0,
    reactive_power: float = 200e3,
    parallel: float = 2.0,
    series: float = 4.0,
    steps: float = 1.0,
    line_voltage: float = 44000.0,
    connection: str = "wye",
    frequency: float = 50.0,
    faulted: float = 0.0,
) -> CapacitorBank:
    """Calculate a capacitor bank as Elplek's window does; the defaults are the window's.

    ``voltage`` and ``reactive_power`` are the nominal values of one capacitor, and
    ``line_voltage`` is the line-line voltage of the network. ``faulted`` is for two
    connected wyes only. Elplek marks the values in yellow and calculates nothing when a
    number is not above 0 (``faulted`` below 0), and shows ``?`` when more capacitors are
    faulted than are in parallel; these are refused.
    """
    if connection not in CONNECTIONS:
        raise ValueError(f"connection must be one of {', '.join(CONNECTIONS)}")
    if frequency not in (50, 60):
        raise ValueError("frequency must be 50 or 60 Hz, as in Elplek's window")
    values = (voltage, reactive_power, parallel, series, steps, line_voltage)
    if min(values) <= 0:
        raise ValueError("the voltages, the power and the numbers must be above 0")
    if connection != "two_wyes" and faulted != 0:
        raise ValueError("faulted capacitors are for two connected wyes only")
    if not 0 <= faulted <= parallel:
        raise ValueError("faulted must be from 0 to the number of capacitors in parallel")

    capacitance = reactive_power / (2 * pi * frequency * voltage**2)
    current = 2 * pi * frequency * capacitance * parallel * line_voltage / series
    if connection == "delta":
        branch_current = current
        step_current = branch_current * sqrt(3)
        capacitor_voltage = line_voltage / series
    else:
        branch_current = current / sqrt(3)
        step_current = branch_current if connection == "wye" else 2 * branch_current
        capacitor_voltage = line_voltage / series / sqrt(3)
    neutral_current = overvoltage = None
    if faulted > 0:
        phase = line_voltage / sqrt(3)
        remaining = 6 * series * (parallel - faulted) + 5 * faulted
        nominal_current = reactive_power / voltage
        neutral_current = (
            nominal_current * parallel * phase * 3 * faulted / (series * voltage * remaining)
        )
        overvoltage = phase / (series * voltage) * 600 * series * parallel / remaining
    step_reactive_power = step_current * line_voltage * sqrt(3)
    return CapacitorBank(
        capacitance=capacitance,
        nominal_current=reactive_power / voltage,
        capacitor_voltage=capacitor_voltage,
        capacitor_voltage_percent=capacitor_voltage * 100 / voltage,
        branch_current=branch_current,
        branch_capacitance=capacitance * parallel / series,
        branch_impedance=series / parallel / (2 * pi * frequency * capacitance),
        step_current=step_current,
        step_reactive_power=step_reactive_power,
        bank_current=step_current * steps,
        bank_reactive_power=step_reactive_power * steps,
        neutral_current=neutral_current,
        overvoltage_percent=overvoltage,
    )


def capacitor_bank_parameters(diagram: SldDiagram, label: str) -> dict[str, float]:
    """The values that the window's copy button takes from a capacitor of a diagram
    (``CopyParam``): one capacitor's voltage, its reactive power 2 pi f V^2 C at the
    diagram's frequency, the numbers in parallel and in series, and the frequency. They
    are arguments of `capacitor_bank`."""
    component = diagram.find(label)
    if component.kind != "Capacitor":
        raise ValueError(f"{component.kind} {label} is not a capacitor")
    voltage = component["V"]
    return {
        "voltage": voltage,
        "reactive_power": 2 * pi * diagram.frequency * voltage**2 * component["C"],
        "parallel": component["Np"],
        "series": component["Ns"],
        "frequency": diagram.frequency,
    }
