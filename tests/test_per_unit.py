from __future__ import annotations

import dataclasses

import pytest

from elplek.per_unit import per_unit_calculator, six_places

# Elplek 0.995, "Per Unit calculator": the bases in kV and MVA, Z1 and Z2 in %, and what
# the window shows: both in ohm, then +, -, sqrt(+) and sqrt(-).
ELPLEK = {
    (10, 25, 12, 5): ("0.4800", "0.2000", "0.6800", "0.2800", "0.5200", "0.4363"),
    (400, 0.63, 6, 50): ("15238", "1.27E5", "1.42E5", "- 1.12E5", "1.28E5", "****"),
    # the rounded values are added: 0.12346 + 0.12346 would be 0.2469
    (1, 1, 12.346, 12.346): ("0.1235", "0.1235", "0.2470", "0.0", "0.1747", "0.0"),
}


@pytest.mark.parametrize("case", ELPLEK)
def test_reproduces_elplek(case: tuple[float, float, float, float]) -> None:
    assert dataclasses.astuple(per_unit_calculator(*case)) == ELPLEK[case]


def test_six_places() -> None:
    """From the source; Elplek showed 1.27E5 and 15238, the others were not compared."""
    assert [six_places(x) for x in (0.00005, 0.5, 2.0, 99999.4, 99999.7, 2.5e7, 3e8)] == [
        "0.0", "0.5000", "2", "99999", "1E5", "2.5E7", "1.0e8",
    ]  # fmt: skip


def test_wrong_values() -> None:
    with pytest.raises(ValueError, match="bases"):
        per_unit_calculator(0, 1, 1)
    with pytest.raises(ValueError, match="at least 0"):
        per_unit_calculator(1, 1, -1)
