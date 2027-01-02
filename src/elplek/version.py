"""The version of the installed pyplek."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version


def installed_version() -> str:
    """Such as "0.3.1", or "" if the package is used without being installed."""
    try:
        return version("pyplek")
    except PackageNotFoundError:
        return ""
