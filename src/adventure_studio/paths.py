"""Where the files lie that are not Python: the engine, the tools, the examples and the template."""

import os
from pathlib import Path

PACKAGED = Path(__file__).resolve().parent / "data"  # made by setup.py; the repository has none
INSTALLED = PACKAGED.is_dir()
ROOT = PACKAGED if INSTALLED else Path(__file__).resolve().parents[2]
ENGINE = ROOT / "engine"
EXAMPLES = ROOT / "examples"
TEMPLATE = ROOT / "templates/nowa_gra"
TOOLS = ROOT / ".tools"
USER = Path(os.environ.get("AAS_HOME") or Path.home() / ".atari_adventure_studio")  # what the program remembers
