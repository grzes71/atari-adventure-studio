"""Packs a project into data tables and assembles the .xex with MADS."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

from . import abi
from .assets import encode_text, render_map, zx0_pack, zx0_unpack
from .emulator import find_mads
from .errors import ProjectError
from .logic import compile_room, shared_text_id, shared_texts, used_animations
from .model import Place, Project, load_project

ENGINE_DIR = Path(__file__).resolve().parents[2] / "engine"
PANEL_FIELD = 10  # verbs and items stand in four columns this wide


@dataclass(frozen=True)
class MemoryReport:
    engine: int
    shared: int
    charsets: dict[str, int]
    rooms: dict[str, int]
    data_used: int
    data_free: int

    def __str__(self) -> str:
        lines = [f"Silnik: {self.engine} B z {abi.DATA - abi.ENGINE} B", f"Dane wspólne: {self.shared} B"]
        lines += [f"Zestaw znaków {name}: {size} B" for name, size in self.charsets.items()]
        lines += [f"Lokacja {name}: {size} B" for name, size in self.rooms.items()]
        lines += [f"Dane razem: {self.data_used} B, wolne: {self.data_free} B"]
        return "\n".join(lines)


@dataclass(frozen=True)
class BuildResult:
    xex: Path
    labels: dict[str, int]
    report: MemoryReport
    project: Project


class _Data:
    """The data segment and the symbols that point into it."""

    def __init__(self):
        self.bytes = bytearray()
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


def _label(text: str, file: str) -> bytes:
    """A verb or item name for one panel field."""
    encoded = encode_text(text, file=file)[:-1]
    if not 0 < len(encoded) < PANEL_FIELD or max(encoded) >= 0x80:
        raise ProjectError(file, text, f"nazwa musi mieć od 1 do {PANEL_FIELD - 1} znaków")
    return encoded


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


def _pack(project: Project, pack: _Packer) -> tuple[_Data, MemoryReport]:
    data = _Data()
    config, items = project.config, list(project.items)
    rooms = list(project.rooms)

    verbs = b"".join(_label(v, "project.json").ljust(PANEL_FIELD, b"\0") for v in config.verbs)
    for item in project.items.values():
        _label(item.name, "items.json")
    texts = shared_texts(project)
    data.table("VERB_LABELS", verbs)
    data.table("FONT_PACKED", pack((ENGINE_DIR / "font.fnt").read_bytes()))
    data.pointers("SHARED", [data.add(encode_text(text, file="texts.json")) for text in texts])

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
    data.pointers("ANIM", [data.add(b"".join(p + q for p, q in a.frames)) for a in animations])

    data.symbols |= {
        "START_ROOM": rooms.index(config.start.room),
        "START_COLUMN": config.start.at[0],
        "START_ROW": config.start.at[1],
    }

    charset_sizes, room_sizes = {}, {}
    addresses = []
    for name, charset in project.charsets.items():
        packed = pack(charset)
        charset_sizes[name] = len(packed)
        addresses.append(data.add(packed))
    data.pointers("CHARSET", addresses)
    maps, blocks = [], []
    for name in rooms:
        packed_map, packed_block = pack(render_map(name, project)), pack(compile_room(name, project))
        room_sizes[name] = len(packed_map) + len(packed_block)
        maps.append(data.add(packed_map))
        blocks.append(data.add(packed_block))
    data.pointers("ROOM_MAP", maps)
    data.pointers("ROOM_LOGIC", blocks)

    used, limit = len(data.bytes), abi.DATA_END + 1 - abi.DATA
    if used > limit:
        sizes = "; ".join(f"{name}: {size} B" for name, size in room_sizes.items())
        raise ProjectError("project.json", "rooms", f"dane zajmują {used} B, a mieści się {limit} B ({sizes})")
    shared = used - sum(charset_sizes.values()) - sum(room_sizes.values())
    return data, MemoryReport(0, shared, charset_sizes, room_sizes, used, limit - used)


def _read_labels(path: Path) -> dict[str, int]:
    labels = {}
    for line in path.read_text(encoding="latin-1").splitlines():
        parts = line.split()
        if len(parts) == 3 and len(parts[1]) == 4:
            labels[parts[2]] = int(parts[1], 16)
    return labels


def build(root: Path, start_room: str | None = None, out: Path | None = None) -> BuildResult:
    """Build the game; `start_room` replaces the room it starts in, for trying a room out."""
    root = Path(root).resolve()
    project = load_project(root)
    if start_room is not None:
        project = _starting_in(start_room, project)
    data, sizes = _pack(project, _Packer(root / "build/cache"))
    out = Path(out).resolve() if out else root / "build"
    out.mkdir(parents=True, exist_ok=True)
    abi.write_inc(out / "abi.inc")
    (out / "data.bin").write_bytes(data.bytes)
    symbols = "".join(f"{name} = ${value:04X}\n" for name, value in data.symbols.items())
    (out / "data.inc").write_text("; Generated by builder.py\n" + symbols, encoding="ascii")
    # MADS opens files through the ANSI API on Windows: give it only plain relative names.
    shutil.copytree(ENGINE_DIR, out / "engine", dirs_exist_ok=True)
    run = subprocess.run(
        [find_mads(), "engine/main.asm", "-c", "-i:.", "-i:engine",
         "-o:game.xex", "-t:labels.txt", "-l:listing.txt"],
        cwd=out, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="latin-1",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),  # exists on Windows only
    )
    if run.returncode:
        raise RuntimeError(f"MADS zakończył się błędem:\n{run.stdout}{run.stderr}")
    xex = out / f"{root.name}.xex"
    (out / "game.xex").replace(xex)
    found = _read_labels(out / "labels.txt")
    engine = found["ENGINE_END"] - abi.ENGINE
    report = MemoryReport(engine, sizes.shared, sizes.charsets, sizes.rooms, sizes.data_used, sizes.data_free)
    return BuildResult(xex, found, report, project)


def _starting_in(room: str, project: Project) -> Project:
    if room not in project.rooms:
        raise ProjectError("project.json", room, "nieznana nazwa: lokacja")
    x1, y1, x2, y2 = project.rooms[room].walk[0]
    start = Place(room=room, at=((x1 + x2) // 2, (y1 + y2) // 2))
    return replace(project, config=project.config.model_copy(update={"start": start}))
