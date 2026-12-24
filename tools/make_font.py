#!/usr/bin/env python3
"""Draws engine/font.fnt, the 128-character panel font (original artwork).

A glyph is up to six 5-pixel rows (hex), starting at screen line 1, with an
optional seventh row for descenders. Strokes are doubled in width because
single hi-res pixels shimmer on a TV. Characters after "=" are drawn as-is,
8 pixels wide.
"""

from pathlib import Path

GLYPHS = {
    " ": "00 00 00 00 00 00", "!": "04 04 04 04 00 04", '"': "0A 0A 00 00 00 00", "#": "0A 1F 0A 0A 1F 0A",
    "$": "0F 14 0E 05 1E 04", "%": "19 1A 04 08 13 13", "&": "0C 12 0C 15 12 0D", "'": "04 04 00 00 00 00",
    "(": "02 04 04 04 04 02", ")": "08 04 04 04 04 08", "*": "00 0A 04 1F 04 0A", "+": "00 04 04 1F 04 04",
    ",": "00 00 00 00 04 04 08", "-": "00 00 00 1F 00 00", ".": "00 00 00 00 00 04", "/": "01 02 02 04 08 08",
    "0": "0E 11 11 11 11 0E", "1": "04 0C 04 04 04 0E", "2": "0E 11 02 04 08 1F", "3": "1E 01 0E 01 01 1E",
    "4": "02 06 0A 12 1F 02", "5": "1F 10 1E 01 11 0E", "6": "0E 10 1E 11 11 0E", "7": "1F 01 02 04 04 04",
    "8": "0E 11 0E 11 11 0E", "9": "0E 11 11 0F 01 0E", ":": "00 04 00 00 04 00", ";": "00 04 00 00 04 04 08",
    "<": "02 04 08 08 04 02", "=": "00 00 1F 00 1F 00", ">": "08 04 02 02 04 08", "?": "0E 11 02 04 00 04",
    "@": "0E 11 17 17 10 0E", "[": "0E 08 08 08 08 0E", "\\": "10 08 08 04 02 02", "]": "0E 02 02 02 02 0E",
    "^": "04 0A 11 00 00 00", "_": "00 00 00 00 00 00 1F", "`": "08 04 00 00 00 00",
    "A": "0E 11 11 1F 11 11", "B": "1E 11 1E 11 11 1E", "C": "0E 11 10 10 11 0E", "D": "1E 11 11 11 11 1E",
    "E": "1F 10 1E 10 10 1F", "F": "1F 10 1E 10 10 10", "G": "0F 10 10 13 11 0F", "H": "11 11 1F 11 11 11",
    "I": "0E 04 04 04 04 0E", "J": "07 02 02 02 12 0C", "K": "12 14 18 14 12 11", "L": "10 10 10 10 10 1F",
    "M": "=C6 EE FE D6 C6 C6", "N": "=C6 E6 F6 DE CE C6", "O": "0E 11 11 11 11 0E", "P": "1E 11 11 1E 10 10",
    "Q": "0E 11 11 11 12 0D", "R": "1E 11 11 1E 12 11", "S": "0F 10 0E 01 01 1E", "T": "1F 04 04 04 04 04",
    "U": "11 11 11 11 11 0E", "V": "11 11 11 11 0A 04", "W": "=C6 C6 D6 FE EE C6", "X": "11 0A 04 04 0A 11",
    "Y": "11 11 0A 04 04 04", "Z": "1F 02 04 08 10 1F",
    "a": "00 0E 01 0F 11 0F", "b": "10 10 1E 11 11 1E", "c": "00 0F 10 10 10 0F", "d": "01 01 0F 11 11 0F",
    "e": "00 0E 11 1F 10 0E", "f": "06 08 1C 08 08 08", "g": "00 0F 11 11 0F 01 0E", "h": "10 10 1E 11 11 11",
    "i": "04 00 0C 04 04 0E", "j": "02 00 06 02 02 02 0C", "k": "10 12 14 18 14 12", "l": "0C 04 04 04 04 0E",
    "m": "=00 EC FE D6 D6 C6", "n": "00 1E 11 11 11 11", "o": "00 0E 11 11 11 0E", "p": "00 1E 11 11 1E 10 10",
    "q": "00 0F 11 11 0F 01 01", "r": "00 16 18 10 10 10", "s": "00 0F 10 0E 01 1E", "t": "08 1C 08 08 08 06",
    "u": "00 11 11 11 11 0F", "v": "00 11 11 11 0A 04", "w": "=00 C6 D6 D6 FE 6C", "x": "00 11 0A 04 0A 11",
    "y": "00 11 11 11 0F 01 0E", "z": "00 1F 02 04 08 1F",
    "{": "06 04 08 04 04 06", "|": "04 04 04 04 04 04", "}": "0C 04 02 04 04 0C", "~": "00 00 0D 16 00 00",
    "ł": "0C 05 06 0C 14 0E", "Ł": "10 12 14 18 10 1F",
}
ACUTE, DOT, OGONEK = 0x0C, 0x18, 0x06
MARKS = {"ć": ("c", ACUTE), "ń": ("n", ACUTE), "ó": ("o", ACUTE), "ś": ("s", ACUTE), "ź": ("z", ACUTE),
         "ż": ("z", DOT), "Ć": ("C", ACUTE), "Ń": ("N", ACUTE), "Ó": ("O", ACUTE), "Ś": ("S", ACUTE),
         "Ź": ("Z", ACUTE), "Ż": ("Z", DOT), "ą": ("a", OGONEK), "ę": ("e", OGONEK), "Ą": ("A", OGONEK),
         "Ę": ("E", OGONEK)}
POLISH = "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ"


def glyph(char: str) -> bytearray:
    if char in MARKS:
        base, mark = MARKS[char]
        rows = glyph(base)
        if mark == OGONEK:
            rows[7] = mark
        else:
            rows[0] = mark
        return rows
    text = GLYPHS[char]
    rows = bytearray(8)
    for y, value in enumerate(text.lstrip("=").split(), start=1):
        bits = int(value, 16)
        rows[y] = bits if text.startswith("=") else (bits << 2 | bits << 1)
    return rows


def screen_code(char: str) -> int:
    if char in POLISH:
        return 64 + POLISH.index(char)
    code = ord(char)
    return code - 32 if code < 96 else code


font = bytearray(1024)
for char in [*GLYPHS, *MARKS]:
    code = screen_code(char)
    font[code * 8 : code * 8 + 8] = glyph(char)
Path(__file__).resolve().parents[1].joinpath("engine/font.fnt").write_bytes(font)
