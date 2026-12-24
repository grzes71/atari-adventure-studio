"""What the windows remember between runs."""

from PySide6.QtCore import QSettings


def settings() -> QSettings:
    return QSettings(QSettings.IniFormat, QSettings.UserScope, "AtariAdventureStudio", "edytor")
