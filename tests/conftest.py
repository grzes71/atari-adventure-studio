import json
import shutil
import subprocess
from pathlib import Path

import pytest

from adventure_studio.emulator import find_mads

FIXTURES = Path(__file__).parent / "fixtures"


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
