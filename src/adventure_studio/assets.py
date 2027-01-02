"""Turns graphics and texts into the bytes the 6502 engine reads."""

from __future__ import annotations

import contextlib
import io
import textwrap

from zx0.zx0 import zx0_compress

from .bands import band_at, band_rows, room_bands
from .errors import ProjectError
from .model import POLISH, SCREEN_COLUMNS, SCREEN_ROWS, PlacedPrefab, Project, RoomObject, Sound

TEXT_WIDTH, TEXT_LINES = 38, 6
PAGE, NEWLINE, END = 0xFD, 0xFE, 0xFF
PLAIN = str.maketrans({"„": '"', "”": '"', "“": '"', "’": "'", "–": "-", "—": "-", "…": "...", "\u00a0": " "})


def zx0_pack(data: bytes) -> bytes:
    """Compress to ZX0 v1 and prove the result can be read back."""
    with contextlib.redirect_stdout(io.StringIO()):  # the package prints a progress bar
        packed = bytes(zx0_compress(bytes(data), classic=True)[0])
    if zx0_unpack(packed) != bytes(data):
        raise AssertionError("ZX0: dane po rozpakowaniu różnią się od oryginału")
    return packed


def zx0_unpack(data: bytes) -> bytes:
    position = bits = mask = last = 0
    reuse_bit = False
    out = bytearray()

    def byte() -> int:
        nonlocal position, last
        last = data[position]
        position += 1
        return last

    def bit() -> int:
        nonlocal bits, mask, reuse_bit
        if reuse_bit:
            reuse_bit = False
            return last & 1
        mask >>= 1
        if not mask:
            mask, bits = 128, byte()
        return int(bool(bits & mask))

    def number() -> int:
        value = 1
        while not bit():
            value = value << 1 | bit()
        return value

    def copy(offset: int, length: int) -> None:
        for _ in range(length):
            out.append(out[-offset])

    offset = 1
    while True:
        for _ in range(number()):
            out.append(byte())
        if not bit():
            copy(offset, number())
            if not bit():
                continue
        while True:
            high = number()
            if high == 256:
                return bytes(out)
            offset = high * 128 - (byte() >> 1)
            reuse_bit = True
            copy(offset, number() + 1)
            if not bit():
                break


def screen_code(char: str, letters: dict[str, int] | None = None) -> int | None:
    """`letters` tells where a font has the Polish letters, if not where the default one does."""
    if char in POLISH:
        return (letters or {}).get(char, 64 + POLISH.index(char))
    code = ord(char)
    if 32 <= code < 96:
        return code - 32
    if 97 <= code < 127:
        return code
    return None


def encode_text(text: str, width: int = TEXT_WIDTH, lines: int = TEXT_LINES, file: str = "",
                letters: dict[str, int] | None = None) -> bytes:
    """Word-wrap to `width` columns and `lines` lines a page, in screen codes."""
    text = text.translate(PLAIN)
    wrapped: list[str] = []
    for paragraph in text.split("\n"):
        wrapped += textwrap.wrap(paragraph, width, break_long_words=False, break_on_hyphens=False) or [""]
    out = bytearray()
    for number, line in enumerate(wrapped):
        if len(line) > width:
            raise ProjectError(file, line, f"słowo dłuższe niż wiersz ({width} znaków)")
        if number:
            out.append(NEWLINE if number % lines else PAGE)
        for char in line:
            code = screen_code(char, letters)
            if code is None:
                raise ProjectError(file, text, f"znaku {char!r} nie ma w czcionce")
            out.append(code)
    out.append(END)
    return bytes(out)


TONES = {"pure": 0xA0, "noise": 0x80, "buzz": 0xC0}  # POKEY's distortion


def encode_sound(sound: Sound) -> bytes:
    """Pitch, tone with volume, and frames for each step; no frames mean the end."""
    steps = [bytes([step.pitch, TONES[step.tone] | step.volume, step.frames]) for step in sound.steps]
    return b"".join(steps) + bytes(3)


def draw_prefab(tiles: bytearray, placed: PlacedPrefab, room_name: str, project: Project) -> None:
    bands, prefab = room_bands(project, room_name), project.prefabs[placed.prefab]
    file = f"rooms/{room_name}.json"
    column, row = placed.at
    if column + prefab.width > SCREEN_COLUMNS or row + prefab.height > SCREEN_ROWS:
        raise ProjectError(file, placed.prefab, f"prefab na pozycji {[column, row]} wystaje poza ekran")
    for y, line in enumerate(prefab.tiles, start=row):
        band = band_at(bands, y)
        if band is None:
            raise ProjectError(file, placed.prefab, f"w wierszu {y} nie ma pasa, na którym prefab mógłby leżeć")
        charset = band.charset
        if prefab.charset != charset:
            raise ProjectError(
                file, placed.prefab,
                f"prefab używa zestawu {prefab.charset!r}, a w wierszu {y} obowiązuje {charset!r}",
            )
        tiles[y * SCREEN_COLUMNS + column : y * SCREEN_COLUMNS + column + prefab.width] = bytes(line)


def render_map(room_name: str, project: Project) -> bytes:
    """The 40 × 18 background without objects."""
    tiles = bytearray(b"".join(bytes(line) for _, line in band_rows(project, room_name)))
    tiles = tiles.ljust(SCREEN_COLUMNS * SCREEN_ROWS, b"\0")
    for placed in project.rooms[room_name].map:
        draw_prefab(tiles, placed, room_name, project)
    return bytes(tiles)


def object_tiles(
    obj: RoomObject, room_name: str, project: Project
) -> tuple[tuple[int, int, int, int], list[bytes]]:
    """(x, y, width, height) shared by all states and the tiles of each state.

    If the last state has a condition, a hidden state is added after it.
    """
    background = render_map(room_name, project)
    names = [state.prefab for state in obj.states]
    if obj.states[-1].conditions:
        names.append(None)
    column, row, width, height = object_rect(obj, project)
    states = []
    for name in names:
        tiles = bytearray(background)
        if name is not None:
            draw_prefab(tiles, PlacedPrefab(prefab=name, at=obj.at), room_name, project)
        states.append(
            b"".join(tiles[y * SCREEN_COLUMNS + column :][:width] for y in range(row, row + height))
        )
    return (column, row, width, height), states


def object_rect(obj: RoomObject, project: Project) -> tuple[int, int, int, int]:
    """(x, y, width, height) that every state of the object fits in."""
    prefabs = [project.prefabs[state.prefab] for state in obj.states if state.prefab is not None]
    width = max((prefab.width for prefab in prefabs), default=1)
    height = max((prefab.height for prefab in prefabs), default=1)
    return (*obj.at, width, height)


def check_overlaps(room_name: str, project: Project) -> None:
    """Objects must not overlap: hiding one of them would also erase the other."""
    placed = []
    for obj in project.rooms[room_name].objects:
        x, y, width, height = rect = object_rect(obj, project)
        for other, (left, top, columns, rows) in placed:
            if x < left + columns and left < x + width and y < top + rows and top < y + height:
                raise ProjectError(
                    f"rooms/{room_name}.json", obj.id,
                    f"obiekt zachodzi na {other}; zrób z nich jeden obiekt o kilku stanach",
                )
        placed.append((obj.id, rect))
