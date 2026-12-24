"""Command line: aas build PROJECT_DIR"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .builder import build
from .emulator import EmulatorError
from .errors import ProjectError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aas", description="Atari Adventure Studio")
    commands = parser.add_subparsers(dest="command", required=True)
    build_command = commands.add_parser("build", help="zbuduj plik .xex z katalogu projektu")
    build_command.add_argument("project", type=Path)
    args = parser.parse_args(argv)
    try:
        result = build(args.project)
    except (ProjectError, EmulatorError) as error:
        print(f"Błąd: {error}", file=sys.stderr)
        return 1
    print(result.report)
    print(f"Gotowe: {result.xex}")
    return 0
