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
    preview_command = commands.add_parser("preview", help="uruchom grę w oknie z podglądem stanu")
    preview_command.add_argument("project", type=Path)
    preview_command.add_argument("--room", help="zacznij w tej lokacji")
    edit_command = commands.add_parser("edit", help="otwórz edytor ekranów")
    edit_command.add_argument("project", type=Path, nargs="?", help="bez katalogu: lista gier")
    args = parser.parse_args(argv)
    if args.command == "edit":
        from .editor.window import run as run_editor

        return run_editor(args.project)
    if args.command == "preview":
        from .preview.session import Session
        from .preview.window import run

        return run(Session(args.project), args.room)
    try:
        result = build(args.project)
    except (ProjectError, EmulatorError) as error:
        print(f"Błąd: {error}", file=sys.stderr)
        return 1
    print(result.report)
    print(f"Gotowe: {result.xex}")
    return 0
