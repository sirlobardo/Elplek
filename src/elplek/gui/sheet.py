"""The table of results as a spreadsheet takes it. This does not use Qt."""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Sequence

from .language import tr

_FACTORS = {"": 1.0, "k": 1e3, "M": 1e6, "G": 1e9, "m": 1e-3}
# as `study.quantity` writes a value, with the angle of a phasor
_VALUE = re.compile(r"(-?[\d.]+(?:e[+-]?\d+)?) ([kMGm]?)(\w+)(?: ∠ (-?[\d.]+)°)?")

Rows = Sequence[Sequence[str]]


def numbers(columns: Sequence[str], rows: Rows) -> tuple[list[str], list[list[str]]]:
    """The table with its units in the headers: ``1.089 kA ∠ -12.0°`` is 1089 and -12.

    A column that has something else than values of one unit stays as it is.
    """
    headers: list[str] = []
    cells: list[list[str]] = [[] for _ in rows]
    for name, column in zip(columns, zip(*rows)):
        found = [_VALUE.fullmatch(text) for text in column]
        units = {value[3] for value in found if value}
        if len(units) != 1 or any(text and not value for text, value in zip(column, found)):
            headers.append(name)
            for line, text in zip(cells, column):
                line.append(text)
            continue
        angles = any(value and value[4] for value in found)
        headers += [f"{name} ({units.pop()})", *([tr(f"{name} angle (°)")] if angles else [])]
        for line, value in zip(cells, found):
            line.append(f"{float(value[1]) * _FACTORS[value[2]]:.10g}" if value else "")
            if angles:
                line.append(f"{float(value[4]):g}" if value and value[4] else "")
    return headers, cells


def text(columns: Sequence[str], rows: Rows, separator: str, decimal: str = ".") -> str:
    """The table as lines, with the decimal sign that the spreadsheet of the user reads.

    With another one 1.234 could be read as one thousand two hundred and thirty-four.
    """
    headers, cells = numbers(columns, rows)
    file = io.StringIO()
    writer = csv.writer(file, delimiter=separator)
    writer.writerow(headers)
    for line in cells:
        writer.writerow([_local(cell, decimal) for cell in line])
    return file.getvalue()


def _local(cell: str, decimal: str) -> str:
    number = re.fullmatch(r"-?\d+(\.\d+)?(e[+-]?\d+)?", cell)
    return cell.replace(".", decimal) if number else cell
