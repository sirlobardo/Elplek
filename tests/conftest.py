"""What all the tests have."""

from __future__ import annotations

import sys

import pytest


@pytest.fixture(autouse=True)
def own_preferences(tmp_path_factory, monkeypatch):
    """The tests of the window neither read nor change what the user's window keeps."""
    module = sys.modules.get("elplek.gui.window")
    if module is not None:
        from PySide6.QtCore import QSettings

        kept = str(tmp_path_factory.mktemp("preferences") / "kept.ini")
        monkeypatch.setattr(
            module, "preferences", lambda: QSettings(kept, QSettings.Format.IniFormat)
        )
        copies = tmp_path_factory.mktemp("recovery")
        monkeypatch.setattr(sys.modules["elplek.gui.recovery"], "folder", lambda: copies)


@pytest.fixture(autouse=True)
def _closed_windows_are_deleted():
    """Without the closed windows of the other tests.

    Qt gives its style to every widget that is still there, and with hundreds of windows that
    takes minutes.
    """
    yield
    widgets, window = sys.modules.get("PySide6.QtWidgets"), sys.modules.get("elplek.gui.window")
    if widgets is None or window is None or widgets.QApplication.instance() is None:
        return
    for widget in widgets.QApplication.topLevelWidgets():
        if isinstance(widget, window.MainWindow) and not widget.isVisible():
            widget.deleteLater()
    core = sys.modules["PySide6.QtCore"]
    core.QCoreApplication.sendPostedEvents(None, core.QEvent.Type.DeferredDelete.value)
