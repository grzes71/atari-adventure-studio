import shutil
import subprocess

import pytest

from adventure_studio import abi
from adventure_studio.assets import render_map
from adventure_studio.builder import build
from adventure_studio.cli import main
from adventure_studio.emulator import Emulator
from adventure_studio.model import ProjectError, load_project
from conftest import edit_json, list_files


@pytest.mark.parametrize("pal", [True, False])
def test_start_room_is_shown(mini, pal):
    project = load_project(mini)
    result = build(mini)
    with Emulator(result.xex, pal=pal) as emu:
        emu.frame(150)
        state = lambda name: emu.peek(abi.STATE[name])[0]  # noqa: E731
        assert state("MODE") == abi.MODE["IDLE"]
        assert state("ROOM") == 0
        assert (state("HERO_X"), state("HERO_Y")) == (10 * 4 + 2, 16 * 8 + 7)
        assert emu.peek(abi.CHARSETS[0], 1024) == project.charsets["a"]
        screen = emu.peek(abi.SCREEN, 720)
        background = render_map("pokoj", project)
        assert screen[:400] == background[:400]
        assert (screen[10 * 40 + 4], screen[16 * 40 + 30]) == (5, 20)  # closed door, key


def test_report_adds_up(mini):
    report = build(mini).report
    assert set(report.rooms) == {"pokoj", "sien"}
    assert report.data_used == sum(report.rooms.values()) + sum(report.charsets.values()) + report.shared
    assert report.data_used + report.data_free == sum(size for _, size in abi.REGIONS.values())
    assert report.data_free == sum(report.free.values())
    assert 0 < report.engine <= 0x2000


def test_data_that_does_not_fit_lists_room_sizes(mini):
    import random

    noise = random.Random(1)
    for n in range(40):
        (mini / f"charsets/z{n:02}.fnt").write_bytes(noise.randbytes(1024))
        shutil.copyfile(mini / "prefabs/tlo_sien.json", mini / f"prefabs/t{n:02}.json")
        edit_json(mini / f"prefabs/t{n:02}.json", lambda p, n=n: p.update(charset=f"z{n:02}"))

        def use(room, n=n):
            room.update(bands=[f"t{n:02}"], map=[], objects=[])

        name = mini / f"rooms/r{n:02}.json"
        name.write_text((mini / "rooms/pokoj.json").read_text(encoding="utf-8"), encoding="utf-8")
        edit_json(name, use)
    list_files(mini)
    with pytest.raises(ProjectError, match=r"zestaw znaków z\d\d: \d+ B"):
        build(mini)


def test_command_line_build(mini, capsys):
    assert main(["build", str(mini)]) == 0
    assert (mini / "build/mini.xex").is_file()
    assert "pokoj" in capsys.readouterr().out


def test_command_line_reports_project_errors(mini, capsys):
    (mini / "rooms/sien.json").unlink()
    assert main(["build", str(mini)]) == 1
    assert "rooms/sien.json" in capsys.readouterr().err


def test_second_build_packs_only_what_changed(mini, monkeypatch):
    import adventure_studio.builder as builder

    first = build(mini).xex.read_bytes()
    packed = []
    pack = builder.zx0_pack
    monkeypatch.setattr(builder, "zx0_pack", lambda data: packed.append(data) or pack(data))
    assert build(mini).xex.read_bytes() == first and packed == []
    edit_json(mini / "rooms/pokoj.json", lambda r: r.update(shared_color=2))
    build(mini, out=mini / "build/podglad")
    assert len(packed) == 1


def test_damaged_cache_is_packed_again(mini):
    first = build(mini).xex.read_bytes()
    for file in (mini / "build/cache").iterdir():
        file.write_bytes(file.read_bytes()[:5])
    assert build(mini).xex.read_bytes() == first


def test_mads_gets_no_standard_input(mini, monkeypatch):
    """In a Windows program without a console the inherited handle may be invalid."""
    options = {}
    run = subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda command, **kw: options.update(kw) or run(command, **kw))
    build(mini)
    assert options["stdin"] == subprocess.DEVNULL


def test_build_under_the_rom(mini, capsys):
    assert main(["build", "--under-rom", str(mini)]) == 0
    assert (mini / "build/rom_high.bin").stat().st_size > 0
