"""Cells and rectangles that always stay on the screen."""

from __future__ import annotations

from ..model import SCREEN_COLUMNS, SCREEN_ROWS, Cell, Rect

Handle = tuple[int, int]  # -1, 0 or 1 across and down
HANDLES = [(x, y) for y in (-1, 0, 1) for x in (-1, 0, 1) if x or y]


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(value, high))


def clamp_cell(cell: Cell, width: int = 1, height: int = 1, rows: tuple[int, int] = (0, SCREEN_ROWS)) -> Cell:
    """The nearest place where something this big fits between the rows (the second one excluded)."""
    first, end = rows
    return (_clamp(cell[0], 0, max(0, SCREEN_COLUMNS - width)), _clamp(cell[1], first, max(first, end - height)))


def rect_from(a: Cell, b: Cell) -> Rect:
    (x1, y1), (x2, y2) = clamp_cell(a), clamp_cell(b)
    return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)


def move(rect: Rect, dx: int, dy: int) -> Rect:
    width, height = rect[2] - rect[0], rect[3] - rect[1]
    x, y = clamp_cell((rect[0] + dx, rect[1] + dy), width + 1, height + 1)
    return x, y, x + width, y + height


def resize(rect: Rect, handle: Handle, cell: Cell) -> Rect:
    """Drag one side or corner to the cell; the opposite ones stay and one cell always remains."""
    (x, y), (x1, y1, x2, y2) = clamp_cell(cell), rect
    if handle[0] < 0:
        x1 = min(x, x2)
    elif handle[0] > 0:
        x2 = max(x, x1)
    if handle[1] < 0:
        y1 = min(y, y2)
    elif handle[1] > 0:
        y2 = max(y, y1)
    return x1, y1, x2, y2


def nearest_cell(areas: list[Rect], cell: Cell) -> Cell:
    """The cell of the areas closest to the given one."""
    found = [(_clamp(cell[0], x1, x2), _clamp(cell[1], y1, y2)) for x1, y1, x2, y2 in areas]
    return min(found, key=lambda place: abs(place[0] - cell[0]) + abs(place[1] - cell[1]))
