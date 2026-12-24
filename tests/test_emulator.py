import pytest

from adventure_studio.emulator import Emulator, EmulatorError
from conftest import FIXTURES


def test_program_runs_and_reads_joystick(assemble):
    emu = Emulator(assemble(FIXTURES / "hello.asm"))
    emu.frame(120)
    assert emu.peek(0x0600) == b"\x2a"
    emu.joystick(1, 0, True)
    emu.frame(3)
    assert emu.peek(0x0601, 2) == bytes([7, 0])
    emu.joystick(0, 0, False)
    emu.frame(3)
    assert emu.peek(0x0601, 2) == bytes([15, 1])


def test_two_emulators_are_independent(assemble):
    xex = assemble(FIXTURES / "hello.asm")
    a, b = Emulator(xex), Emulator(xex)
    a.frame(120)
    assert a.peek(0x0600) == b"\x2a"
    assert b.peek(0x0600) != b"\x2a"


def test_screenshot_has_atari_frame_size(assemble, tmp_path):
    from PIL import Image

    emu = Emulator(assemble(FIXTURES / "hello.asm"), pal=False)
    emu.frame(10)
    emu.screenshot(tmp_path / "shot.png")
    assert Image.open(tmp_path / "shot.png").size == (384, 240)


def test_missing_program_is_reported(tmp_path):
    with pytest.raises(EmulatorError, match="nothing.xex"):
        Emulator(tmp_path / "nothing.xex")
