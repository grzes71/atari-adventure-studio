import os
import signal
import subprocess
import sys

import pytest

from adventure_studio import abi, emulator
from adventure_studio.builder import build
from adventure_studio.emulator import SCREEN_WIDTH, Emulator, EmulatorError, tool_names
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


def test_colours_change_inside_a_line(assemble, tmp_path):
    """Otherwise the tests of the borders between bands would miss a change that comes too early."""
    source = tmp_path / "stripes.asm"
    source.write_text(" org $2000\nstart lda #0\n sta $d40e\n sta $d400\nloop inx\n stx $d01a\n jmp loop\n run start\n")
    with Emulator(assemble(source)) as emu:
        emu.frame(120)
        pixels = emu.step(0, 0, False).pixels
    line = pixels[100 * SCREEN_WIDTH : 101 * SCREEN_WIDTH]
    assert len(set(line)) > 5


def test_two_emulators_are_independent(assemble):
    xex = assemble(FIXTURES / "hello.asm")
    a, b = Emulator(xex), Emulator(xex)
    a.frame(120)
    assert a.peek(0x0600) == b"\x2a"
    assert b.peek(0x0600) != b"\x2a"


@pytest.mark.skipif(sys.platform == "win32", reason="there is no signal that stops a process")
def test_an_emulator_that_hangs_is_reported(assemble, monkeypatch):
    emu = Emulator(assemble(FIXTURES / "hello.asm"))
    monkeypatch.setattr(emulator, "REPLY_LIMIT", 0.2)
    os.kill(emu._process.pid, signal.SIGSTOP)
    with pytest.raises(EmulatorError, match="przestał odpowiadać"):
        emu.frame()
    emu.close()
    assert not emu._process.is_alive()


def test_missing_program_is_reported(tmp_path):
    with pytest.raises(EmulatorError, match="nothing.xex"):
        Emulator(tmp_path / "nothing.xex")


@pytest.mark.parametrize(
    "platform, names", [("win32", ("mads.exe", "atari800.dll")), ("linux", ("mads", "libatari800.so"))]
)
def test_tool_names(platform, names):
    assert tool_names(platform) == names


def test_project_path_with_spaces_and_polish_letters(mini):
    root = mini.rename(mini.with_name("Moja gra ąę"))
    result = build(root)
    assert result.xex == root / "build/Moja gra ąę.xex"
    emu = Emulator(result.xex)
    emu.frame(150)
    assert emu.peek(abi.STATE["MODE"])[0] == abi.MODE["IDLE"]


def test_tools_get_only_plain_relative_paths(mini, monkeypatch):
    """MADS and the emulator open files through the ANSI API of Windows."""
    commands = []
    run = subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda command, **kw: commands.append(command) or run(command, **kw))
    build(mini.rename(mini.with_name("Moja gra ąę")))
    assert all(argument.isascii() for argument in commands[0][1:])


def test_step_holds_the_stick_for_one_frame_and_returns_the_picture(play):
    player = play()
    before = player.state("CUR_X")
    for _ in range(20):
        frame = player.emu.step(1, 0, False)
    assert player.state("CUR_X") > before
    assert frame.state == player.emu.peek(abi.STATE["FLAGS"], abi.STATE_SIZE)
    assert len(frame.pixels) == 384 * 240
    assert (frame.pixels, player.emu.palette) == player.emu._call("screen")
    assert len(player.emu.palette) == 256


def test_tools_built_for_windows_are_found_in_the_sources(tmp_path, monkeypatch):
    (tmp_path / "windows").mkdir()
    (tmp_path / "windows/mads.exe").write_bytes(b"")
    monkeypatch.setattr(emulator, "TOOLS", tmp_path)
    monkeypatch.setattr(emulator.sys, "platform", "win32")
    monkeypatch.delenv("AAS_MADS", raising=False)
    monkeypatch.setenv("PATH", "")
    assert emulator.find_mads() == (tmp_path / "windows/mads.exe").resolve()


def test_reset_starts_the_computer_again(mini):
    COLDST = 0x244
    with Emulator(build(mini).xex) as emu:
        emu.frame(150)
        assert emu.peek(COLDST)[0] == 1
