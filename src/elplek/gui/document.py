"""A drawing of the window that can be copied and saved."""

from __future__ import annotations

from math import ceil, sqrt
from pathlib import Path

from PySide6.QtCore import QMarginsF, QSize, QSizeF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPageSize, QPainter, QPdfWriter, QPixmap
from PySide6.QtWidgets import QWidget

from .language import tr
from .theme import on_paper

_DETAIL = 3  # pixels of an image for one on the screen
_PIXELS = 50e6  # a very large diagram gets fewer
_EXACT = QPageSize.SizeMatchPolicy.ExactMatch


class DocumentWidget(QWidget):
    """A widget that paints itself with `draw`, on the screen or for a document.

    What follows the pointer is in `draw_pointer`. While only the pointer moves, the rest is not
    drawn again: `follow_pointer` asks for that, and `update` for a new drawing.
    """

    TITLE = ""
    NAME = "graph"  # for the messages
    FORMATS = (".png", ".svg", ".pdf")
    _drawn: QPixmap | None = None  # the drawing without the pointer

    def draw(self, painter: QPainter) -> None:
        raise NotImplementedError

    def for_document(self) -> DocumentWidget:
        """The same drawing as it is in a document."""
        raise NotImplementedError

    def draw_pointer(self, painter: QPainter) -> None:
        """What is over the drawing at the pointer, on the screen only."""

    def update(self, *args) -> None:
        self._drawn = None
        super().update(*args)

    def follow_pointer(self) -> None:
        super().update()

    def changeEvent(self, event) -> None:  # noqa: N802
        self._drawn = None  # another font, for example
        super().changeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        ratio = self.devicePixelRatioF()
        size = QSize(ceil(self.width() * ratio), ceil(self.height() * ratio))
        if self._drawn is None or self._drawn.size() != size:
            self._drawn = QPixmap(size)
            self._drawn.setDevicePixelRatio(ratio)
            self._drawn.fill(Qt.GlobalColor.transparent)
            painter = QPainter(self._drawn)
            self.draw(painter)
            painter.end()
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._drawn)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.draw_pointer(painter)

    def _font(self, size: int = 11, bold: bool = False) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(size)
        font.setBold(bold)
        return font

    def image(self) -> QImage:
        drawing = self.for_document()
        size = drawing.size()
        detail = min(_DETAIL, sqrt(_PIXELS / max(size.width() * size.height(), 1)))
        image = QImage(size * detail, QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        painter = QPainter(image)
        painter.scale(detail, detail)
        with on_paper():
            drawing.draw(painter)
        painter.end()
        return image

    def write(self, path: Path) -> None:
        """Save the drawing as an image or, with lines instead of pixels, as SVG or PDF."""
        kind = path.suffix.lower()
        if kind not in self.FORMATS:
            formats = ", ".join(self.FORMATS)
            raise ValueError(f"The {self.NAME} can be saved as {formats}, not as {kind}.")
        path.open("ab").close()  # the error of a place where nothing can be written
        self._write(path, kind)

    def _write(self, path: Path, kind: str) -> None:
        if kind == ".png":
            if not self.image().save(str(path), "PNG"):
                raise OSError("The image could not be written.")
            return
        drawing = self.for_document()
        size = drawing.size()
        if kind == ".svg":
            from PySide6.QtSvg import QSvgGenerator

            device, scale = QSvgGenerator(), 1.0
            device.setFileName(str(path))
            device.setSize(size)
            device.setViewBox(drawing.rect())
        else:
            device, scale = QPdfWriter(str(path)), 10.0
            page = QSizeF(size) * 0.75  # points
            device.setPageSize(QPageSize(page, QPageSize.Unit.Point, "", _EXACT))
            device.setPageMargins(QMarginsF())
            device.setResolution(960)
        device.setTitle(tr(self.TITLE))
        painter = QPainter()
        if not painter.begin(device):
            raise OSError("The file could not be written.")
        painter.scale(scale, scale)
        with on_paper():
            drawing.draw(painter)
        if not painter.end():
            raise OSError("The file could not be written.")
