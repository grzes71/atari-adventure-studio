"""Pictures from picture.py as Qt images."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPixmap

from ..model import Project
from ..picture import PALETTE, TILE_HEIGHT, TILE_WIDTH, prefab_picture

COLOR_TABLE = [0xFF000000 | color for color in PALETTE]


def to_image(picture: bytes, width: int, height: int) -> QImage:
    """One image pixel for each picture pixel; draw it twice as wide as high."""
    image = QImage(bytes(picture), width, height, width, QImage.Format_Indexed8)
    image.setColorTable(COLOR_TABLE)
    return image.copy()  # the bytes above will not outlive this call


def prefab_image(project: Project, name: str, colors: list[int]) -> QImage:
    prefab = project.prefabs[name]
    charset = project.charsets.get(prefab.charset, bytes(1024))
    return to_image(prefab_picture(prefab, charset, colors), prefab.width * TILE_WIDTH, prefab.height * TILE_HEIGHT)


def prefab_icon(project: Project, name: str, colors: list[int], size: int = 48) -> QIcon:
    image = prefab_image(project, name, colors)
    wide = image.scaled(image.width() * 2, image.height())
    return QIcon(QPixmap.fromImage(wide.scaled(size, size, Qt.KeepAspectRatio)))


def color_of(number: int) -> QColor:
    return QColor(PALETTE[number & 254])
