"""The page with the font of the panel and the places of Polish letters in it."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from ..assets import encode_text
from ..errors import ProjectError
from ..model import FONT, POLISH, PROJECT, default_font
from .images import color_of
from .page import Page
from .prefab_editor import CELL, TABLE_COLUMNS, TABLE_ROWS, CharsetTable

SAMPLE = "Zażółć gęślą jaźń", "ĄĆĘŁŃÓŚŹŻ 0123456789 ?!"
SAMPLE_SCALE = 2


def text_image(codes: list[bytes], font: bytes, back: int, front: int) -> QImage:
    """Lines of characters of ANTIC 2 in two colours; codes from 128 on are in inverse."""
    width = max(map(len, codes))
    pixels = b"".join(
        bytes(font[(code & 127) * CELL + y] ^ (255 if code & 128 else 0) for code in line).ljust(width, b"\0")
        for line in codes for y in range(CELL))
    image = QImage(pixels, width * CELL, len(codes) * CELL, width, QImage.Format_Mono)
    image.setColorTable([color_of(back).rgb(), color_of(front).rgb()])
    return image.convertToFormat(QImage.Format_RGB32)  # a copy: the bytes above will not outlive this call


class FontTable(CharsetTable):
    """The 128 characters of the font; a click chooses one."""

    def show_font(self, font: bytes, back: int, front: int) -> None:
        self.columns, self.rows = TABLE_COLUMNS, TABLE_ROWS
        self._image = text_image([bytes(range(row * TABLE_COLUMNS, (row + 1) * TABLE_COLUMNS)) for row in range(TABLE_ROWS)],
                                 font, back, front)
        self.updateGeometry()
        self.resize(self.sizeHint())
        self.update()


class Sample(QWidget):
    """A text as it will look in the game."""

    def __init__(self):
        super().__init__()
        self.image = QImage()

    def show_image(self, image: QImage) -> None:
        self.image = image
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        return self.image.size() * SAMPLE_SCALE

    minimumSizeHint = sizeHint

    def paintEvent(self, event) -> None:
        QPainter(self).drawImage(QRect(self.rect().topLeft(), self.sizeHint()), self.image)


class FontPage(Page):
    load_requested = Signal()

    def __init__(self):
        super().__init__()
        self.letters = QListWidget(maximumWidth=110)
        self.letters.setIconSize(QSize(2 * CELL, 2 * CELL))
        self.letters.currentRowChanged.connect(lambda _: self._show_letter())
        self.table = FontTable(3)
        self.table.chosen.connect(self._place_letter)
        self.sample = Sample()
        self.load_font = QPushButton("Wczytaj czcionkę…")
        self.load_font.clicked.connect(lambda: self.load_requested.emit())
        self.default_letters = QPushButton("Domyślne miejsca liter")
        self.default_letters.clicked.connect(lambda: self._set_letters("domyślne miejsca liter", {}))
        self.default = QPushButton("Domyślna czcionka i litery")
        self.default.clicked.connect(self._restore)
        buttons = QHBoxLayout()
        for button in (self.load_font, self.default_letters, self.default):
            buttons.addWidget(button)
        buttons.addStretch()
        right = QVBoxLayout()
        right.addWidget(QLabel("Tą czcionką gra pisze polecenia, ekwipunek i wszystkie teksty. Jest w pliku font.fnt w folderze gry.",
                               wordWrap=True))
        right.addLayout(buttons)
        right.addWidget(QLabel("Wybierz polską literę z listy, a potem kliknij w tabeli znak, którym gra ma ją pisać. "
                               "Jeśli czcionka nie ma tej litery, wskaż podobną, na przykład „a” dla „ą”.", wordWrap=True))
        right.addWidget(self.table)
        right.addWidget(self.sample)
        right.addStretch()
        layout = QHBoxLayout(self)
        layout.addWidget(self.letters)
        layout.addLayout(right, 1)

    def show_document(self) -> None:
        project = self.document.project
        font, codes, panel = project.font, project.config.letter_codes, project.config.panel
        front = panel.back & 0xF0 | panel.text  # the Atari gives the letters the hue of the background
        with QSignalBlocker(self.letters):
            row = max(0, self.letters.currentRow())
            self.letters.clear()
            for letter in POLISH:
                icon = QPixmap.fromImage(text_image([bytes([codes[letter]])], font, panel.back, front).scaled(
                    2 * CELL, 2 * CELL, Qt.KeepAspectRatio))
                self.letters.addItem(QListWidgetItem(QIcon(icon), letter))
            self.letters.setCurrentRow(row)
        self.table.show_font(font, panel.back, front)
        self.sample.show_image(text_image([encode_text(line, letters=codes)[:-1] for line in SAMPLE], font, panel.back, front))
        self.default_letters.setEnabled(bool(project.config.letters))
        self.default.setEnabled(bool(project.config.letters) or font != default_font())
        self._show_letter()

    @property
    def letter(self) -> str:
        return self.letters.currentItem().text()

    def _show_letter(self) -> None:
        self.table.tile = self.document.project.config.letter_codes[self.letter]
        self.table.update()

    def _config(self, letters: dict[str, int]):
        return self.document.project.config.model_copy(update={"letters": letters})

    def _set_letters(self, label: str, letters: dict[str, int]) -> None:
        self.act.emit(lambda document: document.change(label, {PROJECT: self._config(letters)}))

    def _place_letter(self, code: int) -> None:
        letters = self.document.project.config.letters
        if code == 0:
            self.act.emit(self._refuse_space)
        elif self.document.project.config.letter_codes[self.letter] != code:
            self._set_letters(f"miejsce litery {self.letter}", {**letters, self.letter: code})

    def _refuse_space(self, _document) -> None:
        raise ProjectError(PROJECT, "letters", "Pierwszy znak w tabeli to spacja. Wybierz inny.")

    def _restore(self) -> None:
        files = {FONT: default_font()}
        if self.document.project.config.letters:
            files[PROJECT] = self._config({})
        self.act.emit(lambda document: document.change("domyślna czcionka", files))
