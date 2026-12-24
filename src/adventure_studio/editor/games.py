"""Making a new game and remembering the ones opened lately."""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QSettings

from ..errors import ProjectError
from ..model import CONFIG_FILES, read_file
from ..writer import save_file, to_json

ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = ROOT / "templates/nowa_gra"
EXAMPLE = ROOT / "examples/wieza"
MAX_RECENT = 8


def create_game(folder: Path) -> None:
    """Fill a new or empty folder with the smallest game that works; the folder gives it its title."""
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ProjectError(folder.name, "", "ten katalog nie jest pusty; wybierz albo utwórz pusty")
    try:
        shutil.copytree(TEMPLATE, folder, dirs_exist_ok=True, ignore=shutil.ignore_patterns("build"))
        config = read_file(folder, "project.json").model_copy(update={"title": folder.name})
        save_file(folder / "project.json", to_json(config).encode("utf-8"))
    except OSError as error:
        raise ProjectError(folder.name, "", f"nie można utworzyć gry: {error.strerror or error}") from error


def is_game(folder: Path) -> bool:
    return (folder / CONFIG_FILES[0]).is_file()


def _settings() -> QSettings:
    return QSettings(QSettings.IniFormat, QSettings.UserScope, "AtariAdventureStudio", "edytor")


def recent_games() -> list[Path]:
    """Games opened lately that still exist, then the example."""
    saved = _settings().value("ostatnie") or []
    paths = [Path(path) for path in ([saved] if isinstance(saved, str) else saved)]
    return [path for path in dict.fromkeys([*paths, EXAMPLE]) if is_game(path)]


def remember_game(folder: Path) -> None:
    others = [path for path in recent_games() if path not in (folder, EXAMPLE)]
    _settings().setValue("ostatnie", [str(path) for path in [folder, *others][:MAX_RECENT]])
