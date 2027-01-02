import pytest

from adventure_studio.editor.document import Document
from adventure_studio.editor.geometry import clamp_cell, move, nearest_cell, rect_from, resize
from adventure_studio.editor.layers import LAYERS, cut_prefab, empty_band, unique, usable_prefabs
from adventure_studio.errors import ProjectError
from adventure_studio.model import Prefab


@pytest.mark.parametrize("cell, expected", [((-5, 3), (0, 3)), ((50, 3), (37, 3)), ((4, -9), (4, 0)), ((4, 99), (4, 16))])
def test_a_place_outside_the_screen_is_corrected(cell, expected):
    assert clamp_cell(cell, 3, 2) == expected


def test_drawing_from_right_to_left():
    assert rect_from((9, 8), (2, 3)) == (2, 3, 9, 8)
    assert rect_from((9, 8), (99, -4)) == (9, 0, 39, 8)


def test_moving_keeps_the_size():
    assert move((36, 15, 39, 17), 5, 5) == (36, 15, 39, 17)
    assert move((3, 3, 5, 4), -9, 2) == (0, 5, 2, 6)


@pytest.mark.parametrize("handle, cell, expected", [
    ((-1, -1), (2, 2), (2, 2, 9, 9)), ((1, 1), (12, 11), (5, 5, 12, 11)), ((1, 0), (12, 0), (5, 5, 12, 9)),
    ((0, -1), (0, 3), (5, 3, 9, 9)), ((1, 1), (0, 0), (5, 5, 5, 5)), ((-1, 0), (30, 0), (9, 5, 9, 9)),
    ((1, 1), (99, 99), (5, 5, 39, 17)),
])
def test_resizing(handle, cell, expected):
    assert resize((5, 5, 9, 9), handle, cell) == expected


def test_nearest_cell_of_the_walk_areas():
    assert nearest_cell([(2, 14, 37, 17), (0, 10, 1, 12)], (20, 9)) == (20, 14)
    assert nearest_cell([(2, 14, 37, 17), (0, 10, 1, 12)], (0, 9)) == (0, 10)


def test_unique_names():
    assert [unique("a", []), unique("a", ["a"]), unique("a", ["a", "a2"])] == ["a", "a2", "a3"]


@pytest.fixture
def document(mini):
    document = Document(mini)
    room = document.project.rooms["pokoj"]
    document.create("charsets", "b", bytes(1024))
    document.create("prefabs", "okno", Prefab(charset="b", width=2, height=3, tiles=[[1, 2]] * 3))
    for name, charset in (("gora", "a"), ("dol", "b")):
        document.create("prefabs", name, empty_band(9, charset, [0, 2, 4, 6]))
    document.change("dwa pasy", {"rooms/pokoj.json": room.model_copy(update={"bands": ["gora", "dol"], "map": [], "objects": []})})
    return document


def test_a_prefab_stays_on_the_bands_of_its_charset(document):
    layer = LAYERS["map"]
    document.change("x", layer.add(document.project, "pokoj", "okno", (5, 0)))
    assert document.project.rooms["pokoj"].map[0].at == (5, 9)
    document.change("x", layer.add(document.project, "pokoj", "drzwi_otwarte", (5, 17)))
    assert document.project.rooms["pokoj"].map[1].at == (5, 5)
    assert document.problems() == []


def test_only_prefabs_of_the_room_are_usable(document):
    assert "okno" in usable_prefabs(document.project, "pokoj")
    assert "okno" not in usable_prefabs(document.project, "sien")


def test_a_cut_prefab_must_lie_on_one_charset(document):
    with pytest.raises(ProjectError):
        cut_prefab(document.project, "pokoj", (0, 8, 3, 9))
    assert cut_prefab(document.project, "pokoj", (0, 9, 3, 9)).charset == "b"
    prefab = cut_prefab(document.project, "sien", (0, 8, 3, 14))
    assert (prefab.width, prefab.height) == (4, 7)
    assert prefab.tiles[6] == document.project.prefabs["podloga"].tiles[0][:4]


@pytest.mark.parametrize("name, value", [("walk", (0, 0, 1, 1)), ("hotspots", (0, 0, 1, 1))])
def test_limits(document, name, value):
    with pytest.raises(ProjectError, match="limit"):
        for _ in range(30):
            document.change("x", LAYERS[name].add(document.project, "pokoj", value))
