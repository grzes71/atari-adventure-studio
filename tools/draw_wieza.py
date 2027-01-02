"""Draws the graphics of examples/wieza: charsets, prefabs and the NPC sprites.

Each picture is drawn on a 160 x 144 canvas and cut into 4 x 8 characters.
Colour numbers: 0 COLBAK, 1 COLPF0, 2 COLPF1, 3 COLPF2, 4 COLPF3. A character
can hold colour 3 or 4, not both.
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw

GAME = Path(__file__).resolve().parents[1] / "examples/wieza"
WIDTH, HEIGHT, ZONE = 160, 144, 72


class Zone:
    """One charset; identical characters are stored once."""

    def __init__(self, name):
        self.name, self.chars = name, [bytes(8)]

    def tile(self, image, column, row):
        cell = [[image.getpixel((column * 4 + x, row * 8 + y)) for x in range(4)] for y in range(8)]
        used = {pixel for line in cell for pixel in line}
        if {3, 4} <= used:
            raise SystemExit(f"{self.name}: kolory 3 i 4 w jednym znaku ({column}, {row})")
        rows = bytes(sum(min(pixel, 3) << (6 - 2 * x) for x, pixel in enumerate(line)) for line in cell)
        if rows not in self.chars:
            self.chars.append(rows)
            if len(self.chars) > 128:
                raise SystemExit(f"{self.name}: ponad 128 znaków")
        return self.chars.index(rows) | (0x80 if 4 in used else 0)


def save(path, data):
    """JSON with one row of tiles or pixels a line."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("],[", "],\n[")
                    .replace('","', '",\n"') + "\n", encoding="utf-8")


def cut(name, zone, image, column, row, width, height, colors=None):
    tiles = [[zone.tile(image, x, y) for x in range(column, column + width)] for y in range(row, row + height)]
    own = {"colors": colors} if colors else {}
    save(GAME / f"prefabs/{name}.json", {"charset": zone.name, **own, "width": width, "height": height, "tiles": tiles})


def halves_in(colors):
    return ("gora", 9, colors), ("dol", 9, colors)


def room(name, draw_background, objects, *bands):
    """objects: name -> (column, row, width, height, function drawing over the background);
    bands, from the top: a part of the names, rows, the background and colours 1-3."""
    zones, start = [], 0
    background = Image.new("L", (WIDTH, HEIGHT), 0)
    draw_background(ImageDraw.Draw(background))
    for part, rows, colors in bands:
        zones += [Zone(f"{name}_{part}")] * rows
        cut(f"{name}_tlo_{part}", zones[start], background, 0, start, 40, rows, colors)
        start += rows
    for object_name, (column, row, width, height, draw_object) in objects.items():
        picture = background.copy()
        draw_object(ImageDraw.Draw(picture), column * 4, row * 8)
        cut(object_name, zones[row], picture, column, row, width, height)
    for zone in dict.fromkeys(zones):
        path = GAME / f"charsets/{zone.name}.fnt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"".join(zone.chars).ljust(1024, b"\0"))
        print(f"{zone.name}: {len(zone.chars)} znaków")


def box(d, x, y, width, height, fill, outline=None):
    d.rectangle((x, y, x + width - 1, y + height - 1), fill=fill, outline=outline)


def bricks(d, x, y, width, height, fill, mortar=0):
    """Rows of 8 lines, stones 8 pixels wide."""
    box(d, x, y, width, height, fill)
    for row in range(height // 8):
        top = y + row * 8
        box(d, x, top + 7, width, 1, mortar)
        for joint in range(x + (3 if row % 2 else 7), x + width, 8):
            box(d, joint, top, 1, 8, mortar)


def planks(d, x, y, width, height, fill, step=8, gap=0):
    box(d, x, y, width, height, fill)
    for joint in range(x + step - 1, x + width, step):
        box(d, joint, y, 1, height, gap)


def floor(d, y, fill):
    """Boards seen in perspective: long lines with a few joints."""
    box(d, 0, y, WIDTH, HEIGHT - y, fill)
    for row, top in enumerate(range(y, HEIGHT, 8)):
        box(d, 0, top + 7, WIDTH, 1, 0)
        for joint in range(11 + 20 * (row % 2), WIDTH, 40):
            box(d, joint, top, 1, 8, 0)


# --- the inn ---------------------------------------------------------------


def draw_inn(d):
    planks(d, 0, 8, WIDTH, 104, 1)
    box(d, 0, 0, WIDTH, 7, 2)                       # ceiling beam and posts
    for x in (0, 40, 100, 156):
        box(d, x, 8, 4, 104, 2)
        box(d, x + 3, 8, 1, 104, 0)
    box(d, 8, 48, 24, 64, 0)                        # exit
    planks(d, 9, 50, 22, 62, 2, step=6)
    box(d, 8, 64, 24, 2, 0)
    box(d, 8, 96, 24, 2, 0)
    box(d, 28, 80, 1, 5, 3)
    box(d, 48, 24, 24, 32, 2)                       # window
    box(d, 50, 27, 20, 25, 0)
    box(d, 59, 24, 2, 32, 2)
    box(d, 48, 39, 24, 2, 2)
    for x, y in ((53, 30), (66, 34), (56, 46)):
        box(d, x, y, 1, 1, 2)
    box(d, 90, 36, 2, 4, 3)                         # hook for the rope
    for y in (32, 56):                              # shelves
        box(d, 112, y, 40, 3, 2)
        box(d, 112, y + 3, 40, 1, 0)
    for x, y, colour, height in ((113, 32, 3, 11), (121, 32, 4, 8), (133, 32, 3, 8), (141, 32, 4, 11), (149, 32, 3, 8),
                                 (113, 56, 4, 11), (149, 56, 4, 8), (145, 56, 3, 11)):
        box(d, x, y - height, 2, height, colour)
        box(d, x, y - height, 1, 3, 0)
    box(d, 104, 72, 56, 6, 2)                       # counter
    box(d, 104, 78, 56, 2, 0)
    planks(d, 104, 80, 56, 32, 2, step=14)
    for x in range(106, 158, 14):
        box(d, x, 86, 9, 18, 1)
    box(d, 104, 108, 56, 4, 0)
    box(d, 109, 64, 4, 8, 3)                        # mug
    box(d, 113, 66, 2, 1, 3)
    box(d, 114, 67, 1, 3, 3)
    box(d, 113, 69, 1, 1, 3)
    box(d, 85, 88, 14, 24, 2)                       # barrel
    box(d, 84, 93, 16, 14, 2)
    for x in (87, 91, 95):
        box(d, x, 88, 1, 24, 0)
    for y in (92, 106):
        box(d, 84, y, 16, 2, 3)
    floor(d, 112, 2)


def draw_rope(d, x, y):
    box(d, x + 6, y, 2, 6, 4)
    for ring in (0, 2, 4):
        d.ellipse((x + 1 + ring // 2, y + 4 + ring, x + 11 - ring // 2, y + 28 - ring), outline=0 if ring == 2 else 4)
    box(d, x + 5, y + 26, 2, 5, 4)


# --- the yard --------------------------------------------------------------


def draw_yard(d):
    for x, y in ((46, 9), (54, 33), (63, 12), (79, 26), (88, 6), (94, 44), (105, 21), (49, 57), (107, 60)):
        box(d, x, y, 1, 2, 4)
    d.ellipse((92, 10, 102, 32), fill=4)            # crescent moon
    d.ellipse((89, 8, 99, 28), fill=0)
    d.ellipse((24, 76, 78, 120), fill=1)            # hills
    d.ellipse((64, 84, 130, 124), fill=1)
    box(d, 0, 104, WIDTH, 40, 1)
    for x, y in ((6, 118), (18, 134), (33, 125), (50, 137), (63, 122), (82, 131), (101, 119), (113, 138), (131, 125),
                 (147, 133), (154, 117), (74, 141), (38, 139)):
        box(d, x, y, 1, 3, 0)
        box(d, x + 2, y + 1, 1, 2, 0)
    for y in range(8, 40):                          # the inn
        half = (y - 6) * 5 // 8
        box(d, max(0, 16 - half), y, min(40, 16 + half) - max(0, 16 - half), 1, 3)
    for y in range(15, 40, 8):
        box(d, 0, y, 40, 1, 0)
    planks(d, 0, 40, 36, 72, 3)
    box(d, 0, 40, 36, 2, 0)
    box(d, 12, 72, 16, 40, 0)
    box(d, 16, 72, 8, 40, 4)
    box(d, 8, 48, 20, 16, 0)
    box(d, 12, 48, 5, 16, 4)
    box(d, 18, 48, 6, 16, 4)
    box(d, 12, 55, 12, 1, 0)
    bricks(d, 112, 16, 40, 96, 2)                   # the tower
    for x in (108, 120, 132, 144):
        bricks(d, x, 0, 8, 16, 2)
    bricks(d, 108, 8, 48, 8, 2)
    box(d, 128, 32, 8, 24, 0)
    box(d, 131, 32, 2, 24, 4)
    box(d, 68, 56, 24, 4, 3)                        # the well
    box(d, 71, 52, 18, 4, 3)
    box(d, 75, 48, 10, 4, 3)
    box(d, 69, 60, 2, 28, 3)
    box(d, 89, 60, 2, 28, 3)
    box(d, 71, 68, 18, 2, 3)
    box(d, 79, 70, 1, 18, 3)
    bricks(d, 64, 88, 32, 24, 2)
    box(d, 64, 88, 32, 2, 2)


def draw_door(opened):
    def draw(d, x, y):
        box(d, x, y, 20, 40, 0)
        if opened:
            box(d, x + 1, y + 2, 3, 38, 3)
            for step in range(3):
                box(d, x + 6 + step * 2, y + 36 - step * 4, 12 - step * 2, 3, 2)
        else:
            planks(d, x + 1, y + 2, 18, 38, 3, step=6)
            box(d, x + 1, y + 10, 18, 2, 0)
            box(d, x + 1, y + 30, 18, 2, 0)
            box(d, x + 15, y + 20, 2, 4, 2)
    return draw


# --- the top of the tower ----------------------------------------------------


def draw_tower(d):
    bricks(d, 0, 0, WIDTH, 112, 1)
    d.ellipse((44, 4, 115, 75), fill=2)             # window
    box(d, 44, 40, 72, 48, 2)
    d.ellipse((48, 8, 111, 71), fill=0)
    box(d, 48, 40, 64, 40, 0)
    for x, y in ((57, 29), (66, 17), (92, 15), (101, 33), (61, 46), (105, 50), (95, 41), (74, 25)):
        box(d, x, y, 1, 2, 4)
    box(d, 48, 72, 64, 8, 3)                        # the sea
    for x, y in ((50, 74), (58, 77), (94, 74), (102, 76)):
        box(d, x, y, 5, 1, 0)
    box(d, 40, 80, 80, 6, 2)                        # window sill
    box(d, 40, 86, 80, 2, 0)
    box(d, 68, 72, 24, 5, 2)                        # pedestal
    box(d, 68, 77, 24, 2, 0)
    box(d, 72, 79, 16, 28, 2)
    for x in (76, 82):
        box(d, x, 80, 1, 26, 0)
    box(d, 68, 104, 24, 8, 2)
    box(d, 68, 104, 24, 1, 0)
    d.ellipse((8, 56, 31, 90), fill=0)              # stairs down
    box(d, 8, 72, 24, 40, 0)
    for step in range(4):
        box(d, 12 + step * 4, 80 + step * 8, 20 - step * 4, 3, 2)
    box(d, 128, 24, 20, 2, 2)                       # banner
    box(d, 130, 26, 16, 44, 3)
    for x in range(8):
        box(d, 130 + x, 70, 1, 9 - x, 3)
        box(d, 145 - x, 70, 1, 9 - x, 3)
    box(d, 136, 36, 4, 20, 2)
    box(d, 133, 42, 10, 4, 2)
    box(d, 128, 96, 20, 16, 2)                      # chest
    box(d, 128, 101, 20, 1, 0)
    box(d, 137, 99, 2, 6, 3)
    box(d, 0, 112, WIDTH, 32, 1)
    for row, top in enumerate(range(112, HEIGHT, 8)):
        box(d, 0, top, WIDTH, 1, 0)
        for joint in range(4 + 8 * (row % 2), WIDTH, 16):
            box(d, joint, top, 1, 8, 0)


def draw_lantern(lit):
    def draw(d, x, y):
        box(d, x + 6, y, 4, 3, 2)
        box(d, x + 4, y + 3, 8, 3, 2)
        box(d, x + 2, y + 6, 12, 2, 2)
        box(d, x + 1, y + 28, 14, 4, 2)
        box(d, x + 2, y + 8, 12, 20, 4 if lit else 0)
        for post in (2, 13):
            box(d, x + post, y + 8, 1, 20, 2)
        if not lit:
            box(d, x + 7, y + 22, 2, 6, 2)
        else:
            box(d, x + 7, y + 16, 2, 12, 2)
    return draw


# --- sprites -----------------------------------------------------------------

INNKEEPER = """
..2222..
.222222.
.211112.
.1.11.1.
.111111.
.122221.
.112211.
..1111..
.222222.
22222222
22133122
12111121
12111121
12111121
11111111
.111111.
"""
CAT = """
1......1
1.....11
1....111
.1...1.1
.11..111
.111111.
.11111..
.11111..
.1.1.1..
.1.1.1..
"""


def rows(text, move=None):
    lines = [line.replace(".", "0") for line in text.split()]
    return {"pixels": move(lines) if move else lines}


def nod(lines):
    """The head sinks by one line; the shoulders stay."""
    return ["0" * 8] + lines[:7] + lines[8:]


def swing(lines):
    """The tail curls the other way."""
    return ["0" + line[1:] for line in lines[:2]] + ["1" + lines[2][1:], "1" + lines[3][1:]] + lines[4:]


def sprite(name, frames, color, color2, duration):
    height = len(frames[0]["pixels"])
    save(GAME / f"sprites/{name}.sprite.json", {"version": 1, "sprites": [{
        "id": 1, "description": "stoi", "width": 8, "height": height, "color": color, "color_mode": 4,
        "color2": color2, "animation": {"frame_duration": duration, "loop": True}, "frames": frames}]})


if __name__ == "__main__":
    room("karczma", draw_inn, {"lina": (21, 5, 3, 4, draw_rope)}, *halves_in([0, 34, 38, 8]))
    room("podworze", draw_yard, {"wieza_zamknieta": (31, 9, 5, 5, draw_door(False)),
                                 "wieza_otwarta": (31, 9, 5, 5, draw_door(True))}, *halves_in([128, 178, 6, 36]))
    room("wieza", draw_tower, {"latarnia_zgaszona": (18, 5, 4, 4, draw_lantern(False)),
                               "latarnia_zapalona": (18, 5, 4, 4, draw_lantern(True))}, *halves_in([0, 4, 8, 132]))
    sprite("karczmarz", [rows(INNKEEPER), rows(INNKEEPER, nod)], 0x3A, 0x64, 45)
    sprite("kot", [rows(CAT), rows(CAT, swing)], 0x02, 0x02, 30)
