"""The program with windows; pip makes a command of it that opens no console."""

from __future__ import annotations

import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    """Open the game in the given folder or, without one, the list of games."""
    from .editor.window import run

    argv = sys.argv[1:] if argv is None else argv
    return run(Path(argv[0]) if argv else None)
