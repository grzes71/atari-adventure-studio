"""The window shown when the editor is started without a game."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout,
)

from .. import paths
from ..errors import ProjectError
from .games import EXAMPLES, create_game, example_copy, games_folder, is_game, own_game, recent_games


def ask_new_game(parent=None) -> Path | None:
    """Let the user make a new game; its folder."""
    name, _ = QFileDialog.getSaveFileName(parent, "Nowa gra: podaj nazwę nowego katalogu", str(games_folder()), "Katalog gry (*)",
                                          options=QFileDialog.DontConfirmOverwrite)
    if not name:
        return None
    try:
        create_game(Path(name))
    except ProjectError as error:
        QMessageBox.warning(parent, "Atari Adventure Studio", error.message)
        return None
    return Path(name)


def ask_open_game(parent=None) -> Path | None:
    name = QFileDialog.getExistingDirectory(parent, "Otwórz katalog gry", str(games_folder()))
    if not name:
        return None
    if not is_game(Path(name)):
        QMessageBox.warning(parent, "Atari Adventure Studio", "W tym katalogu nie ma gry (brakuje pliku project.json).")
        return None
    return Path(name)


class StartDialog(QDialog):
    def __init__(self):
        super().__init__(windowTitle="Atari Adventure Studio")
        self.game: Path | None = None
        self.list = QListWidget()
        for path in recent_games():
            copied = paths.INSTALLED and path in EXAMPLES
            item = QListWidgetItem(f"{path.name}\n" + (f"przykład, skopiuje się do {example_copy(path)}" if copied else str(path)))
            item.setData(Qt.UserRole, path)
            self.list.addItem(item)
        self.list.itemActivated.connect(lambda item: self._open(item.data(Qt.UserRole)))
        new, other = QPushButton("Nowa gra…"), QPushButton("Otwórz inną…")
        new.clicked.connect(lambda: self._open(ask_new_game(self)))
        other.clicked.connect(lambda: self._open(ask_open_game(self)))
        self.open_button = QPushButton("Otwórz", default=True)
        self.open_button.clicked.connect(self._open_current)
        buttons = QHBoxLayout()
        for button in (new, other, self.open_button):
            buttons.addWidget(button)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Ostatnie gry"))
        layout.addWidget(self.list)
        layout.addLayout(buttons)
        self.list.setCurrentRow(0)
        self.resize(560, 360)

    def _open_current(self) -> None:
        if self.list.currentItem():
            self._open(self.list.currentItem().data(Qt.UserRole))

    def _open(self, game: Path | None) -> None:
        if game:
            try:
                self.game = own_game(game)
            except ProjectError as error:
                QMessageBox.warning(self, "Atari Adventure Studio", error.message)
                return
            self.accept()
