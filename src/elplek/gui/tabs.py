"""The tabs of the panels around the diagram."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QScrollArea, QTabWidget


class PanelTabs(QTabWidget):
    """The tabs of a panel, which is never so narrow that their names or pages are cut."""

    def __init__(self, least: int = 0) -> None:
        super().__init__()
        self.least = least

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        size = super().minimumSizeHint()
        names = self.tabBar().sizeHint().width() + 8
        if self.cornerWidget() is not None:
            names += self.cornerWidget().sizeHint().width()
        return QSize(max(self.least, size.width(), names, *self._pages()), size.height())

    def _pages(self) -> list[int]:
        """The widths of the pages that cannot be scrolled to the side."""
        never = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        areas = [self.widget(number) for number in range(self.count())]
        return [0] + [
            area.widget().minimumSizeHint().width() + area.verticalScrollBar().sizeHint().width()
            for area in areas
            if isinstance(area, QScrollArea) and area.horizontalScrollBarPolicy() == never
        ]
