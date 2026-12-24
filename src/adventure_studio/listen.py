"""Records a sound the way the game plays it."""

from __future__ import annotations

import tempfile
from pathlib import Path

from . import abi
from .assets import encode_sound
from .builder import assemble, read_labels
from .emulator import Emulator, EmulatorError
from .model import Sound

BOOT_LIMIT = 600
TAIL = 3  # frames after the last step


class Listener:
    """Keeps the emulator running, because only its start takes long."""

    def __init__(self):
        self._emulator: Emulator | None = None
        self._labels: dict[str, int] = {}

    def record(self, sound: Sound) -> bytes:
        if self._emulator is None:
            self._start()
        try:
            self._emulator.poke(self._labels["LISTEN_SOUND"], encode_sound(sound))
            self._emulator.poke(self._labels["LISTEN_GO"], b"\1")
            return self._emulator.record(sum(step.frames for step in sound.steps) + TAIL)
        except EmulatorError:
            self.close()  # the next attempt starts a new one
            raise

    def _start(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            abi.write_inc(Path(folder, "abi.inc"))
            assemble("listen.asm", Path(folder))
            self._labels = read_labels(Path(folder, "labels.txt"))
            self._emulator = Emulator(Path(folder, "game.xex"))
            for _ in range(BOOT_LIMIT):
                self._emulator.frame()
                if self._emulator.peek(self._labels["LISTEN_READY"]) == b"\1":
                    return
        self.close()
        raise EmulatorError("Program do odsłuchu nie wystartował")

    def close(self) -> None:
        if self._emulator:
            self._emulator.close()
            self._emulator = None
