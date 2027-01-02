"""Games saved up to version 1.11 look the same with bands, and nothing is lost on the way to the disk."""

import itertools
import json
import shutil

import pytest

from adventure_studio import abi
from adventure_studio.builder import build
from adventure_studio.cli import main
from adventure_studio.editor.document import Document
from adventure_studio.errors import ProjectError
from adventure_studio.model import Layout, OldRoom, load_project, read_files
from adventure_studio.picture import _tiles_picture, room_picture
from adventure_studio.upgrade import upgrade
from conftest import FIXTURES, ROOM, edit_json, list_files

GAMES = "mini-1.11", "zamek-1.11"


@pytest.fixture
def old(tmp_path):
    return shutil.copytree(FIXTURES / "mini-1.11", tmp_path / "stara")


@pytest.fixture
def halves(tmp_path):
    """Two rooms of the castle; the second one has the background of the first and other colours."""
    root = shutil.copytree(FIXTURES / "zamek-1.11", tmp_path / "zamek")
    droga = json.loads((root / "rooms/droga.json").read_text(encoding="utf-8"))
    like = {key: droga[key] for key in ("charset_a", "charset_b", "map")}
    edit_json(root / "rooms/wieza.json", lambda r: r.update(like, colors=[6, 84, 20, 90, 28], objects=[]))
    return root


def files_of(root):
    return {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()
            and "build" not in path.parts}


def old_picture(root, name, states):
    """As version 1.11 drew it."""
    layout = Layout(root)
    room = layout.read(f"rooms/{name}.json")
    assert isinstance(room, OldRoom)
    charsets = {file[9:-4]: layout.read(file) for file in layout.files if file.startswith("charsets/")}
    rows = [[(0, charsets[room.charset_a if row < 9 else room.charset_b])] * 40 for row in range(18)]
    placed = [(one.prefab, one.at) for one in room.map]
    placed += [(one.states[states[one.id]].prefab, one.at) for one in room.objects if states[one.id] < len(one.states)]
    for prefab, (column, row) in placed:
        if prefab:
            prefab = layout.read(f"prefabs/{prefab}.json")
            for y, line in enumerate(prefab.tiles):
                for x, tile in enumerate(line):
                    rows[row + y][column + x] = tile, charsets[prefab.charset]
    return _tiles_picture(rows, [room.colors] * 18)


def assert_same_pictures(root, before):
    project = load_project(root)
    for name in project.rooms:
        objects = Layout(before).read(f"rooms/{name}.json").objects
        for numbers in itertools.product(*(range(len(one.states) + bool(one.states[-1].conditions)) for one in objects)):
            states = {one.id: number for one, number in zip(objects, numbers)}
            assert room_picture(project, name, states) == old_picture(before, name, states), (name, states)


@pytest.mark.parametrize("game", GAMES)
def test_every_room_looks_the_same(game):
    assert_same_pictures(FIXTURES / game, FIXTURES / game)


def test_backgrounds_become_bands():
    project = load_project(FIXTURES / "zamek-1.11")
    room = project.rooms["droga"]
    assert (room.bands, room.shared_color, room.map) == (["droga_tlo_gora", "droga_tlo_dol"], 28, [])
    assert project.prefabs["droga_tlo_dol"].colors == [144, 180, 6, 26]


def test_other_backgrounds_stay_on_an_empty_band(old):
    project = load_project(old)
    room = project.rooms["pokoj"]
    assert room.bands == ["pokoj_tlo"] and [placed.prefab for placed in room.map] == ["sciana", "podloga"]
    assert project.prefabs["pokoj_tlo"].height == 18 and not any(map(any, project.prefabs["pokoj_tlo"].tiles))


def test_one_background_with_two_sets_of_colours(halves):
    assert_same_pictures(halves, halves)
    project = load_project(halves)
    assert project.rooms["droga"].bands == ["droga_tlo_gora", "droga_tlo_dol"]
    assert project.rooms["wieza"].bands == ["droga_tlo_gora_wieza", "droga_tlo_dol_wieza"]


def test_a_background_used_as_an_object_too_is_copied(halves):
    edit_json(halves / "rooms/wieza.json", lambda r: r.update(
        objects=[{"id": "tlo", "at": [0, 9], "states": [{"prefab": "droga_tlo_dol"}]}]))
    assert_same_pictures(halves, halves)
    project = load_project(halves)
    assert project.prefabs["droga_tlo_dol"].colors is None
    assert project.rooms["droga"].bands == ["droga_tlo_gora", "droga_tlo_dol_droga"]


def test_a_taken_name_gets_a_number(old):
    shutil.copyfile(old / "prefabs/klucz.json", old / "prefabs/pokoj_tlo.json")
    list_files(old)
    assert load_project(old).rooms["pokoj"].bands == ["pokoj_tlo2"]


def test_nothing_more_to_upgrade():
    files = read_files(FIXTURES / "zamek-1.11")
    assert upgrade(files) is files


def test_building_and_checking_leave_the_files_alone(tmp_path, capsys):
    root = shutil.copytree(FIXTURES / "mini-1.11", tmp_path / "gra")
    before = files_of(root)
    assert main(["build", str(root)]) == 0
    main(["check", str(root)])
    assert files_of(root) == before


def test_saving_writes_everything(halves, tmp_path):
    before = shutil.copytree(halves, tmp_path / "przed")
    document = Document(halves)
    assert files_of(halves) == files_of(before)
    assert {"rooms/droga.json", "prefabs/droga_tlo_dol_wieza.json"} <= document.changed_files()
    assert document.label_undo is None and document.problems() == []
    document.save()
    assert document.changed_files() == set()
    assert not any(isinstance(Layout(halves).read(f"rooms/{name}.json"), OldRoom) for name in document.project.rooms)
    assert_same_pictures(halves, before)
    assert Document(halves).changed_files() == set()


def test_saving_can_stop_after_any_file(halves, tmp_path, monkeypatch):
    import adventure_studio.editor.document as module

    save_file = module.save_file
    for limit in itertools.count():
        root = shutil.copytree(halves, tmp_path / f"gra{limit}")
        written = []

        def save(path, data):
            if len(written) == limit:
                raise OSError("dysk jest pełny")
            written.append(path)
            save_file(path, data)

        monkeypatch.setattr(module, "save_file", save)
        document = Document(root)
        try:
            document.save()
        except ProjectError:
            assert_same_pictures(root, halves)
            again = Document(root)
            assert again.project.rooms == document.project.rooms and again.project.prefabs == document.project.prefabs
            monkeypatch.setattr(module, "save_file", save_file)
            document.save()
            assert document.changed_files() == set() and load_project(root).rooms == document.project.rooms
        else:
            break
    assert limit > 30


def test_an_old_room_saved_by_another_program(old):
    document = Document(old)
    sien = document.project.rooms["sien"]
    document.change("kolor", {"rooms/sien.json": sien.model_copy(update={"shared_color": 90})})
    edit_json(old / ROOM, lambda r: r["colors"].__setitem__(0, 6))
    assert document.check_disk().conflicts == {}
    assert document.project.prefabs["pokoj_tlo"].colors[0] == 6 and document.project.rooms["sien"].shared_color == 90
    edit_json(old / "rooms/sien.json", lambda r: r["colors"].__setitem__(4, 70))
    conflicts = document.check_disk().conflicts
    assert conflicts["rooms/sien.json"].shared_color == 70
    document.keep_mine(conflicts)
    assert document.check_disk().conflicts == {} and document.project.rooms["sien"].shared_color == 90
    document.save()
    project = load_project(old)
    assert project.rooms["sien"].shared_color == 90 and project.prefabs["pokoj_tlo"].colors[0] == 6


def test_an_old_room_comes_back_after_saving(old):
    room = (old / ROOM).read_bytes()
    document = Document(old)
    document.save()
    (old / ROOM).write_bytes(room)
    assert document.check_disk().conflicts == {}
    assert document.project.rooms["pokoj"].bands == ["pokoj_tlo"] and document.problems() == []
    assert document.changed_files() == {ROOM}


def test_the_old_game_runs(old):
    from adventure_studio.player import Player

    with Player(build(old), load_project(old)) as player:
        player.wait_idle()
        assert player.emu.peek(abi.SCREEN, 40) != bytes(40)


def test_a_band_still_used_by_an_unsaved_room_stays(old):
    document = Document(old)
    document.change("moje", {ROOM: document.project.rooms["pokoj"].model_copy(update={"shared_color": 90})})
    shutil.copyfile(old / "charsets/a.fnt", old / "charsets/b2.fnt")
    list_files(old)
    edit_json(old / ROOM, lambda r: r.update(charset_b="b2", map=[], objects=[]))
    conflicts = document.check_disk().conflicts
    assert list(conflicts) == [ROOM]
    document.keep_mine(conflicts)
    assert document.project.rooms["pokoj"].bands == ["pokoj_tlo"] and document.problems() == []
    assert document.check_disk().conflicts == {}
    document.save()
    assert Document(old).problems() == [] and Document(old).project.rooms["pokoj"].shared_color == 90


@pytest.mark.parametrize("content", ["czyjeś", None])
def test_files_outside_the_project_are_not_replaced(old, content):
    file = old / "prefabs/pokoj_tlo.json"
    content = content or (old / "prefabs/klucz.json").read_text(encoding="utf-8")
    file.write_text(content, encoding="utf-8")
    assert load_project(old).rooms["pokoj"].bands == ["pokoj_tlo2"]
    Document(old).save()
    assert file.read_text(encoding="utf-8") == content and load_project(old).rooms["pokoj"].bands == ["pokoj_tlo2"]
