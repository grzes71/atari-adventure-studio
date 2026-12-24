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
