"""Makes templates/nowa_gra, the smallest game that works: one room, no items, no dialogs.

Run with the project's Python (.venv).
"""

import json
import shutil
from pathlib import Path

from adventure_studio.editor.document import Document
from adventure_studio.model import load_project
from adventure_studio.writer import to_json

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / "templates/nowa_gra"
EXAMPLE = ROOT / "examples/wieza"

# Characters 1-7, one string a line; digits are colour numbers.
CHARACTERS = [
    ["1111"] * 8,
    ["2222"] * 8,
    ["3333"] * 8,
    ["1111", "1111", "1111", "0000", "1101", "1101", "1101", "0000"],  # bricks
    ["2222", "2222", "2222", "2222", "2222", "2222", "2222", "0000"],  # boards
    ["2220"] * 7 + ["0000"],                                            # the end of a board
    ["3333", "2222", "2222", "2222", "2222", "2222", "2222", "0000"],  # skirting board
]


def write(file: str, data) -> None:
    path = GAME / file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    shutil.rmtree(GAME, ignore_errors=True)
    charset = bytes(8) + b"".join(
        bytes(sum(int(pixel) << (6 - 2 * x) for x, pixel in enumerate(line)) for line in lines) for lines in CHARACTERS)
    (GAME / "charsets").mkdir(parents=True)
    (GAME / "charsets/podstawowy.fnt").write_bytes(charset.ljust(1024, b"\0"))
    (GAME / "sprites").mkdir()
    shutil.copy(EXAMPLE / "sprites/bohater.sprite.json", GAME / "sprites/bohater.sprite.json")
    verbs = load_project(EXAMPLE).config.verbs
    write("project.json", {
        "version": 1, "target": "xl64", "title": "Nowa gra", "start": {"room": "pokoj", "at": [20, 16]},
        "hero": {"sprite": "bohater", "walk": "walk-right"}, "flags": [], "vars": {}, "verbs": verbs,
    })
    write("items.json", {})
    write("texts.json", {"defaults": {verb: "Nic z tego." for verb in verbs} | {
        "Idź": "Nie dojdę tam.", "Mów": "Nie ma z kim rozmawiać.", "Patrz": "Nic ciekawego."}, "shared": {}})
    write("prefabs/sciana.json", {"charset": "podstawowy", "width": 40, "height": 13, "tiles": [[4] * 40] * 13})
    floor = [[7] * 40, *([6 if (x + 5 * row) % 10 == 9 else 5 for x in range(40)] for row in range(4))]
    write("prefabs/podloga.json", {"charset": "podstawowy", "width": 40, "height": 5, "tiles": floor})
    write("rooms/pokoj.json", {
        "colors": [0, 34, 22, 8, 28], "charset_a": "podstawowy", "charset_b": "podstawowy",
        "map": [{"prefab": "sciana", "at": [0, 0]}, {"prefab": "podloga", "at": [0, 13]}],
        "walk": [[2, 14, 37, 17]],
    })
    game = Document(GAME)  # until now with project.json, as in version 1.4
    for name, prefab in game.project.prefabs.items():
        (GAME / f"prefabs/{name}.json").write_text(to_json(prefab), encoding="utf-8")
    (GAME / "rooms/pokoj.json").write_text(to_json(game.project.rooms["pokoj"]), encoding="utf-8")
    game.save()


if __name__ == "__main__":
    main()
