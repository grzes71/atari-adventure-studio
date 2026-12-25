"""Headless Atari 800XL built on libatari800.

The library keeps all of its state in globals, so every Emulator runs in its
own process and is driven through a pipe.
"""

from __future__ import annotations

import ctypes
import multiprocessing
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

from . import abi
from .paths import TOOLS

SCREEN_WIDTH, SCREEN_HEIGHT = 384, 240
SOUND_RATE = 44100  # 16-bit samples, one channel
_JOY0, _TRIG0 = 8, 9  # byte offsets in input_template_t


class Frame(NamedTuple):
    pixels: bytes  # SCREEN_WIDTH x SCREEN_HEIGHT palette numbers
    state: bytes  # abi.STATE_SIZE bytes of the game's state
    sound: bytes  # samples at SOUND_RATE


class EmulatorError(RuntimeError):
    pass


def _find(env: str, name: str, on_path: bool) -> Path:
    built = TOOLS / "windows" / name if sys.platform == "win32" else TOOLS / name  # in the sources
    candidates = [os.environ.get(env), TOOLS / name, built, shutil.which(name) if on_path else None]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate).resolve()  # the tools run in other directories
    raise EmulatorError(f"Nie znaleziono {name}. Uruchom skrypty z katalogu tools/ albo ustaw {env}.")


def tool_names(platform: str) -> tuple[str, str]:
    """File names of MADS and of the emulator library."""
    return ("mads.exe", "atari800.dll") if platform == "win32" else ("mads", "libatari800.so")


def find_mads() -> Path:
    return _find("AAS_MADS", tool_names(sys.platform)[0], on_path=True)


def find_libatari800() -> Path:
    return _find("AAS_LIBATARI800", tool_names(sys.platform)[1], on_path=False)


def _serve(pipe, library: str, xex: str, pal: bool) -> None:
    # The emulator is chatty and writes a config file: give it a scratch home.
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)
    # It also opens files through the ANSI API on Windows, hence the short relative name.
    start = os.getcwd()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        os.environ["HOME"] = home
        shutil.copyfile(xex, Path(home, "game.xex"))
        os.chdir(home)
        try:
            _run(pipe, library, pal)
        finally:
            os.chdir(start)  # Windows cannot remove the current directory


def _run(pipe, library: str, pal: bool) -> None:
    lib = ctypes.CDLL(library)
    for name in ("main_memory", "screen"):
        getattr(lib, f"libatari800_get_{name}_ptr").restype = ctypes.POINTER(ctypes.c_ubyte)
    lib.libatari800_get_sound_buffer.restype = ctypes.c_void_p
    args = [b"atari800", b"-xl", b"-pal" if pal else b"-ntsc", b"-nobasic",
            b"-sound", b"-dsprate", str(SOUND_RATE).encode(), b"-audio16", b"game.xex"]
    ok = lib.libatari800_init(len(args), (ctypes.c_char_p * len(args))(*args))
    pipe.send(bool(ok))
    if not ok:
        return
    inputs = (ctypes.c_ubyte * 64)()
    lib.libatari800_clear_input_array(inputs)
    memory = lib.libatari800_get_main_memory_ptr()
    palette = [c & 0xFFFFFF for c in (ctypes.c_int * 256).in_dll(lib, "Colours_table")]

    def pixels() -> bytes:
        return ctypes.string_at(lib.libatari800_get_screen_ptr(), SCREEN_WIDTH * SCREEN_HEIGHT)

    def sound() -> bytes:
        return ctypes.string_at(lib.libatari800_get_sound_buffer(), lib.libatari800_get_sound_buffer_len())

    while True:
        try:
            command, *values = pipe.recv()
        except EOFError:
            return
        if command == "frame":
            for _ in range(values[0]):
                lib.libatari800_next_frame(inputs)
            pipe.send(None)
        elif command == "record":
            samples = []
            for _ in range(values[0]):
                lib.libatari800_next_frame(inputs)
                samples.append(sound())
            pipe.send(b"".join(samples))
        elif command == "joystick":
            inputs[_JOY0], inputs[_TRIG0] = values
            pipe.send(None)
        elif command == "peek":
            start, size = values
            pipe.send(bytes(memory[start : start + size]))
        elif command == "poke":
            start, data = values
            for offset, value in enumerate(data):
                memory[start + offset] = value
            pipe.send(None)
        elif command == "screen":
            pipe.send((pixels(), palette))
        elif command == "step":
            inputs[_JOY0], inputs[_TRIG0] = values
            lib.libatari800_next_frame(inputs)
            state = memory[abi.STATE["FLAGS"] : abi.STATE["FLAGS"] + abi.STATE_SIZE]
            pipe.send(Frame(pixels(), bytes(state), sound()))


def _stick(dx: int, dy: int, fire: bool) -> tuple[int, int]:
    return (dy < 0) | (dy > 0) << 1 | (dx < 0) << 2 | (dx > 0) << 3, int(fire)


class Emulator:
    def __init__(self, xex: Path, pal: bool = True):
        if not Path(xex).is_file():
            raise EmulatorError(f"Brak pliku programu: {xex}")
        context = multiprocessing.get_context("spawn")
        self._pipe, child = context.Pipe()
        self._process = context.Process(
            target=_serve, args=(child, str(find_libatari800()), str(xex), pal), daemon=True
        )
        self._process.start()
        child.close()
        if not self._reply():
            raise EmulatorError(f"Emulator nie uruchomił pliku {xex}")
        self.palette: list[int] = self._call("screen")[1]  # 256 colours, 0xRRGGBB

    def _reply(self):
        try:
            return self._pipe.recv()
        except (EOFError, ConnectionError) as error:
            raise EmulatorError("Proces emulatora zakończył się nieoczekiwanie") from error

    def _call(self, *message):
        try:
            self._pipe.send(message)
        except OSError as error:
            raise EmulatorError("Proces emulatora już nie działa") from error
        return self._reply()

    def frame(self, n: int = 1) -> None:
        self._call("frame", n)

    def record(self, n: int) -> bytes:
        """Run n frames and return their sound."""
        return self._call("record", n)

    def joystick(self, dx: int, dy: int, fire: bool) -> None:
        """Hold the stick: dx and dy are -1, 0 or 1; positive is right and down."""
        self._call("joystick", *_stick(dx, dy, fire))

    def step(self, dx: int, dy: int, fire: bool) -> Frame:
        """Run one frame with the stick held this way."""
        return self._call("step", *_stick(dx, dy, fire))

    def peek(self, addr: int, n: int = 1) -> bytes:
        return self._call("peek", addr, n)

    def poke(self, addr: int, data: bytes) -> None:
        self._call("poke", addr, data)

    def screenshot(self, path: Path) -> None:
        from PIL import Image

        pixels, palette = self._call("screen")
        image = Image.frombytes("P", (SCREEN_WIDTH, SCREEN_HEIGHT), pixels)
        image.putpalette([c >> shift & 255 for c in palette for shift in (16, 8, 0)])
        image.save(path)

    def close(self) -> None:
        self._pipe.close()
        self._process.join(timeout=2)
        if self._process.is_alive():
            self._process.terminate()

    def __enter__(self) -> "Emulator":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
