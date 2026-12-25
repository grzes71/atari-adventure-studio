"""Writes project files as JSON that people can read and compare."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from pydantic import BaseModel

LINE = 110


def to_json(model: BaseModel) -> str:
    """Only what was set, so a file that was read and written again keeps its content."""
    return format_json(model.model_dump(mode="json", by_alias=True, exclude_unset=True)) + "\n"


def format_json(value, indent: int = 0) -> str:
    line = json.dumps(value, ensure_ascii=False)
    numbers = isinstance(value, list) and all(isinstance(part, int) for part in value)  # a row of tiles
    if not isinstance(value, (dict, list)) or numbers or indent + len(line) <= LINE:
        return line
    inner = indent + 2
    if isinstance(value, dict):
        parts = [f"{json.dumps(key, ensure_ascii=False)}: {format_json(part, inner)}" for key, part in value.items()]
        opening, closing = "{}"
    else:
        parts = [format_json(part, inner) for part in value]
        opening, closing = "[]"
    pad = "\n" + " " * inner
    return f"{opening}{pad}{f',{pad}'.join(parts)}\n{' ' * indent}{closing}"


def save_file(path: Path, data: bytes) -> None:
    """Replace the file in one step; after an error the old one is untouched."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        if path.exists():
            os.chmod(temporary, path.stat().st_mode)
        else:
            umask = os.umask(0)
            os.umask(umask)
            os.chmod(temporary, 0o666 & ~umask)
        os.replace(temporary, path)
    except BaseException:
        os.chmod(temporary, 0o600)  # Windows does not remove read-only files
        os.unlink(temporary)
        raise
