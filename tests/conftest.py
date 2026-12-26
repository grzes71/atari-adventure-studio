import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from adventure_studio.builder import build
from adventure_studio.emulator import find_mads
from adventure_studio.model import load_project
from adventure_studio.player import Player

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # windows without a screen
os.environ["AAS_HOME"] = tempfile.mkdtemp(prefix="aas-tests-")  # settings of the windows
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="aas-tests-")  # the same, up to version 1.3
FIXTURES = Path(__file__).parent / "fixtures"

ROOM = "rooms/pokoj.json"


@pytest.fixture
def assemble(tmp_path):
    def run(source: Path) -> Path:
        out = tmp_path / (source.stem + ".xex")
        subprocess.run([find_mads(), str(source), f"-o:{out}"], check=True, capture_output=True)
        return out

    return run


@pytest.fixture
def mini(tmp_path):
    """A writable copy of the smallest valid project."""
    root = tmp_path / "mini"
    shutil.copytree(FIXTURES / "mini", root)
    return root


def edit_json(path: Path, change) -> None:
    """Load a JSON file, let `change` modify the data, and save it back."""
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def play(mini):
    players = []

    def run(change=None, do=None, room=ROOM, wait="IDLE") -> Player:
        if do is not None:
            edit_json(mini / ROOM, lambda r: r["hotspots"][0].update(rules=[{"verb": "Otwórz", "do": do}]))
        if change:
            edit_json(mini / room, change)
        player = Player(build(mini), load_project(mini))
        players.append(player)
        player.wait_mode(wait)
        player.emu.frame(2)
        return player

    yield run
    for player in players:
        player.emu.close()
