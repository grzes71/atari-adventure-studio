"""The contract between the builder and the 6502 engine.

Everything both sides must agree on is defined here; the engine gets it as a
generated abi.inc.
"""

from pathlib import Path

# Memory map
ENGINE = 0x2000
DATA, DATA_END = 0x4000, 0x9FFF
CHARSETS = (0xA800, 0xAC00, 0x9C00, 0x9800)  # the last two take memory for data, in games that need them
PANEL_FONT = 0xB000
MAX_BANDS = 4


def regions(slots: int = 2) -> dict[str, tuple[int, int]]:
    """Where rooms can be stored: address and size; the last two are under the system ROM.

    `slots` is how many charsets a room of the game has at most.
    """
    return {
        "main": (DATA, DATA_END + 1 - DATA - 1024 * max(0, slots - 2)),
        "rom_high": (0xD800, 0x27FA),  # up to the processor's vectors
        "rom_low": (0xC000, 0x1000),
    }


REGIONS = regions()
SCREEN = 0xB400
PANEL = SCREEN + 720
ROOM_BLOCK, ROOM_BLOCK_SIZE = 0xB800, 2048
# While the title screen is shown, around the font of the panel:
MUSIC_PLAYER = 0xA300  # up to TITLE_SCREEN
TITLE_SCREEN = 0xAC00
MUSIC_SONG, MUSIC_SONG_SIZE = 0xB400, 0x0C00
MUSIC_ZP = 0xE0  # 10 bytes on page zero, where only the system's arithmetic would look

# Game state; FLAGS..FACING is what a save file will hold
STATE = {
    "FLAGS": 0xA000,
    "VARS": 0xA020,
    "ITEMS": 0xA060,
    "ROOM": 0xA0A0,
    "HERO_X": 0xA0A1,
    "HERO_Y": 0xA0A2,
    "FACING": 0xA0A3,
    "MODE": 0xA0B0,
    "CUR_X": 0xA0B1,
    "CUR_Y": 0xA0B2,
    "HOVER": 0xA0B3,
    "VERB": 0xA0B4,
    "HELD": 0xA0B5,
    "TEXT_ID": 0xA0B6,
}
CURSOR_START_X, CURSOR_START_Y = 80, 72  # written when a game begins
STATE_SIZE = STATE["TEXT_ID"] + 1 - STATE["FLAGS"]
MODE = {"LOADING": 0, "IDLE": 1, "WALKING": 2, "TEXT": 3, "DIALOG": 4, "ENDED": 5, "TITLE": 6}

NONE = 0xFF
NOWHERE, INVENTORY = 0xFE, 0xFF
ANY_VERB = 0xFE
VERB_COUNT = 10
GO_VERB, TALK_VERB, USE_VERB, GIVE_VERB, LOOK_VERB = 0, 1, 2, 8, 9  # "go" is chosen by itself
PANEL_VERBS = (0, 1, 2, 6, 4), (8, 3, 9, 7, 5)  # the two rows of the panel, by the verbs' numbers
VISIBLE_OPTIONS = 4  # answers shown at once in a dialog
PANEL_SLOTS = 12  # items shown at once; with more, the last field leads to the next page
SHARED_TEXT = 0x80

COND = {"END": 0, "FLAG": 1, "NOT_FLAG": 2, "VAR_EQ": 3, "VAR_GT": 4, "HAS_ITEM": 5, "ITEM_HERE": 6}
OP = {
    "END": 0x00,
    "IF": 0x01,
    "JUMP": 0x02,
    "SET_FLAG": 0x03,
    "CLEAR_FLAG": 0x04,
    "SET_VAR": 0x05,
    "ADD_VAR": 0x06,
    "MOVE_ITEM": 0x07,
    "SAY": 0x08,
    "WALK": 0x09,
    "ANIM": 0x0A,
    "WAIT": 0x0B,
    "DIALOG": 0x0C,
    "GOTO_ROOM": 0x0D,
    "END_GAME": 0x0E,
    "SOUND": 0x0F,
}

# Offsets in the room block header
ROOM_SHARED_COLOR, ROOM_BAND_COUNT = 0, 1
ROOM_CHARSETS = 2  # the charset in each slot, NONE when it is not used
ROOM_BAND_ENDS, ROOM_BAND_PAGES, ROOM_BAND_COLORS = 6, 10, 14  # the last row, the charset's address, 4 colours
ROOM_OBJECTS, ROOM_HOTSPOTS, ROOM_WALK, ROOM_NPCS = 30, 32, 34, 36
ROOM_ENTER, ROOM_EXIT, ROOM_DIALOGS, ROOM_TEXTS = 38, 40, 42, 44
ROOM_HEADER = 46


def constants() -> dict[str, int]:
    plain = {k: v for k, v in globals().items() if k.isupper() and isinstance(v, int)}
    groups = {f"{prefix}_{k}": v for prefix, table in (("MODE", MODE), ("COND", COND), ("OP", OP))
              for k, v in table.items()}
    charsets = {f"CHARSET_{slot}": address for slot, address in enumerate(CHARSETS)}
    return {**{k: v for k, v in plain.items() if k != "NONE"}, "NONE": NONE, **charsets, **STATE, **groups}


def write_inc(path: Path) -> None:
    lines = [f"{name} = ${value:0{4 if value > 255 else 2}X}\n" for name, value in constants().items()]
    path.write_text("; Generated from abi.py\n" + "".join(lines), encoding="ascii")
