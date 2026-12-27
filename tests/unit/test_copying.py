# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Boxes that are copied and pasted, in the same drawing and into others."""

import copy

import pytest

from sightscript.domain.errors import DomainError
from sightscript.training.copying import copy_boxes, paste_boxes
from sightscript.training.program import MAIN, Program, link
from tests.pretend import draw, taught

pytestmark = pytest.mark.vplan("V24")


@pytest.fixture
def p(tmp_path):
    out = Program(tmp_path)
    out.m = taught(out)
    return out


def places(program, key, boxes):
    return [(program.drawing(key)["nodes"][b]["x"], program.drawing(key)["nodes"][b]["y"]) for b in boxes]


def test_the_wires_between_the_copied_boxes_come_along(p):
    fn = p.add_function("F")
    b = draw(p, fn, {"a": ("see", {"images": [p.m["find"]], "delay": 2.5}), "s": ("scan", {"image": p.m["food"], "into": "food"}), "c": ("compare", {"op": ">", "right": "5"}),
                     "e": ("end", {}), "k": ("skip", {})}, "a.yes>s a.no>e s.ok>c s:value>c.left")  # fmt: skip
    p.aim(fn, b["k"], b["a"], True)
    p.aim(fn, b["k"], b["s"], True)
    before = copy.deepcopy(p.functions[fn]["nodes"])
    made = paste_boxes(p, copy_boxes(p, fn, [b["a"], b["s"], b["c"], b["k"]]), fn, 0, 500)
    nodes = p.functions[fn]["nodes"]
    a, s, c, k = made
    assert {n: nodes[n] for n in before} == before  # nothing of the old ones has changed
    assert nodes[a]["to"] == {"yes": s} and nodes[s]["to"] == {"ok": c} and nodes[c]["left"] == link(s, "value") and nodes[k]["aims"] == [a, s]
    assert nodes[a]["images"] == [p.m["find"]] and nodes[a]["delay"] == 2.5 and places(p, fn, made) == [(0, 500), (300, 500), (600, 500), (1200, 500)]
    nodes[a]["images"].append("x")
    assert nodes[b["a"]]["images"] == [p.m["find"]]  # a copy of its own
    # at the same place again: a little beside
    assert places(p, fn, paste_boxes(p, copy_boxes(p, fn, [b["c"]]), fn, 600, 500)) == [(630, 530)]
    p.save()
    assert Program(p.folder).functions[fn]["nodes"] == nodes


def test_values_from_a_box_that_was_not_copied(p):
    fn, other = p.add_function("F"), p.add_function("G")
    p.set_input(fn, "", "pic", "image", p.m["search"])
    b = draw(p, fn, {"a": ("click", {}), "s": ("scan", {"image": p.m["food"], "into": "food"}), "c": ("compare", {"right": "5"})}, "s:value>c.left")
    p.connect(fn, p.input_box(fn, "pic"), "value", b["a"], "image")
    copied = copy_boxes(p, fn, [b["a"], b["c"]])
    a, c = paste_boxes(p, copied, fn, 0, 400)
    nodes = p.functions[fn]["nodes"]
    assert nodes[a]["image"] == nodes[b["a"]]["image"] and nodes[c]["left"] == link(b["s"], "value")  # taken from there again
    a, c = paste_boxes(p, copied, other, 0, 0)
    nodes = p.functions[other]["nodes"]
    assert nodes[a]["image"] == p.m["search"] and nodes[c]["left"] == "" and p.functions[other]["start"] == a  # the usual picture, and nothing
    # another box got the key meanwhile
    p.delete_box(fn, b["s"])
    p.functions[fn]["nodes"][b["s"]] = {**copied.around[b["s"]], "into": "wood"}
    _a, c = paste_boxes(p, copied, fn, 0, 800)
    assert p.functions[fn]["nodes"][c]["left"] == ""


def test_inputs_and_outputs_of_functions(p):
    fn, other = p.add_function("F"), p.add_function("G")
    p.set_input(fn, "", "much", "number", "7")
    b = draw(p, fn, {"a": ("assign", {"into": "twice"})}, "")
    first = p.input_box(fn, "much")
    p.connect(fn, first, "value", b["a"], "value")
    p.set_output(fn, "", "twice")
    out = next(k for k, n in p.functions[fn]["nodes"].items() if n["kind"] == "output")
    copied = copy_boxes(p, fn, [first, b["a"], out])
    # in the same function there is one input of that name, and any number of output boxes
    made = paste_boxes(p, copied, fn, 0, 500)
    nodes = p.functions[fn]["nodes"]
    assert [nodes[k]["kind"] for k in made] == ["assign", "output"] and nodes[made[0]]["value"] == link(first, "value") and nodes[made[1]]["value"] == link(made[0], "value")
    assert len(p.functions[fn]["inputs"]) == 1 and p.functions[fn]["outputs"] == ["twice"]
    # another function gets them
    made = paste_boxes(p, copied, other, 0, 0)
    fresh, nodes = p.input_box(other, "much"), p.functions[other]["nodes"]
    assert len(made) == 3 and nodes[made[1]]["value"] == link(fresh, "value") and p.functions[other]["inputs"] == p.functions[fn]["inputs"] and p.functions[other]["outputs"] == ["twice"]
    with pytest.raises(DomainError, match="LOCAL_USED"):
        paste_boxes(p, copy_boxes(p, fn, [first]), fn, 0, 0)
    p.set_input(p.add_function("H"), "", "much", "image")
    with pytest.raises(DomainError, match="LOCAL_USED"):
        paste_boxes(p, copied, "f3", 0, 0)


def test_boxes_of_main_go_into_other_mains(p):
    fn = p.add_function("F")
    p.set_input(fn, "", "n", "number")
    p.set_input(fn, "", "old", "number")
    b = draw(p, MAIN, {"i": ("input", {"value": "$x"}), "c": ("call", {"function": fn, "args": {"old": "3"}, "row": ""}), "g": ("gather", {}), "w": ("wait", {"seconds": "2"})}, "c.ok>g.p2 g.ok>w i:value>c.args.n")
    copied = copy_boxes(p, MAIN, b.values())
    p.drop_input(fn, "old")  # the function has changed meanwhile
    tab = p.add_tab("Other")
    p.open_tab(tab)
    made = paste_boxes(p, copied, MAIN, 0, 0)
    nodes = p.main["nodes"]
    i, c, g, w = made
    assert nodes[c]["args"] == {"n": link(i, "value")} and nodes[c]["to"] == {"ok": f"{g}.p2"} and nodes[g]["to"] == {"ok": w} and p.main["start"] == c
    with pytest.raises(DomainError, match="PASTE_WHERE"):
        paste_boxes(p, copied, fn, 0, 0)
    for drawing in p.tabs.values():
        drawing["nodes"], drawing["start"] = {}, ""
    p.delete_function(fn)
    with pytest.raises(DomainError, match="PASTE_GONE"):
        paste_boxes(p, copied, MAIN, 0, 0)
