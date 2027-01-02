"""How far Elplek's 32 bits move the motors of `beispiel.sld` at the first instant of a fault.

Elplek finds the entries of the machines' `dI/dV` by solving the network in single precision
(`Calc_dIdV`, `CLUdecomp`, `CLUbacksub`). Here its matrix is written as the Pascal does it, with
the same numbers of the nodes, the same equations and every operation rounded to 32 bits, and
the motors' initial currents follow from `ConstrCurrEq`. The change against 64 bits is the error
that Elplek can have. Its size is what counts: the last bits of Elplek's own run are not known
(its processor keeps 80 bits between two operations), so the data are also varied by 3e-7.

The generator's voltage change is that of the port, and the negative and zero sequence of the
fault are taken without rounding errors.

    python python-port/reference-cases/rounding_sld_beispiel.py
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, replace
from math import pi, sqrt
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_sld_beispiel as reference  # noqa: E402

import elplek.mixed_machine_fault as mixed  # noqa: E402
import elplek.sld_dynamic_fault as dynamic  # noqa: E402

_VARIED = (*dynamic._TRANSFORMERS, dynamic._LINE, dynamic._INDUCTION_MACHINE,
           "Feeder", "Generator", "Load")  # fmt: skip


def _single(value: float) -> float:
    return float(np.float32(value))


def _multiply(a, b) -> np.ndarray:
    """`Cmult`: two products in 64 bits, stored in 32."""
    return (np.asarray(a).astype(complex) * np.asarray(b).astype(complex)).astype(np.complex64)


def _divide(a, b) -> np.ndarray:
    """`Cdiv`."""
    b = complex(b)
    product = _multiply(a, b.conjugate()).astype(complex)
    return (product / (b.real**2 + b.imag**2)).astype(np.complex64)


def decompose(matrix: np.ndarray) -> tuple[np.ndarray, list[int]]:
    """`CLUdecomp`, which divides the rows by their largest element to choose the pivots."""
    a = matrix.astype(np.complex64)
    n = len(a)
    largest = a[np.arange(n), np.argmax(np.abs(a.astype(complex)), axis=1)]
    scale = np.array([_divide(1, value) for value in largest])
    order = []
    for j in range(n):
        weights = np.abs(scale[j:].astype(complex)) * np.abs(a[j:, j].astype(complex))
        pivot = j + int(np.argmax(weights.astype(np.float32)))
        if pivot != j:
            a[[j, pivot]] = a[[pivot, j]]
            scale[pivot] = scale[j]
        order.append(pivot)
        if j < n - 1:
            a[j + 1 :, j] = _multiply(a[j + 1 :, j], _divide(1, a[j, j]))
            a[j + 1 :, j + 1 :] -= _multiply(a[j + 1 :, j, None], a[None, j, j + 1 :])
    return a, order


def substitute(decomposed: tuple[np.ndarray, list[int]], right: np.ndarray) -> np.ndarray:
    """`CLUbacksub` for every column of ``right``."""
    a, order = decomposed
    b = np.array(right, np.complex64)
    n = len(a)
    for i, pivot in enumerate(order):
        b[[i, pivot]] = b[[pivot, i]]
    for i in range(n - 1):
        b[i + 1 :] -= _multiply(a[i + 1 :, i, None], b[None, i])
    for i in range(n - 1, -1, -1):
        rest = b[i].copy()
        for j in np.flatnonzero(a[i, i + 1 :]) + i + 1:
            rest -= _multiply(a[i, j], b[j])
        b[i] = _divide(rest, a[i, i])
    return b


@dataclass(frozen=True)
class _Case:
    """What the port used for one fault."""

    data: dynamic.SldLoadFlowNetwork
    parts: dict
    sources: tuple
    loads: list[complex]
    fault: mixed.MixedMachineFault
    currents: np.ndarray

    @property
    def motors(self) -> list[int]:
        components = self.data.diagram.components
        return [
            i
            for i in self.data.passive_indices
            if components[i].kind == dynamic._INDUCTION_MACHINE
        ]


def _case(diagram, fault_type: str) -> _Case:
    """Solve the fault with the port and keep what it is made of."""
    kept: dict = {}
    originals = {
        (dynamic, "_passive_parts"): lambda a, r: kept.update(data=a[0], parts=r[0]),
        (dynamic, "_prefault_state"): lambda a, r: kept.update(sources=r.sources, loads=a[3]),
        (mixed, "mixed_fault_initial_state"): lambda a, r: kept.update(
            fault=a[0], currents=r.asynchronous_states
        ),
    }
    functions = {key: getattr(*key) for key in originals}

    def watched(key):
        def call(*arguments):
            result = functions[key](*arguments)
            originals[key](arguments, result)
            return result

        return call

    try:
        for module, name in originals:
            setattr(module, name, watched((module, name)))
        dynamic.solve_sld_dynamic_fault(diagram, fault_type, times=[0.0])
    finally:
        for (module, name), function in functions.items():
            setattr(module, name, function)
    return _Case(**kept)


def elplek_matrix(case: _Case, motor_impedances, *, rounded: bool) -> np.ndarray:
    """The positive sequence matrix of `ConstrMatr`, in the order of Elplek's nodes.

    ``motor_impedances`` are `Zint` in the network `Derivates` and `Zapp` in `Steady`.
    """
    number = _single if rounded else float
    data = case.data
    size = max(node for nodes in data.nodes for node in nodes if node is not None)
    matrix = np.zeros((size + 1, size + 1), dtype=complex)  # row 0 is not used

    def rounding(value) -> complex:
        return complex(np.complex64(value)) if rounded else complex(value)

    def put(row: int, column: int, value) -> None:
        matrix[row, column] = rounding(value)

    def between(a: int, b: int, admittance, to_earth=0) -> None:  # Twonode
        for own, other in ((a, b), (b, a)):
            matrix[own, own] = rounding(matrix[own, own] + rounding(to_earth + admittance))
            matrix[own, other] = rounding(matrix[own, other] - admittance)

    omega = number(2 * pi * data.diagram.frequency)
    source_places = [*data.feeder_indices, *data.generator_indices]
    for place, component in enumerate(data.diagram.components):
        nodes = data.nodes[place]
        if not component.in_use:
            continue
        if component.kind in ("Feeder", "Generator"):
            bus, current, neutral = nodes[:3]
            put(current, current, case.sources[source_places.index(place)].impedance)
            put(current, neutral, -1)
            put(current, bus, 1)
            put(bus, current, -1)
            put(neutral, neutral, 1)
        elif component.kind == dynamic._INDUCTION_MACHINE:  # ASMotmat
            bus, current, neutral = nodes[:3]
            put(bus, current, 1)
            put(current, bus, 1)
            put(current, neutral, -1)
            put(current, current, -motor_impedances[case.motors.index(place)])
            put(neutral, neutral, 1)
        elif component.kind == "Load":
            bus, current, neutral = nodes[:3]
            admittance = rounding(case.loads[data.load_indices.index(place)])
            matrix[bus, bus] = rounding(matrix[bus, bus] + admittance)
            put(neutral, neutral, 1)
            put(bus, neutral, -admittance)
            put(current, bus, admittance)
            put(current, neutral, -admittance)
            put(current, current, -1)
        elif component.kind == dynamic._LINE:  # Trlmat
            part = case.parts[place]
            a, b = (data.buses[row] for row in part.rows)
            admittance = rounding(1 / rounding(-1 / part.positive[0, 1]))
            between(a, b, admittance, rounding(1j * part.positive[0].sum().imag))
        elif component.kind in dynamic._TRANSFORMERS:
            _put_transformer(put, component, nodes, omega, number, rounding)
        elif component.kind == "Short Circuit":  # Shortmat, without its own condition
            put(nodes[0], nodes[1], 1)
            put(nodes[1], nodes[1], 1)
    return matrix[1:, 1:]


def _put_transformer(put, component, nodes, omega: float, number, rounding) -> None:
    """`Trafoimp` with `TrafoYYMat` or `TrafoYDMat`, for one unit without taps."""

    def value(name: str) -> float:
        return number(dynamic._value(component, name))

    voltage, secondary, leakage, resistance = (value(n) for n in ("V1", "V2", "X", "R"))
    delta = component.kind == "Transformator Y D"
    power = value("VAn")
    smallest = number(0.004 * number(power / (voltage * sqrt(3)))) if power > 99 else 1.0
    open_circuit = number(0.57735 * voltage / max(value("Io1"), smallest))
    l11 = number(sqrt(open_circuit**2 - resistance**2) / omega)
    l22 = number(secondary * secondary * l11 / (voltage * voltage))
    l22 = number(3 * l22) if delta else l22
    half = number(number(leakage / (2 * sqrt(3) * omega)) * sqrt(3))
    l12 = min(number((l11 - half) * sqrt(l22 / l11)), number(sqrt(l11 * l22)))
    up, down, primary, output, neutral, last = nodes[:6]
    put(up, primary, 1)
    put(primary, primary, complex(resistance, number(omega * l11)))
    put(primary, up, -1)
    put(primary, neutral, 1)
    put(neutral, neutral, 1)
    put(down, output, 1)
    if delta:  # TrafoYDeq; ``last`` is the current in a coil of the delta
        lead = dynamic._value(component, "+30?")
        turn = complex(1.5, 0.5 * sqrt(3))
        if lead > 0:
            turn = sqrt(3) * complex(np.exp(-1j * lead * pi / 6))
        turn = rounding(turn)
        put(primary, last, 1j * number(omega * l12))
        put(output, output, 1)
        put(output, last, -turn.conjugate())
        put(last, up, l22)
        put(last, neutral, -l22)
        put(last, down, -l12 * turn)
        put(last, primary, complex(-l22 * resistance, -number((l11 * l22 - l12 * l12) * omega)))
    else:  # TrafoeqD; ``last`` is the neutral of the secondary
        across = number(number(leakage * l22 / (l11 * sqrt(3))) * sqrt(3))
        put(primary, output, 1j * number(omega * l12))
        put(output, output, -1j * across * l11)
        put(output, down, l11)
        put(output, last, -l11)
        put(output, up, -l12)
        put(output, neutral, l12)
        put(output, primary, resistance * l12)
        put(last, last, 1)


@dataclass(frozen=True)
class Rounding:
    """``network``: the largest relative difference between the port's `dI/dV` and that of
    Elplek's matrix, both in 64 bits. ``steady``: the same for the motors' steady currents, in
    ampere. ``change``: what 32 bits change of the motors' initial currents. ``by_fault``: what
    the fault changes of them."""

    network: float
    steady: float
    change: np.ndarray
    by_fault: np.ndarray


def rounding_of_motors(diagram, fault_type: str) -> Rounding:
    case = _case(diagram, fault_type)
    network, data = case.fault.network, case.data
    n, m = len(network.machines), len(network.feeder_voltage)
    internal = np.array(
        [
            complex(p.stator_resistance, p.angular_frequency * p.stator_inductance)
            for p in network.machines
        ]
    )
    apparent = np.array([p.terminal_voltage / p.terminal_current for p in network.machines])

    # the port's dI/dV
    effective = network.impedance - network.feeder_transfer @ network.feeder_current_ratio
    d = -np.linalg.inv(effective)
    c = -d @ network.feeder_transfer @ network.feeder_admittance
    port = np.block(
        [
            [network.feeder_admittance + network.feeder_current_ratio @ c,
             network.feeder_current_ratio @ d],
            [c, d],
        ]
    )  # fmt: skip

    # the same from Elplek's matrix, with the fault as an impedance between node and earth
    short = next(i for i, x in enumerate(data.diagram.components) if x.kind == "Short Circuit")
    at = data.nodes[short][0] - 1
    places = [*data.feeder_indices, *data.generator_indices, *case.motors]
    rows = [data.nodes[place][1] - 1 for place in places]
    exact = elplek_matrix(case, internal, rounded=False)
    right = np.zeros((len(exact), m + n + 1), dtype=complex)
    right[rows, range(m + n)] = 1
    right[at, -1] = 1
    solved = np.linalg.solve(exact, right)
    voltage, currents = solved[at], solved[rows]
    beyond = -voltage[0] * currents[0, -1] / (port[0, 0] - currents[0, 0]) - voltage[-1]
    own = currents[:, :-1] - np.outer(currents[:, -1], voltage[:-1]) / (voltage[-1] + beyond)
    # The port takes the phase shifts of the transformers out of the network.
    turn = np.exp(1j * np.round(np.angle(port / own) / (pi / 6)) * pi / 6)
    agreement = float(np.abs(port / (own * turn) - 1).max())

    def with_fault(matrix: np.ndarray, sources: np.ndarray) -> np.ndarray:
        """`SolveEarthFaultCurrent` with its trial current, and `PosSeqNet`."""
        decomposed = decompose(matrix)
        before = substitute(decomposed, sources)[at]
        trial = _multiply(np.float32(0.025), before)
        third = (trial / np.float32(3)).astype(np.complex64)
        changed = np.array(sources, np.complex64)
        changed[at] += third
        after = substitute(decomposed, changed)[at] + _multiply(third, beyond)
        current = np.array(
            [_divide(x, y) for x, y in zip(_multiply(trial, before), before - after, strict=True)]
        )
        changed = np.array(sources, np.complex64)
        changed[at] += (current / np.float32(3)).astype(np.complex64)
        return substitute(decomposed, changed)[rows]

    coupling, rotor, emf, prefault = mixed._asynchronous_constants(network)
    machine = case.fault.synchronous
    voltages = mixed._source_voltages(case.fault, [item.reference_voltage for item in machine])
    of_source, of_motor = own[:, :m] * turn[:, :m], own[:, m:] * turn[:, m:]
    load = apparent - internal
    steady = np.linalg.solve(
        np.eye(n) - of_motor[m:] @ np.diag(load), of_source[m:] @ voltages
    )
    sources = of_source[:m] @ voltages + of_motor[:m] @ (load * steady)
    port_steady = mixed._steady_asynchronous_currents(network, network.feeder_admittance @ voltages)

    def equations(entries: np.ndarray, sources: np.ndarray, steady: np.ndarray):
        """The motors' rows of `ConstrCurrEq` without the generator's voltage change."""
        a, b, c, d = entries[:m, :m], entries[:m, m:], entries[m:, :m], entries[m:, m:]
        reduced = d - c @ np.linalg.solve(a, b)
        back = (reduced - d) @ np.linalg.inv(d)
        matrix = np.eye(n) + reduced @ np.diag(1j * coupling) + back
        known = reduced @ (1j * (coupling * prefault + emf * rotor))
        return matrix, known + c @ np.linalg.solve(a, sources) + back @ steady

    generator = machine[0].index
    matrix, known = equations(port, sources, steady)
    column = port[m:, [generator]]
    change = np.linalg.lstsq(column, matrix @ case.currents - known, rcond=None)[0][0]

    entries = with_fault(elplek_matrix(case, internal, rounded=True), right[:, :-1]) * turn
    frame = turn[0] / turn[0, 0]
    given = right[:, :m] @ (voltages * frame[:m])
    in_steady = with_fault(elplek_matrix(case, apparent, rounded=True), given[:, None])[:, 0]
    in_steady = in_steady * turn[:, 0] / turn[0, 0]
    matrix, known = equations(entries, in_steady[:m], in_steady[m:])
    rounded = np.linalg.solve(matrix, known + entries[m:, generator] * change)
    return Rounding(
        network=agreement,
        steady=float(np.abs(port_steady - steady).max()),
        change=rounded - case.currents,
        by_fault=case.currents - prefault,
    )


def varied(diagram, rng: np.random.Generator):
    """The diagram with every number of its network changed by up to 3e-7 of it."""

    def change(value):
        # switches and counts, which are small whole numbers, stay
        if isinstance(value, str) or (value == round(value) and abs(value) < 400):
            return value
        return value * (1 + 3e-7 * rng.uniform(-1, 1))

    return replace(
        diagram,
        components=tuple(
            replace(c, parameters=tuple(map(change, c.parameters))) if c.kind in _VARIED else c
            for c in diagram.components
        ),
    )


def spread(fault_type: str, runs: int = 100) -> np.ndarray:
    """The sizes of the changes of the motors' currents, one row for each variation."""
    rng = np.random.default_rng(1)
    diagram = reference.diagram()
    return np.array(
        [np.abs(rounding_of_motors(varied(diagram, rng), fault_type).change) for _ in range(runs)]
    )


def main() -> None:
    print("Change of the initial currents of Asm1, Asm2 and Asm3 by 32 bits, in ampere")
    for fault_type in ("single_line_to_ground", "line_to_line_ab", "double_line_to_ground_ab"):
        own = rounding_of_motors(reference.diagram(), fault_type)
        sizes = spread(fault_type)
        print(f"{fault_type}: {np.abs(own.change).round(3)} with the data of the file")
        for name, values in (("median", np.median(sizes, axis=0)), ("largest", sizes.max(axis=0))):
            print(f"    {name} of {len(sizes)} variations: {values.round(3)}")


if __name__ == "__main__":
    main()
