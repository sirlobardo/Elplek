"""Elplek's per unit calculator.

This is the window "Per Unit calculator" of the menu "View", item "Per Unit calc."
(``TPuForm``, ``perunit.pas``). Two impedances given in % of a base, Base Volt in kV and
Base MVA, are shown in ohm (``PuToOhms``): Z = z/100 V^2/S. The buttons +, -, sqrt(+)
and sqrt(-) combine the two ohm values as the window shows them, rounded, and not as
they were calculated (``Values``). Elplek calculates in single precision, and so does this
module.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def six_places(value: float) -> str:
    """``SixPlaces`` (``emtp.pas``): a positive number in at most six places, as Delphi
    formats it: 0.0 below 0.000099, four decimals below 1, five significant digits below
    1e5, three below 1e8 and 1.0e8 above."""
    if value < 0.000099:
        return "0.0"
    if value < 1.0:
        return f"{value:.4f}"
    if value < 1e8:
        text = f"{value:.{5 if value < 1e5 else 3}G}"
        if "E" in text:  # Delphi writes the exponent without its sign and its zeros
            mantissa, exponent = text.split("E")
            text = f"{mantissa}E{int(exponent)}"
        return text
    return "1.0e8"


def _single(value: float) -> np.float32:
    return np.float32(value)


@dataclass(frozen=True)
class PerUnitCalculator:
    """The two impedances in ohm and the results of the four buttons, as the window shows
    them: ``***`` and ``****`` are Elplek's for values it cannot combine, and a negative
    difference is written as ``- `` and its size."""

    first: str
    second: str
    total: str
    difference: str
    root_of_sum: str
    root_of_difference: str


def per_unit_calculator(
    base_kv: float, base_mva: float, first_percent: float, second_percent: float = 1.0
) -> PerUnitCalculator:
    """Fill in the window: the bases and the two impedances in %.

    Elplek changes nothing while a base is not above 0 or an impedance below 0; these
    are refused here. The window starts with 1 % in both impedances.
    """
    if base_kv <= 0 or base_mva <= 0:
        raise ValueError("the bases must be above 0")
    if first_percent < 0 or second_percent < 0:
        raise ValueError("the impedances must be at least 0 %")
    reference = _single(_single(base_kv) * _single(base_kv) / _single(base_mva))
    shown = [
        six_places(float(_single(_single(percent) * reference * _single(0.01))))
        for percent in (first_percent, second_percent)
    ]
    one, two = (_single(float(text)) for text in shown)
    difference = _single(one - two)
    return PerUnitCalculator(
        first=shown[0],
        second=shown[1],
        total=six_places(float(_single(one + two))),
        difference=(
            six_places(float(difference))
            if difference >= 0
            else "- " + six_places(float(abs(difference)))
        ),
        root_of_sum=six_places(float(_single(np.sqrt(one * one + two * two)))),
        root_of_difference=(
            six_places(float(_single(np.sqrt(one * one - two * two)))) if one >= two else "****"
        ),
    )
