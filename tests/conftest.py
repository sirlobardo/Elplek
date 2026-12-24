"""What all the tests have."""

from __future__ import annotations

import sys

import pytest


@pytest.fixture(autouse=True)
def own_preferences(tmp_path_factory, monkeypatch):
    """The tests of the window neither read nor change what the user's own window keeps."""
    module = sys.modules.get("elplek.gui.window")
    if module is not None:
        from PySide6.QtCore import QSettings

        kept = str(tmp_path_factory.mktemp("preferences") / "kept.ini")
        monkeypatch.setattr(
            module, "preferences", lambda: QSettings(kept, QSettings.Format.IniFormat)
        )
