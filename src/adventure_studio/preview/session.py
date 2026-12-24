"""Builds a project and runs it in the emulator; knows nothing about windows."""

from __future__ import annotations

from pathlib import Path

from .. import abi
from ..builder import build
from ..emulator import Emulator, EmulatorError, Frame
from ..game_state import GameState
from ..model import Project
from .keys import Keys


BOOT_LIMIT = 600


def _skip_boot(emulator: Emulator) -> None:
    """Run up to the moment the engine puts the cursor in its first place."""
    for _ in range(BOOT_LIMIT):
        if emulator.peek(abi.STATE["CUR_X"], 2) == bytes([abi.CURSOR_START_X, abi.CURSOR_START_Y]):
            return
        emulator.frame()


class Session:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.keys = Keys()
        self.pal = True
        self.paused = False
        self.project: Project | None = None
        self.emulator: Emulator | None = None
        self._frame: Frame | None = None
        self._frame_time = 1 / 50

    def restart(self, room: str | None = None) -> None:
        """Build and start the game, in `room` if given. When it fails, the old game goes on."""
        result = build(self.root, start_room=room, out=self.root / "build/podglad")
        emulator = Emulator(result.xex, pal=self.pal)
        _skip_boot(emulator)
        self.close()
        self.project, self.emulator, self._frame = result.project, emulator, None
        self._frame_time = 1 / 50 if self.pal else 1 / 60
        self.keys.release_all()

    @property
    def frame_time(self) -> float:
        """Seconds a frame lasts in the running game."""
        return self._frame_time

    @property
    def state(self) -> GameState | None:
        return self._frame and GameState.read(self._frame.state, self.project)

    def step(self) -> Frame:
        if self.emulator is None:
            raise EmulatorError("Gra nie działa")
        if self._frame is None or not self.paused:
            self._frame = self.emulator.step(*self.keys.next_frame())
        return self._frame

    def close(self) -> None:
        if self.emulator:
            self.emulator.close()
            self.emulator = None
