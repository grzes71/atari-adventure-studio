"""Builds a project and runs it in the emulator; knows nothing about windows."""

from __future__ import annotations

from pathlib import Path

from .. import abi
from ..builder import build
from ..emulator import Emulator, EmulatorError, Frame
from ..game_state import INVENTORY_NAME, GameState, flag_poke, item_poke, var_poke
from ..model import Project
from .keys import Keys


BOOT_LIMIT = 600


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

    def restart(self, room: str | None = None, keep: GameState | None = None) -> None:
        """Build and start the game, in `room` if given, with the flags, variables and items of `keep`.

        When it fails, the old game goes on.
        """
        result = build(self.root, start_room=room, out=self.root / "build/podglad")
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

    def step(self) -> Frame:
        if self.emulator is None:
            raise EmulatorError("Gra nie działa")
        if self._frame is None or not self.paused:
            self._frame = self.emulator.step(*self.keys.next_frame())
            self._state = self._frame.state
        return self._frame

    def close(self) -> None:
        if self.emulator:
            self.emulator.close()
            self.emulator = None
