"""Plays a built game through the emulated joystick, the way a person would."""

from __future__ import annotations

from . import abi
from .builder import BuildResult
from .emulator import Emulator
from .game_state import GameState
from .logic import verb_center, verb_columns
from .model import Project

TAP_FRAMES = 4  # shorter than the engine's hold time, so the cursor jumps


class PlayerError(RuntimeError):
    pass


def _decode(codes: bytes, letters: dict[str, int]) -> str:
    polish = {code: letter for letter, code in letters.items() if 64 <= code < 97}  # not when it borrows a plain one
    text = ""
    for code in codes:
        code &= 0x7F
        if code in polish:
            text += polish[code]
        else:
            text += chr(code + 32) if code < 64 else chr(code)
    return text


class Player:
    def __init__(self, result: BuildResult, project: Project, pal: bool = True):
        self.project = project
        self._first_item = result.labels["first_item"]
        self.emu = Emulator(result.xex, pal=pal)

    def __enter__(self) -> "Player":
        return self

    def __exit__(self, *exc) -> None:
        self.emu.close()

    def state(self, name: str) -> int:
        return self.emu.peek(abi.STATE[name])[0]

    @property
    def game(self) -> GameState:
        return GameState.read(self.emu.peek(abi.STATE["FLAGS"], abi.STATE_SIZE), self.project)

    @property
    def room(self) -> str | None:
        return self.game.room

    def flag(self, name: str) -> bool:
        return self.game.flags[name]

    def var(self, name: str) -> int:
        return self.game.vars[name]

    def item_place(self, name: str) -> int:
        return self.emu.peek(abi.STATE["ITEMS"] + list(self.project.items).index(name))[0]

    def has(self, name: str) -> bool:
        return self.item_place(name) == abi.INVENTORY

    def wait_mode(self, *modes: str, limit: int = 1500) -> str:
        """Run until the engine is in one of the modes; return its name."""
        wanted = {abi.MODE[mode]: mode for mode in modes}
        for _ in range(limit):
            mode = self.state("MODE")
            if mode in wanted:
                return wanted[mode]
            self.emu.frame()
        raise PlayerError(f"po {limit} ramkach MODE = {self.state('MODE')}, oczekiwano {modes}")

    def run_until(self, condition, limit: int = 1500) -> int:
        """Run frame by frame until condition() holds; return the frame count."""
        for frame in range(limit):
            if condition():
                return frame
            self.emu.frame()
        raise PlayerError(f"warunek niespełniony po {limit} ramkach")

    def wait_idle(self, limit: int = 1500) -> None:
        self.wait_mode("IDLE", limit=limit)
        self.emu.frame(2)  # let the panel catch up

    def start(self) -> None:
        """Leave the title screen, if the game has one."""
        if self.project.title_screen:
            self.wait_mode("TITLE")
            self.click()

    def move_to(self, x: int, y: int) -> None:
        """Hold the stick until the cursor is within one pixel of the point."""
        for name, target, axis in (("CUR_X", x, 0), ("CUR_Y", y, 1)):
            step = target - self.state(name)
            if abs(step) < 2:
                continue
            sign = 1 if step > 0 else -1
            self.emu.joystick(*((sign, 0) if axis == 0 else (0, sign)), False)
            for _ in range(200):
                self.emu.frame()
                if (target - self.state(name)) * sign < 2:
                    break
            else:
                raise PlayerError(f"kursor nie dotarł do {name} = {target}")
            self.emu.joystick(0, 0, False)
            self.emu.frame(2)
        self.emu.frame(2)

    def tap(self, dx: int, dy: int) -> None:
        self.emu.joystick(dx, dy, False)
        self.emu.frame(TAP_FRAMES)
        self.emu.joystick(0, 0, False)
        self.emu.frame(3)

    def click(self) -> None:
        self.emu.joystick(0, 0, True)
        self.emu.frame(3)
        self.emu.joystick(0, 0, False)
        self.emu.frame(3)

    def hotspot_center(self, spot_id: str) -> tuple[int, int]:
        spot = next(s for s in self.project.rooms[self.room].hotspots if s.id == spot_id)
        x1, y1, x2, y2 = spot.rect
        return (x1 + x2 + 1) * 2, (y1 + y2 + 1) * 4

    def hotspot(self, spot_id: str) -> None:
        self.move_to(*self.hotspot_center(spot_id))
        self.click()

    def cell(self, column: int, row: int) -> None:
        self.move_to(column * 4 + 2, row * 8 + 4)
        self.click()

    def verb(self, name: str) -> None:
        verbs = self.project.config.verbs
        number = verbs.index(name)
        row, line = next((row, line) for row, line in enumerate(abi.PANEL_VERBS) if number in line)
        self.move_to(verb_center(verb_columns(verbs)[line.index(number)]), (19 + row) * 8 + 4)
        self.click()

    def item(self, name: str) -> None:
        carried = [item for item in self.project.items if self.has(item)]
        number = carried.index(name)
        if len(carried) > abi.PANEL_SLOTS:
            page, number = divmod(number, abi.PANEL_SLOTS - 1)
            while self.emu.peek(self._first_item)[0] != page * (abi.PANEL_SLOTS - 1):
                self._slot(abi.PANEL_SLOTS - 1)
                self.emu.frame(3)
        self._slot(number)

    def _slot(self, number: int) -> None:
        self.move_to(number % 4 * 40 + 20, (21 + number // 4) * 8 + 4)
        self.click()

    def read_panel(self) -> list[str]:
        codes = self.emu.peek(abi.PANEL, 240)
        return [_decode(codes[i : i + 40], self.project.config.letter_codes) for i in range(0, 240, 40)]
