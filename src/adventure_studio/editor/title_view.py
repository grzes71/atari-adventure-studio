"""The page where the title screen is written and drawn."""

from __future__ import annotations

import unicodedata

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QRadioButton, QScrollArea, QVBoxLayout,
    QWidget,
)

from ..assets import PLAIN, screen_code
from ..model import SCREEN_COLUMNS, TITLE_ROWS, TITLE_SCREEN, TitleScreen, atari_font
from .font_view import FontTable, text_image
from .images import color_of
from .page import Page
from .prefab_editor import PrefabGrid
from .widgets import Choice, ColorButton

INVERSE = 128
SPACE = 0
MOVES = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
TITLE_ROW, START_ROW = 10, 14
START = "FIRE - START"


def rom_code(char: str) -> int | None:
    """The screen code of a character in the system ROM, which has no Polish letters: they lose their marks."""
    char = char.translate(PLAIN)[:1].replace("ł", "l").replace("Ł", "L")
    char = unicodedata.normalize("NFKD", char)[:1]
    if not char or char in "`{}~":  # there are pictures in their places
        return None
    return screen_code(char)


def new_title(title: str) -> TitleScreen:
    """Black and white, with the title of the game in the middle."""
    tiles = [[SPACE] * SCREEN_COLUMNS for _ in range(TITLE_ROWS)]
    for row, text in ((TITLE_ROW, title), (START_ROW, START)):
        codes = [code for code in map(rom_code, text.strip()) if code is not None][:SCREEN_COLUMNS]
        left = (SCREEN_COLUMNS - len(codes)) // 2
        tiles[row][left : left + len(codes)] = codes
    return TitleScreen(back=0, text=14, border=0, tiles=tiles)


class TitleGrid(PrefabGrid):
    """The screen; it takes the keyboard while `writing`."""

    key = Signal(int, str)

    def __init__(self, scale: int):
        super().__init__(scale)
        self.setFocusPolicy(Qt.StrongFocus)
        self.writing = True
        self.place = 0, 0  # where the next letter goes

    def show_screen(self, screen: TitleScreen, font: bytes) -> None:
        self.columns, self.rows = SCREEN_COLUMNS, TITLE_ROWS
        self._image = text_image([bytes(row) for row in screen.tiles], font, screen.back,
                                 screen.back & 0xF0 | screen.text)
        self.updateGeometry()
        self.resize(self.sizeHint())
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.writing:
            self.mark(*self.place)

    def event(self, event) -> bool:
        if event.type() == QEvent.ShortcutOverride and self.writing and self._is_mine(event):
            event.accept()  # a letter, not the shortcut of a menu
            return True
        return super().event(event)

    @staticmethod
    def _is_mine(event) -> bool:
        keys = (*MOVES, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Backspace, Qt.Key_Delete, Qt.Key_Home, Qt.Key_End)
        held = event.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)
        if held and held != Qt.ControlModifier | Qt.AltModifier:  # these two together are the right Alt of Windows
            return False
        return event.text() != "" and event.text().isprintable() or not held and event.key() in keys

    def keyPressEvent(self, event) -> None:
        if self.writing and self._is_mine(event):
            self.key.emit(event.key(), event.text() if event.text().isprintable() else "")
        else:
            super().keyPressEvent(event)


class TitlePage(Page):
    hovered = Signal(int, int)

    def __init__(self):
        super().__init__()
        self._font = atari_font()
        self._step = 0  # typing in one place and one stroke of the mouse are undone together
        self._line_start = 0  # where Enter goes back to
        self.grid = TitleGrid(3)
        self.grid.painted.connect(self._press)
        self.grid.picked.connect(self._pick)
        self.grid.hovered.connect(self.hovered)
        self.grid.key.connect(self._key)
        self.table = FontTable(2)
        self.table.show_font(self._font, 0, 14)
        self.table.chosen.connect(self._choose)
        self.write, self.draw = QRadioButton("Pisanie z klawiatury"), QRadioButton("Rysowanie znakiem z tabeli")
        tools = QButtonGroup(self)
        for button in (self.write, self.draw):
            tools.addButton(button)
        self.write.setChecked(True)
        self.write.toggled.connect(self._change_tool)
        self.inverse = QCheckBox("Negatyw")
        self.tile_label = QLabel()
        self.back, self.border, self.letters = ColorButton(), ColorButton(), Choice()
        self.back.chosen.connect(lambda color: self._set("kolor tła tytułu", back=color))
        self.border.chosen.connect(lambda color: self._set("kolor ramki tytułu", border=color))
        self.letters.chosen.connect(lambda text: self._set("jasność liter tytułu", text=int(text)))
        self.remove = QPushButton("Usuń ekran tytułowy")
        self.remove.clicked.connect(lambda: self._replace("usunięcie ekranu tytułowego", None))

        colors = QFormLayout()
        colors.addRow("Tło", self.back)
        colors.addRow("Jasność liter", self.letters)
        colors.addRow("Ramka", self.border)
        side = QVBoxLayout()
        side.addLayout(colors)
        side.addWidget(QLabel("Atari daje literom w tym trybie odcień tła,\nwybiera się tylko ich jasność."))
        for widget in (self.write, self.draw, self.inverse, self.table, self.tile_label):
            side.addWidget(widget)
        side.addWidget(QLabel("Pisanie: kliknij miejsce i pisz.\nRysowanie: lewy przycisk myszy maluje.\n"
                              "Prawy przycisk pobiera znak z ekranu.\n\nZnaki pochodzą z pamięci Atari, która\n"
                              "nie ma polskich liter: „ł” zmieni się w „l”."))
        side.addStretch()
        side.addWidget(self.remove)
        self.area = QScrollArea(alignment=Qt.AlignCenter)
        self.area.setWidget(self.grid)
        self.editor = QWidget()
        inside = QHBoxLayout(self.editor)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(self.area, 1)
        inside.addLayout(side)

        self.empty = QWidget()
        self.add = QPushButton("Dodaj ekran tytułowy")
        self.add.clicked.connect(self._add)
        middle = QVBoxLayout(self.empty)
        middle.addStretch()
        middle.addWidget(QLabel("Ta gra nie ma ekranu tytułowego i od razu zaczyna się w pierwszej lokacji."),
                         alignment=Qt.AlignCenter)
        middle.addWidget(self.add, alignment=Qt.AlignCenter)
        middle.addStretch()
        layout = QVBoxLayout(self)
        layout.addWidget(self.editor)
        layout.addWidget(self.empty)
        self._show_tile()

    @property
    def screen_data(self) -> TitleScreen | None:
        return self.document.project.title_screen

    def show_document(self) -> None:
        screen = self.screen_data
        self.editor.setVisible(screen is not None)
        self.empty.setVisible(screen is None)
        if screen is None:
            return
        self.grid.show_screen(screen, self._font)
        self.area.setStyleSheet(f"QScrollArea {{ background: {color_of(screen.border).name()}; }}")
        self.back.show_color(screen.back)
        self.border.show_color(screen.border)
        self.letters.show_names([str(number) for number in range(0, 16, 2)], str(screen.text))

    def set_scale(self, scale: int) -> None:
        self.grid.scale = scale
        if self.document and self.screen_data:
            self.show_document()

    def show_grid(self, shown: bool) -> None:
        self.grid.show_grid = shown
        self.grid.update()

    # --- changes -------------------------------------------------------------

    def _replace(self, label: str, screen: TitleScreen | None, merge: str = "") -> None:
        self.act.emit(lambda document: document.change(label, {TITLE_SCREEN: screen}, merge or None))

    def _set(self, label: str, merge: str = "", **fields) -> None:
        self._replace(label, self.screen_data.model_copy(update=fields), merge)

    def _add(self) -> None:
        self._replace("dodanie ekranu tytułowego", new_title(self.document.project.config.title))
        self.grid.setFocus()

    def _put(self, label: str, column: int, row: int, code: int) -> None:
        tiles = [list(line) for line in self.screen_data.tiles]
        tiles[row][column] = code
        self._set(label, f"title-{self._step}", tiles=tiles)

    def _press(self, column: int, row: int, starts: bool) -> None:
        self._step += starts
        if self.draw.isChecked():
            self._put("rysowanie ekranu tytułowego", column, row, self._code(self.table.tile))
        elif starts:
            self._line_start = column
            self._go(column, row)

    def _pick(self, column: int, row: int) -> None:
        code = self.screen_data.tiles[row][column]
        self.inverse.setChecked(code >= INVERSE)
        self.draw.setChecked(True)
        self._choose(code & 127)

    def _choose(self, tile: int) -> None:
        """A character clicked in the table is written at once when writing, and becomes the brush."""
        self.table.tile = tile
        self.table.update()
        self._show_tile()
        if self.write.isChecked() and self.document:
            self._write(tile)
            self.grid.setFocus()

    def _show_tile(self) -> None:
        self.tile_label.setText(f"Znak {self.table.tile}")

    def _code(self, tile: int) -> int:
        return tile | (INVERSE if self.inverse.isChecked() else 0)

    def _change_tool(self) -> None:
        self.grid.writing = self.write.isChecked()
        self.grid.update()

    # --- writing -------------------------------------------------------------

    def _go(self, column: int, row: int) -> None:
        self.grid.place = max(0, min(column, SCREEN_COLUMNS - 1)), max(0, min(row, TITLE_ROWS - 1))
        self.grid.update()

    def _write(self, tile: int) -> None:
        column, row = self.grid.place
        self._put("pisanie na ekranie tytułowym", column, row, self._code(tile))
        self._go(column + 1, row)

    def _key(self, key: int, text: str) -> None:
        column, row = self.grid.place
        if text:
            code = rom_code(text)
            if code is not None:
                self._write(code)
        elif key == Qt.Key_Backspace:
            if column:
                self._put("pisanie na ekranie tytułowym", column - 1, row, SPACE)
                self._go(column - 1, row)
        elif key == Qt.Key_Delete:
            self._put("pisanie na ekranie tytułowym", column, row, SPACE)
        else:
            self._step += 1
            if key in MOVES:
                across, down = MOVES[key]
                self._go(column + across, row + down)
            elif key in (Qt.Key_Home, Qt.Key_End):
                self._go(0 if key == Qt.Key_Home else SCREEN_COLUMNS - 1, row)
            else:
                self._go(self._line_start, row + 1)
