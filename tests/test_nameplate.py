"""The calculators ``pyplek feeder`` and ``pyplek transformer``."""

from __future__ import annotations

import csv
import io
from math import hypot, sqrt

import pytest

from elplek.cli import main
from elplek.nameplate import feeder_impedances, transformer_impedances


def _run(capsys, *arguments: str) -> tuple[int, list[list[str]], str]:
    status = main([*arguments, "--csv"])
    out, err = capsys.readouterr()
    return status, list(csv.reader(io.StringIO(out))), err


@pytest.mark.parametrize("earthing", [{}, {"rg": 0.02, "xg": 0.05}])
def test_the_faults_of_the_impedances_are_those_that_were_given(earthing) -> None:
    v, three, one = 13.8e3, 20e3, 15e3
    z = feeder_impedances(v, 10, current=three, one_phase_current=one, x0_r0=5, **earthing)
    z1, z2, z0 = (complex(z[f"R{n}"], z[f"X{n}"]) for n in "120")
    zg = complex(earthing.get("rg", 0), earthing.get("xg", 0))
    assert v / sqrt(3) / abs(z1) == pytest.approx(three)
    assert sqrt(3) * v / abs(z1 + z2 + z0 + 3 * zg) == pytest.approx(one)
    assert z1 == z2 and z1.imag / z1.real == pytest.approx(10)
    assert z0.imag / z0.real == pytest.approx(5)
    powers = {"power": sqrt(3) * v * three, "one_phase_power": sqrt(3) * v * one}
    assert feeder_impedances(v, 10, x0_r0=5, **powers, **earthing) == pytest.approx(z)


def test_a_feeder_without_a_one_phase_fault_has_no_zero_sequence() -> None:
    assert set(feeder_impedances(13.8e3, 10, power=5e8)) == {"R1", "X1", "R2", "X2"}


def test_two_windings() -> None:
    base = 13.8**2
    found = transformer_impedances([13.8e3], [1e6], [5], r=[1.1], z0=[4], x0_r0=3)
    assert found["R"] == pytest.approx(0.011 * base)
    assert hypot(found["R"], found["X"]) == pytest.approx(0.05 * base)
    assert hypot(found["R0"], found["X0"]) == pytest.approx(0.04 * base)
    assert found["X0"] / found["R0"] == pytest.approx(3)
    assert set(transformer_impedances([13.8e3], [1e6], [5], x_r=[6])) == {"R", "X"}


@pytest.mark.parametrize("by", ["r", "x_r"])
def test_three_windings(by) -> None:
    volts, powers, z, r = [138e3, 34.5e3, 13.8e3], [30e6, 20e6, 20e6], [10, 16, 6], [0.6, 0.7, 0.5]
    given = r if by == "r" else [sqrt(a**2 - b**2) / b for a, b in zip(z, r)]
    found = transformer_impedances(volts, powers, z, z0=[9, 15, 5], **{by: given})
    v1, v2, v3 = volts
    bases = [v1**2 / 30e6, v1**2 / 20e6, v2**2 / 20e6]
    pairs = [found["R1"] + found["R2"] * (v1 / v2) ** 2, found["R1"] + found["R3"] * (v1 / v3) ** 2,
             found["R2"] + found["R3"] * (v2 / v3) ** 2]  # fmt: skip
    for i, (reactance, zero) in enumerate(zip(("X1", "X3", "X2"), ("Z0_12", "Z0_13", "Z0_23"))):
        assert pairs[i] == pytest.approx(r[i] / 100 * bases[i])
        assert hypot(pairs[i], found[reactance]) == pytest.approx(z[i] / 100 * bases[i])
        assert found[zero] == pytest.approx([9, 15, 5][i] / z[i])


@pytest.mark.parametrize("given", [
    {}, {"current": 1e4, "power": 1e8}, {"current": 0}, {"current": 1e4, "x0_r0": 5},
    {"current": 1e4, "one_phase_current": 1e4}, {"current": 1e4, "rg": 1},
    {"current": 1e4, "one_phase_current": 1e6, "x0_r0": 5},
    {"current": 1e4, "one_phase_current": 1e4, "x0_r0": 0},
    {"current": 1e4, "one_phase_current": 1e4, "one_phase_power": 1e8, "x0_r0": 5},
])  # fmt: skip
def test_a_feeder_refuses(given) -> None:
    with pytest.raises(ValueError):
        feeder_impedances(13.8e3, 10, **given)
    with pytest.raises(ValueError):
        feeder_impedances(0, 10, current=1e4)


@pytest.mark.parametrize(("v", "s", "z", "others"), [
    ([1e4], [1e6], [5], {}), ([1e4], [1e6], [5], {"r": [6]}), ([1e4], [0], [5], {"r": [1]}),
    ([1e4], [1e6, 1e6], [5], {"r": [1]}), ([1e4, 1e3], [1e6], [5], {"r": [1]}),
    ([1e4], [1e6], [5], {"r": [1], "x_r": [6]}), ([1e4], [1e6], [5], {"r": [1], "z0": [4]}),
    ([1e4], [1e6], [5], {"r": [-1]}), ([1e5, 1e4, 1e3], [1e6] * 3, [5] * 2, {"x_r": [6] * 3}),
    ([1e5, 1e4, 1e3], [1e6] * 3, [5] * 3, {"x_r": [6] * 3, "x0_r0": 5}),
])  # fmt: skip
def test_a_transformer_refuses(v, s, z, others) -> None:
    with pytest.raises(ValueError):
        transformer_impedances(v, s, z, **others)


def test_the_feeder_in_the_terminal(capsys) -> None:
    data = ("feeder", "--voltage", "13800", "--power", "500e6", "--x-r", "10")
    status, rows, _ = _run(capsys, *data, "--base-mva", "100")
    assert status == 0 and rows[0] == ["quantity", "ohm", "pu"]
    assert hypot(float(rows[1][2]), float(rows[2][2])) == pytest.approx(0.2, rel=1e-5)
    _, rows, _ = _run(capsys, *data, "--base-mva", "100", "--base-kv", "6.9")
    assert hypot(float(rows[1][2]), float(rows[2][2])) == pytest.approx(0.8, rel=1e-5)
    _, rows, _ = _run(capsys, *data)
    assert rows[0] == ["quantity", "ohm"] and len(rows) == 5
    status, _, err = _run(capsys, *data, "--power-1ph", "9e9", "--x0-r0", "5")
    assert status == 1 and "at most" in err
    status, _, err = _run(capsys, *data, "--base-kv", "13.8")
    assert status == 1 and "--base-mva" in err


def test_the_transformer_in_the_terminal(capsys) -> None:
    status, rows, _ = _run(capsys, "transformer", "--voltage", "138e3,34.5e3,13.8e3", "--power",
                           "30e6,20e6,20e6", "--z", "10,16,6", "--r", "0.6,0.7,0.5")  # fmt: skip
    assert status == 0
    assert [row[0] for row in rows[1:]] == ["R1", "R2", "R3", "X1", "X3", "X2"]
    with pytest.raises(SystemExit):
        main(["transformer", "--voltage", "1,x", "--power", "1", "--z", "5", "--r", "1"])
    assert "invalid number value: '1,x'" in capsys.readouterr().err
