"""Draws the graphics of examples/zamek: charsets, prefabs and the sprites.

Works like draw_wieza.py. Colour 4 is not used, because it is also the colour of the cursor.
"""

import shutil

import draw_wieza
from draw_wieza import HEIGHT, WIDTH, box, bricks, floor, halves_in, planks, room, rows, sprite

from adventure_studio.assets import screen_code

GAME = draw_wieza.GAME.parent / "zamek"
FLOOR = 112  # the line where the walls end


# --- pieces --------------------------------------------------------------------


def paving(d, fill):
    box(d, 0, FLOOR, WIDTH, HEIGHT - FLOOR, fill)
    for row, top in enumerate(range(FLOOR, HEIGHT, 8)):
        box(d, 0, top, WIDTH, 1, 0)
        for joint in range(4 + 8 * (row % 2), WIDTH, 16):
            box(d, joint, top, 1, 8, 0)


def arch(d, x, y, width, frame, inside=0):
    """A doorway down to the floor."""
    box(d, x, y, width, FLOOR - y, frame)
    box(d, x + 3, y + 5, width - 6, FLOOR - y - 5, inside)
    box(d, x + 5, y + 3, width - 10, 2, inside)


def door(d, x, y, width, frame, wood, handle):
    arch(d, x, y, width, frame)
    planks(d, x + 4, y + 6, width - 8, FLOOR - y - 6, wood, step=4)
    box(d, x + 4, y + 13, width - 8, 2, frame)
    box(d, x + 4, FLOOR - 10, width - 8, 2, frame)
    box(d, x + width - 7, y + 24, 1, 4, handle)


def stairs_up(d, x, y, width, frame, step):
    arch(d, x, y, width, frame)
    for number in range(4):
        left = x + 3 + number * 3
        box(d, left, FLOOR - 4 - number * 8, x + width - 3 - left, 3, step)


def window(d, x, y, width, height, frame, sky=0, bar=True):
    box(d, x, y, width, height, frame)
    box(d, x + 2, y + 3, width - 4, height - 6, sky)
    if bar:
        box(d, x + width // 2 - 1, y, 2, height, frame)
        box(d, x, y + height // 2, width, 2, frame)


def torch(d, x, y, wood, flame):
    box(d, x + 1, y + 8, 2, 12, wood)
    box(d, x, y + 6, 4, 2, wood)
    box(d, x + 1, y, 2, 6, flame)
    box(d, x, y + 3, 4, 3, flame)


def shelf(d, x, y, width, wood):
    box(d, x, y, width, 3, wood)
    box(d, x, y + 3, width, 1, 0)


def barrel(d, x, y, wood, hoop):
    box(d, x + 1, y, 14, 24, wood)
    box(d, x, y + 5, 16, 14, wood)
    for joint in (4, 8, 12):
        box(d, x + joint, y, 1, 24, 0)
    for line in (4, 18):
        box(d, x, y + line, 16, 2, hoop)


def books(d, x, y, width, colours):
    """A row of books that stand on the line y."""
    for number, left in enumerate(range(x, x + width - 1, 2)):
        height = (13, 11, 14, 10)[number % 4]
        box(d, left, y - height, 2, height, colours[number % len(colours)])
        box(d, left + 1, y - height, 1, height, 0)


def night(d, places):
    for x, y in places:
        box(d, x, y, 1, 2, 3)


# --- outside ---------------------------------------------------------------------


def draw_road(d):
    night(d, ((8, 10), (30, 25), (52, 9), (70, 30), (88, 14), (150, 8), (76, 5)))
    d.ellipse((-20, 80, 70, 150), fill=1)
    d.ellipse((50, 86, 180, 150), fill=1)
    box(d, 104, 40, 48, 56, 2)                      # the castle far away
    for x in (100, 120, 140):
        box(d, x, 24, 16, 72, 2)
        for tooth in (0, 6, 12):
            box(d, x + tooth, 20, 4, 4, 2)
        box(d, x + 7, 36, 2, 6, 3)
    box(d, 122, 72, 12, 24, 0)
    box(d, 16, 40, 8, 72, 2)                        # a tree
    for x, y, width in ((4, 32, 32), (0, 16, 28), (12, 8, 24), (8, 24, 32)):
        box(d, x, y, width, 8, 1)
        box(d, x + 4, y + 6, width - 12, 1, 0)
    box(d, 0, FLOOR, WIDTH, 32, 1)
    for number, y in enumerate(range(96, HEIGHT, 4)):  # colour 3 in the forest is colour 2 in the grass
        box(d, 124 - number * 8, y, 12 + number * 3, 4, 3 if y < FLOOR else 2)
    for x, y in ((6, 118), (20, 134), (33, 125), (52, 118), (12, 126), (142, 122), (150, 134), (136, 138)):
        box(d, x, y, 1, 3, 0)
        box(d, x + 2, y + 1, 1, 2, 0)
    box(d, 64, 73, 16, 39, 2)                       # a milestone
    box(d, 66, 71, 12, 2, 2)
    box(d, 67, 88, 10, 1, 0)
    box(d, 67, 92, 7, 1, 0)
    box(d, 67, 96, 9, 1, 0)
    box(d, 64, 110, 16, 2, 0)


def draw_letter(d, x, y):
    box(d, x + 1, y + 6, 10, 9, 3)
    for step in range(4):
        box(d, x + 2 + step, y + 7 + step, 1, 1, 0)
        box(d, x + 9 - step, y + 7 + step, 1, 1, 0)


def draw_bridge(d):
    night(d, ((6, 12), (20, 30), (34, 8), (14, 50), (36, 60)))
    bricks(d, 56, 16, 104, 96, 2)                   # the wall
    for x in range(56, 160, 12):
        box(d, x, 8, 8, 8, 2)
    box(d, 0, 96, 56, 16, 1)                        # water
    for x, y in ((4, 99), (20, 103), (36, 100), (12, 108), (44, 107)):
        box(d, x, y, 6, 1, 0)
    box(d, 88, 32, 48, 80, 3)                       # the gate
    box(d, 92, 40, 40, 72, 0)
    box(d, 96, 36, 32, 4, 0)
    window(d, 144, 48, 12, 24, 3, bar=False)
    planks(d, 0, FLOOR, WIDTH, 32, 3, step=12)
    for y in (FLOOR, 124, 136):
        box(d, 0, y, WIDTH, 1, 0)


def draw_portcullis(is_open):
    def draw(d, x, y):
        box(d, x, y, 40, 72, 0)
        for post in range(2, 40, 6):
            box(d, x + post, y, 2, 8 if is_open else 72, 2)
        for bar in (4,) if is_open else range(4, 72, 12):
            box(d, x, y + bar, 40, 2, 2)
        if is_open:
            box(d, x + 12, y + 32, 16, 40, 1)       # the yard behind it
            box(d, x + 16, y + 48, 8, 24, 0)
    return draw


def draw_yard(d):
    night(d, ((6, 4), (40, 9), (66, 3), (100, 7), (130, 4), (152, 10)))
    bricks(d, 0, 24, WIDTH, 88, 1)
    for x in range(0, 160, 12):
        box(d, x, 16, 8, 8, 1)
    bricks(d, 56, 8, 48, 104, 2)                    # the keep
    for x in (56, 72, 88):
        box(d, x, 0, 8, 8, 2)
    window(d, 72, 20, 16, 28, 3)
    door(d, 68, 60, 24, 3, 2, 3)                    # the great hall
    planks(d, 4, 56, 28, 56, 2, step=6)             # the stable
    for y in range(40, 56, 2):
        box(d, 18 - (y - 38), y, 2 * (y - 38), 2, 3)
    box(d, 10, 72, 16, 40, 0)
    arch(d, 36, 64, 20, 3)                          # the gate to the bridge
    for x in (42, 48):
        box(d, x, 72, 1, 12, 2)
    box(d, 128, 48, 28, 64, 2)                      # the kitchen
    box(d, 124, 40, 36, 8, 3)
    box(d, 148, 24, 6, 16, 2)
    door(d, 132, 64, 20, 3, 1, 3)
    box(d, 104, 72, 24, 4, 3)                       # the well
    box(d, 106, 76, 2, 18, 3)
    box(d, 124, 76, 2, 18, 3)
    box(d, 106, 82, 20, 2, 3)
    box(d, 115, 84, 1, 10, 3)
    bricks(d, 104, 96, 24, 16, 2)
    box(d, 104, 94, 24, 2, 3)
    paving(d, 1)


def draw_tower(d):
    night(d, ((6, 12), (22, 34), (38, 9), (60, 26), (77, 8), (95, 40), (110, 14), (140, 30), (152, 7), (70, 50)))
    d.ellipse((112, 8, 143, 55), fill=3)            # the moon
    box(d, 0, 80, WIDTH, 32, 1)                     # the forest below
    for x in range(0, WIDTH, 8):
        box(d, x + 2, 74 + x % 3, 4, 8, 1)
    bricks(d, 0, 88, WIDTH, 24, 2)
    for x in range(0, WIDTH, 16):
        box(d, x, 80, 10, 8, 2)
    stairs_up(d, 8, 64, 24, 2, 3)
    box(d, 80, 16, 2, 72, 2)                        # the flag
    for y in range(16, 40):
        box(d, 82, y, 24 - abs(y - 28) // 2, 1, 3)
    paving(d, 2)


# --- the castle ------------------------------------------------------------------


def draw_stable(d):
    planks(d, 0, 0, WIDTH, FLOOR, 1)
    box(d, 0, 8, WIDTH, 6, 2)
    for x in (40, 84, 128):
        box(d, x, 14, 4, 98, 2)
        box(d, x + 3, 14, 1, 98, 0)
    box(d, 44, 72, 84, 4, 2)
    box(d, 44, 88, 84, 4, 2)
    arch(d, 8, 60, 24, 2)
    for y in range(88, FLOOR, 2):                   # hay
        box(d, 146 - (y - 86) // 2, y, 14 + (y - 86) // 2, 2, 3)
    for x, y in ((140, 104), (148, 96), (152, 106), (144, 110)):
        box(d, x, y, 4, 1, 0)
    box(d, 52, 96, 28, 16, 2)                       # a trough
    box(d, 54, 96, 24, 3, 3)
    floor(d, FLOOR, 2)


def draw_hook(d, x, y):
    box(d, x + 3, y, 2, 14, 3)
    box(d, x + 1, y + 14, 6, 2, 3)
    box(d, x, y + 9, 2, 6, 3)
    box(d, x + 6, y + 9, 2, 6, 3)


def draw_kitchen(d):
    bricks(d, 0, 0, WIDTH, FLOOR, 1)
    box(d, 0, 0, WIDTH, 6, 2)
    door(d, 8, 60, 24, 2, 3, 2)
    box(d, 52, 40, 40, 72, 2)                       # the fireplace
    box(d, 48, 36, 48, 6, 2)
    box(d, 58, 56, 28, 56, 0)
    box(d, 60, 8, 24, 28, 2)
    for x, height in ((62, 10), (66, 16), (70, 20), (74, 15), (78, 18), (81, 9)):
        box(d, x, FLOOR - 4 - height, 3, height, 3)
    box(d, 58, 108, 28, 4, 2)
    box(d, 64, 68, 16, 14, 2)                       # a pot
    box(d, 62, 66, 20, 3, 2)
    shelf(d, 100, 40, 28, 2)
    for x, height in ((102, 8), (109, 12), (117, 6), (122, 10)):
        box(d, x, 40 - height, 4, height, 3)
        box(d, x, 41 - height, 1, 2, 0)
    box(d, 100, 84, 28, 4, 2)                       # a table
    for x in (102, 123):
        box(d, x, 88, 3, 24, 2)
    box(d, 106, 78, 10, 6, 3)
    paving(d, 1)


def draw_wooden_door(is_open):
    def draw(d, x, y):
        if is_open:
            arch(d, x, y, 24, 2)
            planks(d, x + 3, y + 6, 4, FLOOR - y - 6, 3, step=4)
        else:
            door(d, x, y, 24, 2, 3, 2)
    return draw


def draw_pantry(d):
    bricks(d, 0, 0, WIDTH, FLOOR, 1)
    arch(d, 8, 60, 24, 2)
    for y in (32, 56):
        shelf(d, 44, y, 108, 2)
    for x, y, width, height in ((46, 32, 6, 8), (54, 32, 4, 12), (92, 32, 8, 6), (104, 32, 4, 10), (140, 32, 8, 9),
                                (46, 56, 8, 6), (58, 56, 4, 11), (110, 56, 6, 9), (120, 56, 4, 12), (140, 56, 8, 7)):
        box(d, x, y - height, width, height, 3)
        box(d, x, y - height + 2, width, 1, 0)
    for x in (120, 128, 136):                       # sausages
        box(d, x, 0, 1, 6, 2)
        box(d, x - 1, 6, 3, 12, 3)
    for x in (48, 68, 132):
        barrel(d, x, 88, 2, 3)
    box(d, 92, 80, 32, 32, 2)                       # a crate
    for y in (87, 95, 103):
        box(d, 92, y, 32, 1, 0)
    paving(d, 1)


def draw_cheese(d, x, y):
    box(d, x + 1, y + 6, 14, 10, 3)
    box(d, x + 1, y + 9, 14, 1, 0)
    for spot, line in ((4, 12), (9, 11), (12, 13)):
        box(d, x + spot, y + line, 2, 2, 0)


def draw_candle(d, x, y):
    box(d, x + 3, y + 5, 3, 11, 3)
    box(d, x + 4, y + 2, 1, 3, 2)
    box(d, x + 1, y + 14, 7, 2, 2)


def draw_hall(d):
    bricks(d, 0, 0, WIDTH, FLOOR, 1)
    box(d, 0, 0, WIDTH, 8, 2)
    for x in (24, 52, 84, 108):
        box(d, x, 8, 4, 104, 2)
        box(d, x - 2, 8, 8, 4, 2)
        box(d, x - 1, 106, 6, 6, 2)
        box(d, x + 3, 12, 1, 94, 0)
    door(d, 4, 60, 20, 2, 3, 2)                     # the yard
    door(d, 30, 60, 20, 2, 3, 2)                    # the chapel
    door(d, 88, 60, 20, 2, 3, 2)                    # the library
    stairs_up(d, 112, 60, 20, 2, 3)                 # the bedroom
    box(d, 58, 16, 24, 32, 3)                       # a banner over the throne
    box(d, 66, 22, 8, 16, 2)
    box(d, 62, 26, 16, 4, 2)
    for x in (58, 70):
        for step in range(6):
            box(d, x + step, 48 + step, 12 - 2 * step, 1, 3)
    box(d, 62, 64, 16, 40, 2)                       # the throne
    box(d, 64, 66, 12, 22, 3)
    box(d, 58, 86, 4, 18, 2)
    box(d, 78, 86, 4, 18, 2)
    box(d, 62, 90, 16, 4, 3)
    box(d, 56, 104, 28, 8, 2)
    box(d, 56, 104, 28, 1, 0)
    for x in (12, 38, 96, 120, 144):
        torch(d, x, 24, 2, 3)
    paving(d, 2)


def draw_iron_door(is_open):
    def draw(d, x, y):
        arch(d, x, y, 20, 2)
        if is_open:
            for step in range(4):
                box(d, x + 4, y + 20 + step * 8, 12 - step * 3, 3, 1)
        else:
            for post in range(4, 16, 3):
                box(d, x + post, y + 6, 1, FLOOR - y - 6, 2)
            for bar in range(12, FLOOR - y, 12):
                box(d, x + 4, y + bar, 12, 2, 2)
            box(d, x + 12, y + 26, 3, 5, 3)
    return draw


def draw_library(d):
    planks(d, 0, 0, WIDTH, FLOOR, 1)
    arch(d, 8, 60, 24, 2)
    box(d, 40, 12, 112, 100, 2)
    for x in (42, 80, 118):
        for y in (32, 52, 72, 92):
            box(d, x, y - 16, 34 if x < 118 else 32, 16, 0)
            books(d, x, y, 34 if x < 118 else 32, (3, 1, 3, 3, 1))
    box(d, 12, 20, 20, 24, 2)                       # a map
    box(d, 14, 22, 16, 20, 3)
    for x, y in ((16, 26), (20, 30), (24, 27), (21, 36)):
        box(d, x, y, 4, 1, 0)
    box(d, 86, 80, 20, 4, 3)                        # a lectern
    box(d, 88, 76, 7, 4, 3)
    box(d, 97, 76, 7, 4, 3)
    box(d, 94, 84, 4, 28, 1)
    box(d, 90, 108, 12, 4, 1)
    floor(d, FLOOR, 2)


def draw_bookcase(is_open):
    def draw(d, x, y):
        box(d, x, y, 32, FLOOR - y, 2)
        if is_open:
            box(d, x + 6, y + 4, 20, FLOOR - y - 4, 0)
            for step in range(4):
                box(d, x + 10, y + 24 + step * 8, 14 - step * 2, 3, 1)
        else:
            for line in (20, 40):
                box(d, x + 2, y + line - 16, 28, 16, 0)
                books(d, x + 2, y + line, 28, (3, 3, 1))
            planks(d, x + 2, y + 44, 28, FLOOR - y - 46, 1, step=14)
    return draw


def draw_workshop(d):
    bricks(d, 0, 0, WIDTH, FLOOR, 1)
    arch(d, 8, 60, 24, 2)
    for y in (28, 52):
        shelf(d, 44, y, 52, 2)
        for number, x in enumerate(range(46, 94, 8)):
            height = (8, 12, 10)[(number + y) % 3]
            box(d, x, y - height + 4, 5, height - 4, 3)
            box(d, x + 1, y - height, 2, 4, 3)
    box(d, 112, 48, 36, 64, 2)                      # the furnace
    box(d, 124, 0, 12, 48, 2)
    box(d, 118, 72, 24, 24, 0)
    for x, height in ((120, 8), (124, 14), (129, 18), (134, 12), (138, 7)):
        box(d, x, 96 - height, 3, height, 3)
    box(d, 112, 60, 36, 2, 0)
    box(d, 44, 84, 56, 4, 2)                        # a table
    for x in (46, 95):
        box(d, x, 88, 3, 24, 2)
    d.ellipse((50, 68, 62, 84), fill=3)             # an alembic
    box(d, 55, 60, 3, 10, 3)
    box(d, 58, 60, 16, 2, 3)
    box(d, 72, 62, 2, 14, 3)
    box(d, 68, 76, 10, 8, 3)
    box(d, 84, 80, 10, 4, 3)
    paving(d, 1)


def draw_bedroom(d):
    planks(d, 0, 0, WIDTH, FLOOR, 1, step=16)
    box(d, 0, 0, WIDTH, 6, 2)
    arch(d, 8, 60, 24, 2)
    window(d, 44, 20, 20, 36, 2)
    box(d, 40, 16, 4, 44, 3)                        # curtains
    box(d, 64, 16, 4, 44, 3)
    box(d, 76, 24, 44, 6, 2)                        # the bed
    box(d, 78, 30, 40, 30, 3)
    for x in range(84, 118, 8):
        box(d, x, 30, 1, 30, 0)
    box(d, 76, 24, 3, 88, 2)
    box(d, 117, 24, 3, 88, 2)
    box(d, 79, 84, 38, 18, 3)
    box(d, 79, 84, 38, 2, 0)
    box(d, 82, 74, 14, 10, 2)
    box(d, 79, 102, 38, 6, 2)
    floor(d, FLOOR, 2)


def draw_wardrobe(is_open):
    def draw(d, x, y):
        if is_open:
            stairs_up(d, x, y, 28, 2, 3)
        else:
            box(d, x, y, 28, FLOOR - y - 2, 2)
            box(d, x + 13, y + 4, 1, FLOOR - y - 8, 0)
            for panel in (3, 16):
                box(d, x + panel, y + 8, 9, 22, 3)
                box(d, x + panel, y + 36, 9, 22, 3)
            box(d, x + 11, y + 32, 1, 4, 3)
            box(d, x + 15, y + 32, 1, 4, 3)
    return draw


def draw_chapel(d):
    bricks(d, 0, 0, WIDTH, FLOOR, 1)
    arch(d, 8, 60, 24, 2)
    d.ellipse((64, 4, 95, 48), fill=2)              # stained glass
    box(d, 64, 24, 32, 40, 2)
    d.ellipse((67, 8, 92, 46), fill=3)
    box(d, 67, 26, 26, 34, 3)
    box(d, 79, 8, 2, 52, 0)
    for y in (24, 40):
        box(d, 67, y, 26, 2, 0)
    box(d, 60, 88, 40, 24, 2)                       # the altar
    box(d, 56, 84, 48, 5, 3)
    box(d, 76, 94, 8, 12, 3)
    for x in (60, 96):
        box(d, x, 72, 3, 12, 3)
    box(d, 44, 0, 2, 84, 3)                         # the bell rope
    box(d, 43, 80, 4, 6, 3)
    box(d, 120, 88, 24, 24, 2)                      # the statue of a knight
    box(d, 118, 86, 28, 3, 2)
    box(d, 124, 44, 16, 42, 2)
    box(d, 128, 32, 8, 12, 2)
    box(d, 129, 36, 6, 1, 0)
    box(d, 131, 50, 2, 34, 3)
    box(d, 128, 56, 8, 2, 3)
    box(d, 126, 94, 12, 12, 0)
    paving(d, 1)


def draw_dungeon(d):
    bricks(d, 0, 0, WIDTH, FLOOR, 1)
    stairs_up(d, 8, 60, 24, 2, 3)
    for x in (44, 104):
        torch(d, x, 36, 2, 3)
    for x in (56, 92):                              # chains
        for y in range(0, 48, 6):
            box(d, x + (y // 6) % 2, y, 2, 4, 2)
        box(d, x - 1, 48, 5, 3, 2)
    arch(d, 128, 60, 24, 2)                         # the cell
    for x in range(132, 148, 4):
        box(d, x, 66, 1, 46, 3)
    box(d, 40, 104, 12, 8, 2)                       # bones
    box(d, 42, 98, 8, 6, 3)
    box(d, 43, 100, 2, 2, 0)
    box(d, 47, 100, 2, 2, 0)
    paving(d, 1)


def draw_treasury_door(is_open):
    def draw(d, x, y):
        box(d, x, y, 32, FLOOR - y, 2)
        box(d, x + 4, y + 4, 24, FLOOR - y - 4, 0)
        if is_open:
            box(d, x + 4, y + 4, 4, FLOOR - y - 4, 3)
            box(d, x + 14, FLOOR - 10, 10, 6, 3)
            box(d, x + 16, FLOOR - 13, 6, 3, 3)
        else:
            box(d, x + 5, y + 5, 22, FLOOR - y - 5, 3)
            for bolt in range(9, FLOOR - y, 10):
                box(d, x + 7, y + bolt, 18, 1, 0)
            box(d, x + 12, y + 20, 8, 10, 2)        # a stone face
            box(d, x + 13, y + 23, 2, 2, 0)
            box(d, x + 17, y + 23, 2, 2, 0)
            box(d, x + 14, y + 27, 4, 1, 0)
    return draw


def draw_cell(d):
    bricks(d, 0, 0, WIDTH, FLOOR, 1)
    arch(d, 8, 60, 24, 2)
    window(d, 76, 16, 24, 20, 2, bar=False)
    for x in (82, 88, 94):
        box(d, x, 16, 1, 20, 2)
    box(d, 108, 84, 44, 5, 2)                       # a bunk
    box(d, 110, 89, 3, 23, 2)
    box(d, 146, 89, 3, 23, 2)
    box(d, 110, 80, 14, 4, 3)
    for number in range(9):                         # days counted on the wall
        box(d, 116 + number * 3, 56 + number % 2, 1, 8, 3)
    box(d, 48, 100, 12, 12, 2)                      # a bucket
    box(d, 47, 98, 14, 2, 3)
    paving(d, 1)


def draw_treasury(d):
    bricks(d, 0, 0, WIDTH, FLOOR, 1)
    arch(d, 8, 60, 24, 2)
    for x in (44, 120):                             # chests
        box(d, x, 88, 28, 24, 2)
        box(d, x, 96, 28, 1, 0)
        box(d, x + 12, 94, 4, 6, 3)
        box(d, x + 2, 82, 24, 6, 3)
        for coin in range(4, 24, 5):
            box(d, x + coin, 80, 3, 2, 3)
    for y in range(100, FLOOR, 2):                  # gold
        box(d, 74 - (y - 98) // 2, y, 6 + (y - 98), 2, 3)
        box(d, 108 - (y - 98) // 2, y, 4 + (y - 98), 2, 3)
    box(d, 84, 72, 20, 4, 2)                        # the pedestal
    box(d, 88, 76, 12, 30, 2)
    box(d, 91, 76, 1, 30, 0)
    box(d, 84, 106, 20, 6, 2)
    for x in (52, 128):
        torch(d, x, 32, 2, 3)
        box(d, x - 8, 60, 20, 12, 2)                # shields
        box(d, x - 6, 62, 16, 8, 3)
        box(d, x + 1, 60, 2, 12, 2)
    paving(d, 1)


def draw_crown(d, x, y):
    box(d, x + 2, y + 9, 12, 6, 3)
    for tooth in (2, 7, 12):
        box(d, x + tooth, y + 4, 2, 5, 3)
    for stone in (4, 7, 10):
        box(d, x + stone, y + 11, 2, 2, 2)


# --- sprites -----------------------------------------------------------------

GUARD = """
...22...
..2222..
.222222.
.222222.
.211112.
..1111..
...11...
.222222.
22222222
22122122
21222212
21222212
21222212
11222211
..2222..
..2222..
..2..2..
..2..2..
..2..2..
..2..2..
..2..2..
..1..1..
.11..11.
.11..11.
"""
COOK = """
..2222..
.222222.
.222222.
..2222..
.111111.
.1.11.1.
.111111.
..1..1..
...11...
.111111.
11222211
11222211
11222211
1.2222.1
1.2222.1
..2222..
.122221.
.122221.
.122221.
.122221.
.122221.
.111111.
..1..1..
.11..11.
"""
ALCHEMIST = """
...22...
...22...
..2222..
..2222..
.222222.
22222222
..1111..
..1..1..
..1111..
..2222..
.222222.
22222222
22222222
12222221
12222221
..2222..
..2222..
.222222.
.222222.
.222222.
.222222.
22222222
22222222
.11..11.
"""
GHOST = """
..1111..
.111111.
.1.11.1.
.1.11.1.
.111111.
..1..1..
..1111..
.111111.
11111111
11111111
1.1111.1
1.1111.1
..1111..
..1111..
..11111.
...1111.
...1111.
....111.
.....11.
......1.
"""
QUEEN = """
.2.22.2.
.222222.
..1111..
.1.11.1.
.111111.
.111111.
2.1111.2
2..11..2
.222222.
22222222
22122122
11222211
1.2222.1
..2222..
..2222..
.222222.
.222222.
.222222.
22222222
22222222
22222222
22222222
22222222
.2.22.2.
"""
GOAT = """
.1....1.
.11..11.
..1111..
.1.11.1.
.111111.
..1111..
..1221..
...22...
.111111.
11111111
11111111
11111111
.1.11.1.
.1.11.1.
.1.11.1.
.2.22.2.
"""


TITLE = """
........................................
..*..............................*......
................*.......................
......................*.................
.....*............................*.....
...#####..###..#...#.#####.#...#........
......#..#...#.##.##.#.....#..#.........
.....#...#####.#.#.#.####..###..........
....#....#...#.#...#.#.....#..#.........
...#####.#...#.#...#.#####.#...#........
........................................
........................................
...................##...................
........#..........##..........#........
........#.........####.........#........
.......###.......######.......###.......
......#####......#.##.#......#####......
......#.#.#.#.#.########.#.#.#.#.#......
......############################......
......############....############......
......###########......###########......
########################################
........................................
...........Naciśnij przycisk............
""".strip("\n").splitlines()
TITLE_CODES = {".": 0, "#": 128, "*": 10}


def title_screen():
    """In screen codes; the last line is plain text."""
    lines = [[TITLE_CODES[char] for char in line] for line in TITLE[:-1]]
    lines.append([screen_code(char.replace(".", " ")) for char in TITLE[-1]])
    rows = ",\n    ".join(str(line) for line in lines)
    (GAME / "title_screen.json").write_text(
        f'{{\n  "back": 0,\n  "text": 14,\n  "border": 0,\n  "tiles": [\n    {rows}\n  ]\n}}\n', encoding="utf-8")


def halves(name, column, row, width, height, draw):
    """An object in both zones of the screen is two objects, one for each charset."""
    top = 9 - row
    return {f"{name}_gora": (column, row, width, top, draw),
            f"{name}_dol": (column, 9, width, height - top, lambda d, x, y: draw(d, x, y - 8 * top))}


def both(closed, opened, place, draw):
    return halves(closed, *place, draw(False)) | halves(opened, *place, draw(True))


def breathe(lines):
    """The head sinks by one line."""
    return ["0" * 8] + lines[:7] + lines[8:]


def chew(lines):
    return [*lines[:5], lines[6], lines[5], *lines[7:]]


def float_up(lines):
    return [*lines[1:], "0" * 8]


if __name__ == "__main__":
    draw_wieza.GAME = GAME
    for folder in ("charsets", "prefabs", "sprites"):
        shutil.rmtree(GAME / folder, ignore_errors=True)
    title_screen()
    room("droga", draw_road, {"list": (17, 7, 3, 2, draw_letter)},  # three bands, so that the path can be brown
         ("niebo", 7, [144, 180, 6, 26]), ("las", 7, [146, 178, 6, 24]), ("trawa", 4, [0, 196, 24, 26]))
    room("most", draw_bridge, both("krata", "krata_otwarta", (23, 5, 10, 9), draw_portcullis), *halves_in([144, 132, 6, 22]))
    room("dziedziniec", draw_yard, {}, *halves_in([144, 4, 10, 38]))
    room("stajnia", draw_stable, {"hak": (25, 4, 2, 2, draw_hook)}, *halves_in([0, 34, 38, 26]))
    room("kuchnia", draw_kitchen, both("drzwi", "drzwi_otwarte", (33, 8, 6, 6), draw_wooden_door), *halves_in([0, 20, 4, 40]))
    room("spizarnia", draw_pantry, {"ser": (18, 5, 4, 2, draw_cheese), "swieca": (32, 5, 2, 2, draw_candle)}, *halves_in([0, 4, 36, 26]))
    room("sala", draw_hall, both("loch", "loch_otwarty", (34, 8, 5, 6), draw_iron_door), *halves_in([0, 4, 20, 54]))
    room("biblioteka", draw_library, both("regal", "regal_otwarty", (30, 8, 8, 6), draw_bookcase), *halves_in([0, 18, 22, 56]))
    room("pracownia", draw_workshop, {}, *halves_in([0, 4, 36, 202]))
    room("sypialnia", draw_bedroom, both("szafa", "szafa_odsunieta", (31, 6, 7, 8), draw_wardrobe), *halves_in([0, 84, 20, 90]))
    room("kaplica", draw_chapel, {}, *halves_in([0, 4, 8, 150]))
    room("lochy", draw_dungeon, both("wrota", "wrota_otwarte", (19, 8, 8, 6), draw_treasury_door), *halves_in([0, 2, 6, 24]))
    room("cela", draw_cell, {}, *halves_in([0, 146, 4, 152]))
    room("skarbiec", draw_treasury, {"korona": (22, 7, 4, 2, draw_crown)}, *halves_in([0, 4, 36, 28]))
    room("wieza", draw_tower, {}, *halves_in([144, 178, 6, 26]))
    sprite("straznik", [rows(GUARD), rows(GUARD, breathe)], 0x3A, 0x46, 50)
    sprite("kucharka", [rows(COOK), rows(COOK, breathe)], 0x3A, 0x0C, 40)
    sprite("alchemik", [rows(ALCHEMIST), rows(ALCHEMIST, breathe)], 0x3A, 0x56, 45)
    sprite("duch", [rows(GHOST), rows(GHOST, float_up)], 0x9C, 0x9C, 25)
    sprite("krolowa", [rows(QUEEN), rows(QUEEN, breathe)], 0x3A, 0x48, 55)
    sprite("koza", [rows(GOAT), rows(GOAT, chew)], 0x0A, 0x04, 20)
    shutil.copy(draw_wieza.Path(__file__).resolve().parents[1] / "examples/wieza/sprites/bohater.sprite.json",
                GAME / "sprites/bohater.sprite.json")
