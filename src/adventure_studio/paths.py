"""Where the files lie that are not Python: the engine, the tools, the examples and the template."""

import os
import tomllib
from importlib import metadata
from pathlib import Path

PACKAGED = Path(__file__).resolve().parent / "data"  # made by setup.py; the repository has none
PAGE = "https://github.com/grzes71/atari-adventure-studio"
INSTALLED = PACKAGED.is_dir()
ROOT = PACKAGED if INSTALLED else Path(__file__).resolve().parents[2]
ENGINE = ROOT / "engine"
EXAMPLES = ROOT / "examples"
TEMPLATE = ROOT / "templates/nowa_gra"
TOOLS = ROOT / ".tools"
USER = Path(os.environ.get("AAS_HOME") or Path.home() / ".atari_adventure_studio")  # what the program remembers


def version() -> str:
    if INSTALLED:
        return metadata.version("atari-adventure-studio")
    # The metadata of an editable install would stay at the version from the day of installing.
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
