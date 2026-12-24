"""Keeps the mouse wheel from changing values."""

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QWidget


class _WheelFilter(QObject):
    def eventFilter(self, watched, event) -> bool:
        if event.type() != QEvent.Wheel:
            return False
        event.ignore()  # the parent gets it, so a scroll area scrolls
        return True


def ignore_wheel(widget: QWidget) -> None:
    widget.installEventFilter(_WheelFilter(widget))
