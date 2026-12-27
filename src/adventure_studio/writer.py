"""Writes project files as YAML and JSON that people can read and compare."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import yaml
from pydantic import BaseModel

from .model import FOLDERS, ITEMS, PROJECT, SINGLE, TEXTS, file_name

LINE = 110


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True

    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)

    def represent_list(self, data):
        short = not any(isinstance(part, (dict, list)) for part in data)  # in one line, such as a place
        return self.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=short)


_Dumper.add_representer(list, _Dumper.represent_list)


def dump(model: BaseModel):
    return model.model_dump(mode="json", by_alias=True, exclude_unset=True)


def project_yaml(files: dict[str, BaseModel | bytes], paths: dict[str, str]) -> bytes:
    """project.yaml of a game made of these files, which are at these paths in its folder."""
    resources = {kind: paths[file] for kind, file in SINGLE.items() if file in paths}
    for folder, suffix in FOLDERS.items():
        names = sorted(file[len(folder) + 1 : -len(suffix)] for file in paths if file.startswith(f"{folder}/"))
        if names:
            resources[folder] = {name: paths[file_name(folder, name)] for name in names}
    data = {**dump(files[PROJECT]), "items": dump(files[ITEMS]), "texts": dump(files[TEXTS]), "resources": resources}
    return yaml.dump(data, Dumper=_Dumper, allow_unicode=True, sort_keys=False, default_flow_style=False,
                     width=LINE).encode("utf-8")


def to_json(model: BaseModel) -> str:
    """Only what was set, so a file that was read and written again keeps its content."""
    return format_json(dump(model)) + "\n"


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
