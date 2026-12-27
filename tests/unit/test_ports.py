# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Wires that carry values, input and output boxes, boxes with several ports, and pictures that may be missing."""

import json

import numpy as np
import pytest

from sightscript.domain.errors import DomainError
from sightscript.training.program import MAIN, Program, link
from sightscript.vision.frame import load_image
from tests.pretend import draw, older, taught
from tests.unit.test_run import World, call, click, see

pytestmark = pytest.mark.vplan("V24")


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def scan(ref, **more):
    return "scan", {"image": ref, **more}


def ports(*names, value=False):
    return {"ports": [{"id": f"p{n}", "name": name} | ({"value": ""} if value else {}) for n, name in enumerate(names, 1)]}


def refused(code, fn):
    with pytest.raises(DomainError, match=code):
        fn()


def test_a_value_goes_from_the_scan_to_the_tables_only_over_wires(w):
    """Scan → output box → dot of the call → output box of main, and an input box of main → dot of the call."""
    m, p = w.m, w.p
    read = w.fn("Read", {"s": scan(m["teams"]), "c": ("compare", {"op": "<", "right": "1"})}, "s.ok>c s:value>c.left")
    p.set_output(read, "", "teams", value="")
    p.connect(read, "n1", "", "o1")
    p.set_input(read, "", "most", "number")
    p.connect(read, "i1", "", "n2", "right")  # takes over what was written there
    assert p.functions[read]["inputs"] == [{"name": "most", "type": "number", "default": "1"}]
    w.main({"a": call(read), "b": ("compare", {"op": "=", "right": "3"}), "e": ("end", {"good": False})}, "a.ok>b a:teams>b.left b.no>e")
    out, amount = p.add_box(MAIN, "output"), p.add_box(MAIN, "input", value="$most")
    p.connect(MAIN, "n1", "teams", out)
    p.connect(MAIN, amount, "", "n1")
    assert ("FLOW_VALUE_MISSING", "main → …") in p.problems() and p.drawing(MAIN)["nodes"]["n1"]["args"] == {"most": "→i1.value"}
    p.drawing(MAIN)["nodes"][out]["into"] = "$teams"
    assert p.variables() == {"$teams": "Read → teams"} and "$most" in p.names_used()
    w.memory["$most"] = 4.0
    assert w.run().code == "RUN_DONE" and w.memory == {"$most": 4, "$teams": 3} and w.said("yes")[0]["text"] == "3 < 4"


def test_the_output_of_one_function_is_the_input_of_the_next(w):
    m, p = w.m, w.p
    read, tell = w.fn("Read", {"s": scan(m["food"])}), w.fn("Tell", {"a": ("assign", {"into": "x", "value": "n / 2"})}, inputs=[("n", "number")])
    p.set_output(read, "", "food", value=link("n1", "value"))
    p.set_output(tell, "", "half", value=link("n1", "value"))
    w.main({"a": call(read), "b": call(tell, outs={"half": "$half"})}, "a.ok>b a:food>b")
    assert w.run().code == "RUN_DONE" and w.memory == {"$half": 2_600_000}


def test_a_picture_arrives_over_a_wire(w):
    m, p = w.m, w.p
    press = w.fn("Press", {"c": click("")}, inputs=[("what", "image")])
    p.connect(press, "i1", "value", "n1", "image")
    w.main({"a": call(press)})
    box = p.add_box(MAIN, "input")
    assert ("INPUT_MISSING", "main → Press: what") in p.problems()
    p.connect(MAIN, box, "", "n1")
    assert p.drawing(MAIN)["nodes"][box]["type"] == "image" and any(c == "FLOW_ITEM_MISSING" for c, _ in p.problems())
    p.drawing(MAIN)["nodes"][box]["image"] = m["search"]
    assert w.run().code == "RUN_DONE" and w.game.at == "panel"
    assert p.pictures_of(MAIN, p.drawing(MAIN)["nodes"]["n1"]) == [m["search"]]


def test_a_value_that_is_not_there_yet_is_an_error_and_never_zero(w):
    m = w.m
    fn = w.fn("Early", {"c": ("compare", {"op": "<", "right": "5"}), "s": scan(m["teams"]), "e": ("end", {})}, "c.no>s c.yes>e s:value>c.left")
    w.main({"a": call(fn)})
    end = w.run()
    assert (end.code, end.text) == ("RUN_ERROR", "LINK_EMPTY")


def test_what_can_not_be_joined(w):
    m, p = w.m, w.p
    fn = w.fn("F", {"s": scan(m["teams"]), "c": click(m["search"]), "x": ("ask", {}), "l": see(m["city"])}, inputs=[("pic", "image", m["city"]), ("free", "number")])
    p.set_output(fn, "", "o", value="")
    refused("LINK_NO_SLOT", lambda: p.connect(fn, "n1", "", "n2"))
    refused("LINK_TYPE", lambda: p.connect(fn, "n1", "", "n2", "image"))
    refused("LINK_NOTHING", lambda: p.connect(fn, "n3", "", "o1"))
    refused("LINK_NO_SLOT", lambda: p.connect(fn, "i1", "", "o1"))
    refused("WIRE_END", lambda: p.wire(fn, "n1", "ok", "o1"))
    refused("SKIP_WHAT", lambda: p.aim(fn, p.add_box(fn, "skip"), "n3", True))
    p.connect(fn, "i1", "", "n4", "images.0")
    p.connect(fn, "i2", "", "n4")  # nothing was said about it, so it becomes a picture as well and takes the filled place
    assert p.functions[fn]["nodes"]["n4"]["images"] == ["→i2.value"] and p.functions[fn]["inputs"][1]["type"] == "image"
    source, out = p.add_box(MAIN, "input"), p.add_box(MAIN, "output")
    refused("LINK_IDLE", lambda: p.connect(MAIN, source, "", out))
    p.unplug(fn, "n4", "images.0")
    p.connect(fn, "n1", "", "o1")
    p.delete_box(fn, "n1")
    assert p.functions[fn]["nodes"]["o1"]["value"] == ""
    p.delete_box(fn, "o1")
    p.delete_box(fn, "i2")
    assert p.functions[fn]["outputs"] == [] and [i["name"] for i in p.functions[fn]["inputs"]] == ["pic"] and p.functions[fn]["start"] == "n2"


def test_one_into_many_goes_by_name_and_then_on(w):
    p = w.p
    note = {n: ("assign", {"into": "$log", "value": f"$log * 10 + {n[1]}"}) for n in ("a1", "a2", "a3", "a4")}
    w.main({"s": ("spread", ports("2", "10", "B")), **note}, "s.p1>a2 s.p2>a1 s.p3>a3 s.ok>a4")
    w.memory["$log"] = 0.0
    assert w.run().code == "RUN_DONE" and w.memory["$log"] == 1234  # "10" < "2" < "B"
    p.name_port(MAIN, "n1", "p2", "b")
    w.memory["$log"] = 0.0
    assert w.run().code == "RUN_DONE" and w.memory["$log"] == 2314 and [f["name"] for f in w.said("port")] == ["2", "B", "b"]


def test_a_failed_way_stops_the_ones_behind_it(w):
    m = w.m
    fn = w.fn("Shop", {"s": see(m["shop"], wait=2)})
    w.main({"s": ("spread", ports("01", "02")), "a": call(fn), "b": ("assign", {"into": "$x", "value": "1"})}, "s.p1>a s.p2>b")
    assert w.run().text == "PICTURE_NOT_SEEN" and w.memory == {} and w.p.unknown


def test_many_into_one_passes_on_each_picture(w):
    """Three pictures into one click: the same box works through them by name."""
    m, p = w.m, w.p
    fn = w.fn("Way", {"g": ("gather", ports("3", "1", "2", value=True)), "c": click(""), "e": ("assign", {"into": "x", "value": "1"})}, "g.each>c g.ok>e",
              inputs=[("one", "image", m["gather"]), ("two", "image", m["search"]), ("three", "image", m["find"])], outputs=["x"])  # fmt: skip
    for n in (1, 2, 3):
        p.connect(fn, f"i{n}", "", "n1", f"ports.p{n}")
    p.connect(fn, "n1", "", "n2")
    w.main({"a": call(fn, outs={"x": "$done"})})
    assert w.run().code == "RUN_DONE" and w.game.sent == ["1001"] and w.memory == {"$done": 1}
    assert [f["image"] for f in w.said("sent")] == ["city / search", "panel / find", "mine / gather"]


def test_many_into_one_from_several_ways(w):
    """One goes out into three scans, and all of them come back into one box that adds up."""
    m, p = w.m, w.p
    way = {"s": ("spread", ports("01", "02")), "a": scan(m["teams"]), "b": scan(m["food"]), "g": ("gather", ports("01", "02", value=True))}
    fn = w.fn("Add", {"z": ("assign", {"into": "total", "value": "0"}), **way, "n": ("assign", {"into": "now"}), "u": ("assign", {"into": "total", "value": "total + now"})},
              "z.ok>s s.p1>a s.p2>b a.ok>g.p1 b.ok>g.p2 g.each>n n.ok>u g:value>n", outputs=["total"])  # fmt: skip
    w.main({"a": call(fn, outs={"total": "$sum"})})
    assert w.run().code == "RUN_DONE" and w.memory == {"$sum": 5_200_003}
    assert p.outputs(p.functions[fn]["nodes"]["n5"]) == ["each", "ok"]


def test_waiting_until_every_port_has_come(w):
    m, p = w.m, w.p
    boxes = {"s": ("spread", ports("01", "02")), "a": scan(m["teams"]), "b": scan(m["food"]), "g": ("gather", {**ports("x", "y", value=True), "all": True}), "t": ("assign", {"into": "total", "value": "v"}),
             "v": ("assign", {"into": "v"})}  # fmt: skip
    fn = w.fn("Both", boxes, "s.p1>a s.p2>b a.ok>g.p1 b.ok>g.p2 g.ok>v v.ok>t g:p2>v", outputs=["total"])
    w.main({"a": call(fn, outs={"total": "$sum"})})
    assert w.run().code == "RUN_DONE" and w.memory == {"$sum": 5_200_000}
    assert len(w.said("port_wait")) == 1 and p.gives(p.functions[fn]["nodes"]["n4"]) == ["p1", "p2"]
    p.wire(fn, "n1", "p2", "")  # nothing brings the second one any more
    end = w.run()
    assert (end.code, end.text) == ("RUN_ERROR", "PORTS_MISSING")


def test_ports_have_limits(w):
    p = w.p
    fn = p.add_function("F")
    box, other = p.add_box(fn, "spread"), p.add_box(fn, "wait")
    assert [q["name"] for q in p.functions[fn]["nodes"][box]["ports"]] == ["01", "02"]
    p.wire(fn, box, "p2", other)
    refused("PORTS_LEAST", lambda: p.drop_port(fn, box, "p1"))
    for _ in range(6):
        p.add_port(fn, box)
    refused("PORTS_MOST", lambda: p.add_port(fn, box))
    refused("FLOW_NAME_USED", lambda: p.name_port(fn, box, "p1", "03"))
    p.drop_port(fn, box, "p2")
    assert p.functions[fn]["nodes"][box]["to"] == {} and p.add_port(fn, box) == "p9" and p.functions[fn]["nodes"][box]["ports"][-1]["name"] == "02"
    assert ("PORTS_OPEN", "F → 01 02 03 04 05 06 07 08") in p.problems(fn)


def skipping(w, fn, *boxes, **more):
    skip = w.p.add_box(fn, "skip", **more)
    for box in boxes:
        w.p.aim(fn, skip, box, True)
    return skip


def test_a_farm_is_skipped_when_a_picture_is_missing(w):
    """One box in main, pointing to the calls, is all there is to set up."""
    m, p = w.m, w.p
    shop = w.fn("Shop", {"t": scan(m["teams"], into="n"), "s": see(m["shop"], wait=100)}, "t.ok>s", outputs=["n"])
    outer = w.fn("Outer", {"a": call(shop)})
    w.main({"a": call(outer), "b": call(shop, outs={"n": "$n"}), "c": ("assign", {"into": "$end", "value": "1"})}, "a.ok>b b.ok>c")
    skipping(w, MAIN, "n1", "n2", skip_s=4)
    before = w.time
    assert w.run().code == "RUN_DONE" and w.memory == {"$end": 1} and w.time - before < 14
    assert [f["detail"] for f in w.said("skipped")] == ["shop", "shop"] and not w.said("failed")
    (kept,) = p.unknown
    assert kept["why"] == "SKIPPED|shop" and (p.folder / kept["picture"]).exists()
    w.game.at = "panel"
    fn = p.drawing(MAIN)["nodes"]["n2"]
    p.wire(MAIN, "n2", "skip", p.add_box(MAIN, "assign", into="$skipped", value="1"))
    assert w.run().code == "RUN_DONE" and w.memory == {"$end": 1, "$skipped": 1} and fn["to"]["ok"]
    assert {u["node"] for u in p.unknown} == {"n1", "n2"}


def test_only_the_newest_skipped_picture_is_kept(w):
    m, p = w.m, w.p
    fn = w.fn("Shop", {"s": see(m["shop"])})
    skipping(w, fn, "n1", skip_s=1)
    w.main({"a": call(fn)})
    w.run()
    w.game.at = "panel"
    w.run()
    assert len(p.unknown) == 1 and len(list((p.folder / "unknown").iterdir())) == 1
    assert np.array_equal(load_image(p.folder / p.unknown[0]["picture"]), w.game.show())


def test_only_the_box_is_skipped(w):
    m, p = w.m, w.p
    fn = w.fn("Go", {"a": click(m["popup"]), "b": see(m["shop"]), "c": click(m["search"])}, "a.ok>b b.yes>c")
    skip = skipping(w, fn, "n1", "n2", skip_s=1, what="box")
    w.main({"a": call(fn)})
    assert w.run().code == "RUN_DONE" and w.game.at == "panel" and len(w.said("skipped")) == 2
    w.game.at = "city"
    p.functions[fn]["nodes"][skip]["what"] = "function"
    assert w.run().code == "RUN_DONE" and w.game.at == "city" and len(w.said("skipped")) == 1


def test_only_what_is_not_seen_is_skipped(w):
    """A press without effect stays an error, and a wire the owner drew goes first."""
    m, p = w.m, w.p
    fn = w.fn("Open", {"a": click(m["search"], expect=m["find"], expect_s=1), "s": see(m["shop"], wait=1), "x": ("assign", {"into": "x", "value": "1"})}, "s.no>x", outputs=["x"])
    skipping(w, fn, "n1", "n2")
    w.main({"a": call(fn, outs={"x": "$x"})})
    w.game.lost = 9
    assert w.run().text == "EXPECT_NOT_SEEN" and not w.said("skipped")
    p.functions[fn]["start"], w.game.at = "n2", "city"
    assert w.run().code == "RUN_DONE" and w.memory == {"$x": 1} and not w.said("skipped")
    q = w.fn("Read", {"a": scan(m["food"], reads="number", into="f", wait=1)})
    skipping(w, q, "n1")
    p.drawing(MAIN)["nodes"]["n1"] |= {"function": q, "outs": {}}
    w.game.unread = True
    assert w.run().text == "FLOW_UNREADABLE"


def test_a_watch_may_be_skipped_too(w):
    m, p = w.m, w.p
    watch = w.fn("Guard", {"s": see(m["popup"]), "b": see(m["shop"])}, "s.yes>b", kind="watch")
    skipping(w, watch, "n2", skip_s=1)
    w.main({"w": call(watch), "a": ("wait", {"seconds": "8"})}, "w.ok>a")

    def once(r):
        w.game.popup = 1 if 102 < w.time < 104 else 0

    assert w.run(each=once).code == "RUN_DONE" and w.said("skipped") and w.said("watch_done") and p.called(watch)


def test_a_program_of_the_version_before_is_taken_over(tmp_path):
    p = Program(tmp_path)
    m, fn = taught(p), p.add_function("Read")
    draw(p, fn, {"s": see(m["city"]), "a": scan(m["food"], into="amount"), "c": ("compare", {"left": "amount", "op": "<", "right": "most"}), "d": ("assign", {"into": "x", "value": "amount + most"})}, "s.yes>a a.ok>c c.yes>d")
    p.functions[fn] |= {"inputs": [{"name": "place", "type": "image", "default": m["city"]}, {"name": "most", "type": "number", "default": "5"}], "outputs": ["amount"]}
    p.functions[fn]["nodes"]["n1"]["images"] = ["=place"]
    older(p, 2)
    old = (tmp_path / "program.json").read_bytes()
    q = Program(tmp_path)
    nodes = q.functions[fn]["nodes"]
    assert nodes["n1"]["images"] == ["→i1.value"] and (nodes["n3"]["left"], nodes["n3"]["right"]) == ("→n2.value", "→i2.value")
    assert nodes["o1"]["value"] == "→n2.value" and nodes["n4"]["value"] == "amount + most" and q.functions[fn]["start"] == "n1" and not q.problems(fn)
    q.save()
    assert (tmp_path / "program.schema2.json").read_bytes() == old and json.loads((tmp_path / "program.json").read_text())["schema"] == 7
    assert Program(tmp_path).data == q.data


def waits(all_=True, **times):
    return "gather", {"ports": [{"id": f"p{i}", "name": n, "value": "", "wait": t} for i, (n, t) in enumerate(times.items(), 1)], "all": all_}


def took(w, **more):
    began = w.time
    end = w.run(**more)
    return end.code, round(w.time - began)


def test_ports_wait_at_the_same_time(w):
    w.memory.update({"$a1": 4.0, "$a2": 10.0})
    w.main({"b": ("assign", {"into": "$n", "value": "0"}), "g": waits(a1="$a1", a2="$a2", a3="3 * 2"), "e": ("assign", {"into": "$n", "value": "$n + 1"})}, "b.ok>g.p1 g.ok>e")
    seen = []
    assert took(w, each=lambda r: seen.append((r.phase, r.timers()))) == ("RUN_DONE", 10) and w.memory["$n"] == 1  # as long as the longest, not 20; and once
    assert [f["name"] for f in w.said("port_timer")] == ["a2", "a3", "a1"]
    middle = next(t for phase, t in seen if phase == "wait" and dict(t)["a1"] == 0)
    assert dict(middle)["a2"] > 5 and 0 < dict(middle)["a3"] < 3
    # an empty time is no time, and without any it works as before
    w.p.main["nodes"][w.boxes["g"]]["ports"] = waits(a1="", a2="0", a3="-3")[1]["ports"]
    assert took(w) == ("RUN_DONE", 0)


def test_every_way_counts_from_its_own_end(w):
    way = {"s": ("spread", ports("1", "2")), "a": ("wait", {"seconds": "5"}), "b": ("wait", {"seconds": "2"}), "g": waits(x="6", y="1"), "e": ("assign", {"into": "$n", "value": "1"})}
    w.main(way, "s.p1>a s.p2>b a.ok>g.p1 b.ok>g.p2 g.ok>e")
    assert took(w) == ("RUN_DONE", 11)  # 5, then 6 that go on while the second way needs 2


def test_without_all_the_first_that_is_over_goes_first(w):
    w.memory["$order"] = ""
    way = {"s": ("spread", ports("1", "2", "3")), "a": ("assign", {"into": "$v", "value": "1"}), "b": ("assign", {"into": "$v", "value": "2"}), "c": ("assign", {"into": "$v", "value": "3"}),
           "g": waits(False, x="6", y="", z="3"), "e": ("assign", {"into": "$order", "value": '$order & "-" & "x"'}), "end": ("assign", {"into": "$done", "value": "1"})}  # fmt: skip
    w.main(way, "s.p1>a s.p2>b s.p3>c a.ok>g.p1 b.ok>g.p2 c.ok>g.p3 g.each>e s.ok>end")
    assert took(w) == ("RUN_DONE", 6) and w.memory["$order"].count("x") == 3 and w.memory["$done"] == 1
    assert [f["name"] for f in w.said("port") if f["name"] in "xyz"] == ["y", "z", "x"]


def test_a_watch_steps_in_while_ports_wait_and_its_time_does_not_count(w):
    m = w.m
    popup = w.p.add_watch("Popup", m["ok"])
    w.main({"w": call(popup), "g": waits(a="8", b="4")}, "w.ok>g.p1")

    def later(r):
        if w.time > start + 3 and not w.game.closed:
            w.game.popup = 1

    start = w.time
    code, seconds = took(w, each=later)
    assert code == "RUN_DONE" and w.game.closed == 1 and seconds >= 8


def test_waiting_times_are_checked_and_follow_a_new_name(w):
    p = w.p
    boxes = w.main({"g": waits(a="$none", b="2")})
    assert [c for c, _ in p.problems()] == ["FORMULA_KEY"]  # but no "nothing is joined": it begins with this box
    w.memory["$cho"] = "abc"
    p.set_wait(MAIN, boxes["g"], " $CHO ", "p1")
    assert p.main["nodes"][boxes["g"]]["ports"][0]["wait"] == "$CHO" and p.problems(stored=w.memory) == [] and "$cho" in p.names_used() and "$cho" in p.globals_read()
    assert w.run().text == "FORMULA_TEXT"
    p.rename_variable("$cho", "$pause")
    assert p.main["nodes"][boxes["g"]]["ports"][0]["wait"] == "$pause"
    with pytest.raises(DomainError, match="FORMULA_SYNTAX"):
        p.set_wait(MAIN, boxes["g"], "3 +", "p1")
    with pytest.raises(DomainError, match="FORMULA_TEXT"):
        p.set_wait(MAIN, boxes["g"], "soon", "p1")
    p.main.update(nodes={}, start="")
    boxes = w.main({"g": waits(a="", b="")})
    assert [c for c, _ in p.problems()] == ["PORTS_OPEN"]


def test_a_delay_can_come_from_an_input(w):
    m = w.m
    fn = w.fn("F", {"a": click(m["search"], delay="slow * 2", tries=0)}, inputs=[("slow", "number", "1")])
    w.main({"c": call(fn, {"slow": "50"})})
    assert took(w)[1] >= 100  # also more than a minute
    w.game.at = "city"
    w.p.main["nodes"][w.boxes["c"]]["args"] = {"slow": "-4"}
    assert took(w)[1] < 3
    node = w.p.functions[fn]["nodes"]["n1"]
    assert "slow" in [n["name"] for n in w.p.locals_of(fn) if n["used"]]
    w.p.rename_name(fn, "slow", "pace")
    assert node["delay"] == "pace * 2" and w.p.problems(fn) == []
    for text, kept in (("2.5", 2.5), ("90", 90.0), ("-1", 0.0), ("", None), ("other", "other")):
        w.p.set_wait(fn, "n1", text)
        assert node["delay"] == kept
    assert "LOCAL_UNKNOWN" in [c for c, _ in w.p.problems(fn)]


def test_a_time_is_worked_out_without_an_equals_sign(w):
    w.main({"t": ("wait", {"seconds": "2 * (3 + 1)"})})
    assert took(w) == ("RUN_DONE", 8)
    for text, code in (("2 *", "FORMULA_SYNTAX"), ("soon", "FORMULA_TEXT")):
        w.p.main["nodes"][w.boxes["t"]]["seconds"] = text
        end = w.run() if w.p.problems() == [] else None
        assert end is None and code in [c for c, _ in w.p.problems()] or end is not None and end.text == code
