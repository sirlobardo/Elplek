"""Faults of `beispiel.sld` and the pages of Elplek's report window."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python-port" / "reference-cases"))
import compare_sld_beispiel as reference  # noqa: E402

import elplek.mixed_machine_fault as mixed  # noqa: E402
from elplek import solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_load_flow import _load_scenarios  # noqa: E402


def test_the_whole_reports_are_read() -> None:
    example = reference.diagram()
    meters = {item.label for item in example.components if item.kind == "Current Transformer"}
    assert len(meters) == 16
    for name in reference.IEC_EXPORTS.values():
        assert reference.read_report(name)[0].keys() == {"fault", *meters}
    for name in reference.FLOW_EXPORTS:
        assert reference.read_dynamic(name).keys() == meters
    for name, (_, time, *_) in reference.DYNAMIC_EXPORTS.items():
        assert reference.read_dynamic(name).keys() == (meters if time else {"fault", *meters})


def test_currents_are_those_of_elplek() -> None:
    errors = reference.compare()
    assert sum(not name.endswith("angle") for name in errors) == (16 * 16 + 11) * 3 + 4 * 2
    assert {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]} == {}


def test_a_load_of_an_old_file_has_the_scenarios_of_a_new_load() -> None:
    example = reference.diagram()
    load = example.find("Ld1")
    assert load.sections == ()
    for name in "ABC":
        scenarios = _load_scenarios(load, name)
        assert scenarios.keys() == {name}
        assert scenarios[name].power() == pytest.approx(1 / 3)
    # without a scenario the load's own data count, and the current is another one
    own = solve_sld_dynamic_fault(example, "three_phase", times=[0.0])
    assert abs(own.fault_currents[0][0]) == pytest.approx(7169.8, abs=0.1)


def test_motor_rows_are_those_of_constr_curr_eq(monkeypatch) -> None:
    """The first instant satisfies Elplek's ``ConstrCurrEq`` as the Pascal writes it.

    With ``Y = [[A, B], [C, D]]`` Elplek's ``dI/dV`` of the sources and the
    asynchronous machines, ``S = D - C*inv(A)*B`` from ``PartialElimination``,
    ``S*j*Xk`` from ``CompleteMotMotMatrix``, ``(S - D)*inv(D)`` (``pdcb``) and
    ``C*inv(A)`` (``dImotors_dIsources``), the motor rows are
    ``(1 + S*j*Xk + pdcb)*x - C_g*dE = S*j*(Xk*Io + 1.5*omega*Msr*J)
    + C*inv(A)*Iss + pdcb*Isf``. The generator's voltage change ``dE`` is fitted.
    """
    captured = []
    original = mixed.mixed_fault_initial_state

    def capture(fault):
        state = original(fault)
        captured.append((fault, state))
        return state

    monkeypatch.setattr(mixed, "mixed_fault_initial_state", capture)
    solve_sld_dynamic_fault(reference.diagram(), "single_line_to_ground", times=[0.0])
    assert captured
    for fault, state in captured:
        net = fault.network
        assert len(net.machines) == 3 and len(fault.synchronous) == 1
        zeff = net.impedance - net.feeder_transfer @ net.feeder_current_ratio
        d = -np.linalg.inv(zeff)
        c = np.linalg.inv(zeff) @ net.feeder_transfer @ net.feeder_admittance
        a = net.feeder_admittance + net.feeder_current_ratio @ c
        s = d - c @ np.linalg.solve(a, net.feeder_current_ratio @ d)
        pdcb = (s - d) @ np.linalg.inv(d)
        coupling, rotor, emf, prefault = mixed._asynchronous_constants(net)
        references = [item.reference_voltage for item in fault.synchronous]
        voltages = mixed._source_voltages(fault, references)
        steady = mixed._steady_asynchronous_currents(net, net.feeder_admittance @ voltages)
        sources = net.feeder_admittance @ voltages + net.feeder_current_ratio @ steady
        x = state.asynchronous_states
        residual = (np.eye(3) + s @ np.diag(1j * coupling) + pdcb) @ x - (
            s @ (1j * (coupling * prefault + emf * rotor))
            + c @ np.linalg.solve(a, sources)
            + pdcb @ steady
        )
        generator = c[:, [fault.synchronous[0].index]]
        change = np.linalg.lstsq(generator, residual, rcond=None)[0]
        assert abs(change[0]) > 1.0
        assert np.abs(residual - generator @ change).max() < 1e-9 * np.abs(x).max()
