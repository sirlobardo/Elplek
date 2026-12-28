"""Number formats of Delphi that Elplek writes with.

Delphi's ``Format('%g')`` uses the fixed form while the digits before the point are not more
than the precision and the number is at least 0.00001, else E and an exponent without its
zeros or a plus sign (``1.27E5`` in Elplek's windows). Elplek keeps its numbers in single
precision, so they are rounded to single first. A number exactly between two others, such as
455.625 with five digits, is rounded up as Delphi does, where Python takes the even digit.
"""

from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

import numpy as np


def single(value: float) -> float:
    """``value`` in single precision, as a Python float."""
    return float(np.float32(value))


def fixed(value: float | Decimal, decimals: int) -> str:
    """Delphi's ``%f`` of ``value``, without spaces."""
    return f"{Decimal(value).quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_UP):f}"


def scientific(value: float, decimals: int) -> tuple[str, int]:
    """The mantissa with ``decimals`` digits after the point, and the exponent, of ``value``."""
    number = Decimal(value)
    power = number.adjusted() if number else 0
    mantissa = fixed(number.scaleb(-power), decimals)
    if abs(Decimal(mantissa)) >= 10:
        power += 1
        mantissa = fixed(number.scaleb(-power), decimals)
    return mantissa, power


def general(value: float, precision: int) -> str:
    """Delphi's ``%g`` of ``value`` with ``precision`` significant digits, without spaces."""
    if value < 0:
        return "-" + general(-value, precision)
    if value == 0:
        return "0"
    exponent = math.floor(math.log10(value))
    if round(value, precision - 1 - exponent) >= 10**precision:
        exponent += 1  # rounds up to one more digit before the point
    if value < 1e-5 or exponent >= precision:
        mantissa, power = scientific(value, precision - 1)
        if "." in mantissa:
            mantissa = mantissa.rstrip("0").rstrip(".")
        return f"{mantissa}E{power}"
    text = fixed(value, max(precision - 1 - exponent, 0))
    return text.rstrip("0").rstrip(".") if "." in text else text


def remove_spaces(value: float) -> str:
    """``RemoveSpaces`` (``routines.pas``): ``%12.6g`` of a single without its spaces."""
    return general(single(value), 6)


def eng_format(value: float) -> str:
    """``EngFormat`` (``routines.pas``): six significant digits, five below 1, with the
    exponents -6, 3 and 6 written as ``e-6``, ``e3`` and ``e6``."""
    size = single(abs(value))
    if size < 1e-6:
        text = general(size, 6)
    elif size < 0.001:
        text = general(single(size * 1e6), 6) + "e-6"
    elif size < 1.0:
        text = general(size, 5)
    elif size < 1000.0:
        text = general(size, 6)
    elif size < 1e6:
        text = general(single(size * 0.001), 6) + "e3"
    elif size < 1e9:
        text = general(single(size * 1e-6), 6) + "e6"
    else:
        text = general(size, 6)
    return ("-" if value < 0 else "") + text
