"""Builds a project and runs it in the emulator; knows nothing about windows."""

from __future__ import annotations

from pathlib import Path

from .. import abi
from ..builder import build
from ..emulator import Emulator, EmulatorError, Frame
from ..game_state import INVENTORY_NAME, GameState, flag_poke, item_poke, var_poke
from ..model import SCREEN_COLUMNS, Project
from .keys import Keys


BOOT_LIMIT = 600
PANEL_TOP, PANEL_ROWS, ANSWER_ROW = 144, 6, 2  # the first line of the panel; its first row with answers


def _skip_boot(emulator: Emulator) -> None:
    """Run up to the moment the engine puts the cursor in its first place."""
    for _ in range(BOOT_LIMIT):
        if emulator.peek(abi.STATE["CUR_X"], 2) == bytes([abi.CURSOR_START_X, abi.CURSOR_START_Y]):
            return
        emulator.frame()


def _restore(state: GameState, emulator: Emulator, project: Project) -> None:
    """Set what still exists in the project. The engine is just unpacking the first room, so its
    objects and its script will already see these values."""
    for name, value in state.flags.items():
        if name in project.config.flags:
            emulator.poke(*flag_poke(project, name, value, emulator.peek(abi.STATE["FLAGS"], abi.STATE_SIZE)))
    for name, value in state.vars.items():
        if name in project.config.vars:
            emulator.poke(*var_poke(project, name, value))
    for name, place in state.items.items():
        if name in project.items and (place in project.rooms or place in (None, INVENTORY_NAME)):
            emulator.poke(*item_poke(project, name, place))


class Session:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.keys = Keys()
        self.pal = True
        self.paused = False
        self.project: Project | None = None
        self.emulator: Emulator | None = None
        self._frame: Frame | None = None
        self._state: bytes | None = None
        self._frame_time = 1 / 50
        self._choosing = 0  # the address of the engine's variable
        self._answer: int | None = None  # the row of the answer that the mouse has chosen
        self._pushed = False

    def restart(self, room: str | None = None, keep: GameState | None = None) -> None:
        """Build and start the game, in `room` if given, with the flags, variables and items of `keep`.

        The title screen is shown only when the game starts from the beginning.
        When it fails, the old game goes on.
        """
        result = build(self.root, start_room=room, out=self.root / "build/podglad", title=keep is None)
        emulator = Emulator(result.xex, pal=self.pal)
        _skip_boot(emulator)
        if keep:
            _restore(keep, emulator, result.project)
        # The engine sets this a few frames later; `state` may be asked for it before that.
        start = list(result.project.rooms).index(result.project.config.start.room)
        emulator.poke(abi.STATE["ROOM"], bytes([start]))
        self.close()
        self.project, self.emulator, self._frame, self._state = result.project, emulator, None, None
        self._frame_time = 1 / 50 if self.pal else 1 / 60
        self.keys.release_all()
        self._choosing = result.labels["choosing"]
        self._answer = None

    @property
    def frame_time(self) -> float:
        """Seconds a frame lasts in the running game."""
        return self._frame_time

    @property
    def state(self) -> GameState | None:
        """The game's memory now; after the emulator has died, the last state seen."""
        if self.emulator:
            try:
                self._state = self.emulator.peek(abi.STATE["FLAGS"], abi.STATE_SIZE)
            except EmulatorError:
                pass
        return self._state and GameState.read(self._state, self.project)

    def set_flag(self, name: str, value: bool) -> None:
        state = self.emulator.peek(abi.STATE["FLAGS"], abi.STATE_SIZE)
        self.emulator.poke(*flag_poke(self.project, name, value, state))

    def set_var(self, name: str, value: int) -> None:
        self.emulator.poke(*var_poke(self.project, name, value))

    def move_item(self, name: str, place: str | None) -> None:
        self.emulator.poke(*item_poke(self.project, name, place))

    # --- the mouse ---------------------------------------------------------------

    def point(self, x: int, y: int) -> None:
        """Put the game's cursor here."""
        if self.emulator and not self.paused:
            self.emulator.poke(abi.STATE["CUR_X"], bytes([x, y]))

    def click(self, y: int, again: bool = False) -> None:
        """Press the button; among the answers of a dialog, choose the one in this line of the picture.

        The second click of a double one (`again`) chooses nothing: the first may have changed the answers.
        """
        if not self.emulator or self.paused:
            return
        rows = self._answer_rows()
        if rows is None:
            self.keys.click("fire")
        elif not again and (y - PANEL_TOP) // 8 in rows:
            self._answer = (y - PANEL_TOP) // 8

    def _answer_rows(self) -> dict[int, bool] | None:
        """The panel's rows with answers and whether each is the marked one; None when there are none to choose."""
        if not self.emulator.peek(self._choosing)[0]:
            return None
        panel = self.emulator.peek(abi.PANEL, PANEL_ROWS * SCREEN_COLUMNS)
        rows = {row: panel[row * SCREEN_COLUMNS :][:SCREEN_COLUMNS] for row in range(ANSWER_ROW, PANEL_ROWS)}
        found = {row: any(code & 0x80 for code in line) for row, line in rows.items() if any(line)}
        return found if any(found.values()) else None  # none in the node, or not marked yet

    def _choose(self) -> tuple[int, int, bool]:
        """The joystick for one frame on the way to the chosen answer; the game counts single pushes."""
        rows = self._answer_rows()
        if rows is None or self._answer not in rows:
            self._answer = None
            return 0, 0, False
        if self._pushed:
            self._pushed = False
            return 0, 0, False
        marked = next(row for row, now in rows.items() if now)
        if marked == self._answer:
            self._answer = None
            self.keys.click("fire")
            return self.keys.next_frame()
        self._pushed = True
        return 0, 1 if marked < self._answer else -1, False

    def step(self) -> Frame:
        if self.emulator is None:
            raise EmulatorError("Gra nie działa")
        if self._frame is None or not self.paused:
            self._frame = self.emulator.step(*(self.keys.next_frame() if self._answer is None else self._choose()))
            self._state = self._frame.state
        return self._frame

    def close(self) -> None:
        if self.emulator:
            self.emulator.close()
            self.emulator = None
