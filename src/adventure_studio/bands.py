"""The horizontal bands that a room's picture consists of, each with its own charset and colours."""

from __future__ import annotations

from typing import NamedTuple

from .model import ZONE_ROWS, Project, Room


class Band(NamedTuple):
    start: int
    rows: int
    charset: str
    colors: tuple[int, int, int, int]  # the background and colours 1-3

    @property
    def end(self) -> int:
        return self.start + self.rows


def room_bands(project: Project, name: str) -> list[Band]:
    """From the top; with mistakes in the project they may not fill the screen."""
    room = project.rooms[name]
    colors = tuple(room.colors[:4])
    return [Band(0, ZONE_ROWS, room.charset_a, colors), Band(ZONE_ROWS, ZONE_ROWS, room.charset_b, colors)]


def band_at(bands: list[Band], row: int) -> Band | None:
    return next((band for band in bands if band.start <= row < band.end), None)


def room_charsets(bands: list[Band]) -> list[str]:
    """Without repetitions; the place on the list is the charset's slot in the memory."""
    return list(dict.fromkeys(band.charset for band in bands))


def shared_color(room: Room) -> int:
    """Colour 4, which is also the cursor's."""
    return room.colors[4]
