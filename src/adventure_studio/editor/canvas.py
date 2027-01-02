"""The room's picture and everything done on it with the mouse."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..bands import room_bands
from ..errors import ProjectError
from ..model import SCREEN_COLUMNS, SCREEN_ROWS, Cell, Project, Rect
from ..picture import ROOM_HEIGHT, ROOM_WIDTH, draw_sprite, room_picture
from .geometry import HANDLES, clamp_cell, move, rect_from, resize
from .images import to_image
from .layers import LAYERS, Changes, Item

MARGIN = 10  # around the picture, so that handles at its edge can be seen
CELL = 8  # screen pixels at scale 1
HANDLE = 5  # half of a handle's side
COLORS = {"map": "#7bdff2", "objects": "#b2f7ef", "hotspots": "#ffd166", "walk": "#80ed99", "actors": "#ff99c8"}
ARROWS = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
MOVED = "przesunięcie"


class RoomCanvas(QWidget):
    selected = Signal()
    changed = Signal(str, object, str)  # what was done, files, undo merge key
    refused = Signal(str)
    hovered = Signal(int, int)

    def __init__(self):
        super().__init__(mouseTracking=True, focusPolicy=Qt.StrongFocus)
        self.project: Project | None = None
        self.room = ""
        self.layer = "map"
        self.selection: int | None = None
        self.states: dict[str, int] = {}  # which state of an object is shown
        self.scale = 3
        self.show_grid = True
        self._image = None
        self._add: Callable[[Cell], Changes] | None = None
        self._ghost: tuple[Cell, int, int] | None = None  # what is being placed: cell and size
        self._region: Callable[[Rect], None] | None = None
        self._drag: Callable[[Cell], None] | None = None
        self._drawn: Rect | None = None
        self._drags = 0

    # --- what is shown -------------------------------------------------------

    def show_room(self, project: Project, room: str) -> None:
        if room != self.room:
            self.states = {}
            self.selection = None
            self.cancel()
        self.project, self.room = project, room
        if self.selection is not None and self.selection >= len(self.items()):
            self.selection = None
        self.redraw()

    def redraw(self) -> None:
        picture = bytearray(room_picture(self.project, self.room, self.states))
        for npc in self.project.rooms[self.room].npcs:
            self._draw_actor(picture, npc.sprite, npc.anim, npc.at)
        config = self.project.config
        if config.start.room == self.room:
            self._draw_actor(picture, config.hero.sprite, config.hero.walk, config.start.at)
        self._image = to_image(picture, ROOM_WIDTH, ROOM_HEIGHT)
        self.updateGeometry()
        self.resize(self.sizeHint())
        self.update()

    def _draw_actor(self, picture: bytearray, sprite: str, anim: str, at: Cell) -> None:
        animation = self.project.sprites.get(sprite, {}).get(anim)
        if animation:
            draw_sprite(picture, animation, 0, at)

    def items(self) -> list[Item]:
        return LAYERS[self.layer].items(self.project, self.room)

    def set_layer(self, layer: str) -> None:
        self.layer = layer
        self.cancel()
        self.select(None)

    def select(self, index: int | None) -> None:
        self.selection = index
        self.update()
        self.selected.emit()

    def show_state(self, object_id: str, state: int) -> None:
        self.states[object_id] = state
        self.redraw()

    def set_scale(self, scale: int) -> None:
        self.scale = scale
        if self.project:
            self.redraw()

    # --- tools ---------------------------------------------------------------

    def place_next(self, add: Callable[[Cell], Changes], width: int = 1, height: int = 1) -> None:
        """The next click adds something of this size; Escape gives up."""
        self.cancel()
        self._add, self._ghost = add, (self._middle(width, height), width, height)
        self.setCursor(Qt.CrossCursor)
        self.setFocus()
        self.update()

    def draw_next(self, done: Callable[[Rect], None]) -> None:
        """The next drag marks a rectangle; Escape gives up."""
        self.cancel()
        self._region = done
        self.setCursor(Qt.CrossCursor)
        self.setFocus()

    def cancel(self) -> None:
        self._add = self._ghost = self._region = self._drag = self._drawn = None
        self.unsetCursor()
        self.update()

    @staticmethod
    def _middle(width: int, height: int) -> Cell:
        return clamp_cell(((SCREEN_COLUMNS - width) // 2, (SCREEN_ROWS - height) // 2), width, height)

    def _change(self, label: str, change: Callable[[], Changes], merge: str = "") -> bool:
        try:
            files = change()
        except ProjectError as error:
            self.cancel()
            self.refused.emit(error.message)
            return False
        self.changed.emit(label, files, merge)
        return True

    def _append(self, add: Callable[[], Changes]) -> None:
        if self._change("dodanie", add):
            self.select(len(LAYERS[self.layer].content(self.project, self.room)) - 1)

    # --- places on the screen ------------------------------------------------

    def sizeHint(self) -> QSize:
        side = CELL * self.scale
        return QSize(SCREEN_COLUMNS * side + 2 * MARGIN, SCREEN_ROWS * side + 2 * MARGIN)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def cell_at(self, point: QPoint) -> Cell:
        """May lie outside the room."""
        side = CELL * self.scale
        return (point.x() - MARGIN) // side, (point.y() - MARGIN) // side

    def cell_rect(self, rect: Rect) -> QRect:
        side, (x1, y1, x2, y2) = CELL * self.scale, rect
        return QRect(MARGIN + x1 * side, MARGIN + y1 * side, (x2 - x1 + 1) * side, (y2 - y1 + 1) * side)

    def frame_rect(self, item: Item) -> QRect:
        x, y, width, height = item.frame
        s = self.scale
        return QRect(MARGIN + x * 2 * s, MARGIN + y * s, width * 2 * s, height * s)

    def handle_point(self, item: Item, handle: tuple[int, int]) -> QPoint:
        rect = self.frame_rect(item)
        return QPoint(rect.x() + rect.width() * (handle[0] + 1) // 2, rect.y() + rect.height() * (handle[1] + 1) // 2)

    def _hit(self, point: QPoint, items: list[Item]) -> int | None:
        """The selected item if it is there; else the one that counts first or lies on top."""
        found = [index for index, item in enumerate(items) if self.frame_rect(item).contains(point)]
        if self.selection in found:
            return self.selection
        if not found:
            return None
        return found[0] if self.layer == "hotspots" else found[-1]

    # --- mouse ---------------------------------------------------------------

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton or not self.project:
            return
        point = event.position().toPoint()
        cell = self.cell_at(point)
        self._drags += 1
        if self._add:
            add = self._add
            self.cancel()
            self._append(lambda: add(cell))
            return
        items = self.items()
        if self._region or (event.modifiers() & Qt.ShiftModifier and self._can_draw()):
            self._start_drawing(cell)
            return
        if self.selection is not None and self._grab_selected(items[self.selection], point):
            return
        hit = self._hit(point, items)
        if hit != self.selection:
            self.select(hit)
        if hit is not None:
            self._start_moving(items[hit].rect, cell)
        elif self._can_draw():
            self._start_drawing(cell)

    def _can_draw(self) -> bool:
        return self.layer in ("hotspots", "walk")

    def _grab_selected(self, item: Item, point: QPoint) -> bool:
        """Start dragging a handle or the place to stand."""
        layer, index, merge = LAYERS[self.layer], self.selection, f"drag-{self._drags}"
        if item.resizable:
            for handle in HANDLES:
                corner = self.handle_point(item, handle) - point
                if max(abs(corner.x()), abs(corner.y())) <= HANDLE + 1:
                    self._drag = lambda cell: self._change(
                        "zmiana rozmiaru",
                        lambda: layer.place(self.project, self.room, index, resize(item.rect, handle, cell)), merge)
                    return True
        if item.stand and self.cell_rect((*item.stand, *item.stand)).contains(point):
            self._drag = lambda cell: self._change(
                "przesunięcie punktu dojścia",
                lambda: layer.move_stand(self.project, self.room, index, cell), merge)
            return True
        return False

    def _start_moving(self, rect: Rect, start: Cell) -> None:
        layer, index, merge = LAYERS[self.layer], self.selection, f"drag-{self._drags}"

        def drag(cell: Cell) -> None:
            target = move(rect, cell[0] - start[0], cell[1] - start[1])
            self._change(MOVED, lambda: layer.place(self.project, self.room, index, target), merge)

        self._drag = drag

    def _start_drawing(self, start: Cell) -> None:
        def drag(cell: Cell) -> None:
            self._drawn = rect_from(start, cell)
            self.update()

        self._drag = drag

    def mouseMoveEvent(self, event) -> None:
        cell = self.cell_at(event.position().toPoint())
        self.hovered.emit(*clamp_cell(cell))
        if self._ghost:
            _, width, height = self._ghost
            self._ghost = clamp_cell(cell, width, height), width, height
            self.update()
        elif self._drag:
            self._drag(cell)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return
        drawn, region = self._drawn, self._region
        if self._drag:
            self.cancel()
        if drawn and region:
            region(drawn)
        elif drawn:
            self._append(lambda: LAYERS[self.layer].add(self.project, self.room, drawn))

    # --- keyboard ------------------------------------------------------------

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.cancel()
        elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete_selected()
        elif event.key() in ARROWS and self.selection is not None:
            self._nudge(*ARROWS[event.key()], bool(event.modifiers() & Qt.ShiftModifier))
        else:
            super().keyPressEvent(event)

    def _nudge(self, dx: int, dy: int, size: bool) -> None:
        layer, index, item = LAYERS[self.layer], self.selection, self.items()[self.selection]
        if not size:
            target = move(item.rect, dx, dy)
        elif item.resizable:
            target = resize(item.rect, (abs(dx), abs(dy)), (item.rect[2] + dx, item.rect[3] + dy))
        else:
            return
        self._change(MOVED, lambda: layer.place(self.project, self.room, index, target),
                     f"arrows-{self.layer}-{index}")

    def delete_selected(self) -> None:
        if self.selection is not None:
            index = self.selection
            self.cancel()
            if self._change("usunięcie", lambda: LAYERS[self.layer].delete(self.project, self.room, index)):
                self.select(None)

    # --- painting ------------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#222"))
        if not self._image:
            return
        whole = self.cell_rect((0, 0, SCREEN_COLUMNS - 1, SCREEN_ROWS - 1))
        painter.drawImage(whole, self._image)
        if self.show_grid:
            self._paint_grid(painter, whole)
        color = QColor(COLORS[self.layer])
        items = self.items()
        for index, item in enumerate(items):
            if index != self.selection:
                self._paint_item(painter, item, color, False)
        if self.selection is not None:
            self._paint_item(painter, items[self.selection], color, True)
        painter.setPen(QPen(Qt.white, 2, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        if self._ghost:
            (x, y), width, height = self._ghost
            painter.drawRect(self.cell_rect((x, y, x + width - 1, y + height - 1)))
        if self._drawn:
            painter.drawRect(self.cell_rect(self._drawn))

    def _paint_grid(self, painter: QPainter, whole: QRect) -> None:
        side = CELL * self.scale
        painter.setPen(QColor(255, 255, 255, 26))
        for x in range(whole.left(), whole.right() + 2, side):
            painter.drawLine(x, whole.top(), x, whole.bottom())
        for y in range(whole.top(), whole.bottom() + 2, side):
            painter.drawLine(whole.left(), y, whole.right(), y)
        painter.setPen(QPen(QColor(255, 255, 255, 130), 1, Qt.DashLine))
        for band in room_bands(self.project, self.room)[1:]:
            border = whole.top() + band.start * side
            painter.drawLine(whole.left(), border, whole.right(), border)

    def _paint_item(self, painter: QPainter, item: Item, color: QColor, selected: bool) -> None:
        rect = self.frame_rect(item)
        inside = QColor(color)
        inside.setAlpha(60 if selected else 20)
        painter.setPen(QPen(color, 3 if selected else 1))
        painter.setBrush(inside)
        painter.drawRect(rect)
        width, height = painter.fontMetrics().horizontalAdvance(item.label) + 8, painter.fontMetrics().height()
        tag = QRect(rect.left(), max(0, rect.top() - height), width, height)
        painter.fillRect(tag, color)
        painter.setPen(Qt.black)
        painter.drawText(tag, Qt.AlignCenter, item.label)
        if item.stand:
            place = self.cell_rect((*item.stand, *item.stand))
            painter.setPen(QPen(color, 3 if selected else 1))
            painter.drawLine(place.left() + 3, place.center().y(), place.right() - 3, place.center().y())
            painter.drawLine(place.center().x(), place.top() + 3, place.center().x(), place.bottom() - 3)
        if selected and item.resizable:
            painter.setPen(Qt.black)
            painter.setBrush(Qt.white)
            for handle in HANDLES:
                point = self.handle_point(item, handle)
                painter.drawRect(point.x() - HANDLE, point.y() - HANDLE, 2 * HANDLE, 2 * HANDLE)
