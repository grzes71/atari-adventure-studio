"""Draws rooms, prefabs and sprites without the emulator, for editing.

A picture holds one colour number (as in the Atari's registers) for each ANTIC 4
pixel, which is twice as wide as high.
"""

from __future__ import annotations

from .bands import band_at, band_rows, room_bands, shared_color
from .model import SCREEN_COLUMNS, SCREEN_ROWS, Cell, Prefab, Project
from .sprites import Animation

TILE_WIDTH, TILE_HEIGHT = 4, 8
ROOM_WIDTH, ROOM_HEIGHT = SCREEN_COLUMNS * TILE_WIDTH, SCREEN_ROWS * TILE_HEIGHT
SPRITE_WIDTH = 8

# 0xRRGGBB of every colour number: the emulator's PAL palette.
PALETTE = tuple(int(color, 16) for color in """
040404 0f0f0f 1b1b1b 272727 333333 414141 4f4f4f 5e5e5e 686868 787878 898989 9a9a9a ababab bfbfbf d3d3d3 eaeaea
2c0100 380800 431300 4f2000 5b2c00 693a01 77480b 855619 906124 9f7134 b08246 c29357 d3a468 e6b87c facc90 ffe3a7
380000 430100 4f0700 5b1305 671f10 742d1e 833c2d 914a3b 9b5446 ab6456 bc7667 cd8778 de988a f1ab9d ffc0b1 ffd7c8
390000 450002 50040a 5c0f17 681b23 762931 84373f 92464e 9d5058 ac6068 bd7179 ce838a e0949c f3a7af ffbbc3 ffd2da
350024 400030 4c003b 580747 641353 712161 80306f 8e3e7e 984988 a85998 b96aa9 ca7bba db8dcb efa0df ffb4f3 ffcbff
2a0044 350050 41005b 4d0767 591373 662181 752f8f 833e9d 8d48a7 9d58b7 ae6ac8 bf7bd9 d08cea e4a0fd f8b4ff ffcbff
18005a 240065 2f0270 3c0b7c 481888 552696 6434a4 7243b2 7c4dbc 8c5dcc 9d6edd ae80ee c091ff d3a4ff e7b8ff fecfff
00015a 000965 061470 12217c 1e2d88 2c3b96 3b49a4 4957b2 5462bc 6372cc 7583dd 8694ee 97a5ff abb9ff bfcdff d6e4ff
000a44 001650 00225b 032e67 0d3a73 1b4881 29568f 38649d 426fa7 527fb7 6490c8 75a1d9 86b2ea 9ac5fd aed9ff c5f0ff
001624 002230 002d3b 003a47 034653 0f5361 1e626f 2d707e 377a88 478a98 599ba9 6aadba 7bbecb 8fd1df a3e5f3 bafcff
002200 002e02 00390a 004517 015123 0b5f31 1a6d3f 287c4e 338658 439668 54a779 66b88a 77c99c 8adcaf 9ff0c3 b6ffda
002600 003100 003c00 024900 0a5500 196201 27710b 367f19 408924 509934 61aa46 73bb57 84cc68 97e07c acf490 c3ffa7
002100 002c00 053800 114400 1d5000 2b5d00 396c00 487a04 52840d 62941d 74a52f 85b640 96c852 a9db65 beef7a d5ff91
041700 0f2200 1b2e00 273a00 334600 415400 4f6200 5e7100 687b06 788b15 899c27 9aad38 abbe4a bfd25e d3e672 eafc89
1a0a00 251600 312100 3d2d00 493a00 574700 655600 736404 7e6e0d 8d7e1d 9f8f2f b0a140 c1b252 d4c565 e8d97a fff091
2c0100 380800 431300 4f2000 5b2c00 693a01 77480b 855619 906124 9f7134 b08246 c29357 d3a468 e6b87c facc90 ffe3a7
""".split())


def _tiles_picture(rows: list[list[tuple[int, bytes]]], colors_of_rows: list[list[int]]) -> bytes:
    """Rows of (tile, charset it comes from), and the five colours of each row."""
    out = bytearray()
    for row, colors in zip(rows, colors_of_rows, strict=True):
        for line in range(TILE_HEIGHT):
            for tile, charset in row:
                pixels = charset[(tile & 127) * 8 + line]
                for shift in (6, 4, 2, 0):
                    number = pixels >> shift & 3
                    if number == 3 and tile & 128:
                        number = 4
                    out.append(colors[number] & 254)
    return bytes(out)


def prefab_picture(prefab: Prefab, charset: bytes, colors: list[int]) -> bytes:
    """width * 4 by height * 8 pixels."""
    return _tiles_picture([[(tile, charset) for tile in row] for row in prefab.tiles], [colors] * len(prefab.tiles))


def room_picture(project: Project, name: str, states: dict[str, int]) -> bytes:
    """The room without actors, each object in the given state (else in its last one).

    Mistakes in the project do not matter: what can be drawn is drawn, so a prefab
    in the wrong zone has its own characters.
    """
    room, empty = project.rooms[name], bytes(1024)
    bands = room_bands(project, name)
    zones = [band_at(bands, row) for row in range(SCREEN_ROWS)]
    rows = [[(tile, project.charsets.get(charset, empty)) for tile in line]
            for charset, line in band_rows(project, name)]
    rows += [[(0, empty)] * SCREEN_COLUMNS for _ in range(SCREEN_ROWS - len(rows))]
    placed = [(one.prefab, one.at) for one in room.map]
    for obj in room.objects:
        number = states.get(obj.id, len(obj.states) - 1)
        if number < len(obj.states):  # else hidden
            placed.append((obj.states[number].prefab, obj.at))
    for prefab_name, (column, row) in placed:
        prefab = project.prefabs.get(prefab_name)
        if prefab:
            charset = project.charsets.get(prefab.charset, empty)
            for y, line in enumerate(prefab.tiles[: SCREEN_ROWS - row], start=row):
                for x, tile in enumerate(line[: SCREEN_COLUMNS - column], start=column):
                    rows[y][x] = tile, charset
    colors = [[*(band.colors if band else (0, 0, 0, 0)), shared_color(room)] for band in zones]
    return _tiles_picture(rows, colors)


def sprite_place(animation: Animation, at: Cell) -> tuple[int, int]:
    """The top left pixel of an actor that stands in the cell."""
    return at[0] * TILE_WIDTH - 2, at[1] * TILE_HEIGHT + TILE_HEIGHT - animation.height


def draw_sprite(picture: bytearray, animation: Animation, frame: int, at: Cell, mirrored: bool = False) -> None:
    """Draw an actor on a room's picture."""
    left, top = sprite_place(animation, at)
    for y, row in enumerate(sprite_pixels(animation, frame)):
        for x, color in enumerate(reversed(row) if mirrored else row):
            if color is not None and 0 <= left + x < ROOM_WIDTH and 0 <= top + y < ROOM_HEIGHT:
                picture[(top + y) * ROOM_WIDTH + left + x] = color


def sprite_pixels(animation: Animation, frame: int) -> list[list[int | None]]:
    """Colour numbers in rows; None is transparent."""
    first, second = animation.color & 254, animation.color2 & 254
    colors = [None, first, second, first | second]
    return [
        [colors[a >> bit & 1 | (b >> bit & 1) << 1] for bit in range(7, -1, -1)]
        for a, b in zip(*animation.frames[frame])
    ]
