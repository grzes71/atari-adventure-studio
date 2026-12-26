"""Making a new game and remembering the ones opened lately."""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from .. import paths
from ..errors import ProjectError
from ..model import CONFIG_FILES, read_file
from ..preview.settings import settings
from ..writer import save_file, to_json

EXAMPLE = paths.EXAMPLES / "wieza"
EXAMPLES = [EXAMPLE, paths.EXAMPLES / "zamek"]
MAX_RECENT = 8


def create_game(folder: Path) -> None:
    """Fill a new or empty folder with the smallest game that works; the folder gives it its title."""
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ProjectError(folder.name, "", "ten katalog nie jest pusty; wybierz albo utwórz pusty")
    try:
        shutil.copytree(paths.TEMPLATE, folder, dirs_exist_ok=True, ignore=shutil.ignore_patterns("build"))
        config = read_file(folder, "project.json").model_copy(update={"title": folder.name})
        save_file(folder / "project.json", to_json(config).encode("utf-8"))
    except OSError as error:
        raise ProjectError(folder.name, "", f"nie można utworzyć gry: {error.strerror or error}") from error


def example_copy(example: Path) -> Path:
    """Where the user's own copy of an example belongs; an update of the program replaces the original."""
    documents = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
    return Path(documents) / "Atari Adventure Studio" / example.name


def own_game(folder: Path) -> Path:
    """The folder to work in: for an example of the installed program a copy, made when it is missing."""
    if not paths.INSTALLED or folder not in EXAMPLES:
        return folder
    copy = example_copy(folder)
    if not is_game(copy):
        try:
            shutil.copytree(folder, copy, ignore=shutil.ignore_patterns("build"))
        except OSError as error:
            raise ProjectError(folder.name, "", f"nie można skopiować przykładu do {copy}: "
                               f"{error.strerror or error}") from error
    return copy


def is_game(folder: Path) -> bool:
    return (folder / CONFIG_FILES[0]).is_file()


def recent_games() -> list[Path]:
    """Games opened lately that still exist, then the examples."""
    saved = settings().value("ostatnie") or []
    opened = [Path(path) for path in ([saved] if isinstance(saved, str) else saved)]
    examples = [copy if paths.INSTALLED and is_game(copy := example_copy(one)) else one for one in EXAMPLES]
    return [path for path in dict.fromkeys([*opened, *examples]) if is_game(path)]


def games_folder() -> Path:
    """Where to look for a game or make a new one: next to the one opened lately."""
    documents = Path(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation))
    lately = [path.parent for path in recent_games() if path not in EXAMPLES]
    return next((folder for folder in (*lately, documents / "Atari Adventure Studio", documents) if folder.is_dir()), Path.home())


def remember_game(folder: Path) -> None:
    others = [path for path in recent_games() if path not in (folder, *EXAMPLES)]
    settings().setValue("ostatnie", [str(path) for path in [folder, *others][:MAX_RECENT]])
