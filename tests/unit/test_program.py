# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""What the owner built: names, inputs, pictures and files."""

import numpy as np
import pytest

from sightscript.domain.errors import DomainError
from sightscript.training import formula, match
from sightscript.training.look import Look, Match, number_of
from sightscript.training.program import MAIN, Program
from tests.pretend import PLACES, Game, component, draw, older, taught
from tests.ui.desktop import SIZE, roi, texture

pytestmark = pytest.mark.vplan("V24")


@pytest.fixture
def p(tmp_path):
    return Program(tmp_path)


@pytest.mark.vplan("V17")
def test_numbers_as_the_game_writes_them():
    for text, value in {"100K": 100_000, "5.2M": 5_200_000, "1B": 10**9, "1,234,567": 1_234_567, "1.234.567": 1_234_567, "12,5M": 12_500_000, "1,234K": 1_234_000, "1.234M": 1_234_000,
                        "Level 7": 7, "3/5": 3, "Food 4.1 m": 4_100_000, "0": 0}.items():  # fmt: skip
        assert number_of(text) == value, text
    for text in ("", "abc", "5 of 7", "1,23,4", "1.2.3"):
        assert number_of(text) is None, text


def test_names_inside_a_function():
    s = formula.Scope({"lúa": 5.0, "mine_level": 2.0, "who": "Farm A"})
    assert s.value("lúa * 2 + Mine_Level") == 12 and s.value("MAX(lúa; 7)") == 7 and s.value("5M") == 5_000_000 and s.holds("who", "=", '"farm a"')[0]
    for text, code in (("$food", "LOCAL_ONLY"), ("@A1 + 1", "LOCAL_ONLY"), ("gone", "FORMULA_EMPTY"), ("lúa lúa", "FORMULA_SYNTAX")):
        with pytest.raises(formula.FormulaError) as error:
            s.value(text)
        assert error.value.code == code
    formula.check("a + b * MIN(c, 2)", inside=True)
    with pytest.raises(formula.FormulaError, match="LOCAL_ONLY"):
        formula.check("$a", inside=True)
    assert formula.locals_in('lúa + SUM(x) - "text" + $y') == {"lúa", "x"} and formula.rename_local('a + ab + "a" - A', "a", "b") == 'b + ab + "a" - b'
    assert formula.local_name(" Mine level ") == "mine_level"
    for bad in ("", "2x", "$a", "a-b", "sum"):
        with pytest.raises(formula.FormulaError, match="LOCAL_NAME"):
            formula.local_name(bad)


def test_a_new_name_is_followed_everywhere(p):
    m, fn, other = taught(p), p.add_function("Read it"), p.add_function("Other")
    assert p.functions[fn]["name"] == "Read_it"
    p.set_input(fn, "", "pic", "image")
    p.set_input(fn, "", "n", "number", "5")
    p.set_input(other, "", "p", "image")
    p.set_input(other, "", "q", "number")
    draw(p, fn, {"a": ("see", {"images": ["=pic", m["city"]]}), "b": ("scan", {"image": "=pic", "into": "x"}), "c": ("compare", {"left": "x + n", "right": "n"}),
                 "d": ("call", {"function": other, "args": {"p": "=pic", "q": "n"}, "outs": {"r": "x"}}), "e": ("parallel", {"cases": [{"id": "c1", "image": "=pic", "press": True, "leave": False}]}),
                 "f": ("click", {"image": m["search"], "expect": "=pic"})}, "a.yes>b b.ok>c")  # fmt: skip
    p.set_output(fn, "", "x")
    caller = p.add_box(MAIN, "call", function=fn, args={"pic": m["food"], "n": "3"}, outs={"x": "$x"})
    p.set_input(fn, "pic", "where", "image")
    p.set_input(fn, "n", "limit", "number", "6")
    p.set_output(fn, "x", "found")
    n = p.functions[fn]["nodes"]
    assert n["n1"]["images"][0] == n["n2"]["image"] == n["n4"]["args"]["p"] == n["n5"]["cases"][0]["image"] == n["n6"]["expect"] == "→i1.value"
    assert (n["n2"]["into"], n["n3"]["left"], n["n4"]["args"]["q"], n["n4"]["outs"]["r"]) == ("x", "x + limit", "limit", "x")
    assert [b["input"] for b in n.values() if b["kind"] == "input"] == ["where", "limit"] and n["o1"]["output"] == "found" and n["o1"]["value"] == "x"
    box = p.drawing(MAIN)["nodes"][caller]
    assert box["args"] == {"where": m["food"], "limit": "3"} and box["outs"] == {"found": "$x"} and p.variables() == {"$x": "Read_it → found"}
    assert p.known(fn) == ["where", "limit", "x"]
    for bad in (lambda: p.set_input(fn, "", "x", "text"), lambda: p.set_output(fn, "", "found"), lambda: p.set_input(fn, "limit", "where", "number")):
        with pytest.raises(DomainError, match="LOCAL_USED"):
            bad()
    with pytest.raises(DomainError, match="FLOW_IN_USE"):
        p.drop_input(fn, "limit")
    with pytest.raises(DomainError, match="FORMULA_TEXT"):
        p.set_input(fn, "limit", "limit", "number", "abc")
    p.drop_output(fn, "found")
    assert box["outs"] == {} and "o1" not in n


def test_what_is_written_becomes_an_input(p):
    m, fn = taught(p), p.add_function("Buy")
    k = draw(p, fn, {"a": ("see", {"images": [m["city"], m["shop"]]}), "b": ("click", {"image": m["buy"]}), "c": ("compare", {"left": "x", "right": "100K"}), "d": ("wait", {"seconds": "x"})}, "a.yes>b")
    p.make_input(fn, k["a"], "images.1", "Screen")
    p.make_input(fn, k["b"], "image", "button")
    p.make_input(fn, k["c"], "right", "price")
    nodes = p.functions[fn]["nodes"]
    assert nodes["n1"]["images"] == [m["city"], "→i1.value"] and nodes["n2"]["image"] == "→i2.value" and nodes["n3"]["right"] == "→i3.value"
    assert [(i["name"], i["type"], i["default"]) for i in p.functions[fn]["inputs"]] == [("screen", "image", m["shop"]), ("button", "image", m["buy"]), ("price", "number", "100K")]
    with pytest.raises(DomainError, match="LOCAL_USED"):
        p.make_input(fn, k["b"], "image", "again")
    with pytest.raises(DomainError, match="INPUT_FIXED"):  # it is worked out from other names already
        p.make_input(fn, k["d"], "seconds", "time")
    with pytest.raises(DomainError, match="FLOW_IN_USE"):  # it is the usual picture of an input
        p.delete(m["buy"])
    p.fix_input(fn, k["b"], "image")
    assert nodes["n2"]["image"] == m["buy"] and [i["name"] for i in p.functions[fn]["inputs"]] == ["screen", "price"]


def test_deleting_and_copying(p):
    m, fn = taught(p), p.add_function("Look")
    p.add_box(fn, "see", images=[m["avatar"]])
    box = p.add_box(MAIN, "call", function=fn)
    end = p.add_box(MAIN, "end")
    p.wire(MAIN, box, "ok", end)
    for ref in (m["city"], fn):
        with pytest.raises(DomainError, match="FLOW_IN_USE"):
            p.delete(ref) if ref in p.screens else p.delete_function(ref)
    copy = p.copy_function(fn, "Look 2")
    p.functions[copy]["nodes"]["n1"]["images"].append("x")
    assert p.functions[fn]["nodes"]["n1"]["images"] == [m["avatar"]]
    p.delete_box(MAIN, end)
    assert p.drawing(MAIN)["nodes"][box]["to"] == {}
    p.delete_box(MAIN, box)
    p.delete_function(fn)
    p.delete_function(copy)
    p.delete(m["city"])
    assert m["avatar"] not in p.marks and p.drawing(MAIN)["start"] == ""
    for bad in ("", "main", "Main"):
        with pytest.raises(DomainError, match="FLOW_NAME"):
            p.add_function(bad)


def test_files_are_kept_and_read_again(p, tmp_path):
    m = taught(p)
    fn = p.add_watch("Popup", m["popup"])
    p.save()
    again = Program(tmp_path)
    assert again.data == p.data and np.array_equal(again.picture(again.screens[m["city"]]["shot"]), p.picture(p.screens[m["city"]]["shot"]))
    assert again.add_unknown(np.zeros((90, 90, 3), np.uint8), "now", fn, "n1", "X", "game")
    picture = again.unknown[0]["picture"]
    again.save()
    assert picture == "unknown/Popup-popup-00001.png" and (tmp_path / picture).exists()
    again.drop_unknown(picture)
    again.clean(picture)
    assert not (tmp_path / picture).exists()
    again.clean(again.screens[m["city"]]["shot"])
    assert (tmp_path / again.screens[m["city"]]["shot"]).exists()  # still used
    (tmp_path / "program.json").write_text("{broken")
    with pytest.raises(DomainError, match="FLOW_FILE"):
        Program(tmp_path)


def test_recognition_of_marks_and_screens(p):
    m, game = taught(p), Game()
    look = Look(p, game.show(), window="game")
    assert look.seen(m["city"]).ok and look.seen(m["search"]).ok and not look.seen(m["shop"]).ok and look.seen(m["food"]).ok
    assert Look(p, game.show(), window="launcher").seen(m["city"]) is None
    assert p.signs(m["city"]) == [m["avatar"]] and p.signs(m["shop"]) == [m["buy"]] and p.signs(m["teams"]) == [m["avatar"]]
    assert p.mark_for(m["city"], "click") == m["search"] and p.mark_for(m["city"], "scan") == m["food"] and p.mark_for(m["shop"], "drag") == ""
    assert p.title(m["food"]) == "city / food"
    assert p.small_picture(m["food"]).shape[:2] == (24, 150) and p.small_picture(m["city"]).shape == (SIZE[1], SIZE[0], 3) and p.small_picture("=x") is None
    with pytest.raises(DomainError, match="TEMPLATE_TOO_PLAIN"):
        p.draw(m["search"], game.show(), (0.5, 0.5, 0.1, 0.1))
    assert len(p.places()) == sum(len(v) for v in PLACES.values())


def test_learning_another_look_of_the_same(p):
    screen = p.add_screen("s", np.full((360, 640, 3), 40, np.uint8))
    mark, box = p.add_mark(screen, "b", "button"), (300, 100, 80, 60)

    def picture(behind):
        image = np.full((360, 640, 3), 40, np.uint8)
        image[100:160, 300:380] = texture(box, behind)
        image[105:155, 305:375] = texture((0, 0, 70, 50), 5)
        return image

    p.draw(mark, picture(1), roi(box))
    assert not Look(p, picture(2)).find(mark).ok
    p.learn(mark, picture(2))
    p.learn(mark, picture(3))
    assert Look(p, picture(4)).find(mark).ok and len(p.marks[mark]["looks"][0]["pictures"]) == 3 <= match.VIEWS_KEPT
    with pytest.raises(DomainError, match="LEARN_TOO_DIFFERENT"):
        p.learn(mark, np.full((360, 640, 3), 40, np.uint8))
    with pytest.raises(DomainError, match="LEARN_OTHER_SIZE"):
        p.learn(mark, np.zeros((90, 90, 3), np.uint8))


def test_tables_keep_their_references(p):
    one = p.add_table("My store")
    p.set_cell(one, "B2", "$food")
    p.set_cell(one, "C2", "@my_store@B2")
    fn = p.add_function("F")
    box = p.add_box(MAIN, "call", function=fn, args={"a": "@My_store@B2"}, outs={"b": "@My_store@A1"})
    p.rename_table(one, "Kho")
    node = p.drawing(MAIN)["nodes"][box]
    assert p.tables[one]["cells"]["C2"] == node["args"]["a"] == "@Kho@B2" and node["outs"]["b"] == "@Kho@A1"
    with pytest.raises(DomainError, match="TABLE_NOT_EMPTY"):
        p.resize_table(one, 2, 6)
    p.write_cell("@B3", 1500.0)
    assert p.tables[one]["cells"]["B3"] == "1500"


def test_older_cell_references_are_rewritten_and_nothing_else(tmp_path):
    p = Program(tmp_path)
    table = p.add_table("A1")  # even a table with such a name is told apart
    p.tables[table]["cells"] = {"A1": "5", "B1": "$level = @a@1", "C1": "@A1@b@1 + 1"}
    box = p.add_box(MAIN, "assign", value="@a@1 + 1", into="@C@2")
    press = p.add_box(p.add_function("F"), "click", tries=0)
    p.main["minutes"], p.main["mode"] = 7, "endless"
    older(p, 4)
    q = Program(tmp_path)
    node = q.drawing(MAIN)["nodes"][box]
    assert q.tables[table]["cells"] == {"A1": "5", "B1": "$level = @A1", "C1": "@A1@B1 + 1"} and (node["value"], node["into"]) == ("@A1 + 1", "@C2")
    assert q.functions["f1"]["nodes"][press]["tries"] == 0  # a value of the owner is kept
    q.rename_table(table, "Kho")
    assert q.tables[table]["cells"]["C1"] == "@Kho@B1 + 1" and q.tables[table]["cells"]["B1"] == "$level = @A1"
    assert list(q.tabs) == ["main1"] and (q.main["name"], q.main["minutes"], q.main["mode"], q.main["errors"]) == ("main", 7, "endless", 5) and "main" not in q.data
    q.save()
    assert (tmp_path / "program.schema4.json").exists() and Program(tmp_path).data == q.data


def test_tabs_are_mains_of_their_own(tmp_path):
    p = Program(tmp_path)
    fn = p.add_function("Read")
    table = p.add_table("Kho")
    call = p.add_box(MAIN, "call", function=fn)
    p.add_box(MAIN, "assign", into="$food", value="@Kho@A1")
    p.main["minutes"] = 9
    first = p.data["tab"]
    copy = p.add_tab(" Try  out ", first)
    assert p.main["name"] == "Try out" and p.main["minutes"] == 9 and p.main["nodes"] == p.tabs[first]["nodes"]
    p.delete_box(MAIN, call)
    assert call in p.tabs[first]["nodes"] and call not in p.main["nodes"]  # the first one is untouched
    with pytest.raises(DomainError, match="FLOW_IN_USE.*main → Read"):
        p.delete_function(fn)  # a tab that is not open still needs it
    empty = p.add_tab("Empty")
    assert p.main["nodes"] == {} and p.main["minutes"] == 120 and not p.called(fn) and p.variables(own=True) == {}
    assert p.variables() == {"$food": "main"} and p.names_used() == {"$food"}
    p.rename_table(table, "Store")
    assert [n["value"] for k in (first, copy) for n in p.tabs[k]["nodes"].values() if n["kind"] == "assign"] == ["@Store@A1"] * 2
    for bad, code in (("", "FLOW_NAME"), ("MAIN", "FLOW_NAME_USED")):
        with pytest.raises(DomainError, match=code):
            p.add_tab(bad)
    p.open_tab(first)
    assert p.called(fn)
    p.save()
    assert Program(tmp_path).data == p.data
    p.delete_tab(first)
    assert p.data["tab"] == copy
    p.delete_tab(empty)
    with pytest.raises(DomainError, match="TAB_LAST"):
        p.delete_tab(copy)


def round_button(back, place=(200, 120), size=60, seed=7):
    """A round button in front of a background, on a window of 640 x 360."""
    image = np.repeat(np.repeat(np.random.default_rng(back).integers(20, 230, (45, 80, 1), np.uint8), 8, 0), 8, 1).repeat(3, 2)
    face, (x, y) = texture((0, 0, size, size), seed), place
    inside = match.ellipse(size, size) > 0
    image[y : y + size, x : x + size][inside] = face[inside]
    return image


def test_a_round_frame_leaves_the_background_out(tmp_path):
    p, box = Program(tmp_path), (200 / 640, 120 / 360, 60 / 640, 60 / 360)
    screen = p.add_screen("city", round_button(1))
    square, circle = p.add_mark(screen, "square", "button"), p.add_mark(screen, "circle", "button")
    p.marks[circle]["round"] = True
    for mark in (square, circle):
        p.draw(mark, round_button(1), box)
    same, other, gone = (Look(p, round_button(*v)) for v in ((1,), (2,), (2, (200, 120), 60, 99)))
    assert same.find(square).ok and same.find(circle).ok
    assert not other.find(square).ok and other.find(circle).ok and not gone.find(circle).ok
    p.learn(circle, round_button(2))
    p.learn(circle, round_button(3))
    assert Look(p, round_button(4)).find(circle).ok and not Look(p, round_button(4, seed=99)).find(circle).ok
    small = p.small_picture(circle)
    assert small[0, 0].max() <= 63 and np.array_equal(small[30, 30], round_button(1)[150, 230])  # the corners are dark


def test_the_owner_sets_how_alike_a_picture_must_be(tmp_path):
    p = Program(tmp_path)
    m = taught(p)
    game = Game()
    look = Look(p, game.show())
    assert look.find(m["search"]).percent == (100, 92)
    p.set_default("match", 80)
    assert Look(p, game.show()).find(m["search"]).percent[1] == 80
    p.marks[m["search"]]["match"] = 97
    assert Look(p, game.show()).find(m["search"]).percent[1] == 97 and Look(p, game.show()).find(m["close"]).needed == 0.8
    p.learn(m["search"], game.show())
    p.set_default("match", 5)
    assert p.data["defaults"]["match"] == 70  # never so low that everything is alike
    assert Match(0.9199, 0.92, (0, 0), (0, 0, 0, 0)).percent == (91, 92) and Match(0.99999, 0.92, (0, 0), (0, 0, 0, 0)).percent == (100, 92)
    assert Look(p, game.show()[::2, ::2].copy()).find(m["search"]).percent[1] == 91  # another window size


def test_a_component_is_made_and_changed(tmp_path):
    p = Program(tmp_path)
    key = p.set_component("", "Farm acc", [("", "ID"), ("", "gold bars"), ("", "run")])
    own = p.components[key]
    assert own == {"name": "$farm_acc", "fields": ["id", "gold_bars", "run"], "rows": [], "grow": False}
    assert p.add_entries(key, ["1001", " farm  b "]) == ["1001", "farm b"]
    p.set_entry(key, 0, "gold_bars", "5M")
    p.set_entry(key, 0, "run", "$farm_acc[1001].gold_bars + @a1")
    table = p.add_table("Kho")
    p.set_cells(table, {"A1": "1", "B1": '$farm_acc[1001].run & "$farm_acc[1001].run"', "C1": "$farm_acc[$who].gold_bars"})
    box = p.add_box(MAIN, "assign", into="$farm_acc[1001].run", value="COUNT($farm_acc)")
    # nothing is taken twice, and one that is wrong changes nothing
    for names, code in ((["1002", "FARM B"], "COMPONENT_TWICE"), ([""], "COMPONENT_KEY_TEXT"), (["$x"], "COMPONENT_KEY_TEXT"), (['a"b'], "COMPONENT_KEY_TEXT")):
        with pytest.raises(DomainError, match=code):
            Program.add_entries(p, key, names)
        own["rows"] = own["rows"][:2]
    # other names, another order, one more, all at once
    p.set_component(key, "Farm", [("id", "id"), ("run", "gold_bars"), ("gold_bars", "run"), ("", "wood")], grow=True)
    assert own["name"] == "$farm" and own["fields"] == ["id", "gold_bars", "run", "wood"] and own["grow"]
    assert own["rows"][0] == {"id": "1001", "run": "5M", "gold_bars": "$farm[1001].run + @A1"}
    cells = p.tables[table]["cells"]
    assert cells["B1"] == '$farm[1001].gold_bars & "$farm_acc[1001].run"' and cells["C1"] == "$farm[$who].run" and p.main["nodes"][box]["into"] == "$farm[1001].gold_bars"
    # a key that is changed is followed where it is written down
    p.set_entry(key, 0, "id", "1009 x")
    assert cells["B1"].startswith('$farm["1009 x"].gold_bars') and p.main["nodes"][box]["into"] == '$farm["1009 x"].gold_bars'
    with pytest.raises(DomainError, match="COMPONENT_TWICE"):
        p.set_entry(key, 0, "id", "Farm b")
    with pytest.raises(DomainError, match="COMPONENT_VALUE"):
        p.set_entry(key, 0, "wood", "$a = 1")
    # what is used can not go away
    for fields, code in (([("id", "id"), ("run", "run"), ("wood", "wood")], "COMPONENT_IN_USE"), ([("id", "id")], "COMPONENT_LEAST"), ([("run", "run"), ("id", "id")], "COMPONENT_KEY"), ([("id", "id"), ("", "a"), ("", "A")], "COMPONENT_TWICE"), ([("id", "id"), ("", "1a")], "LOCAL_NAME")):
        with pytest.raises(DomainError, match=code):
            p.set_component(key, "Farm", fields)
    with pytest.raises(DomainError, match="COMPONENT_IN_USE"):
        p.delete_component(key)
    assert set(p.component_users("$farm", "run")) == {"@Kho@C1", "$farm[1009 x]"} and p.component_users("$farm", "wood") == []
    p.save()
    assert Program(tmp_path).components == p.components
    p.set_cells(table, {"B1": "", "C1": ""})
    p.main.update(nodes={}, start="")
    p.set_entry(key, 0, "gold_bars", "")
    p.drop_entries(key, [0])
    p.delete_component(key)
    assert not p.components


def test_a_component_and_a_variable_never_have_the_same_name(tmp_path):
    p = Program(tmp_path)
    table = p.add_table("Kho")
    p.set_cells(table, {"A1": "$level = 5", "A2": "$read + 1"})
    p.add_box(MAIN, "assign", into="$food", value="1")
    for name in ("level", "$food", "read", "$old"):
        with pytest.raises(DomainError, match="COMPONENT_NAME"):
            p.set_component("", name, [("", "id"), ("", "a")], stored=["$old"])
    assert not p.components
    key = p.set_component("", "farm", [("", "id"), ("", "a")])
    with pytest.raises(DomainError, match="COMPONENT_NAME"):
        p.set_component("", "Farm", [("", "id"), ("", "a")])
    with pytest.raises(DomainError, match="COMPONENT_NAME"):
        p.set_component(key, "food", [("id", "id"), ("a", "a")])
    with pytest.raises(DomainError, match="COMPONENT_NAME"):
        p.set_cell(table, "B1", "$farm = 3")
    with pytest.raises(DomainError, match="COMPONENT_NAME"):
        p.rename_variable("$food", "farm")
    with pytest.raises(DomainError, match="COMPONENT_WHOLE"):
        p.target("$Farm")
    p.main["nodes"]["n1"]["into"] = "$farm"
    assert [c for c, _ in p.problems()] == ["COMPONENT_WHOLE"] and p.global_kind("$farm") == "component"


def test_a_component_is_put_into_a_table(tmp_path):
    p = Program(tmp_path)
    key = p.set_component("", "farm", [("", "id"), ("", "go"), ("", "run")])
    p.add_entries(key, ["1001", "farm 2", "1003"])
    p.set_entry(key, 0, "go", "500")
    p.set_entry(key, 2, "run", "=2*2")
    assert p.export_cells(key, "B2", [0], False, False) == {"B2": "$farm[1001].go", "C2": "$farm[1001].run"}
    cells = p.export_cells(key, "B2", [1, 2], True, True)
    assert cells == {"B2": "id", "C2": "go", "D2": "run", "B3": '$farm["farm 2"].id', "C3": '$farm["farm 2"].go', "D3": '$farm["farm 2"].run', "B4": "$farm[1003].id", "C4": "$farm[1003].go", "D4": "$farm[1003].run"}
    assert p.export_cells(key, "A1", [0, 2], True, False, p.book()) == {"A1": "1001", "B1": "500", "C1": "", "A2": "1003", "B2": "", "C2": "4"}
    with pytest.raises(DomainError, match="TABLE_SIZE"):
        p.export_cells(key, "BG1", [0], True, False)
    table = p.add_table("Kho")
    p.set_cells(table, cells)
    p.set_entry(key, 2, "run", "9")
    assert p.book().value("@D4") == 9  # it follows


def test_arrays_of_earlier_versions_become_components(tmp_path):
    p = Program(tmp_path)
    table, other = p.add_table("Kho"), p.add_table("Two")
    p.tables[table]["cells"] = {"A1": "$store = @A2:@D4", "A2": "ID", "B2": "Gold bars", "C2": "1st", "D2": "", "A3": "1001", "B3": "5M", "C3": "@B3 * 2", "A4": "farm b", "B4": "=2*3",
                                "F1": '$store[$id, "gold bars"] + 1', "F2": '$store[$store[1001, "id"], "1st"]', "F3": '$store[#1, "id"]', "F4": '$store[$id, "gold" & " bars"]', "F5": "COUNT($store)"}  # fmt: skip
    p.tables[other]["cells"] = {"A1": "a", "A2": "x", "A3": "X", "D1": "$bad = @A1:@B3"}
    p.main["nodes"] = {}
    box = p.add_box(MAIN, "assign", into='$STORE[@Two@A1, "GOLD BARS"]', value='$store["farm b"; "Gold Bars"]')
    p.data |= {"schema": 6, "grow": ["$store"]}
    del p.data["components"]
    p.save()
    old = (tmp_path / "program.json").read_bytes()
    q = Program(tmp_path)
    assert q.left_over == ["$bad"] and q.tables[other]["cells"]["D1"] == "$bad = @A1:@B3"  # two entries with one name: nothing is guessed
    [own] = q.components.values()
    assert own == {"name": "$store", "grow": True, "fields": ["id", "gold_bars", "f_1st", "field_4"], "rows": [{"id": "1001", "gold_bars": "5M", "f_1st": "@Kho@B3 * 2"}, {"id": "farm b", "gold_bars": "=2*3"}]}
    cells = q.tables[table]["cells"]
    assert cells["A1"] == "$store" and cells["B3"] == "$store[1001].gold_bars" and cells["C4"] == '$store["farm b"].f_1st' and cells["B2"] == "Gold bars"
    assert cells["F1"] == "$store[$id].gold_bars + 1" and cells["F2"] == "$store[$store[1001].id].f_1st" and cells["F5"] == "COUNT($store)"
    assert cells["F3"] == '$store[#1, "id"]' and cells["F4"] == '$store[$id, "gold" & " bars"]'  # was worked out: it stays, and is an error that can be seen
    node = q.main["nodes"][box]
    assert (node["into"], node["value"]) == ("$STORE[@Two@A1].gold_bars", '$store["farm b"].gold_bars')
    b = q.book({"$id": 1001.0})
    assert [b.value(f"@Kho@{c}") for c in ("A3", "B3", "C3", "A4", "B4", "F1", "F2")] == [1001, 5_000_000, 10_000_000, "farm b", 6, 5_000_001, 10_000_000]
    with pytest.raises(DomainError):
        b.value("@Kho@F3")
    with pytest.raises(DomainError, match="ARRAY_GONE"):
        q.set_cell(other, "E1", "$new = @A1:@B2")
    q.save()
    assert (tmp_path / "program.schema6.json").read_bytes() == old and Program(tmp_path).data == q.data and Program(tmp_path).left_over == []


def test_constants_are_set_once(tmp_path):
    p = Program(tmp_path)
    table, main2 = p.add_table("Kho"), ""
    a = p.add_box(MAIN, "assign", into="$a", value="$90")
    b = p.add_box(MAIN, "assign", into="$b", value="$a + $10")
    p.wire(MAIN, a, "ok", b)
    nodes = p.main["nodes"]
    assert p.problems() == [] and p.constants(MAIN) == {"$a": {90.0}} and [p.global_kind(n) for n in ("$a", "$b", "$c")] == ["constant", "main", "idle"]
    nodes[b]["into"] = "$a"
    assert [c for c, _ in p.problems()] == ["CONSTANT_LOCKED", "CONSTANT_LOCKED"]
    nodes[b]["value"] = "$90"
    assert p.problems() == []  # the same again changes nothing
    nodes[b]["value"] = "$80"
    assert {c for c, _ in p.problems()} == {"CONSTANT_TWICE"} and "$a: 80, 90" in p.problems()[0][1]
    nodes[b] |= {"into": "$b", "value": "1"}
    main2 = p.add_tab("Other")
    p.open_tab(main2)
    p.add_box(MAIN, "loop", mode="count", into="$a", last="3")
    assert "CONSTANT_LOCKED" in [c for c, _ in p.problems()]  # main tabs share their variables
    p.delete_tab(main2)
    p.set_cell(table, "A1", "$c = $5M")
    nodes = p.main["nodes"]
    nodes[b]["into"] = "$c"
    assert [c for c, _ in p.problems()] == ["VARIABLE_DEFINED"] and p.global_kind("$c") == "constant"
    nodes[b]["into"] = "@A1"
    assert [c for c, _ in p.problems()] == ["CONSTANT_LOCKED"]  # nor is the cell itself written over
    with pytest.raises(DomainError, match="CONSTANT_LOCKED"):
        p.write_cell("@Kho@a1", 5.0)
    assert p.tables[table]["cells"] == {"A1": "$c = $5M"}
    fn = p.add_function("F")
    p.set_input(fn, "", "x", "number", "1")
    one, two = p.add_box(fn, "assign", into="a", value="$3"), p.add_box(fn, "scan", into="a")
    p.wire(fn, one, "ok", two)
    assert "CONSTANT_LOCKED" in [c for c, _ in p.problems(fn)]
    p.functions[fn]["nodes"][two]["into"] = "other"
    assert "CONSTANT_LOCKED" not in [c for c, _ in p.problems(fn)]
    p.functions[fn]["nodes"][one]["into"] = "x"
    assert "CONSTANT_LOCKED" in [c for c, _ in p.problems(fn)]  # a call gives it as well


def test_a_global_variable_gets_another_name_everywhere(tmp_path):
    p = Program(tmp_path)
    table = p.add_table("Kho")
    component(p, "Name", "id food", "a b")
    fn = p.add_function("Read")
    p.set_output(fn, "", "id")
    p.set_output(fn, "", "food")
    call = p.add_box(MAIN, "call", function=fn, row="$name[$id]", args={"x": "$id + 1"})
    test = p.add_box(MAIN, "compare", test='$id == "$id" && $id2 > 1')
    p.wire(MAIN, call, "ok", test)
    p.add_tab("Other")
    p.open_tab("main2") if "main2" in p.tabs else None
    p.add_box(MAIN, "assign", into="$x", value="$name[$ID].food")
    p.set_cells(table, {"F1": "$name[$id].food", "F2": "$who = $id"})
    first = p.tabs["main1"]["nodes"]
    assert p.globals_read()["$id"] and set(p.globals_read()) == {"$name", "$id", "$id2"} and "@Kho@F2" in p.globals_read()["$id"]
    for taken in ("who", "$x", "$id2", "$old"):
        with pytest.raises(DomainError, match="VARIABLE_USED"):
            p.rename_variable("$id", taken, stored=["$old"])
    with pytest.raises(DomainError, match="CONSTANT_LEFT"):
        p.rename_variable("$id", "$9")
    with pytest.raises(DomainError, match="FLOW_KEY"):
        p.rename_variable("$id", "_id")
    assert p.rename_variable("$id", "Acc") == "$acc"
    assert first[call]["row"] == "$name[$acc]" and first[call]["outs"] == {"id": "$acc"} and first[call]["args"] == {"x": "$acc + 1"}  # the output no longer has its name
    assert first[test]["test"] == '$acc == "$id" && $id2 > 1' and p.tables[table]["cells"]["F2"] == "$who = $acc"
    p.rename_component("$name", "$farm")
    assert p.tables[table]["cells"]["F1"] == "$farm[$acc].food" and first[call]["row"] == "$farm[$acc]"
    # an output with another name still goes to its field
    p.rename_name(fn, "food", "corn")
    assert first[call]["outs"] == {"id": "$acc", "corn": "$farm[$acc].food"}


def test_names_inside_a_function_are_listed_and_renamed(tmp_path):
    p = Program(tmp_path)
    fn = p.add_function("F")
    p.set_input(fn, "", "most", "number", "5")
    p.set_input(fn, "", "idle", "text", "x")
    scan = p.add_box(fn, "scan", into="food")
    test = p.add_box(fn, "compare", test="food > most && k != 2")
    p.add_box(fn, "assign", into="k", value="$3")
    p.set_output(fn, "", "food")
    call = p.add_box(MAIN, "call", function=fn, args={"most": "7"}, outs={"food": "$food"})
    names = {n["name"]: n for n in p.locals_of(fn)}
    assert {k: v["kinds"] for k, v in names.items()} == {"most": ["input_number"], "idle": ["input_text"], "food": ["inside", "output"], "k": ["constant"]}
    assert not names["idle"]["used"] and len(names["most"]["used"]) == 1 and names["food"]["written"] == ["food ← …"] and len(names["food"]["used"]) == 2
    for taken in ("most", "k", "food"):
        with pytest.raises(DomainError, match="LOCAL_USED"):
            p.rename_name(fn, "idle", taken)
    assert p.rename_name(fn, "food", "Corn") == "corn" and p.rename_name(fn, "most", "limit") == "limit" and p.rename_name(fn, "k", "k") == "k"
    nodes = p.functions[fn]["nodes"]
    assert nodes[scan]["into"] == "corn" and nodes[test]["test"] == "corn > limit && k != 2" and p.functions[fn]["outputs"] == ["corn"]
    assert p.main["nodes"][call]["args"] == {"limit": "7"} and p.main["nodes"][call]["outs"] == {"corn": "$food"}


def test_small_tables_of_earlier_versions_become_larger_once(tmp_path):
    p = Program(tmp_path)
    table = p.add_table("Kho")
    p.tables[table] |= {"cols": 5, "rows": 40, "cells": {"A1": "1"}}
    del p.data["wide"]
    p.save()
    again = Program(tmp_path)
    assert (again.tables[table]["cols"], again.tables[table]["rows"], again.tables[table]["cells"]) == (12, 40, {"A1": "1"})
    again.resize_table(table, 4, 10)
    again.save()
    assert Program(tmp_path).tables[table]["cols"] == 4  # what the owner chose stays
    again.set_default("table_cols", 7)
    assert again.tables[again.add_table("New")]["cols"] == 7
