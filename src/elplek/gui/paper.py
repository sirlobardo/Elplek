"""The whole diagram with its results for a document or a printer."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFont, QPainter
from PySide6.QtPrintSupport import QPrinter

from ..sld import SldDiagram
from .document import DocumentWidget
from .labels import Display
from .scene import DiagramScene
from .theme import on_paper, tone

_MARGIN = 12
_LARGEST = 1.5  # a small diagram is not blown up to the whole sheet


class DiagramPaper(DocumentWidget):
    """The diagram in light colors, without the grid and without what is selected.

    ``shown`` are the results of the scene in the window.
    """

    TITLE = "Diagram of pyplek"
    NAME = "diagram"

    def __init__(
        self, diagram: SldDiagram, shown: tuple, display: Display = Display()
    ) -> None:
        super().__init__()
        with on_paper():
            self._scene = DiagramScene(diagram, display)
            self._scene.show_notes(*shown)
        self._scene.plain = True
        self._scene.setBackgroundBrush(Qt.GlobalColor.white)
        area = self._scene.itemsBoundingRect()
        self._area = area.adjusted(-_MARGIN, -_MARGIN, _MARGIN, _MARGIN)
        self.resize(self._area.size().toSize())

    def draw(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._scene.render(painter, QRectF(self.rect()), self._area)

    def for_document(self) -> DiagramPaper:
        return self

    def print_on(self, printer: QPrinter, note: str) -> None:
        """Fill the sheet with the diagram, with a line of text below it."""
        painter = QPainter(printer)
        if not painter.isActive():
            return
        dot = printer.resolution() / 96
        sheet = QRectF(painter.viewport())
        room = sheet.adjusted(0, 0, 0, -22 * dot)
        scale = min(room.width() / self.width(), room.height() / self.height(), _LARGEST * dot)
        painter.save()
        painter.translate((room.width() - scale * self.width()) / 2, 0)
        painter.scale(scale, scale)
        with on_paper():
            self.draw(painter)
        painter.restore()
        font = QFont(self.font())
        font.setPixelSize(round(11 * dot))
        painter.setFont(font)
        with on_paper():
            painter.setPen(tone("#64748B"))
        painter.drawText(sheet, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft, note)
        painter.end()
