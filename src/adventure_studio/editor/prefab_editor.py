"""Putting prefabs together from characters, and the table of a charset."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox, QFormLayout, QHBoxLayout, QLabel, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from ..model import SCREEN_COLUMNS, SCREEN_ROWS, Prefab, Project
from ..picture import TILE_HEIGHT, TILE_WIDTH, prefab_picture
from ..preview.wheel import ignore_wheel
from .images import to_image
from .layers import NEW_COLORS
from .widgets import Choice

CELL = 8
TABLE_COLUMNS, TABLE_ROWS = 16, 8
FIFTH = 128  # added to a tile's number: colour 3 becomes colour 4


class TileWidget(QWidget):
    """A grid of characters with whole-number scaling."""

    hovered = Signal(int, int)

    def __init__(self, scale: int):
        super().__init__(mouseTracking=True)
        self.scale = scale
        self.columns, self.rows = 1, 1
        self._image = None
        self.show_grid = True

    def show_tiles(self, tiles: list[list[int]], charset: bytes, colors: list[int]) -> None:
        self.columns, self.rows = len(tiles[0]), len(tiles)
        prefab = Prefab.model_construct(charset="", width=self.columns, height=self.rows, tiles=tiles)
        picture = prefab_picture(prefab, charset, colors)
        self._image = to_image(picture, self.columns * TILE_WIDTH, self.rows * TILE_HEIGHT)
        self.updateGeometry()
        self.resize(self.sizeHint())
        self.update()

    def sizeHint(self) -> QSize:
        side = CELL * self.scale
        return QSize(self.columns * side + 1, self.rows * side + 1)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def cell_rect(self, column: int, row: int) -> QRect:
        side = CELL * self.scale
        return QRect(column * side, row * side, side, side)

    def cell_at(self, point: QPoint) -> tuple[int, int] | None:
        column, row = point.x() // (CELL * self.scale), point.y() // (CELL * self.scale)
        return (column, row) if 0 <= column < self.columns and 0 <= row < self.rows else None

    def paintEvent(self, event) -> None:
        if not self._image:
            return
        painter, side = QPainter(self), CELL * self.scale
        painter.drawImage(QRect(0, 0, self.columns * side, self.rows * side), self._image)
        if not self.show_grid:
            return
        painter.setPen(QColor(255, 255, 255, 60))
        for column in range(self.columns + 1):
            painter.drawLine(column * side, 0, column * side, self.rows * side)
        for row in range(self.rows + 1):
            painter.drawLine(0, row * side, self.columns * side, row * side)

    def mark(self, column: int, row: int) -> None:
        painter = QPainter(self)
        rect = self.cell_rect(column, row).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(Qt.black, 3))
        painter.drawRect(rect)
        painter.setPen(QPen(Qt.yellow, 1))
        painter.drawRect(rect)


class CharsetTable(TileWidget):
    """All 128 characters; a click chooses one."""

    chosen = Signal(int)

    def __init__(self, scale: int = 3):
        super().__init__(scale)
        self.tile = 0

    def show_charset(self, charset: bytes, colors: list[int]) -> None:
        high = self.tile & FIFTH
        self.show_tiles([[row * TABLE_COLUMNS + column | high for column in range(TABLE_COLUMNS)]
                         for row in range(TABLE_ROWS)], charset, colors)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        row, column = divmod(self.tile & 127, TABLE_COLUMNS)
        self.mark(column, row)

    def mousePressEvent(self, event) -> None:
        cell = self.cell_at(event.position().toPoint())
        if cell:
            self.chosen.emit(cell[1] * TABLE_COLUMNS + cell[0])


class PrefabGrid(TileWidget):
    """The prefab: the left button paints, the right one takes the character under the mouse."""

    painted = Signal(int, int, bool)  # column, row, whether this starts a stroke
    picked = Signal(int, int)

    def mousePressEvent(self, event) -> None:
        cell = self.cell_at(event.position().toPoint())
        if cell and event.button() == Qt.LeftButton:
            self.painted.emit(*cell, True)
        elif cell and event.button() == Qt.RightButton:
            self.picked.emit(*cell)

    def mouseMoveEvent(self, event) -> None:
        cell = self.cell_at(event.position().toPoint())
        if cell:
            self.hovered.emit(*cell)
            if event.buttons() & Qt.LeftButton:
                self.painted.emit(*cell, False)


class ColorSource(Choice):
    """Which room lends its colours: neither prefabs nor charsets have their own."""

    _element = None

    def start_with(self, element: str, project: Project, charset: str, room: str) -> None:
        """For another element: this room if it uses the charset, else the first that does."""
        if element != self._element:
            self._element = element
            fitting = [name for name, one in project.rooms.items() if charset in (one.charset_a, one.charset_b)]
            names = [room] if room in fitting else fitting or list(project.rooms)
            if names:
                self.show_names(list(project.rooms), names[0])

    def show_rooms(self, project: Project) -> list[int]:
        names, current = list(project.rooms), self.currentText()
        if not names:
            return NEW_COLORS
        self.show_names(names, current if current in names else names[0])
        return project.rooms[self.currentText()].colors


class PrefabView(QWidget):
    edited = Signal(str, object, str)
    hovered = Signal(int, int)

    def __init__(self):
        super().__init__()
        self.project: Project | None = None
        self.name = ""
        self._strokes = 0
        self.grid = PrefabGrid(3)
        self.grid.painted.connect(self._paint)
        self.grid.picked.connect(self._pick)
        self.grid.hovered.connect(self.hovered)
        self.table = CharsetTable()
        self.table.chosen.connect(lambda tile: self.choose(tile | self.table.tile & FIFTH))
        self.fifth = QCheckBox("Kolor 4 zamiast koloru 3")
        self.fifth.toggled.connect(lambda on: self.choose(self.table.tile & 127 | (FIFTH if on else 0)))
        self.tile_label = QLabel()
        self.charset = Choice()
        self.charset.chosen.connect(lambda name: self._set("zmiana zestawu znaków", charset=name))
        self.width_box = QSpinBox(minimum=1, maximum=SCREEN_COLUMNS, keyboardTracking=False)
        self.height_box = QSpinBox(minimum=1, maximum=SCREEN_ROWS, keyboardTracking=False)
        for box in (self.width_box, self.height_box):
            ignore_wheel(box)
            box.valueChanged.connect(self._resize)
        self.colors = ColorSource()
        self.colors.chosen.connect(self._draw)

        fields = QFormLayout()
        fields.addRow("Zestaw znaków", self.charset)
        fields.addRow("Szerokość", self.width_box)
        fields.addRow("Wysokość", self.height_box)
        fields.addRow("Kolory z lokacji", self.colors)
        side = QVBoxLayout()
        side.addLayout(fields)
        side.addWidget(self.table)
        side.addWidget(self.fifth)
        side.addWidget(self.tile_label)
        side.addWidget(QLabel("Lewy przycisk myszy maluje wybranym znakiem,\nprawy pobiera znak z prefabu."))
        side.addStretch()
        area = QScrollArea(alignment=Qt.AlignCenter)
        area.setStyleSheet("QScrollArea { background: #222; }")
        area.setWidget(self.grid)
        layout = QHBoxLayout(self)
        layout.addWidget(area, 1)
        layout.addLayout(side)

    @property
    def prefab(self) -> Prefab:
        return self.project.prefabs[self.name]

    def load(self, project: Project, name: str, like: str) -> None:
        """`like` is the room whose colours are used first, if it can hold the prefab."""
        self.project, self.name = project, name
        self.colors.start_with(name, project, self.prefab.charset, like)
        self.charset.show_names(list(project.charsets), self.prefab.charset)
        for box, value in ((self.width_box, self.prefab.width), (self.height_box, self.prefab.height)):
            with QSignalBlocker(box):
                box.setValue(value)
        self._draw()

    def _draw(self) -> None:
        colors = self.colors.show_rooms(self.project)
        charset = self.project.charsets.get(self.prefab.charset, bytes(1024))
        self.grid.show_tiles(self.prefab.tiles, charset, colors)
        self.table.show_charset(charset, colors)
        self.tile_label.setText(f"Znak {self.table.tile & 127}")

    def set_scale(self, scale: int) -> None:
        self.grid.scale = scale
        if self.project and self.name in self.project.prefabs:
            self._draw()

    def choose(self, tile: int) -> None:
        self.table.tile = tile
        with QSignalBlocker(self.fifth):
            self.fifth.setChecked(bool(tile & FIFTH))
        self._draw()

    def _set(self, label: str, merge: str = "", **fields) -> None:
        self.edited.emit(label, {f"prefabs/{self.name}.json": self.prefab.model_copy(update=fields)}, merge)

    def _paint(self, column: int, row: int, starts: bool) -> None:
        self._strokes += starts
        tiles = [list(line) for line in self.prefab.tiles]
        tiles[row][column] = self.table.tile
        self._set("malowanie znakami", f"stroke-{self._strokes}", tiles=tiles)

    def _pick(self, column: int, row: int) -> None:
        self.choose(self.prefab.tiles[row][column])

    def _resize(self) -> None:
        width, height = self.width_box.value(), self.height_box.value()
        tiles = [(line + [0] * width)[:width] for line in self.prefab.tiles[:height]]
        tiles += [[0] * width for _ in range(height - len(tiles))]
        self._set("zmiana rozmiaru", width=width, height=height, tiles=tiles)


class CharsetView(QWidget):
    """Shows a charset; its characters are drawn in another program."""

    def __init__(self):
        super().__init__()
        self.table = CharsetTable(5)
        self.table.chosen.connect(self._choose)
        self.colors = ColorSource()
        self.colors.chosen.connect(self._draw)
        self.text = QLabel()
        fields = QFormLayout()
        fields.addRow("Kolory z lokacji", self.colors)
        layout = QVBoxLayout(self)
        layout.addLayout(fields)
        layout.addWidget(self.table)
        layout.addWidget(self.text)
        layout.addWidget(QLabel("Znaki rysuje się w osobnym programie. Zapisany plik .fnt od razu pojawia się tutaj."))
        layout.addStretch()

    def load(self, project: Project, name: str, like: str) -> None:
        self.project, self.name = project, name
        self.colors.start_with(name, project, name, like)
        self._draw()

    def _choose(self, tile: int) -> None:
        self.table.tile = tile
        self._draw()

    def _draw(self) -> None:
        charset = self.project.charsets[self.name]
        self.table.show_charset(charset, self.colors.show_rooms(self.project))
        used = len({bytes(charset[n : n + 8]) for n in range(0, 1024, 8)})
        self.text.setText(f"Znak {self.table.tile}. Różnych znaków w zestawie: {used}.")
