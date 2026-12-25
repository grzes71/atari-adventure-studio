"""The game rules in Python: what each click of the player does to the state of the game.

Follows engine/script.asm and engine/dialog.asm. The hero's walking is left out:
every hotspot is taken as reachable.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Callable, Hashable, Iterator, NamedTuple

from .abi import GIVE_VERB, USE_VERB, VISIBLE_OPTIONS
from .logic import areas_apart
from .model import Action, Cell, Condition, Hotspot, Project, Rect, contains, walk_actions

ITEM_VERBS = USE_VERB, GIVE_VERB  # "use" and "give": only these wait for a target after a click on an item
CLOCK_PERIOD = 256  # steps of work between looks at the clock
INVENTORY = "*"  # an item's place; the others are a room's name and None, nowhere

Options = tuple[int, ...]  # answers chosen in dialogs, counted among the visible ones


class State(NamedTuple):
    room: str
    flags: frozenset[str]
    vars: tuple[int, ...]  # in the order of the project
    items: tuple[str | None, ...]
    part: int = 0  # of the walk areas, when they are not all connected


class Move(NamedTuple):
    room: str
    hotspot: str
    verb: str
    item: str | None
    options: Options


class Step(NamedTuple):
    """What a move does; without a state and an ending the game is stuck in a loop."""

    move: Move | None  # None: the game has just started
    rule: int
    state: State | None
    ending: str | None


class _Goto(NamedTuple):
    room: str
    part: int
    asks: str = "goto"  # a named tuple equals any other one with the same content


class _End(NamedTuple):
    text: str
    asks: str = "end"


STUCK = _End("")  # told apart by identity

# The state after a script and what the script asks for; the value is how the player got there.
Results = dict[tuple[State, "_Goto | _End | None"], Options]


class OutOfTime(Exception):
    pass


def _explore(start: dict[Hashable, Options], follow: Callable[[Hashable, Options], tuple[dict, Results]],
             where: Callable[[Hashable], State]) -> Results:
    """All results that can be reached; places from which none can be are stuck."""
    results: Results = {}
    paths, waiting = dict(start), deque(start)
    before: dict[Hashable, list[Hashable]] = {}
    leaving = []
    while waiting:
        place = waiting.popleft()
        following, found = follow(place, paths[place])
        for result, path in found.items():
            results.setdefault(result, path)
        if found:
            leaving.append(place)
        for other, path in following.items():
            before.setdefault(other, []).append(place)
            if other not in paths:
                paths[other] = path
                waiting.append(other)
    can_leave = set(leaving)
    while leaving:
        for place in before.get(leaving.pop(), ()):
            if place not in can_leave:
                can_leave.add(place)
                leaving.append(place)
    for place, path in paths.items():
        if place not in can_leave:
            results[where(place), STUCK] = path
            break
    return results


class Game:
    def __init__(self, project: Project, only_read: bool = True):
        """With `only_read` the state skips flags, variables and items that decide nothing."""
        self.project = project
        config = project.config
        self.look = config.verbs[-1]
        self.item_verbs = {config.verbs[number] for number in ITEM_VERBS}
        self.deadline: float | None = None  # by time.monotonic(); then a script raises OutOfTime
        self._work = 0
        self.cut_off: set[str] = set()  # rooms where a script leads the hero to a place without a way to it
        self.crowded: set[tuple[str, str]] = set()  # dialogs and nodes seen with more answers than can be shown
        self._vars = {name: number for number, name in enumerate(config.vars)}
        self._items = {name: number for number, name in enumerate(project.items)}
        read = self._names_read()
        self.used_items = read & project.items.keys()  # those that some rule or condition asks about
        if any(self._any_item_matters(spot) for room in project.rooms.values() for spot in room.hotspots):
            read |= project.items.keys()
        self._read = read if only_read else {*config.flags, *config.vars, *project.items}
        self._parts = {name: areas_apart(room.walk) for name, room in project.rooms.items()}
        self._cells = {id(spot): _cells(spot.rect) for room in project.rooms.values() for spot in room.hotspots}

    def part(self, room: str, cell: Cell) -> int:
        """The part of the room's walk areas that holds the cell."""
        areas = self.project.rooms[room].walk
        return next((part for area, part in zip(areas, self._parts[room]) if contains([area], cell)), 0)

    def _names_read(self) -> set[str]:
        project, read = self.project, set()

        def add(conditions: list[Condition]) -> None:
            read.update(one.value if isinstance(one.value, str) else one.value[0] for one in conditions)

        def scripts() -> Iterator[list[Action]]:
            for room in project.rooms.values():
                yield from (room.on_enter, room.on_exit)
                yield from (rule.actions for spot in room.hotspots for rule in spot.rules)
            for dialog in project.dialogs.values():
                yield from (option.actions for node in dialog.nodes.values() for option in node.options)

        for script in scripts():
            for action in walk_actions(script):
                add(action.if_ or [])
        for dialog in project.dialogs.values():
            for node in dialog.nodes.values():
                for option in node.options:
                    add(option.conditions)
        for room in project.rooms.values():
            for spot in room.hotspots:
                add(spot.conditions)
                for rule in spot.rules:
                    add(rule.conditions)
                    if rule.item:
                        read.add(rule.item)
        return read

    def _any_item_matters(self, spot: Hotspot) -> bool:
        """Whether holding anything reaches a rule that bare hands do not."""
        bare = {rule.verb for rule in spot.rules if rule.item is None}
        return None in bare and bare >= set(self.project.config.verbs[:-1])

    # --- conditions and scripts ----------------------------------------------

    def holds(self, conditions: list[Condition], state: State) -> bool:
        for condition in conditions:
            kind, value = condition.kind, condition.value
            if kind == "flag":
                good = value in state.flags
            elif kind == "not_flag":
                good = value not in state.flags
            elif kind == "var_eq":
                good = state.vars[self._vars[value[0]]] == value[1]
            elif kind == "var_gt":
                good = state.vars[self._vars[value[0]]] > value[1]
            elif kind == "has_item":
                good = state.items[self._items[value]] == INVENTORY
            else:
                good = state.items[self._items[value]] == state.room
            if not good:
                return False
        return True

    def _run(self, script: list[Action], state: State, path: Options) -> Results:
        results: Results = {(state, None): path}
        for action in script:
            after: Results = {}
            for (state, request), path in results.items():
                if request is None:
                    found = self._perform(action, state, path)
                else:  # a change of rooms or the end stops the script
                    found = {(state, request): path}
                for result, longer in found.items():
                    after.setdefault(result, longer)
            results = after
        return results

    def _tick(self) -> None:
        """One conversation may have more ways through it than there is time for."""
        self._work += 1
        if self._work % CLOCK_PERIOD == 0 and self.deadline is not None and time.monotonic() > self.deadline:
            raise OutOfTime

    def _perform(self, action: Action, state: State, path: Options) -> Results:
        self._tick()
        kind, value = action.kind, action.value
        if kind == "if_":
            return self._run(action.then if self.holds(value, state) else action.else_, state, path)
        if kind == "dialog":
            return self._talk(value, state, path)
        request = None
        if kind == "goto_room":
            request = _Goto(value.room, self.part(value.room, value.at))
        elif kind == "walk":
            if self.part(state.room, value) != state.part:
                self.cut_off.add(state.room)
        elif kind == "end_game":
            request = _End(value)
        elif kind in ("set_flag", "clear_flag"):
            if value in self._read:
                state = state._replace(flags=state.flags | {value} if kind == "set_flag" else state.flags - {value})
        elif kind in ("set_var", "add_var"):
            if value[0] in self._read:
                number = self._vars[value[0]]
                new = value[1] if kind == "set_var" else max(0, min(255, state.vars[number] + value[1]))
                state = state._replace(vars=_replaced(state.vars, number, new))
        elif kind in ("take", "drop", "remove_item"):
            if value in self._read:
                place = {"take": INVENTORY, "drop": state.room, "remove_item": None}[kind]
                state = state._replace(items=_replaced(state.items, self._items[value], place))
        return {(state, request): path}

    def _talk(self, name: str, state: State, path: Options) -> Results:
        dialog = self.project.dialogs[name]

        def follow(place, path):
            self._tick()
            node, state = place
            following, results = {}, {}
            visible = [option for option in dialog.nodes[node].options if self.holds(option.conditions, state)]
            if len(visible) > VISIBLE_OPTIONS:
                self.crowded.add((name, node))
                visible = visible[:VISIBLE_OPTIONS]
            if not visible:
                return {}, {(state, None): path}
            for number, option in enumerate(visible):
                for (after, request), longer in self._run(option.actions, state, (*path, number)).items():
                    if request is not None or option.next is None:
                        results.setdefault((after, request), longer)
                    else:
                        following.setdefault((option.next, after), longer)
            return following, results

        return _explore({(dialog.start, state): path}, follow, lambda place: place[1])

    def _change_rooms(self, results: Results) -> Results:
        """Carry out the changes of rooms that a script asks for, until none does."""
        if not any(isinstance(request, _Goto) for _, request in results):
            return results
        rooms = self.project.rooms

        def follow(place, path):
            state, request = place
            following, found = {}, {}
            for (left, stop), longer in self._run(rooms[state.room].on_exit, state, path).items():
                if stop is not None:
                    found.setdefault((left, stop), longer)
                    continue
                for result, longest in self._run(
                        rooms[request.room].on_enter, left._replace(room=request.room, part=request.part), longer).items():
                    (following if isinstance(result[1], _Goto) else found).setdefault(result, longest)
            return following, found

        moving = {result: path for result, path in results.items() if isinstance(result[1], _Goto)}
        found = {result: path for result, path in results.items() if result not in moving}
        return found | _explore(moving, follow, lambda place: place[0])

    # --- the player ----------------------------------------------------------

    def start(self) -> list[Step]:
        config, project = self.project.config, self.project
        state = State(config.start.room, frozenset(), tuple(config.vars.values()),
                      tuple(item.start for item in project.items.values()), self.part(config.start.room, config.start.at))
        results = self._change_rooms(self._run(project.rooms[state.room].on_enter, state, ()))
        return [_step(None, 0, result) for result in results]

    def moves(self, state: State) -> Iterator[Step]:
        """Every rule that can run now, once for each result; other clicks only show a text."""
        carried = [name for name, number in self._items.items() if state.items[number] == INVENTORY]
        covered = 0
        for spot in self.project.rooms[state.room].hotspots:
            if not self.holds(spot.conditions, state):
                continue
            cells = self._cells[id(spot)]
            if cells & ~covered:
                yield from self._use(spot, state, carried)
            covered |= cells

    def _use(self, spot: Hotspot, state: State, carried: list[str]) -> Iterator[Step]:
        rules = [(number, rule) for number, rule in enumerate(spot.rules) if self.holds(rule.conditions, state)]
        if not rules:
            return
        any_verb = any(rule.verb is None for _, rule in rules)
        named = {rule.item for _, rule in rules}
        in_reach = self.part(state.room, spot.stand) == state.part
        done = set()
        for verb in self.project.config.verbs:
            if not in_reach and verb != self.look:  # looking needs no walking
                continue
            if not (any_verb and verb != self.look or any(rule.verb == verb for _, rule in rules)):
                continue
            items = [name for name in carried if any_verb or name in named] if verb in self.item_verbs else []
            for item in (None, *items):
                for number, rule in rules:
                    if (verb != self.look and rule.item in (None, item)) if rule.verb is None else (
                            rule.verb == verb and rule.item == item):
                        if number not in done:
                            done.add(number)
                            results = self._change_rooms(self._run(rule.actions, state, ()))
                            for result, options in results.items():
                                yield _step(Move(state.room, spot.id, verb, item, options), number, result)
                        break


def _step(move: Move | None, rule: int, result: tuple[State, _End | None]) -> Step:
    state, request = result
    if request is None:
        return Step(move, rule, state, None)
    return Step(move, rule, None, None if request is STUCK else request.text)


def _replaced(values: tuple, number: int, value) -> tuple:
    return (*values[:number], value, *values[number + 1 :])


def _cells(rect: Rect) -> int:
    """The cells of a rectangle as bits of a number."""
    x1, y1, x2, y2 = rect
    row = (1 << (x2 + 1)) - (1 << x1)
    return sum(row << 40 * y for y in range(y1, y2 + 1))
