"""Compiles a room's rules, scripts, dialogs and walk areas into one block."""

from __future__ import annotations

from collections import deque

from . import abi
from .assets import NEWLINE, PAGE, TEXT_LINES, check_overlaps, encode_text, object_tiles
from .bands import Band, room_bands, room_charsets, shared_color
from .errors import ProjectError
from .model import MAX_ANIMATIONS, PROJECT, TEXTS, Action, Condition, Project, walk_actions

MAX_LOCAL_TEXTS = 128
MAX_SHARED_TEXTS = 127
DIALOG_TEXT_LINES = 2
PANEL_FIELD = 10  # items stand in four columns this wide
PANEL_WIDTH = 38  # from cell 1; cells 0 and 39 are margins

Area = tuple[int, int, int, int]


def _word(value: int) -> bytes:
    return value.to_bytes(2, "little")


def panel_label(text: str, file: str, item: str, letters: dict[str, int] | None = None) -> bytes:
    """A verb or item name for one panel field."""
    encoded = encode_text(text, file=file, letters=letters)[:-1]
    if not 0 < len(encoded) < PANEL_FIELD or max(encoded) >= 0x80:
        raise ProjectError(file, item, f"nazwa musi mieć od 1 do {PANEL_FIELD - 1} znaków")
    return encoded


def verb_columns(verbs: list[str]) -> list[tuple[int, int]]:
    """The first cell and the width of the panel's five columns, each as wide as the longer of its two verbs."""
    widths = [max(len(panel_label(verbs[number], PROJECT, verbs[number])) for number in pair)
              for pair in zip(*abi.PANEL_VERBS)]
    gaps = len(widths) - 1
    free = PANEL_WIDTH - sum(widths)
    if free < gaps:
        raise ProjectError(PROJECT, "verbs", "czasowniki nie mieszczą się w dwóch wierszach panelu; "
                           f"skróć najdłuższe, razem o {gaps - free}")
    starts = [1 + sum(widths[:number]) + min(free, 2 * gaps) * number // gaps for number in range(len(widths))]
    return list(zip(starts, widths))


def verb_center(column: tuple[int, int]) -> int:
    """Where the cursor stands on a verb, in its pixels, four to a cell."""
    return column[0] * 4 + column[1] * 2


def shared_texts(project: Project) -> list[str]:
    """Texts that stay in memory: default answers first, in verb order."""
    texts = [project.texts.defaults[verb] for verb in project.config.verbs]
    texts += [project.texts.shared[key] for key in sorted(project.texts.shared)]
    texts += [item.name for item in project.items.values()]
    texts += [item.look for item in project.items.values() if item.look and not item.look.startswith("@")]
    if len(texts) > MAX_SHARED_TEXTS:
        raise ProjectError(TEXTS, "shared", f"{len(texts)} wspólnych tekstów, razem z nazwami i opisami przedmiotów; "
                           f"limit to {MAX_SHARED_TEXTS}")
    return texts


def shared_text_id(reference: str, project: Project) -> int:
    """The number of an "@key" text."""
    return abi.SHARED_TEXT + len(project.config.verbs) + sorted(project.texts.shared).index(reference[1:])


def used_sounds(project: Project) -> list[str]:
    """The sounds in the game, in the order of their numbers."""
    scripts = [script for room in project.rooms.values()
               for script in (room.on_enter, room.on_exit, *(rule.actions for spot in room.hotspots for rule in spot.rules))]
    scripts += [option.actions for dialog in project.dialogs.values()
                for node in dialog.nodes.values() for option in node.options]
    return sorted({action.sound for script in scripts for action in walk_actions(script) if action.sound})


FACING = ["left", "right", "up", "down"]  # numbers in the engine


def used_animations(project: Project) -> list[tuple[str, str]]:
    """(sprite file, animation) pairs in the game; the hero's walk is number 0."""
    hero = project.config.hero
    used = [(hero.sprite, name) for name in hero.walks]
    for name, room in project.rooms.items():
        sprites = {0: hero.sprite} | {npc.actor: npc.sprite for npc in room.npcs}
        used += [(npc.sprite, npc.anim) for npc in room.npcs]
        scripts = [room.on_enter, room.on_exit]
        scripts += [rule.actions for spot in room.hotspots for rule in spot.rules]
        scripts += [option.actions for dialog in project.dialogs.values() if dialog.room == name
                    for node in dialog.nodes.values() for option in node.options]
        for script in scripts:
            used += [(sprites[a.anim.actor], a.anim.anim) for a in walk_actions(script) if a.anim]
    used = list(dict.fromkeys(used))
    if len(used) > MAX_ANIMATIONS:
        raise ProjectError(PROJECT, "sprites", f"gra używa {len(used)} animacji; limit to {MAX_ANIMATIONS}")
    return used


def _gate(a: Area, b: Area) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """A cell in `a` and a cell in `b` one straight step apart, or a common cell."""
    left, right = max(a[0], b[0]), min(a[2], b[2])
    top, bottom = max(a[1], b[1]), min(a[3], b[3])
    if left <= right and top <= bottom:
        cell = ((left + right) // 2, (top + bottom) // 2)
        return cell, cell
    if top <= bottom and left == right + 1:
        row = (top + bottom) // 2
        return ((a[2], row), (b[0], row)) if a[2] < b[0] else ((a[0], row), (b[2], row))
    if left <= right and top == bottom + 1:
        column = (left + right) // 2
        return ((column, a[3]), (column, b[1])) if a[3] < b[1] else ((column, a[1]), (column, b[3]))
    return None


def areas_apart(areas: list[Area]) -> list[int]:
    """For each area the number of the part it belongs to; the hero cannot walk from one part to another."""
    parts = [-1] * len(areas)
    for first in range(len(areas)):
        if parts[first] < 0:
            part, waiting = max(parts) + 1, [first]
            parts[first] = part
            while waiting:
                area = waiting.pop()
                for other in range(len(areas)):
                    if parts[other] < 0 and _gate(areas[area], areas[other]):
                        parts[other] = part
                        waiting.append(other)
    return parts


def walk_table(areas: list[Area]) -> bytes:
    """Areas, next-area matrix and gate matrix; gate [i][j] lies in area i."""
    n = len(areas)
    gates = {(i, j): _gate(areas[i], areas[j]) for i in range(n) for j in range(n) if i != j}
    hops = [[abi.NONE] * n for _ in range(n)]
    for goal in range(n):
        hops[goal][goal] = goal
        queue = deque([goal])
        while queue:
            area = queue.popleft()
            for other in range(n):
                if hops[other][goal] == abi.NONE and gates[other, area]:
                    hops[other][goal] = area
                    queue.append(other)
    out = bytearray([n])
    for area in areas:
        out += bytes(area)
    for row in hops:
        out += bytes(row)
    for i in range(n):
        for j in range(n):
            gate = gates.get((i, j))
            out += bytes(gate[0]) if gate else b"\0\0"
    return bytes(out)


class RoomCompiler:
    """Builds the block; every pointer is an offset from its start."""

    def __init__(self, name: str, project: Project):
        self.name = name
        self.project = project
        self.room = project.rooms[name]
        self.file = f"rooms/{name}.json"
        self.data = bytearray(abi.ROOM_HEADER)
        self.texts: list[bytes] = []
        self.placed: dict[bytes, int] = {}
        self.flags = {flag: n for n, flag in enumerate(project.config.flags)}
        self.vars = {var: n for n, var in enumerate(project.config.vars)}
        self.items = {item: n for n, item in enumerate(project.items)}
        self.rooms = {room: n for n, room in enumerate(project.rooms)}
        self.dialogs = [d for d, dialog in project.dialogs.items() if dialog.room == name]
        self.animations = used_animations(project)
        self.sounds = used_sounds(project)

    def place(self, data: bytes) -> int:
        """Append data, or find an identical piece placed before."""
        data = bytes(data)
        if data not in self.placed:
            self.placed[data] = len(self.data)
            self.data += data
        return self.placed[data]

    def text(self, text: str, lines: int = TEXT_LINES, single: bool = False, file: str = "", owner: str = "") -> int:
        """The number of a text; a problem is about its owner, or else about the text."""
        if text.startswith("@"):
            owner = owner or text  # not what it stands for, which is in another file
        if text.startswith("@"):
            shared = self.project.texts.shared
            if text[1:] not in shared:
                raise ProjectError(file or self.file, text, "brak takiego tekstu w project.yaml")
            if not single and lines == TEXT_LINES:
                return shared_text_id(text, self.project)
            text = shared[text[1:]]  # needs another layout, so the room gets its own copy
        try:
            encoded = encode_text(text, lines=lines, file=file or self.file, letters=self.project.config.letter_codes)
        except ProjectError as error:
            raise ProjectError(error.file, owner or error.item, error.message) from error
        if single and (NEWLINE in encoded or PAGE in encoded):
            raise ProjectError(file or self.file, owner or text, "tekst musi zmieścić się w jednym wierszu (38 znaków)")
        if encoded not in self.texts:
            self.texts.append(encoded)
        if len(self.texts) > MAX_LOCAL_TEXTS:
            raise ProjectError(self.file, "", f"ponad {MAX_LOCAL_TEXTS} tekstów w lokacji")
        return self.texts.index(encoded)

    def conditions(self, conditions: list[Condition]) -> int:
        if not conditions:
            return 0
        out = bytearray()
        for condition in conditions:
            kind, value = condition.kind, condition.value
            out.append(abi.COND[kind.upper()])
            if kind in ("flag", "not_flag"):
                out.append(self.flags[value])
            elif kind in ("var_eq", "var_gt"):
                out += bytes([self.vars[value[0]], value[1]])
            else:
                out.append(self.items[value])
        out.append(abi.COND["END"])
        return self.place(out)

    def script(self, actions: list[Action], file: str = "") -> int:
        if not actions:
            return 0
        code = self.compile_script(actions, file)
        # Jumps are absolute within the block, so a script is never shared.
        offset = len(self.data)
        self.data += code
        return offset

    def compile_script(self, actions: list[Action], file: str = "") -> bytes:
        """Code for the end of the block, where `script` will put it."""
        for action in walk_actions(actions):
            if action.if_:
                self.conditions(action.if_)  # placed first, so the script's own address is final
        out = bytearray()
        self._emit(actions, out, len(self.data), file)
        out.append(abi.OP["END"])
        return bytes(out)

    def _emit(self, actions: list[Action], out: bytearray, base: int, file: str) -> None:
        op = abi.OP
        for action in actions:
            kind, value = action.kind, action.value
            if kind == "if_":
                out += bytes([op["IF"]]) + _word(self.conditions(value))
                skip = len(out)
                out += b"\0\0"
                self._emit(action.then, out, base, file)
                if action.else_:
                    out += bytes([op["JUMP"], 0, 0])
                    end = len(out) - 2
                out[skip : skip + 2] = _word(base + len(out))
                if action.else_:
                    self._emit(action.else_, out, base, file)
                    out[end : end + 2] = _word(base + len(out))
            elif kind in ("set_flag", "clear_flag"):
                out += bytes([op[kind.upper()], self.flags[value]])
            elif kind in ("set_var", "add_var"):
                out += bytes([op[kind.upper()], self.vars[value[0]], value[1] & 255])
            elif kind in ("take", "drop", "remove_item"):
                place = {"take": abi.INVENTORY, "drop": self.rooms[self.name], "remove_item": abi.NOWHERE}
                out += bytes([op["MOVE_ITEM"], self.items[value], place[kind]])
            elif kind in ("say", "end_game"):
                out += bytes([op[kind.upper()], self.text(value, file=file)])
            elif kind == "walk":
                out += bytes([op["WALK"], *value])
            elif kind == "anim":
                sprites = {0: self.project.config.hero.sprite} | {n.actor: n.sprite for n in self.room.npcs}
                number = self.animations.index((sprites[value.actor], value.anim))
                out += bytes([op["ANIM"], value.actor, number])
            elif kind == "wait":
                out += bytes([op["WAIT"], value])
            elif kind == "sound":
                out += bytes([op["SOUND"], self.sounds.index(value)])
            elif kind == "dialog":
                out += bytes([op["DIALOG"], self.dialogs.index(value)])
            elif kind == "goto_room":
                out += bytes([op["GOTO_ROOM"], self.rooms[value.room], *value.at])

    def compile(self) -> bytes:
        room, header = self.room, {}
        header[abi.ROOM_OBJECTS] = self._objects()
        header[abi.ROOM_HOTSPOTS] = self._hotspots()
        header[abi.ROOM_WALK] = self.place(walk_table(room.walk))
        npcs = bytearray([len(room.npcs)])
        for npc in room.npcs:
            npcs += bytes([npc.actor, self.animations.index((npc.sprite, npc.anim)), *npc.at])
        header[abi.ROOM_NPCS] = self.place(npcs)
        header[abi.ROOM_ENTER] = self.script(room.on_enter)
        header[abi.ROOM_EXIT] = self.script(room.on_exit)
        header[abi.ROOM_DIALOGS] = self._dialogs()
        header[abi.ROOM_TEXTS] = self._text_table()  # last: everything above adds texts
        self.data[: abi.ROOM_OBJECTS] = self._bands(room_bands(self.project, self.name))
        for offset, value in header.items():
            self.data[offset : offset + 2] = _word(value)
        if len(self.data) > abi.ROOM_BLOCK_SIZE:
            raise ProjectError(
                self.file, "",
                f"teksty i logika lokacji zajmują {len(self.data)} B; limit to {abi.ROOM_BLOCK_SIZE} B",
            )
        return bytes(self.data)

    def _bands(self, bands: list[Band]) -> bytes:
        charsets, used = list(self.project.charsets), room_charsets(bands)

        def table(values, empty=0) -> bytes:
            return bytes(values).ljust(abi.MAX_BANDS, bytes([empty]))

        return (
            bytes([shared_color(self.room), len(bands)])
            + table((charsets.index(charset) for charset in used), abi.NONE)
            + table(band.end - 1 for band in bands)
            + table(abi.CHARSETS[used.index(band.charset)] >> 8 for band in bands)
            + b"".join(bytes(band.colors) for band in bands).ljust(4 * abi.MAX_BANDS, b"\0")
        )

    def _objects(self) -> int:
        out = bytearray([len(self.room.objects)])
        check_overlaps(self.name, self.project)
        for obj in self.room.objects:
            rect, tiles = object_tiles(obj, self.name, self.project)
            conditions = [self.conditions(state.conditions) for state in obj.states]
            conditions += [0] * (len(tiles) - len(conditions))
            out += bytes([*rect, len(tiles)])
            for condition, data in zip(conditions, tiles):
                out += _word(condition) + _word(self.place(data))
        return self.place(out)

    def _hotspots(self) -> int:
        verbs = self.project.config.verbs
        out = bytearray([len(self.room.hotspots)])
        for spot in self.room.hotspots:
            rules = bytearray()
            for rule in spot.rules:
                verb = abi.ANY_VERB if rule.verb is None else verbs.index(rule.verb)
                item = abi.NONE if rule.item is None else self.items[rule.item]
                rules += bytes([verb, item]) + _word(self.conditions(rule.conditions))
                rules += _word(self.script(rule.actions))
            name = self.text(spot.name, single=True, owner=spot.id)
            out += bytes([*spot.rect, *spot.stand, FACING.index(spot.facing), name])
            out += _word(self.conditions(spot.conditions))
            out += _word(self.place(rules + b"\xff") if rules else 0)
        return self.place(out)

    def _dialogs(self) -> int:
        table = bytearray()
        for dialog_name in self.dialogs:
            file = f"dialogs/{dialog_name}.json"
            dialog = self.project.dialogs[dialog_name]
            order = [dialog.start] + [name for name in dialog.nodes if name != dialog.start]
            pointers = bytearray([len(order)])
            for name in order:
                node = dialog.nodes[name]
                out = bytearray([self.text(node.text, lines=DIALOG_TEXT_LINES, file=file), len(node.options)])
                for option in node.options:
                    out.append(self.text(option.text, single=True, file=file))
                    out += _word(self.conditions(option.conditions)) + _word(self.script(option.actions, file))
                    out.append(abi.NONE if option.next is None else order.index(option.next))
                pointers += _word(self.place(out))
            table += _word(self.place(pointers))
        return self.place(table) if table else 0

    def _text_table(self) -> int:
        table = b"".join(_word(self.place(text)) for text in self.texts)
        return self.place(table) if table else 0


def compile_room(name: str, project: Project) -> bytes:
    return RoomCompiler(name, project).compile()
