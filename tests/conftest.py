import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
import yaml

from adventure_studio.builder import build
from adventure_studio.emulator import find_mads
from adventure_studio.model import FOLDERS, OLD_FILES, SINGLE, file_name, load_project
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


def read_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def write_yaml(path: Path, data) -> None:
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def list_files(root: Path) -> None:
    """List in project.yaml what is in the game's folders now."""
    data = read_yaml(root / "project.yaml")
    data["resources"] = {kind: file for kind, file in SINGLE.items() if (root / file).exists()}
    for kind, suffix in FOLDERS.items():
        names = sorted(path.name.removesuffix(suffix) for path in (root / kind).glob(f"*{suffix}"))
        data["resources"][kind] = {name: file_name(kind, name) for name in names}
    write_yaml(root / "project.yaml", data)


def make_old(root: Path) -> None:
    """The game as version 1.4 would have saved it."""
    data = read_yaml(root / "project.yaml")
    del data["resources"]
    parts = {"items.json": data.pop("items"), "texts.json": data.pop("texts"), "project.json": data}
    assert parts.keys() == set(OLD_FILES.values())
    for file, part in parts.items():
        (root / file).write_text(json.dumps(part, ensure_ascii=False), encoding="utf-8")
    (root / "project.yaml").unlink()


def edit_json(path: Path, change) -> None:
    """Load a JSON file, let `change` modify the data, and save it back; the same for project.yaml and its sections."""
    if "project.yaml" in (path.name, path.parent.name):
        file = path if path.name == "project.yaml" else path.parent
        data = read_yaml(file)
        change(data if path == file else data[path.name])
        write_yaml(file, data)
        return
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
