"""The horizontal bands that a room's picture consists of, each with its own charset and colours."""

from __future__ import annotations

from typing import NamedTuple

from .model import BAND_COLORS, SCREEN_COLUMNS, SCREEN_ROWS, Project, Room


class Band(NamedTuple):
    start: int
    rows: int
    charset: str
    colors: tuple[int, int, int, int]  # the background and colours 1-3

    @property
    def end(self) -> int:
        return self.start + self.rows


def room_bands(project: Project, name: str) -> list[Band]:
    """From the top. Mistakes in the project do not matter: unknown bands are left out and what does not fit
    the screen is cut off, so the bands may not fill it."""
    found, start = [], 0
    for prefab in map(project.prefabs.get, project.rooms[name].bands):
        rows = min(prefab.height, SCREEN_ROWS - start) if prefab else 0
        if rows:
            found.append(Band(start, rows, prefab.charset, tuple(prefab.colors or [0] * BAND_COLORS)))
            start += rows
    return found


def band_rows(project: Project, name: str) -> list[tuple[str, list[int]]]:
    """The characters of the bands: for every row its charset and tiles."""
    known = [prefab for prefab in map(project.prefabs.get, project.rooms[name].bands) if prefab]
    rows = [(prefab.charset, line + [0] * (SCREEN_COLUMNS - prefab.width)) for prefab in known for line in prefab.tiles]
    return rows[:SCREEN_ROWS]


def band_at(bands: list[Band], row: int) -> Band | None:
    return next((band for band in bands if band.start <= row < band.end), None)


def room_charsets(bands: list[Band]) -> list[str]:
    """Without repetitions; the place on the list is the charset's slot in the memory."""
    return list(dict.fromkeys(band.charset for band in bands))


def shared_color(room: Room) -> int:
    """Colour 4, which is also the cursor's."""
    return room.shared_color
