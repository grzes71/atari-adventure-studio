"""Everything that keeps a project from being built, except its total size."""

from __future__ import annotations

from .assets import check_overlaps, draw_prefab
from .errors import ProjectError
from .logic import compile_room, panel_label, shared_texts, used_animations, verb_columns
from .model import ITEMS, PROJECT, SCREEN_COLUMNS, SCREEN_ROWS, PlacedPrefab, Project, reference_problems


def find_problems(project: Project) -> list[ProjectError]:
    problems = reference_problems(project)
    broken = {problem.file for problem in problems}
    for name in project.rooms:
        if f"rooms/{name}.json" not in broken:
            problems += _placement_problems(name, project)
    if not problems:  # the compiler relies on correct references in all files
        try:
            used_animations(project)
        except ProjectError as problem:  # every room would report it again
            return [problem]
        labels = [(verb, PROJECT, verb) for verb in project.config.verbs]
        labels += [(item.name, ITEMS, name) for name, item in project.items.items()]
        for check in (*(lambda one=one: panel_label(*one) for one in labels), lambda: verb_columns(project.config.verbs), lambda: shared_texts(project),
                      *(lambda n=n: compile_room(n, project) for n in project.rooms)):
            try:
                check()
            except ProjectError as problem:
                problems.append(problem)
    return problems


def _placement_problems(name: str, project: Project) -> list[ProjectError]:
    room, problems = project.rooms[name], []
    placed = list(room.map)
    for obj in room.objects:
        placed += [PlacedPrefab(prefab=state.prefab, at=obj.at) for state in obj.states if state.prefab is not None]
    checks = [lambda one=one: draw_prefab(tiles, one, name, project) for one in placed]
    tiles = bytearray(SCREEN_COLUMNS * SCREEN_ROWS)
    for check in (*checks, lambda: check_overlaps(name, project)):
        try:
            check()
        except ProjectError as problem:
            problems.append(problem)
    return problems
