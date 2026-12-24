import json
import os
from pathlib import Path

import pytest

from adventure_studio.model import project_files, read_file
from adventure_studio.writer import save_file, to_json

EXAMPLE = Path(__file__).parents[1] / "examples/wieza"
JSON = [p.relative_to(EXAMPLE).as_posix() for p in project_files(EXAMPLE)
        if p.suffix == ".json" and p.parent.name != "sprites"]


@pytest.mark.parametrize("file", JSON)
def test_saved_example_has_the_same_content(file):
    text = to_json(read_file(EXAMPLE, file))
    assert json.loads(text) == json.loads((EXAMPLE / file).read_text(encoding="utf-8"))


def test_tiles_are_saved_one_row_a_line():
    lines = to_json(read_file(EXAMPLE, "prefabs/karczma_tlo_gora.json")).splitlines()
    assert len([line for line in lines if line.count(",") >= 39]) == 9


def test_failed_save_keeps_the_old_file(tmp_path, monkeypatch):
    path = tmp_path / "a.json"
    path.write_bytes(b"stare")

    def broken(*_):
        raise OSError("dysk pełny")

    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(OSError):
        save_file(path, b"nowe")
    assert path.read_bytes() == b"stare"
    assert list(tmp_path.iterdir()) == [path]


def test_saving_makes_the_folder(tmp_path):
    save_file(tmp_path / "rooms/a.json", b"x")
    assert (tmp_path / "rooms/a.json").read_bytes() == b"x"


def test_failed_save_removes_a_read_only_temporary_file(tmp_path, monkeypatch):
    """Windows neither replaces nor removes read-only files."""
    path = tmp_path / "a.json"
    path.write_bytes(b"stare")
    path.chmod(0o444)
    unlink = os.unlink

    def replace(*_):
        raise PermissionError(13, "Odmowa dostępu")

    def windows_unlink(name):
        if not os.stat(name).st_mode & 0o200:
            raise PermissionError(13, "Odmowa dostępu")
        unlink(name)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(os, "unlink", windows_unlink)
    with pytest.raises(PermissionError):
        save_file(path, b"nowe")
    monkeypatch.undo()
    assert list(tmp_path.iterdir()) == [path]
