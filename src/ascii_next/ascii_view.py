from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetricsF, QTextOption
from PySide6.QtWidgets import QPlainTextEdit


class AsciiView(QPlainTextEdit):
    """Read-only ASCII output centered without changing the exported text."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._centering = False
        option = self.document().defaultTextOption()
        option.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        option.setWrapMode(QTextOption.WrapMode.NoWrap)
        self.document().setDefaultTextOption(option)
        self.document().contentsChanged.connect(self.center_content)

    def center_content(self) -> None:
        if self._centering:
            return
        self._centering = True
        try:
            document = self.document()
            line_height = QFontMetricsF(document.defaultFont()).lineSpacing()
            document_height = document.blockCount() * line_height + 2 * document.documentMargin()
            current = self.viewportMargins().top()
            available = self.viewport().height() + current
            top = max(0, round((available - document_height) / 2))
            if top != current:
                self.setViewportMargins(0, top, 0, 0)
        finally:
            self._centering = False

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.center_content()

    def setFont(self, font) -> None:
        super().setFont(font)
        self.document().setDefaultFont(font)
        self.center_content()
