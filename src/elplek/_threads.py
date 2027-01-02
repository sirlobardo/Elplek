"""One thread for the linear algebra of the program.

The networks of diagrams are small for OpenBLAS, with which numpy solves them. Shared among many
processors, those of some hundred nodes can take ten times as long as with one. OpenBLAS reads
the number when numpy is loaded, so this comes before that. It is left alone when Elplek's port
is a part of another program.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from pathlib import PurePath

_NAME = "OPENBLAS_NUM_THREADS"


def is_program(arguments: Sequence[str]) -> bool:
    """Whether a process with this command line is pyplek, or its window."""
    if "-m" in arguments[:-1]:
        module = arguments[arguments.index("-m") + 1]
        return module.partition(".")[0] == "elplek"
    return any(PurePath(name).stem.startswith("pyplek") for name in arguments[:2])


def use_one_thread() -> None:
    """Take one thread, unless the user has chosen a number."""
    if "numpy" not in sys.modules and is_program(sys.orig_argv):
        os.environ.setdefault(_NAME, "1")


use_one_thread()
