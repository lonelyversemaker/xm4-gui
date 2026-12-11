"""Colour diagnostic messages without modifying the text in the log document."""

from PySide6.QtCore import QEvent
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextBlockUserData
from PySide6.QtWidgets import QPlainTextEdit

from ..engine.events import LogLevel


class _LogData(QTextBlockUserData):
    def __init__(self, level: LogLevel):
        super().__init__()
        self.level = level


class _LogHighlighter(QSyntaxHighlighter):
    # Dark inks on a light background, lighter inks on a dark background.
    colors = {
        "warning": ("#856000", "#f0c75e"),
        "error": ("#ad302e", "#ff8e88"),
        "success": ("#197144", "#73d79d"),
    }

    def __init__(self, view: QPlainTextEdit):
        super().__init__(view.document())
        self.view = view

    def highlightBlock(self, text: str) -> None:
        block = self.currentBlock()
        data = block.userData()
        if isinstance(data, _LogData):
            light_ink = self.view.palette().base().color().lightness() < 128
            color = self.colors[data.level][int(light_ink)]
            self.setFormat(0, block.length() - 1, QColor(color))


class LogView(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.highlighter = _LogHighlighter(self)

    def append_entry(self, entry: str, level: LogLevel) -> None:
        self.appendPlainText(entry)
        if level != "info":
            block = self.document().lastBlock()
            block.setUserData(_LogData(level))
            self.highlighter.rehighlightBlock(block)

    def show_entries(self, entries: list[tuple[str, LogLevel]]) -> None:
        self.setPlainText("\n".join(text for text, _ in entries))
        block = self.document().firstBlock()
        for _, level in entries:
            if level != "info":
                block.setUserData(_LogData(level))
            block = block.next()
        self.highlighter.rehighlight()
        scrollbar = self.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "highlighter"):
            self.highlighter.rehighlight()
