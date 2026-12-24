"""Command line: aas build, check, preview and edit; without a command the editor."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .builder import build
from .emulator import EmulatorError
from .errors import ProjectError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aas", description="Atari Adventure Studio")
    commands = parser.add_subparsers(dest="command")
    build_command = commands.add_parser("build", help="zbuduj plik .xex z katalogu projektu")
    build_command.add_argument("project", type=Path)
    build_command.add_argument("--under-rom", action="store_true",
                               help="umieść lokacje najpierw w pamięci pod ROM-em, do prób na Atari")
    check_command = commands.add_parser("check", help="sprawdź, czy grę da się ukończyć")
    check_command.add_argument("project", type=Path)
    preview_command = commands.add_parser("preview", help="uruchom grę w oknie z podglądem stanu")
    preview_command.add_argument("project", type=Path)
    preview_command.add_argument("--room", help="zacznij w tej lokacji")
    edit_command = commands.add_parser("edit", help="otwórz edytor ekranów")
    edit_command.add_argument("project", type=Path, nargs="?", help="bez katalogu: lista gier")
    args = parser.parse_args(argv)
    if args.command in (None, "edit"):
        from .editor.window import run as run_editor

        return run_editor(getattr(args, "project", None))
    if args.command == "preview":
        from .preview.session import Session
        from .preview.window import run

        return run(Session(args.project), args.room)
    if args.command == "check":
        return check(args.project)
    try:
        result = build(args.project, hidden_first=args.under_rom)
    except (ProjectError, EmulatorError) as error:
        print(f"Błąd: {error}", file=sys.stderr)
        return 1
    print(result.report)
    print(f"Gotowe: {result.xex}")
    return 0


def check(root: Path) -> int:
    """Print the problems, a way to finish the game and the warnings."""
    from .analysis import analyse, describe_move, summary, warnings
    from .model import read_project
    from .problems import find_problems

    try:
        project = read_project(root)
        problems = find_problems(project)
    except ProjectError as error:
        problems = [error]
    if problems:
        for problem in problems:
            print(f"Błąd: {problem}", file=sys.stderr)
        return 1
    analysis = analyse(project)
    print(summary(analysis))
    for text, moves in analysis.endings.items():
        print(f"\nZakończenie „{' '.join(text.split())}”:")
        for number, move in enumerate(moves, start=1):
            print(f"  {number}. {describe_move(move, project)}")
    for warning in warnings(project, analysis):
        print(f"Ostrzeżenie: {warning}")
    return 0 if analysis.endings else 1
