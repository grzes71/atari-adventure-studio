import pytest

from adventure_studio import abi
from adventure_studio.logic import RoomCompiler, compile_room, walk_table
from adventure_studio.model import Action, Condition, ProjectError, load_project
from conftest import edit_json

ROOM = "rooms/pokoj.json"


@pytest.fixture
def ctx(mini):
    return RoomCompiler("pokoj", load_project(mini))


def script(ctx, *actions):
    return ctx.compile_script([Action.model_validate(a) for a in actions])


@pytest.mark.parametrize(
    "action, code",
    [
        ({"set_flag": "otwarte"}, "03 00"),
        ({"clear_flag": "ok"}, "04 01"),
        ({"set_var": ["licznik", 7]}, "05 00 07"),
        ({"add_var": ["licznik", -1]}, "06 00 FF"),
        ({"take": "klucz"}, "07 00 FF"),
        ({"remove_item": "klucz"}, "07 00 FE"),
        ({"drop": "klucz"}, "07 00 00"),
        ({"say": "@cisza"}, "08 8A"),
        ({"say": "Coś nowego"}, "08 00"),
        ({"walk": [5, 15]}, "09 05 0F"),
        ({"wait": 50}, "0B 32"),
        ({"dialog": "rozmowa"}, "0C 00"),
        ({"goto_room": {"room": "pokoj", "at": [3, 15]}}, "0D 00 03 0F"),
        ({"end_game": "@cisza"}, "0E 8A"),
    ],
)
def test_action_bytes(ctx, action, code):
    assert script(ctx, action) == bytes.fromhex(code + "00")


def test_conditions_are_a_zero_terminated_list(ctx):
    conditions = [{"flag": "otwarte"}, {"var_gt": ["licznik", 3]}, {"item_here": "klucz"}]
    offset = ctx.conditions([Condition.model_validate(c) for c in conditions])
    assert ctx.data[offset:] == bytes.fromhex("01 00 04 00 03 06 00 00")


def test_no_conditions_need_no_data(ctx):
    assert ctx.conditions([]) == 0


def test_if_then_else_jumps_over_the_other_branch(ctx):
    action = {"if": [{"flag": "ok"}], "then": [{"wait": 1}], "else": [{"wait": 2}]}
    offset = ctx.script([Action.model_validate(action)])
    code = ctx.data[offset:]
    condition, otherwise = (int.from_bytes(code[i : i + 2], "little") for i in (1, 3))
    end = int.from_bytes(code[8:10], "little")
    assert code[0] == abi.OP["IF"] and ctx.data[condition : condition + 3] == bytes([1, 1, 0])
    assert code[5:8] == bytes([abi.OP["WAIT"], 1, abi.OP["JUMP"]])
    assert ctx.data[otherwise : otherwise + 2] == bytes([abi.OP["WAIT"], 2])
    assert end == otherwise + 2 and ctx.data[end] == abi.OP["END"]


def decode_walk(table):
    n = table[0]
    zones = [tuple(table[1 + 4 * i : 5 + 4 * i]) for i in range(n)]
    base = 1 + 4 * n
    hops = [list(table[base + n * i : base + n * (i + 1)]) for i in range(n)]
    base += n * n
    gates = [[tuple(table[base + 2 * (n * i + j) :][:2]) for j in range(n)] for i in range(n)]
    return zones, hops, gates


def inside(zone, cell):
    return zone[0] <= cell[0] <= zone[2] and zone[1] <= cell[1] <= zone[3]


def test_route_goes_through_the_middle_area():
    zones, hops, gates = decode_walk(walk_table([(0, 14, 10, 17), (11, 14, 20, 17), (21, 14, 30, 17)]))
    assert hops == [[0, 1, 1], [0, 1, 2], [1, 1, 2]]
    a, b = gates[0][1], gates[1][0]
    assert inside(zones[0], a) and inside(zones[1], b)
    assert abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def test_overlapping_areas_share_one_gate():
    zones, _, gates = decode_walk(walk_table([(0, 10, 10, 17), (5, 15, 20, 17)]))
    assert gates[0][1] == gates[1][0]
    assert inside(zones[0], gates[0][1]) and inside(zones[1], gates[0][1])


def test_separate_areas_have_no_route():
    _, hops, _ = decode_walk(walk_table([(0, 14, 5, 17), (7, 14, 9, 17)]))
    assert hops == [[0, 0xFF], [0xFF, 1]]


def test_areas_touching_only_at_a_corner_have_no_route():
    _, hops, _ = decode_walk(walk_table([(0, 10, 5, 12), (6, 13, 9, 15)]))
    assert hops[0][1] == 0xFF


def word(block, at):
    return int.from_bytes(block[at : at + 2], "little")


def test_room_block(mini):
    block = compile_room("pokoj", load_project(mini))
    assert block[:6] == bytes([14, 2, 0, 0xFF, 0xFF, 0xFF])  # both bands use the same charset
    assert block[6:14] == bytes([8, 17, 0, 0, 0xA8, 0xA8, 0, 0])
    assert block[14:30] == bytes([0, 18, 22, 42] * 2 + [0] * 8)
    spots = word(block, abi.ROOM_HOTSPOTS)
    assert block[spots] == 3
    door = block[spots + 1 : spots + 13]
    assert door[:7] == bytes([4, 10, 6, 13, 5, 15, 0])
    rules = word(door, 10)
    assert block[rules : rules + 2] == bytes([4, 0xFF]) and block[rules + 6] == 0xFF
    objects = word(block, abi.ROOM_OBJECTS)
    assert block[objects : objects + 6] == bytes([2, 4, 10, 3, 4, 2])
    texts = word(block, abi.ROOM_TEXTS)
    name = word(block, texts + 2 * door[7])
    assert block[name : name + 6] == bytes([36, 114, 122, 119, 105, 0xFF])


def test_rule_without_verb_matches_any_action_verb(mini):
    edit_json(mini / ROOM, lambda r: r["hotspots"][0]["rules"][0].update(verb=None))
    block = compile_room("pokoj", load_project(mini))
    rules = word(block, word(block, abi.ROOM_HOTSPOTS) + 11)
    assert block[rules] == abi.ANY_VERB


def test_dialog_starts_with_the_start_node(mini):
    edit_json(mini / "dialogs/rozmowa.json", lambda d: d.update(start="b"))
    block = compile_room("pokoj", load_project(mini))
    dialog = word(block, word(block, abi.ROOM_DIALOGS))
    assert block[dialog] == 2
    node = word(block, dialog + 1)
    assert block[node + 1] == 1 and block[node + 7] == 0xFF


def test_room_over_2048_bytes_is_rejected(mini):
    def long_texts(room):
        room["on_enter"] = [{"say": f"{n} " + "bardzo długi tekst " * 11} for n in range(12)]

    edit_json(mini / ROOM, long_texts)
    with pytest.raises(ProjectError, match="2048") as caught:
        compile_room("pokoj", load_project(mini))
    assert caught.value.file == ROOM


def test_hotspot_name_must_fit_in_one_line(mini):
    edit_json(mini / ROOM, lambda r: r["hotspots"][0].update(name="bardzo długa nazwa " * 3))
    with pytest.raises(ProjectError) as caught:
        compile_room("pokoj", load_project(mini))
    assert caught.value.file == ROOM


def test_inc_file_lists_every_constant(tmp_path):
    abi.write_inc(tmp_path / "abi.inc")
    text = (tmp_path / "abi.inc").read_text()
    assert "HERO_X = $A0A1\n" in text and "OP_GOTO_ROOM = $0D\n" in text and "COND_ITEM_HERE = $06\n" in text


def test_overlapping_objects_are_rejected(mini):
    def table_with_a_key(room):
        room["objects"] = [{"id": "stol", "at": [4, 10], "states": [{"prefab": "drzwi_zamkniete"}]},
                           {"id": "drobiazg", "at": [6, 13], "states": [{"prefab": "klucz"}]}]

    edit_json(mini / "rooms/pokoj.json", table_with_a_key)
    with pytest.raises(ProjectError, match="stol") as caught:
        compile_room("pokoj", load_project(mini))
    assert caught.value.item == "drobiazg"


@pytest.mark.parametrize("text", ["@nie_ma", "@dlugi"])
def test_shared_text_as_a_hotspot_name_is_checked(mini, text):
    edit_json(mini / "project.yaml/texts", lambda t: t["shared"].update(dlugi="Dwa\nwiersze"))
    edit_json(mini / "rooms/pokoj.json", lambda r: r["hotspots"][0].update(name=text))
    with pytest.raises(ProjectError):
        compile_room("pokoj", load_project(mini))
