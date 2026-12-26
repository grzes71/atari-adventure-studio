"""What the windows remember between runs, in the user's folder of the program."""

from PySide6.QtCore import QSettings

from .. import paths


def settings() -> QSettings:
    file = paths.USER / "ustawienia.ini"
    found = QSettings(str(file), QSettings.IniFormat)
    if not file.exists():
        old = QSettings(QSettings.IniFormat, QSettings.UserScope, "AtariAdventureStudio", "edytor")  # up to version 1.3
        for key in old.allKeys():
            found.setValue(key, old.value(key))
        found.sync()
    return found
