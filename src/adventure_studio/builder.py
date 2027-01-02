"""Packs a project into data tables and assembles the .xex with MADS."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from . import abi
from .assets import encode_sound, encode_text, render_map, zx0_pack, zx0_unpack
from .bands import room_bands, room_charsets
from .emulator import find_mads
from .errors import ProjectError
from .logic import (
    PANEL_FIELD, compile_room, panel_label, shared_text_id, shared_texts, used_animations, used_sounds, verb_center,
    verb_columns,
)
from .model import ITEMS, PROJECT, TEXTS, Place, Project, load_project
from .paths import ENGINE

TITLE_BLOCK = "ekran tytułowy"
PLAYER_BLOCK, SONG_BLOCK = "odtwarzacz muzyki", "muzyka"
PLAYER_LABELS = {  # what the engine uses, by its names
    "MUSIC_INIT": "music_init", "MUSIC_START": "music_play", "MUSIC_STOP": "music_stop", "MUSIC_UPDATE": "music_update",
    "MUSIC_STEP": "seq_step_idx", "MUSIC_LIST": "seq_ptr_lo",
}


@dataclass(frozen=True)
class MemoryReport:
    engine: int
    shared: int
    sounds: dict[str, int]
    charsets: dict[str, int]
    rooms: dict[str, int]
    data_used: int
    free: dict[str, int]  # by abi.REGIONS
    title: int = 0  # the title screen
    music: int = 0  # with its player

    @property
    def data_free(self) -> int:
        return sum(self.free.values())

    def __str__(self) -> str:
        lines = [f"Silnik: {self.engine} B z {abi.DATA - abi.ENGINE} B", f"Dane wspólne: {self.shared} B"]
        if self.title:
            lines.append(f"Ekran tytułowy: {self.title} B")
        if self.music:
            lines.append(f"Muzyka z odtwarzaczem: {self.music} B")
        lines += [f"Dźwięk {name}: {size} B" for name, size in self.sounds.items()]
        lines += [f"Zestaw znaków {name}: {size} B" for name, size in self.charsets.items()]
        lines += [f"Lokacja {name}: {size} B" for name, size in self.rooms.items()]
        lines += [f"Dane razem: {self.data_used} B, wolne: {self.data_free} B, w tym pod ROM-em {self.data_free - self.free['main']} B"]
        return "\n".join(lines)


@dataclass(frozen=True)
class BuildResult:
    xex: Path
    labels: dict[str, int]
    report: MemoryReport
    project: Project


class DoesNotFit(ProjectError):
    """The report has the sizes, and what is free before rooms and character sets are placed."""

    def __init__(self, message: str, report: MemoryReport):
        super().__init__(PROJECT, "rooms", message)
        self.report = report

    def __reduce__(self):  # so that it can come from another process
        return type(self), (self.message, self.report)


class _Data:
    """The contents of the regions and the symbols that point into the ordinary one."""

    def __init__(self):
        self.parts = {region: bytearray() for region in abi.REGIONS}
        self.bytes = self.parts["main"]
        self.symbols: dict[str, int] = {}

    def add(self, data: bytes) -> int:
        address = abi.DATA + len(self.bytes)
        self.bytes += data
        return address

    def table(self, name: str, data: bytes) -> None:
        self.symbols[name] = self.add(data)

    def pointers(self, name: str, addresses: list[int]) -> None:
        self.table(f"{name}_LO", bytes(a & 255 for a in addresses))
        self.table(f"{name}_HI", bytes(a >> 8 for a in addresses))


class _Packer:
    """zx0_pack with the results kept on disk, because packing a room takes about a second."""

    def __init__(self, cache: Path):
        self.cache = cache
        cache.mkdir(parents=True, exist_ok=True)

    def __call__(self, data: bytes) -> bytes:
        file = self.cache / hashlib.sha256(data).hexdigest()
        try:
            packed = file.read_bytes()
            if zx0_unpack(packed) == data:
                return packed
        except (OSError, IndexError):
            pass
        packed = zx0_pack(data)
        file.write_bytes(packed)
        return packed


def place(blocks: dict[str, bytes], free: dict[str, int], hidden_first: bool = False,
          regions: dict[str, tuple[int, int]] = abi.REGIONS) -> dict[str, int]:
    """The address of every block, given the free bytes at the end of each of the regions.

    The largest blocks go first. Small games stay out of the memory under the ROM, because
    some programs that load games live there.
    """
    left, places = dict(free), {}
    order = sorted(left, key=lambda name: name == "main") if hidden_first else list(left)
    for name, block in sorted(blocks.items(), key=lambda one: -len(one[1])):
        region = next((region for region in order if left[region] >= len(block)), None)
        if region is None:
            total = sum(map(len, blocks.values()))
            largest = sorted(blocks.items(), key=lambda one: -len(one[1]))[:8]
            sizes = "; ".join(f"{name}: {len(block)} B" for name, block in largest)
            raise ProjectError(PROJECT, "rooms", f"dane nie mieszczą się w pamięci: lokacje, zestawy znaków i ekran tytułowy z muzyką "
                               f"zajmują {total} B, a wolne jest {sum(free.values())} B w częściach po "
                               f"{', '.join(str(size) for size in free.values())} B. Największe: {sizes}")
        start, size = regions[region]
        places[name] = start + size - left[region]
        left[region] -= len(block)
    return places


def _pack(project: Project, pack: _Packer, hidden_first: bool) -> tuple[_Data, MemoryReport]:
    data = _Data()
    config, items = project.config, list(project.items)
    rooms = list(project.rooms)
    letters = config.letter_codes

    verbs = b"".join(panel_label(v, PROJECT, v, letters).ljust(PANEL_FIELD, b"\0") for v in config.verbs)
    for name, item in project.items.items():
        panel_label(item.name, ITEMS, name)
    texts = shared_texts(project)
    data.table("VERB_LABELS", verbs)
    columns = verb_columns(config.verbs)
    ends = [start for start, _ in columns[1:]] + [40]  # a click in the gap belongs to the column on its left
    places = {verb: (row, column) for row, line in enumerate(abi.PANEL_VERBS) for column, verb in enumerate(line)}
    for name, value in (
        ("VERB_ROW", lambda row, column: row),
        ("VERB_LEFT", lambda row, column: columns[column][0]),
        ("VERB_WIDTH", lambda row, column: columns[column][1]),
        ("VERB_FROM", lambda row, column: ends[column - 1] if column else 0),
        ("VERB_END", lambda row, column: ends[column]),
        ("VERB_X", lambda row, column: verb_center(columns[column])),
    ):
        data.table(name, bytes(value(*places[verb]) for verb in range(abi.VERB_COUNT)))
    data.table("FONT_PACKED", pack(project.font))
    data.pointers("SHARED", [data.add(encode_text(text, file=TEXTS, letters=letters)) for text in texts])

    data.symbols["ITEM_COUNT"] = len(items)
    names = len(config.verbs) + len(project.texts.shared)
    data.symbols["ITEM_NAMES"] = abi.SHARED_TEXT + names
    looks = bytearray()
    look = names + len(items)
    for item in project.items.values():
        if not item.look:
            looks.append(abi.NONE)
        elif item.look.startswith("@"):
            looks.append(shared_text_id(item.look, project))
        else:
            looks.append(abi.SHARED_TEXT + look)
            look += 1
    data.table("ITEM_LOOKS", bytes(looks) or b"\0")
    starts = [abi.NOWHERE if i.start is None else rooms.index(i.start) for i in project.items.values()]
    data.table("ITEM_START", bytes(starts).ljust(64, bytes([abi.NOWHERE])))
    data.table("VAR_START", bytes(config.vars.values()).ljust(64, b"\0"))

    animations = [project.sprites[sprite][anim] for sprite, anim in used_animations(project)]
    data.table("ANIM_COUNT", bytes(len(a.frames) for a in animations))
    data.table("ANIM_HEIGHT", bytes(a.height for a in animations))
    data.table("ANIM_DURATION", bytes(a.frame_duration for a in animations))
    data.table("ANIM_LOOP", bytes(a.loop for a in animations))
    data.table("ANIM_PLANES", bytes(1 + a.two_players for a in animations))
    data.table("ANIM_COLOR1", bytes(a.color for a in animations))
    data.table("ANIM_COLOR2", bytes(a.color2 for a in animations))
    hero = config.hero
    for symbol, name in ("HERO_UP", hero.up), ("HERO_DOWN", hero.down):
        data.symbols[symbol] = abi.NONE if name is None else used_animations(project).index((hero.sprite, name))
    data.pointers("ANIM", [data.add(b"".join(p + q for p, q in a.frames)) for a in animations])

    sounds = {name: encode_sound(project.sounds[name]) for name in used_sounds(project)}
    data.pointers("SOUND", [data.add(sound) for sound in sounds.values()] or [0])

    data.symbols |= {
        "START_ROOM": rooms.index(config.start.room),
        "START_COLUMN": config.start.at[0],
        "START_ROW": config.start.at[1],
        "PANEL_BACK": config.panel.back,
        "PANEL_TEXT": config.panel.text,
    }

    charsets = {name: pack(charset) for name, charset in project.charsets.items()}
    maps = {name: pack(render_map(name, project)) for name in rooms}
    logic = {name: pack(compile_room(name, project)) for name in rooms}
    labels = "zestaw znaków {}", "lokacja {}, obraz", "lokacja {}, reguły i teksty"
    groups = charsets, maps, logic
    shared = len(data.bytes) + 2 * sum(map(len, groups))  # with the tables of addresses
    regions = abi.regions(max(len(room_charsets(room_bands(project, name))) for name in rooms))
    free = {region: size for region, (_, size) in regions.items()}
    if shared > free["main"]:
        raise ProjectError(PROJECT, "rooms", f"dane wspólne zajmują {shared} B, a mieści się {free['main']} B")
    free["main"] -= shared
    blocks = {label.format(name): block for label, group in zip(labels, groups) for name, block in group.items()}
    title = project.title_screen
    if title:
        blocks[TITLE_BLOCK] = pack(b"".join(map(bytes, title.tiles)))
    song = project.title_music if title else None
    if song:
        player, labels_of_player = _music_player()
        blocks[PLAYER_BLOCK], blocks[SONG_BLOCK] = pack(player), pack(song.data(abi.MUSIC_SONG))
        data.symbols |= labels_of_player | {"SONG_LOOP": 2 * song.loop}
    sound_sizes = {name: len(sound) for name, sound in sounds.items()}
    report = MemoryReport(0, shared - sum(sound_sizes.values()), sound_sizes,
                          {name: len(block) for name, block in charsets.items()},
                          {name: len(maps[name]) + len(logic[name]) for name in rooms},
                          shared + sum(map(len, blocks.values())), free, len(blocks.get(TITLE_BLOCK, b"")),
                          sum(len(blocks.get(name, b"")) for name in (PLAYER_BLOCK, SONG_BLOCK)))
    try:
        places = place(blocks, free, hidden_first, regions)
    except ProjectError as error:
        raise DoesNotFit(error.message, report) from error
    for symbol, label, group in zip(("CHARSET", "ROOM_MAP", "ROOM_LOGIC"), labels, groups):
        data.pointers(symbol, [places[label.format(name)] for name in group])
    for symbol, name in ("TITLE_PACKED", TITLE_BLOCK), ("PLAYER_PACKED", PLAYER_BLOCK), ("SONG_PACKED", SONG_BLOCK):
        data.symbols[symbol] = places.get(name, 0)
    if title:
        data.symbols |= {"TITLE_BACK": title.back, "TITLE_TEXT": title.text, "TITLE_BORDER": title.border}
    for name, address in sorted(places.items(), key=lambda one: one[1]):  # as they lie in memory
        region = next(region for region, (start, size) in regions.items() if start <= address < start + size)
        data.parts[region] += blocks[name]
        free[region] -= len(blocks[name])

    return data, report


def read_labels(path: Path) -> dict[str, int]:
    labels = {}
    for line in path.read_text(encoding="latin-1").splitlines():
        parts = line.split()
        if len(parts) == 3 and len(parts[1]) == 4:
            labels[parts[2]] = int(parts[1], 16)
    return labels


def assemble(source: str, out: Path) -> None:
    """Assemble a file of the engine; makes game.xex and labels.txt in `out`."""
    # MADS opens files through the ANSI API on Windows: give it only plain relative names.
    shutil.copytree(ENGINE, out / "engine", dirs_exist_ok=True)
    run = subprocess.run(
        [find_mads(), f"engine/{source}", "-c", "-i:.", "-i:engine",
         "-o:game.xex", "-t:labels.txt", "-l:listing.txt"],
        cwd=out, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="latin-1",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),  # exists on Windows only
    )
    if run.returncode:
        raise RuntimeError(f"MADS zakończył się błędem:\n{run.stdout}{run.stderr}")


@lru_cache(maxsize=1)
def _music_player() -> tuple[bytes, dict[str, int]]:
    with tempfile.TemporaryDirectory() as folder:
        abi.write_inc(Path(folder, "abi.inc"))
        assemble("music.asm", Path(folder))
        labels = read_labels(Path(folder, "labels.txt"))
        return Path(folder, "game.xex").read_bytes(), {name: labels[label] for name, label in PLAYER_LABELS.items()}


def build(root: Path, start_room: str | None = None, out: Path | None = None,
          hidden_first: bool = False, title: bool = True) -> BuildResult:
    """Build the game; `start_room` replaces the room it starts in, for trying a room out.

    The title screen is left out then, and also when `title` is false.

    `hidden_first` puts rooms under the system ROM even when there is room for them elsewhere.
    """
    root = Path(root).resolve()
    project = load_project(root)
    if start_room is not None:
        project = _starting_in(start_room, project)
    if start_room is not None or not title:
        project = replace(project, title_screen=None)
    data, sizes = _pack(project, _Packer(root / "build/cache"), hidden_first)
    out = Path(out).resolve() if out else root / "build"
    labels = _assemble_game(data, out)
    xex = out / f"{root.name}.xex"
    (out / "game.xex").replace(xex)
    return BuildResult(xex, labels, _with_engine(sizes, labels), project)


def measure(project: Project) -> MemoryReport:
    """The report without the game; the project may be newer than its files."""
    data, sizes = _pack(project, _Packer(project.root / "build/cache"), False)
    return _with_engine(sizes, _assemble_game(data, project.root / "build/pamiec"))


def _with_engine(report: MemoryReport, labels: dict[str, int]) -> MemoryReport:
    return replace(report, engine=labels["ENGINE_END"] - abi.ENGINE)


def _assemble_game(data: _Data, out: Path) -> dict[str, int]:
    out.mkdir(parents=True, exist_ok=True)
    abi.write_inc(out / "abi.inc")
    for region, part in data.parts.items():
        (out / f"{region}.bin").write_bytes(part)
        data.symbols[f"{region.upper()}_START"] = abi.REGIONS[region][0]
        data.symbols[f"{region.upper()}_SIZE"] = len(part)
    symbols = "".join(f"{name} = ${value:04X}\n" for name, value in data.symbols.items())
    (out / "data.inc").write_text("; Generated by builder.py\n" + symbols, encoding="ascii")
    assemble("main.asm", out)
    return read_labels(out / "labels.txt")


def _starting_in(room: str, project: Project) -> Project:
    if room not in project.rooms:
        raise ProjectError(PROJECT, room, "nieznana nazwa: lokacja")
    x1, y1, x2, y2 = project.rooms[room].walk[0]
    start = Place(room=room, at=((x1 + x2) // 2, (y1 + y2) // 2))
    return replace(project, config=project.config.model_copy(update={"start": start}))
