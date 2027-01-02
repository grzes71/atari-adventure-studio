"""Looks through everything the player can do: can the game be finished, and where can they get stuck."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

from .abi import VISIBLE_OPTIONS
from .assets import object_tiles, render_map
from .bands import band_at, room_bands, shared_color
from .errors import ProjectError
from .logic import areas_apart
from .model import ITEMS, PROJECT, SCREEN_COLUMNS, Project, Rule, contains
from .rules import ITEM_VERBS, Game, Move, OutOfTime, State, Step

SECONDS, MAX_STATES = 10.0, 300_000
FIRST_SEARCH = 0.2  # the part of the limits for finding any ending at all
MAX_DEAD_ENDS = 5

Parents = dict[State, "tuple[State, Move] | None"]


@dataclass
class Analysis:
    endings: dict[str, list[Move]] = field(default_factory=dict)  # by the text; the shortest known way
    dead_ends: list[list[Move]] = field(default_factory=list)  # the last move spoils the game
    loops: list[list[Move]] = field(default_factory=list)  # the last move never ends
    complete: bool = False
    states: int = 0
    rooms: set[str] = field(default_factory=set)
    rules_run: set[tuple[str, str, int]] = field(default_factory=set)
    crowded: set[tuple[str, str]] = field(default_factory=set)  # dialogs and nodes with too many answers at once
    cut_off: set[str] = field(default_factory=set)  # rooms where a script cannot lead the hero to its place


def analyse(project: Project, seconds: float = SECONDS, max_states: int = MAX_STATES) -> Analysis:
    """The project must have no wrong references."""
    game, result = Game(project), Analysis()
    started = time.monotonic()
    for search, part in (_find_any_ending, FIRST_SEARCH), (_look_through, 1):
        game.deadline = started + seconds * part
        try:
            search(game, result, int(max_states * part))
        except OutOfTime:  # already at the start of the game
            pass
    result.crowded, result.cut_off = game.crowded, game.cut_off
    return result


def _begin(game: Game, result: Analysis) -> Parents:
    parents: Parents = {}
    for step in game.start():
        if step.state:
            parents[step.state] = None
        elif step.ending is not None:
            result.endings[step.ending] = []
        elif [] not in result.loops:
            result.loops.append([])
    return parents


def _way(parents: Parents, state: State, last: Move) -> list[Move]:
    moves = [last]
    while parents[state]:
        state, move = parents[state]
        moves.append(move)
    return moves[::-1]


def _find_any_ending(game: Game, result: Analysis, max_states: int) -> None:
    """Always go on from the newest state: this finds an ending even when there are too many states."""
    parents = _begin(game, result)
    waiting = list(parents)
    while waiting and not result.endings and len(parents) < max_states and time.monotonic() < game.deadline:
        state = waiting.pop()
        for step in game.moves(state):
            if step.ending is not None:
                result.endings[step.ending] = _way(parents, state, step.move)
            elif step.state and step.state not in parents:
                parents[step.state] = state, step.move
                waiting.append(step.state)


def _look_through(game: Game, result: Analysis, max_states: int) -> None:
    """Go through all states, the closest first."""
    parents = _begin(game, result)
    waiting = deque(parents)
    before: dict[State, list[State]] = {}
    can_end: list[State] = []
    found: set[str] = set()
    loops: dict[str, tuple[State, Move]] = {}  # by the room
    while waiting and len(parents) <= max_states and time.monotonic() < game.deadline:
        state = waiting.popleft()
        ends = False
        try:
            for step in game.moves(state):
                move = step.move
                result.rules_run.add((move.room, move.hotspot, step.rule))
                if step.state is None:
                    ends |= _note_end(step, state, parents, result, found, loops)
                elif step.state != state:
                    before.setdefault(step.state, []).append(state)
                    if step.state not in parents:
                        parents[step.state] = state, move
                        waiting.append(step.state)
        except OutOfTime:
            waiting.append(state)  # not looked through to the end
        if ends:
            can_end.append(state)
    result.complete = not waiting
    result.states = min(len(parents), max_states)
    result.rooms = {state.room for state in parents}
    result.loops += [_way(parents, state, move) for state, move in loops.values()]
    result.dead_ends = _dead_ends(parents, before, [*can_end, *waiting])


def _note_end(step: Step, state: State, parents: Parents, result: Analysis, found: set[str],
              loops: dict[str, tuple[State, Move]]) -> bool:
    if step.ending is None:
        loops.setdefault(state.room, (state, step.move))
        return False
    if step.ending not in found:
        found.add(step.ending)
        result.endings[step.ending] = _way(parents, state, step.move)
    return True


def _dead_ends(parents: Parents, before: dict[State, list[State]], good: list[State]) -> list[list[Move]]:
    """Moves from a state that can still end the game to one that cannot.

    States not looked into are good, so what is found here is certain even in an incomplete search.
    """
    alive = set(good)
    while good:
        for state in before.get(good.pop(), ()):
            if state not in alive:
                alive.add(state)
                good.append(state)
    ways: dict[str, list[Move]] = {}
    for state, parent in parents.items():  # the closest first
        if state not in alive and parent and parent[0] in alive and parent[1].room not in ways:
            ways[parent[1].room] = _way(parents, *parent)
            if len(ways) == MAX_DEAD_ENDS:
                break
    return list(ways.values())


# --- the report --------------------------------------------------------------


def describe_move(move: Move, project: Project) -> str:
    spot = next(spot for spot in project.rooms[move.room].hotspots if spot.id == move.hotspot)
    item = f" {project.items[move.item].name}" if move.item else ""
    options = f" (odpowiedzi: {', '.join(str(n + 1) for n in move.options)})" if move.options else ""
    return f"{move.room}: {move.verb}{item} – {spot.name}{options}"


def summary(analysis: Analysis) -> str:
    """One line about finishing the game."""
    if analysis.endings:
        steps = min(map(len, analysis.endings.values()))
        text = f"Grę da się ukończyć (liczba kroków: {steps})"
    elif analysis.complete:
        text = "Gry nie da się ukończyć"
    else:
        text = "Nie znaleziono sposobu na ukończenie gry"
    return text if analysis.complete else f"{text}; wynik niepełny, sprawdzone stany gry: {analysis.states}"


def warnings(project: Project, analysis: Analysis | None) -> list[ProjectError]:
    """What does not stop the game from being built, but is probably a mistake."""
    if analysis is None:
        return _static_warnings(project)
    found = []
    if analysis.complete and not analysis.endings:
        found.append(ProjectError(PROJECT, "", "gry nie da się ukończyć"))
    for ways, text in ((analysis.dead_ends, "gry nie da się już ukończyć"), (analysis.loops, "gra utknie w pętli")):
        for moves in ways:
            if moves:
                last = moves[-1]
                found.append(ProjectError(f"rooms/{last.room}.json", last.hotspot,
                                          f"po ruchu „{describe_move(last, project)}” (krok {len(moves)}) {text}", rule=0))
            else:
                found.append(ProjectError(PROJECT, "start", f"zaraz po starcie {text}"))
    found += [ProjectError(f"dialogs/{name}.json", node, f"naraz pasuje więcej niż {VISIBLE_OPTIONS} odpowiedzi; "
                           f"gra pokaże tylko pierwsze {VISIBLE_OPTIONS}") for name, node in sorted(analysis.crowded)]
    if analysis.complete:
        for name, room in project.rooms.items():
            file = f"rooms/{name}.json"
            if name not in analysis.rooms:
                found.append(ProjectError(file, "", "do tej lokacji nie da się dojść"))
                continue
            for spot in room.hotspots:
                for number, rule in enumerate(spot.rules):
                    if (name, spot.id, number) not in analysis.rules_run and not _wrong_verb(project, rule):
                        found.append(ProjectError(file, spot.id, f"reguła {number + 1} nigdy nie działa",
                                                  rule=number + 1))
    return found + _static_warnings(project, analysis.cut_off if analysis.complete else None)


def _wrong_verb(project: Project, rule: Rule) -> bool:
    """Whether the rule wants an item with a verb that takes none."""
    return bool(rule.item and rule.verb) and project.config.verbs.index(rule.verb) not in ITEM_VERBS


def _static_warnings(project: Project, cut_off: set[str] | None = None) -> list[ProjectError]:
    """`cut_off` comes from a complete search, which has itself seen what is out of reach for the player."""
    use, give = (project.config.verbs[number] for number in ITEM_VERBS)
    used = Game(project).used_items
    found = [ProjectError(ITEMS, name, "przedmiot nie ma zastosowania w żadnej regule ani warunku")
             for name in project.items if name not in used]
    panel = project.config.panel
    if abs((panel.back & 14) - panel.text) < 4:
        found.append(ProjectError(PROJECT, "panel", "jasność liter panelu jest zbyt bliska jasności tła"))
    for name, room in project.rooms.items():
        file = f"rooms/{name}.json"
        if _uses_cursor_color(project, name):
            found.append(ProjectError(file, "shared_color", "tło lub obiekt używa koloru 4, który jest też kolorem kursora"))
        cursor = shared_color(room) & 0xFE  # the lowest bit of a colour does not count
        if any(cursor == band.colors[0] & 0xFE for band in room_bands(project, name)):
            found.append(ProjectError(file, "shared_color", "kolor 4 jest taki sam jak tło, więc kursora nie widać"))
        if cursor == panel.back & 0xFE:
            found.append(ProjectError(file, "shared_color", "kolor 4 jest taki sam jak tło panelu, więc nie widać na nim kursora"))
        if name in cut_off if cut_off is not None else len(set(areas_apart(room.walk))) > 1:
            found.append(ProjectError(file, "walk", "strefy ruchu nie łączą się ze sobą; bohater może nie dojść do celu"))
        for spot in room.hotspots:
            for number, rule in enumerate(spot.rules, start=1):
                if _wrong_verb(project, rule):
                    found.append(ProjectError(file, spot.id, f"reguła {number} nigdy nie działa: przedmiotu można użyć "
                                              f"tylko z czasownikami „{use}” i „{give}”", rule=number))
            if not spot.rules and not contains(room.walk, spot.stand):
                found.append(ProjectError(file, spot.id, "punkt dojścia leży poza strefami ruchu"))
    return found


def _uses_cursor_color(project: Project, name: str) -> bool:
    """Whether the room has pixels 3 in a tile with the high bit, which means colour 4."""
    room = project.rooms[name]
    tiles = set(enumerate(render_map(name, project)))
    for obj in room.objects:
        (column, row, width, _), states = object_tiles(obj, name, project)
        tiles |= {((row + number // width) * SCREEN_COLUMNS + column + number % width, tile)
                  for state in states for number, tile in enumerate(state)}
    bands = room_bands(project, name)
    for place, tile in tiles:
        if tile & 128:
            charset = band_at(bands, place // SCREEN_COLUMNS).charset
            start = (tile & 127) * 8
            if any(line & line >> 1 & 0b01010101 for line in project.charsets[charset][start : start + 8]):
                return True
    return False
