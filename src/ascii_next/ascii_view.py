from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextOption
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
            document_height = self.document().documentLayout().documentSize().height()
            top = max(0, round((self.viewport().height() - document_height) / 2))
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
