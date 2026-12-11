"""Accent feedback for push buttons and the log drawer toggle."""

from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QRectF, QVariantAnimation
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QPushButton, QToolButton


class _PressFeedback:
    def __init__(self, parent=None):
        super().__init__(parent)
        self._fade = QVariantAnimation(self)
        self._fade.setStartValue(1.0)
        self._fade.setEndValue(0.0)
        self._fade.setDuration(240)
        self._fade.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._fade.valueChanged.connect(lambda _: self.update())
        self.pressed.connect(self._fade.stop)
        self.released.connect(self._fade.start)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isDown():
            intensity = 1.0
        elif self._fade.state() == QAbstractAnimation.State.Running:
            intensity = self._fade.currentValue()
        else:
            return

        accent = self.palette().highlight().color()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        accent.setAlphaF(0.30 * intensity)
        painter.setBrush(accent)
        accent.setAlphaF(0.85 * intensity)
        painter.setPen(QPen(accent, 1.5))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 5, 5)


class PushButton(_PressFeedback, QPushButton):
    pass


class ToolButton(_PressFeedback, QToolButton):
    pass
