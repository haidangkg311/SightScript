# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The program of the owner, carried out against a pretend game with a pretend clock."""

import numpy as np
import pytest

from sightscript.backends.windows.win32 import WindowInfo
from sightscript.domain.clock import SystemClock
from sightscript.domain.errors import DomainError
from sightscript.persistence.windows import EMPTY
from sightscript.runtime import windows_of
from sightscript.training import program as model
from sightscript.training.look import Match
from sightscript.training.program import MAIN, Program
from sightscript.training.run import ProgramRun
from sightscript.training.sight import Sight, adjust, reason
from tests.glyphs import GlyphOcr
from tests.pretend import FIND, FOOD, SEARCH, Game, component, draw, noisy, older, taught
from tests.ui.desktop import ENTRIES, SIZE, START, Desk, roi

pytestmark = pytest.mark.vplan("V24")


class World:
    def __init__(self, folder):
        self.p, self.game, self.time, self.memory, self.log, self.asked = Program(folder), Game(), 100.0, {}, [], []
        self.m = taught(self.p)
        self.entries = [dict(e) for e in ENTRIES]
        self.source = windows_of(lambda: self.entries, SystemClock(), self.game, self.game, Desk(self.game), self.game.grab)

    def fn(self, name, boxes, wires="", kind="sequence", inputs=(), outputs=()):
        key = self.p.add_function(name, kind)
        for i in inputs:
            self.p.set_input(key, "", *i)
        self.boxes = draw(self.p, key, boxes, wires)
        for o in outputs:
            self.p.set_output(key, "", o)
        return key

    def main(self, boxes, wires=""):
        self.boxes = draw(self.p, MAIN, boxes, wires)
        return self.boxes

    def run(self, seconds=600, yes=True, each=None, **more):
        assert self.p.problems(stored=self.memory, only=more.get("only", "")) == []
        self.r = r = ProgramRun(self.source, self.p, lambda *_a, **_k: None, GlyphOcr(), memory=self.memory, now=lambda: self.time, **more)
        stop = self.time + seconds
        self.log = []
        while self.time < stop:
            end = r.step()
            self.log += r.news
            r.news = []
            if end:
                return end
            if r.asking:
                self.asked.append(r.asking)
                r.answer(yes)
            if each:
                each(r)
            self.time += 0.4
        return None

    def run_unchecked(self):
        """As if the check had been passed by."""
        self.p.problems, kept = (lambda **_k: []), self.p.problems
        try:
            return self.run()
        finally:
            self.p.problems = kept

    def said(self, kind):
        return [facts for k, facts in self.log if k == kind]


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def click(ref, **more):
    return "click", {"image": ref, **more}


def see(*refs, **more):
    return "see", {"images": list(refs), **more}


def call(fn, args=None, outs=None, row=""):
    return "call", {"function": fn, "args": args or {}, "outs": outs or {}, "row": row}


def sender(w):
    m = w.m
    return w.fn("Send", {"a": click(m["search"], expect=m["find"]), "b": click(m["find"], expect=m["gather"]), "c": click(m["gather"], expect=m["city"])}, "a.ok>b b.ok>c")


def test_functions_have_names_of_their_own_and_hand_out_results(w):
    m = w.m
    read = w.fn("Read", {"s": see(m["city"]), "a": ("scan", {"image": "=where", "into": "amount"}), "b": ("assign", {"into": "half", "value": "amount * share"})},
                "s.yes>a a.ok>b", inputs=[("where", "image", m["food"]), ("share", "number", "0.5")], outputs=["amount", "half"])  # fmt: skip
    table = w.p.add_table("Kho")
    w.main({"a": call(read, outs={"amount": "$food", "half": "@Kho@B2"}), "b": call(read, {"where": m["teams"], "share": "$food / 100K"}, {"amount": "$teams"})}, "a.ok>b")
    assert w.run().code == "RUN_DONE"
    assert w.memory == {"$food": 5_200_000, "$teams": 3} and w.p.tables[table]["cells"] == {"B2": "2600000"}
    assert not {"amount", "half", "$amount"} & w.memory.keys()
    assert w.said("call")[1]["given"] == "share=52, where=[city / teams]"


def test_a_failed_function_hands_out_nothing_and_keeps_the_picture(w):
    m = w.m
    read = w.fn("Read", {"a": ("scan", {"image": m["food"], "into": "food", "wait": 3}), "b": see(m["shop"], wait=2)}, "a.ok>b", outputs=["food"])
    w.memory["$food"] = 7.0
    w.main({"a": call(read, outs={"food": "$food"})})
    end = w.run()
    assert (end.code, end.text) == ("RUN_ERROR", "PICTURE_NOT_SEEN") and w.memory == {"$food": 7.0}
    (kept,) = w.p.unknown
    assert (kept["function"], kept["node"], kept["window"], kept["why"]) == (read, "n2", "game", "PICTURE_NOT_SEEN|shop")
    assert kept["picture"].startswith("unknown/Read-shop") and (w.p.folder / kept["picture"]).exists()
    w.run()
    assert len(w.p.unknown) == 1  # the same screen at the same box is kept once
    w.p.wire(MAIN, w.boxes["a"], "error", w.p.add_box(MAIN, "end"))  # main expects it
    assert w.run().code == "RUN_DONE"


def test_sending_until_every_team_is_out(w):
    """Counting and going round belong to main or to a function, as in a program."""
    m, send = w.m, sender(w)
    farm = w.fn("Farm", {"r": ("scan", {"image": m["teams"], "into": "out"}), "c": ("compare", {"left": "out", "op": "<", "right": "teams"}), "s": call(send)}, "r.ok>c c.yes>s s.ok>r",
                inputs=[("teams", "number", "5")])  # fmt: skip
    w.main({"a": call(farm), "n": ("assign", {"into": "$laps", "value": "$laps + 1"})}, "a.ok>n")
    w.memory["$laps"] = 1.0
    assert w.run().code == "RUN_DONE"
    assert w.game.sent == ["1001", "1001"] and w.memory["$laps"] == 2 and w.game.clicks and w.r.actions == 6


def test_retries_only_as_often_as_written(w):
    m = w.m
    fn = w.fn("Open", {"a": click(m["search"], expect=m["find"], expect_s=2, tries=2)})
    w.main({"a": call(fn)})
    w.game.lost = 2
    assert w.run().code == "RUN_DONE" and len(w.game.clicks) == 3 and w.r.actions == 3
    w.game.at, w.game.lost, w.game.clicks = "city", 9, []
    end = w.run()
    assert (end.code, end.text) == ("RUN_ERROR", "EXPECT_NOT_SEEN") and len(w.game.clicks) == 3


def test_clicks_and_drags_as_often_as_written(w):
    m = w.m
    fn = w.fn("Many", {"a": click(m["buy"], times=3, tries=0), "b": ("drag", {"image": m["swipe"], "times": 2, "wait": 1})}, "a.ok>b")
    w.main({"a": call(fn)})
    w.game.at = "shop"
    assert w.run().text == "FLOW_ITEM_GONE" and w.game.sent == ["bought"] * 3 and not w.game.drags  # the drag belongs to the city
    drag = w.fn("Drag", {"b": ("drag", {"image": m["swipe"], "times": 2, "tries": 0})})
    w.p.drawing(MAIN)["nodes"]["n1"]["function"] = drag
    w.game.at = "city"
    assert w.run().code == "RUN_DONE" and w.game.drags == [(484, 230, 228, 230, 0.3)] * 2


def test_spending_is_asked_every_time(w):
    m = w.m
    w.p.marks[m["buy"]]["costly"] = True
    fn = w.fn("Buy", {"a": click(m["buy"], tries=0), "b": click(m["buy"], tries=0)}, "a.ok>b")
    w.main({"a": call(fn)})
    w.game.at = "shop"
    assert w.run().code == "RUN_DONE" and w.asked == [("costly", m["buy"])] * 2 and w.game.sent == ["bought"] * 2
    w.game.sent = []
    assert w.run(yes=False).code == "FLOW_REFUSED" and not w.game.sent
    both = w.fn("Case", {"a": ("parallel", {"cases": [{"id": "c1", "image": m["buy"], "press": True, "leave": False}], "wait": 5, "most": 2})})
    w.p.drawing(MAIN)["nodes"]["n1"]["function"] = both
    w.asked = []
    assert w.run().text == "CASE_STUCK" and len(w.asked) == 2 == len(w.game.sent)


def test_parallel_frame_until_the_way_out(w):
    """Whatever shows up is dealt with; the picture marked as the way out leads on."""
    m = w.m
    cases = [{"id": "c1", "image": m["find"], "press": True, "leave": False}, {"id": "c2", "image": m["gather"], "press": False, "leave": False}, {"id": "c3", "image": m["city"], "press": False, "leave": True}]
    fn = w.fn("Go", {"p": ("parallel", {"cases": cases, "wait": 5}), "g": click(m["gather"]), "s": ("scan", {"image": m["teams"], "into": "n"})}, "p.c2>g p.c3>s", outputs=["n"])
    w.main({"a": call(fn, outs={"n": "$n"})})
    w.game.at = "panel"
    assert w.run().code == "RUN_DONE" and w.game.sent == ["1001"] and w.memory == {"$n": 4}
    w.game.at = "odd"
    assert w.run().text == "NOTHING_SEEN"


def test_which_screen_is_it(w):
    m = w.m
    cases = [{"id": f"c{n}", "image": m[s], "press": False, "leave": True} for n, s in enumerate(("city", "shop"), 1)]
    fn = w.fn("Where", {"p": ("parallel", {"cases": cases}), "a": ("assign", {"into": "at", "value": '"city"'}), "b": ("assign", {"into": "at", "value": '"shop"'})}, "p.c1>a p.c2>b", outputs=["at"])
    w.main({"a": call(fn, outs={"at": "$at"})})
    for w.game.at in ("shop", "city"):
        assert w.run().code == "RUN_DONE" and w.memory["$at"] == w.game.at


def test_watch_steps_in_and_the_box_goes_on(w):
    m, send = w.m, sender(w)
    watch = w.p.add_watch("Popup", m["popup"])
    w.main({"w": call(watch), "a": call(send), "o": ("unwatch", {"function": watch}), "b": ("wait", {"seconds": "5"})}, "w.ok>a a.ok>o o.ok>b")

    def surprise(r):
        if w.game.at == "panel" and not w.game.closed:
            w.game.popup = 1

    assert w.run(each=surprise).code == "RUN_DONE"
    assert w.game.closed == 1 and w.game.sent == ["1001"] and [f["function"] for f in w.said("watch")] == ["Popup"]
    assert len(w.said("watch_on")) == len(w.said("watch_off")) == 1
    w.game.popup, w.game.closed = 0, 0  # not switched on in main: nobody deals with it
    w.p.wire(MAIN, "n3", "ok", "")
    w.p.drawing(MAIN)["start"] = "n2"
    assert w.run(each=surprise).code == "RUN_ERROR" and w.game.closed == 0


def test_a_watch_can_not_go_round_for_ever(w):
    m = w.m
    watch = w.p.add_watch("Popup", m["popup"])
    w.p.functions[watch]["most"] = 4
    w.main({"w": call(watch), "a": ("wait", {"seconds": "100"})}, "w.ok>a")
    w.game.popup = 99
    end = w.run()
    assert (end.code, end.text) == ("RUN_ERROR", "WATCH_STUCK") and w.game.closed == 4


def test_watch_ends_by_its_own_picture_or_starts_main_again(w):
    m = w.m
    cases = [{"id": "c1", "image": m["popup"], "press": True, "leave": False}, {"id": "c2", "image": m["shop"], "press": False, "leave": True}]
    watch = w.fn("Guard", {"p": ("parallel", {"cases": cases})}, kind="watch")
    w.main({"w": call(watch), "a": ("wait", {"seconds": "10"})}, "w.ok>a")

    def shop(r):
        w.game.at = "shop" if w.time > 105 else "city"

    assert w.run(each=shop).code == "RUN_DONE" and not w.r.watches and w.said("watch_off")
    home = w.fn("Home", {"s": see(m["shop"]), "e": ("end", {"after": "again"})}, "s.yes>e", kind="watch")
    w.p.drawing(MAIN)["nodes"]["n1"]["function"] = home
    w.time, w.game.at = 200.0, "city"

    def once(r):
        w.game.at = "shop" if 203 < w.time < 205 else "city"

    assert w.run(each=once).code == "RUN_DONE" and len(w.said("restart")) == 1 and w.r.lap == 2


def test_time_of_a_box_stands_still_while_a_watch_works(w):
    m = w.m
    slow = w.fn("Slow", {"s": see(m["popup"]), "w": ("wait", {"seconds": "8"}), "c": click(m["ok"])}, "s.yes>w w.ok>c", kind="watch")
    look = w.fn("Look", {"s": see(m["shop"], wait=4)})
    w.main({"w": call(slow), "a": call(look)}, "w.ok>a")
    w.game.popup = 1

    def later(r):
        w.game.at = "shop" if w.game.closed else "odd"

    assert w.run(each=later).code == "RUN_DONE"


def test_endless_until_the_same_trouble_too_often(w):
    m = w.m
    fn = w.fn("Look", {"s": see(m["shop"], wait=1)})
    w.main({"a": call(fn), "b": ("assign", {"into": "$n", "value": "$n + 1"})}, "a.ok>b")
    w.memory["$n"] = 0.0
    w.p.main.update(mode="endless", errors=3, minutes=1, actions=1)
    w.game.at = "shop"
    assert w.run(seconds=300) is None and w.memory["$n"] > 50  # neither the time nor the laps end it
    w.game.at = "odd"
    end = w.run()
    assert end.code == "RUN_ERRORS" and [f["count"] for f in w.said("lap_failed")] == [1, 2, 3]


def test_limits_of_a_single_run(w):
    w.main({"a": ("wait", {"seconds": "500"})})
    w.p.main["minutes"] = 1
    assert w.run().code == "FLOW_TIME"


def test_one_call_alone(w):
    m, send = w.m, sender(w)
    watch = w.p.add_watch("Popup", m["popup"])
    boxes = w.main({"a": call(watch), "b": call(send), "c": ("end", {"good": False})}, "a.ok>b b.ok>c b.error>c")
    assert w.run(only=boxes["b"]).code == "RUN_DONE" and w.game.sent == ["1001"]
    w.p.main["minutes"] = 1
    w.game.popup = 2
    assert w.run(only=boxes["a"]).code == "FLOW_TIME" and w.game.closed == 2  # a watch goes on by itself
    assert w.run(yes=False).code == "RUN_ERROR"  # main ends badly because the owner drew it so


def test_ends_and_questions(w):
    m = w.m
    fn = w.fn("Ask", {"q": ("ask", {"text": "Go?"}), "e": ("end", {"good": False, "text": "no"})}, "q.no>e")
    w.main({"a": call(fn), "s": ("end", {"after": "stop", "text": "enough"})}, "a.ok>s")
    end = w.run()
    assert (end.code, end.text) == ("RUN_STOPPED", "enough") and w.asked == [("ask", "Go?")]
    end = w.run(yes=False)
    assert (end.code, end.text) == ("RUN_ERROR", "BOX_BAD_END")
    assert m


def test_opening_from_the_icon_and_the_launcher(w, tmp_path):
    icon = tmp_path / "x.lnk"
    icon.write_text("")
    w.entries[0]["icon"], w.source.start, w.game.game = str(icon), lambda _p: setattr(w.game, "launcher", True), False
    w.game.launcher = True
    image = w.source.part("launcher").capture().image  # it is taught in its own window
    w.game.launcher = False
    screen = w.p.add_screen("start", image, "launcher")
    button = w.p.add_mark(screen, "go", "button")
    w.p.draw(button, image, roi(START))
    fn = w.p.add_opening("Open")
    assert {c for c, _ in w.p.problems(fn)} == {"FLOW_ITEM_MISSING"}  # the owner chooses the pictures
    nodes = w.p.functions[fn]["nodes"]
    nodes["n1"]["cases"][0]["image"] = nodes["n3"]["cases"][2]["image"] = w.m["city"]
    nodes["n3"]["cases"][0]["image"] = button
    w.p.drop_case(fn, "n3", "c2")
    w.main({"a": call(fn)})
    assert w.run().code == "RUN_DONE" and w.game.started == 1 and w.game.at == "city"


def test_behind_other_windows(w):
    m = w.m
    fn = w.fn("Open", {"a": click(m["search"], expect=m["find"])})
    w.main({"a": call(fn)})
    w.game.front, w.game.above, w.game.typing = False, True, 3
    assert w.run(behind=True).code == "RUN_DONE" and w.game.fetched == w.game.returned == 1
    w.game.at, w.game.refuse = "city", True
    assert w.run(behind=True).text == "WINDOW_NOT_FETCHED" and w.game.returned == 2


def test_refused_mouse_ends_the_run(w):
    fn = w.fn("Open", {"a": click(w.m["search"])})
    w.main({"a": call(fn)})
    w.p.main["mode"], w.game.moved = "endless", False
    assert w.run().code == "CLICK_NOT_DELIVERED"


def test_no_picture_is_waited_for(w):
    look = w.fn("Look", {"s": see(w.m["shop"], wait=4)})
    w.main({"a": call(look)})
    w.game.minimized, w.game.at = True, "shop"

    def back(r):
        w.game.minimized = w.time < 160
        assert r.phase == "minimized" or w.time > 159

    assert w.run(each=back).code == "RUN_DONE"
    w.game.minimized = True
    assert w.run().code == "WINDOW_MINIMIZED"


def test_unreadable_numbers_are_never_taken(w):
    fn = w.fn("Read", {"a": ("scan", {"image": w.m["food"], "into": "food", "wait": 2})}, outputs=["food"])
    w.main({"a": call(fn, outs={"food": "$food"})})
    w.game.unread = True
    assert w.run().text == "FLOW_UNREADABLE" and not w.memory
    assert np.array_equal(w.p.picture(w.p.unknown[0]["picture"]), w.game.show())


def test_what_is_missing_is_said_before(w):
    p, m = w.p, w.m
    fn = w.fn("F", {"a": ("scan", {"image": m["search"], "into": ""}), "b": ("compare", {"left": "$food", "right": "5"}), "c": ("compare", {"left": "nobody", "right": "5"}),
                    "d": click(m["swipe"]), "e": ("drag", {"image": m["shop"]}), "f": see()}, "a.ok>b b.yes>c c.yes>d d.ok>e e.ok>f", inputs=[("pic", "image")])  # fmt: skip
    w.main({"a": call(fn, {}, {}), "b": call(""), "c": ("compare", {"left": "$gone", "right": "@A1"}), "d": ("assign", {"into": "", "value": "$gone + 1"})}, "a.ok>b b.ok>c c.yes>d")
    codes = {c for c, _ in p.problems()}
    assert codes == {"MARK_SCAN", "FLOW_VALUE_MISSING", "LOCAL_ONLY", "LOCAL_UNKNOWN", "MARK_CLICK", "MARK_DRAG", "FLOW_ITEM_MISSING", "INPUT_MISSING", "FUNCTION_MISSING", "FORMULA_CELL", "FORMULA_KEY"}
    one, two = w.fn("One", {"a": call("")}), w.fn("Two", {"a": call("")})
    p.functions[one]["nodes"]["n1"]["function"], p.functions[two]["nodes"]["n1"]["function"] = two, one
    assert {x for x in p.problems(one)} == {("FUNCTION_CYCLE", "One"), ("FUNCTION_CYCLE", "Two")}
    watch = w.fn("Watch", {"a": click(m["ok"])}, kind="watch")
    assert p.problems(watch) == [("WATCH_START", "Watch")] and p.problems(p.add_function("Empty")) == [("GRAPH_EMPTY", "Empty")]
    assert set(model.IN_MAIN) < set(model.BOXES)


def test_the_screen_may_load_before_anything_is_read(w):
    """After a click the number of before stands still for a moment. Read at once, it would be taken as the real one."""
    m, p = w.m, w.p
    fn = w.fn("Back", {"a": click(m["close"], tries=0), "s": ("scan", {"image": m["teams"], "into": "n"})}, "a.ok>s", outputs=["n"])
    w.main({"a": call(fn, outs={"n": "$n"})})

    def go(delay):
        p.functions[fn]["nodes"]["n2"]["delay"] = delay
        w.game.at, w.game.data["1001"]["teams"], back = "profile", [0, 5], []

        def load(_r):
            if w.game.at == "city":
                back.append(w.time)
                if w.time - back[0] >= 1.0:
                    w.game.data["1001"]["teams"] = [3, 5]

        assert w.run(each=load).code == "RUN_DONE"
        return w.memory["$n"], w.time - back[0]

    assert go(0)[0] == 0  # the mistake of the owner's game
    value, short = go(1.0)
    assert value == 3
    assert go(3.0)[1] > short + 1.5


def test_delays_count_from_the_last_change_of_the_screen(w):
    """Readings in a row wait once; a longer delay waits for the rest; an error or an unseen picture counts as a change."""
    m, p = w.m, w.p
    fn = w.fn("Read", {"a": ("scan", {"image": m["teams"], "into": "a"}), "b": ("scan", {"image": m["food"], "into": "b"}), "c": ("scan", {"image": m["teams"], "into": "c"})}, "a.ok>b b.ok>c")
    w.main({"a": call(fn)})

    def took(*delays):
        for node, delay in zip(p.functions[fn]["nodes"].values(), delays, strict=False):
            node["delay"] = delay
        before = w.time
        assert w.run().code == "RUN_DONE"
        return w.time - before

    none = took(0, 0, 0)
    assert 0.7 < took(1, 1, 1) - none < 1.7
    assert took(1, 1, 6) - none > 3
    late = w.fn("Late", {"s": see(m["shop"], wait=1, delay=0), "c": click(m["search"], delay=4, wait=1)}, "s.no>c")
    w.main({})
    p.drawing(MAIN)["nodes"]["n1"]["function"] = late
    before = w.time
    assert w.run().code == "RUN_DONE" and w.time - before > 5 and w.game.at == "panel"  # the delay is not taken from "wait"


def test_delay_in_a_frame_with_a_watch_and_in_older_files(w):
    m, p = w.m, w.p
    watch = w.fn("Popup", {"a": ("parallel", {"cases": [{"id": "c1", "image": m["popup"], "press": True, "leave": True}]})}, kind="watch")
    frame = [{"id": "c1", "image": m["search"], "press": True, "leave": False}, {"id": "c2", "image": m["find"], "press": False, "leave": True}]
    fn = w.fn("Way", {"a": ("parallel", {"cases": frame, "delay": 5})})
    w.main({"w": call(watch), "a": call(fn)}, "w.ok>a")
    phases = []

    def each(r):
        phases.append(r.phase)
        if phases.count("delay") == 3 and not w.game.closed:
            w.game.popup = 1

    assert w.run(each=each).code == "RUN_DONE" and w.game.at == "panel"
    assert w.game.closed == 1 and w.said("watch_done")  # a watch still steps in, and the box waits anew afterwards
    assert phases.count("delay") > 20 and len(w.said("sent")) == 2

    old = w.fn("Old", {"a": click(m["search"]), "c": ("assign", {"into": "x", "value": "1"}), "s": see(m["find"]), "e": see(m["shop"])}, "a.ok>c c.ok>s s.yes>e")
    nodes = p.functions[old]["nodes"]
    for node in nodes.values():
        node.pop("delay", None)
    nodes["n1"]["settle"], nodes["n3"]["settle"] = 2.5, 0
    p.save()
    nodes = type(p)(p.folder).functions[old]["nodes"]
    assert [n.get("delay") for n in nodes.values()] == [None, None, 2.5, 0] and not any("settle" in n for n in nodes.values())
    assert p.add_box(fn, "wait") and p.functions[fn]["nodes"]["n2"]["seconds"] == "1"


def test_a_press_without_effect_is_repeated_and_then_an_error(w):
    m, p = w.m, w.p
    fn = w.fn("Open", {"a": click(m["search"]), "b": click(m["find"])}, "a.ok>b")
    w.main({"a": call(fn)})
    w.game.lost = 2
    assert w.run().code == "RUN_DONE" and len(w.said("sent")) == 4 and [f["count"] for f in w.said("again")] == [1, 2]
    w.game.at, w.game.lost, before = "city", 99, w.time
    end = w.run()
    assert end.text == "NOTHING_CHANGED" and len(w.said("sent")) == 4 and 12 < w.time - before < 18  # three more, three seconds apart
    p.set_default("tries", 1)
    p.set_default("expect_s", 1)
    before = w.time
    assert w.run().text == "NOTHING_CHANGED" and len(w.said("sent")) == 2 and w.time - before < 6
    p.functions[fn]["nodes"]["n1"]["tries"] = 0  # this box does not look whether anything happened
    assert w.run().text == "FLOW_ITEM_GONE" and len(w.said("sent")) == 1


def test_a_moving_background_and_the_threshold(w, monkeypatch):
    """The picture is still there, but something else moves: that counts as a change from a share the owner sets."""
    m, p = w.m, w.p
    w.main({"a": call(w.fn("Open", {"a": click(m["search"])}))})
    show, w.game.lost = w.game.show, 99

    def windy():
        image = show()
        if w.game.clicks:
            image[300:360, 200:260] = 255  # 1.6 percent of the window
        return image

    monkeypatch.setattr(w.game, "show", windy)
    assert w.run().text == "NOTHING_CHANGED"
    w.game.clicks.clear()
    p.set_default("changed", 1)
    assert w.run().code == "RUN_DONE"


def test_where_and_how_long_a_picture_is_pressed(w):
    m, p = w.m, w.p
    w.main({"a": call(w.fn("Open", {"a": click(m["search"], tries=0)}))})
    from tests.pretend import SEARCH as box

    def spot():
        w.game.at = "city"
        w.game.clicks.clear()
        assert w.run().code == "RUN_DONE"
        [(x, y)] = w.game.clicks
        return round((x - 100 - box[0]) / box[2], 1), round((y - 50 - box[1]) / box[3], 1), w.game.held

    assert spot() == (0.5, 0.5, 0.3)
    p.set_default("point_x", 20)
    p.set_default("hold", 99)
    assert spot() == (0.2, 0.5, 5.0)  # kept inside its limits
    p.marks[m["search"]]["point"] = [0.8, 0.3]
    w.p.functions["f1"]["nodes"]["n1"]["hold"] = 1.0
    assert spot() == (0.8, 0.3, 1.0)


def test_untouched_values_follow_the_settings_also_in_older_files(w):
    p = w.p
    fn = w.fn("F", {"a": click(w.m["search"]), "b": see(w.m["city"])})
    p.functions[fn]["nodes"]["n1"] |= {"delay": 1.0, "wait": 10, "tries": 0, "expect_s": 10, "pause": 2.0}
    p.functions[fn]["nodes"]["n2"] |= {"delay": 0, "wait": 7}
    del p.data["defaults"], p.functions[fn]["nodes"]["n1"]["hold"]
    older(p, 3)
    q = type(p)(p.folder)
    a, b = q.functions[fn]["nodes"].values()
    assert [a[k] for k in ("delay", "wait", "tries", "expect_s", "hold", "pause")] == [None] * 5 + [2.0] and (b["delay"], b["wait"]) == (0, 7)
    assert [q.value(a, k) for k in ("tries", "expect_s", "pause")] == [3, 3, 2.0]
    q.save()
    assert (p.folder / "program.schema3.json").exists() and type(p)(p.folder).data == q.data


def test_a_variable_set_in_a_cell_is_read_anew_and_never_written(w):
    p = w.p
    table = p.add_table("Kho")
    p.set_cell(table, "A1", "25")
    p.set_cell(table, "B1", "$set_level = @A1")
    w.main({"a": ("assign", {"value": "$set_level + 1", "into": "@A1"}), "b": ("assign", {"value": "$set_level", "into": "$seen"})}, "a.ok>b")
    assert p.problems() == [] and w.run().code == "RUN_DONE" and w.memory["$seen"] == 26 and "$set_level" not in w.memory
    with pytest.raises(DomainError, match="VARIABLE_WRITTEN"):
        p.set_cell(table, "C1", "$seen = 1")
    p.drawing(MAIN)["nodes"]["n2"]["into"] = "$set_level"
    assert [c for c, _ in p.problems()] == ["VARIABLE_DEFINED"]
    p.drawing(MAIN)["nodes"]["n2"]["into"] = "$seen"
    p.tables[table]["cells"]["B1"] = "$set_level = @Z9"
    assert "FORMULA_CELL" in [c for c, _ in p.problems()]


def test_only_the_open_tab_is_carried_out(w):
    m, p = w.m, w.p
    w.main({"a": call(w.fn("Open", {"a": click(m["search"])}))})
    first = p.data["tab"]
    second = p.add_tab("Test")
    w.main({"a": ("assign", {"into": "$tried", "value": "1"}), "b": call(w.fn("Lost", {"s": see(m["shop"])}))}, "a.ok>b")
    end = w.run()
    assert end.text == "PICTURE_NOT_SEEN" and end.where.startswith("Test") and not w.game.clicks and w.memory == {"$tried": 1}
    p.add_unknown(w.game.show(), "now", MAIN, "n2", "X|", "game")
    assert p.unknown[-1]["tab"] == second and p.place_of(p.unknown[-1]) == second and p.place_of(p.unknown[0]) != second
    p.open_tab(first)
    assert w.run().code == "RUN_DONE" and w.game.at == "panel" and p.place_of(p.unknown[-1]) == second
    p.delete_tab(second)
    assert p.place_of(p.unknown[-1]) == ""


def test_the_log_says_how_close_a_picture_came(w, monkeypatch):
    m, p = w.m, w.p
    w.main({"a": call(w.fn("Open", {"a": click(m["search"], wait=2)}))})
    show, (x, y, width, height) = w.game.show, SEARCH

    def veiled():
        image = show()
        image[y : y + height // 3, x : x + width] = 128
        return image

    monkeypatch.setattr(w.game, "show", veiled)
    assert w.run().text == "FLOW_ITEM_GONE"
    [near] = w.said("score")
    assert near["image"] == p.title(m["search"]) and 30 < near["score"] < near["needed"] == 92
    monkeypatch.setattr(w.game, "show", show)
    ticks = iter(range(10_000))
    monkeypatch.setattr(w.game, "show", lambda: show() if next(ticks) % 2 else veiled())
    assert w.run().text == "FLOW_ITEM_GONE" and [f["score"] for f in w.said("score_short")] == [100]  # it flickers
    monkeypatch.setattr(w.game, "show", show)
    assert w.run().code == "RUN_DONE" and w.said("sent")[0]["score"] == 100 and not w.said("score")


def test_a_function_fills_a_component_account_by_account(w):
    p, m = w.p, w.m
    rows = component(p, "store", "id food", "1001")
    own = p.component("$store")
    read = w.fn("Read", {"s": see(m["city"]), "a": ("scan", {"image": m["food"], "into": "amount"})}, "s.yes>a", outputs=["amount"])
    w.main({"a": call(read, outs={"amount": "$store[$id].food"}), "b": ("assign", {"into": "$total", "value": "COUNT($store) + $store[1001].food"})}, "a.ok>b")
    w.memory["$id"] = 1002.0
    assert w.run().text == "COMPONENT_ID" and rows == [{"id": "1001"}]  # perhaps misread: nothing is written
    own["grow"] = True
    for who, count in ((1001.0, 1), (1002.0, 2), (1003.0, 3), (1002.0, 3)):
        w.memory["$id"] = who
        assert w.run().code == "RUN_DONE" and w.memory["$total"] == 5_200_000 + count
    assert rows == [{"id": n, "food": "5200000"} for n in ("1001", "1002", "1003")] and p.variables() == {"$total": "main"}
    w.memory["$id"] = "new"
    assert w.run().code == "RUN_DONE" and rows[-1] == {"id": "new", "food": "5200000"} and Program(p.folder).components == p.components
    p.main["nodes"]["n1"]["outs"]["amount"] = "$store[$id].gold"
    assert w.run_unchecked().text == "COMPONENT_NO_FIELD"
    p.main["nodes"]["n1"]["outs"]["amount"] = "$store[$id].id"
    assert w.run_unchecked().text == "COMPONENT_KEY"


def test_check_names_what_is_wrong_with_a_component(w):
    p = w.p
    component(p, "store", "id food", "1 a")
    p.set_cell(p.add_table("Kho"), "E2", "$one = 1")

    def found(value, into="$x"):
        p.main.update(nodes={}, start="")
        w.main({"a": ("assign", {"into": into, "value": value})})
        return [c for c, _ in p.problems()]

    assert found("$store[1].food") == [] == found("COUNT($store)") and found("1", "$store[$one].food") == [] == found("$store[a].food")
    assert found("$store + 1") == ["COMPONENT_WHOLE"] == found("1", "$store") and found("$one[1].a") == ["COMPONENT_NONE"] == found("1", "$one[1].a")
    assert found("$gone[1].a") == ["COMPONENT_NONE"] and found("1", "$store[$gone].food") == ["FORMULA_KEY"]
    assert found("$store[1]") == ["COMPONENT_FIELD"] and found("$store[1].gold") == ["COMPONENT_NO_FIELD"] == found("1", "$store[1].gold") and found("1", "$store[1].id") == ["COMPONENT_KEY"]
    assert found("$store[9].food") == ["COMPONENT_ID"] and found('$store[1, "food"]') == ["COMPONENT_OLD"]
    p.component("$store")["grow"] = True
    assert found("1", "$store[9].food") == []


def test_a_watch_that_writes_an_unknown_entry_ends_the_round(w):
    p, m = w.p, w.m
    component(p, "store", "id food", "1")
    watch = w.fn("Popup", {"s": see(m["ok"]), "a": click(m["ok"]), "b": ("assign", {"into": "n", "value": "1"})}, "s.yes>a a.ok>b", kind="watch", outputs=["n"])
    w.memory["$who"] = 2.0
    w.main({"w": call(watch, outs={"n": "$store[$who].food"}), "z": ("wait", {"seconds": "60"})}, "w.ok>z")
    w.game.popup = 1
    assert w.run().text == "COMPONENT_ID"


def test_a_function_fills_a_whole_entry(w):
    p, m = w.p, w.m
    rows = component(p, "Name", "id food gold_bars note", "a b")
    boxes = {"s": see(m["city"]), "i": ("assign", {"into": "id", "value": '"b"'}), "a": ("scan", {"image": m["food"], "into": "food"}), "g": ("assign", {"into": "gold_bars", "value": "food / 2"}),
             "o": ("assign", {"into": "other", "value": "1"})}  # fmt: skip
    read = w.fn("Read", boxes, "s.yes>i i.ok>a a.ok>g g.ok>o", outputs=["food", "gold_bars", "other", "id"])  # the id comes last and is still written first
    w.memory["$id"] = "a"
    one = w.main({"a": call(read, row="$name[$id]")})["a"]
    assert p.problems(stored=w.memory) == [] and p.variables() == {"$id": "Read → id"} and "$id" in p.names_used()
    assert w.run().code == "RUN_DONE" and w.memory == {"$id": "b"} and rows == [{"id": "a"}, {"id": "b", "food": "5200000", "gold_bars": "2600000"}]
    assert [f["name"] for f in w.said("no_column")] == ["other"]
    box = p.main["nodes"][one]
    box["outs"] = {"food": "$food", "other": "$name[$id].note"}  # what is said for one output goes first
    assert w.run().code == "RUN_DONE" and w.memory["$food"] == 5_200_000 and rows[1]["note"] == "1" and not w.said("no_column")
    name = next(n for n in p.functions[read]["nodes"].values() if n["kind"] == "assign" and n["into"] == "id")
    name["value"] = '"c"'
    assert w.run().text == "COMPONENT_ID" and len(rows) == 2
    nodes = p.functions[read]["nodes"]  # a way past the id: it was not read this time, so the row of the one before must stay as it is
    p.wire(read, next(k for k, n in nodes.items() if n["kind"] == "see"), "yes", next(k for k, n in nodes.items() if n["kind"] == "scan"))
    w.memory["$id"] = "a"
    end = w.run()
    assert end.text == "FORMULA_EMPTY" and rows[0] == {"id": "a"}
    box["row"] = "$name[$gone]"
    assert "FORMULA_KEY" in [c for c, _ in p.problems()]
    box |= {"row": "$gone[$id]", "outs": {}}
    assert "COMPONENT_NONE" in [c for c, _ in p.problems()]
    p.component("$name")["fields"] = ["id", "x", "y", "z"]
    box["row"] = "$name[$id]"
    assert [c for c, _ in p.problems()] == ["ROW_NOTHING"]


def test_manual_places_do_not_depend_on_the_order_of_the_outputs(w):
    p, m = w.p, w.m
    rows = component(p, "Name", "id food", "a b")
    read = w.fn("Read", {"s": see(m["city"]), "i": ("assign", {"into": "id", "value": '"b"'}), "a": ("scan", {"image": m["food"], "into": "food"})}, "s.yes>i i.ok>a", outputs=["food", "id"])
    w.memory["$id"] = "a"
    w.main({"a": call(read, outs={"food": "$name[$id].food", "id": "$id"})})
    assert w.run().code == "RUN_DONE" and rows == [{"id": "a"}, {"id": "b", "food": "5200000"}]


def loop(mode="while", **fields):
    return "loop", {"mode": mode, **fields}


def add(name, value):
    return "assign", {"into": name, "value": value}


def test_a_loop_goes_on_while_its_condition_is_true(w):
    p = w.p
    w.memory |= {"$n": 0.0}
    box = p.main["nodes"][w.main({"l": loop(test="$n < 3 && $n != 7"), "a": add("$n", "$n + 1"), "z": add("$end", "$n * 10")}, "l.each>a l.ok>z")["l"]]
    assert w.run().code == "RUN_DONE" and w.memory == {"$n": 3.0, "$end": 30.0}
    assert [f["lap"] for f in w.said("loop")] == ["1", "2", "3"] and w.said("loop_done") == [{"laps": 3, "text": "3 < 3"}]
    w.memory["$n"] = 9.0
    assert w.run().code == "RUN_DONE" and w.memory["$n"] == 9  # looked at before the first time
    box["once"] = True
    assert w.run().code == "RUN_DONE" and w.memory["$n"] == 10
    box |= {"test": "$n > 0", "laps": 5}
    assert w.run().text == "LOOP_MOST" and w.memory["$n"] == 15
    box["laps"] = None
    p.set_default("laps", 7)
    assert w.run().text == "LOOP_MOST" and w.memory["$n"] == 22
    box |= {"endless": True, "test": "$n < 0"}  # the condition stays and does not count
    p.main["minutes"] = 1
    end = w.run()
    assert end.code == "FLOW_TIME" and w.memory["$n"] > 1000 and w.memory["$end"] == 100 and box["test"] == "$n < 0" and len(w.said("loop")) < 100
    box["endless"] = False
    assert w.run().code == "RUN_DONE"


def test_counting_and_loops_in_loops(w):
    p = w.p
    inner = {"o": loop("count", into="$i", last="3"), "l": loop("count", into="$k", begin="$i", last="1", step="-1"), "a": add("$sum", "$sum + $i * 10 + $k"), "z": add("$end", "$i")}
    keys = w.main(inner, "o.each>l l.each>a o.ok>z")
    w.memory["$sum"] = 0.0
    assert w.run().code == "RUN_DONE" and w.memory["$sum"] == 11 + 22 + 21 + 33 + 32 + 31 and w.memory["$end"] == 3
    assert [f["lap"] for f in w.said("loop")][:3] == ["1/3", "1/1", "2/3"]
    nodes = p.main["nodes"]
    nodes[keys["o"]]["test"] = "$i != 2"  # leaves early
    w.memory["$sum"] = 0.0
    assert w.run().code == "RUN_DONE" and w.memory["$sum"] == 11 and w.memory["$end"] == 2
    nodes[keys["o"]] |= {"test": "", "begin": "5", "step": "1"}
    assert w.run().code == "RUN_DONE" and w.memory["$sum"] == 11  # nothing to count
    nodes[keys["o"]] |= {"begin": "0.5", "last": "1.5", "step": "0.5"}
    p.wire(MAIN, keys["o"], "each", keys["a"])
    w.memory |= {"$sum": 0.0, "$k": 0.0}
    assert w.run().code == "RUN_DONE" and w.memory["$sum"] == 30
    nodes[keys["o"]]["step"] = "0"
    assert w.run().text == "LOOP_STEP"
    nodes[keys["o"]] |= {"begin": "1", "step": "1", "last": "", "endless": True}
    p.main["minutes"] = 1
    assert w.run().code == "FLOW_TIME" and w.memory["$i"] > 100


def test_a_loop_inside_a_function_and_its_value_over_a_wire(w):
    p, m = w.p, w.m
    fn = w.fn("Find", {"l": loop("count", into="", last="most"), "a": ("assign", {"into": "total", "value": "0"}), "c": see(m["city"])}, "l.each>a a.ok>c l:value>a.value", inputs=[("most", "number", "2")], outputs=["total"])
    w.main({"a": call(fn, {"most": "3"}, {"total": "$sum"})})
    assert w.run().code == "RUN_DONE" and [f["lap"] for f in w.said("loop")] == ["1/3", "2/3", "3/3"] and w.memory["$sum"] == 3
    box = next(n for n in p.functions[fn]["nodes"].values() if n["kind"] == "loop")
    box |= {"mode": "while", "test": "total < 5"}
    p.prune()
    assert not any("→" in str(n.get("value")) for n in p.functions[fn]["nodes"].values() if n["kind"] == "assign")  # there is no value any more
    assert "LOCAL_UNKNOWN" not in [c for c, _ in p.problems()]
    box |= {"mode": "rows", "array": "$name", "test": ""}
    assert "LOCAL_ONLY" in [c for c, _ in p.problems()]


def test_every_entry_of_a_component_and_going_on_after_errors(w):
    p, m = w.p, w.m
    rows = component(p, "Name", "id food", "a b c")
    read = w.fn("Read", {"s": see(m["city"], wait=1), "a": ("scan", {"image": m["food"], "into": "food"})}, "s.yes>a", outputs=["food"])
    keys = w.main({"l": loop("rows", array="$name", into="$id"), "c": call(read, row="$name[$id]"), "z": add("$end", "$id")}, "l.each>c l.ok>z")
    box = p.main["nodes"][keys["l"]]
    assert w.run().code == "RUN_DONE" and [r.get("food") for r in rows] == ["5200000"] * 3 and w.memory["$end"] == "c"
    for r in rows:
        del r["food"]
    show, city = w.game.show, w.game.show()

    def lost_with_b():
        return show() if w.memory.get("$id") != "b" else np.full_like(city, 40)

    w.game.show = lost_with_b
    del w.memory["$end"]
    assert w.run().text == "PICTURE_NOT_SEEN" and "food" not in rows[2] and "$end" not in w.memory
    box["go_on"] = True
    assert w.run().code == "RUN_DONE" and "food" not in rows[1] and rows[2]["food"] == "5200000" and w.memory["$end"] == "c" and w.said("loop_failed") == [{"lap": 2, "count": 1, "of": 5}]
    w.game.show = lambda: np.full_like(city, 40)
    p.main["errors"] = 2
    assert w.run().text == "PICTURE_NOT_SEEN" and [f["count"] for f in w.said("loop_given_up")] == [2]  # an endless row of errors is not hidden
    w.game.show = show
    box |= {"endless": True}
    p.main["minutes"] = 1
    assert w.run().code == "FLOW_TIME" and len(w.said("return")) > 6  # again and again from the first entry
    rows.clear()
    assert w.run().text == "LOOP_EMPTY"
    box["endless"] = False
    assert w.run().code == "RUN_DONE"


def test_what_a_loop_leaves_behind_when_a_lap_fails(w):
    """Boxes that wait for several wires must not remember half a lap."""
    p, m = w.p, w.m
    fail = w.fn("Fail", {"s": see(m["gather"], wait=1)}, "")
    boxes = {"l": loop("count", into="$i", last="2", go_on=True), "s": ("spread", {}), "a": add("$a", "$i"), "c": ("compare", {"test": "$i == 1 && $i < 5"}), "f": call(fail), "g": ("gather", {"all": True}), "z": add("$z", "$i")}
    keys = w.main(boxes)
    for start, port, to in (("l", "each", "s"), ("s", "p1", "a"), ("a", "ok", "g.p1"), ("s", "p2", "c"), ("c", "yes", "f"), ("c", "no", "g.p2"), ("g", "ok", "z")):
        end, _, slot = to.partition(".")
        p.wire(MAIN, keys[start], port, keys[end] + (f".{slot}" if slot else ""))
    assert w.run().code == "RUN_DONE" and w.memory == {"$i": 2.0, "$a": 2.0, "$z": 2.0}


def test_check_names_what_is_missing_in_a_loop(w):
    p = w.p

    def found(**fields):
        p.main.update(nodes={}, start="")
        w.main({"l": loop(**fields), "a": add("$a", "1")}, "l.each>a")
        return [c for c, _ in p.problems()]

    assert found() == ["LOOP_OPEN"] and found(endless=True) == [] == found(endless=True, test="$gone > 1") and found(test="$gone > 1") == ["FORMULA_KEY"]
    assert found(mode="count", last="") == ["FLOW_VALUE_MISSING"] == found(mode="rows", array="$x")[1:] and found(mode="count", last="3") == [] and found(mode="count", into="$i", last="3") == [] and found(mode="rows", into="$i", array="$x") == ["COMPONENT_NONE"]
    p.main["nodes"]["n1"]["to"] = {}
    assert "LOOP_BODY" in [c for c, _ in p.problems()] and "$i" in p.variables() and {"$i", "$x"} <= p.names_used()
    p.main.update(nodes={}, start="")
    w.main({"c": ("compare", {"test": "$a > 1 && $b < 2", "left": "$gone"}), "a": add("$a", "1"), "b": add("$b", "1")}, "a.ok>b b.ok>c")
    p.main["start"] = "n2"
    assert p.problems() == [] and p.box_name(MAIN, p.main["nodes"]["n1"]) == "$a > 1 && $b < 2"
    del p.main["nodes"]["n1"]["test"]
    p.save()
    assert Program(p.folder).main["nodes"]["n1"]["test"] == ""  # taught by an earlier version


def test_a_constant_is_a_number_and_the_last_values_are_kept_for_the_display(w):
    fn = w.fn("F", {"a": ("assign", {"into": "limit", "value": "$2.5"}), "b": ("assign", {"into": "x", "value": "limit * n + $1K"})}, "a.ok>b", inputs=[("n", "number", "2")], outputs=["x"])
    w.main({"c": ("assign", {"into": "$c", "value": "$90"}), "d": ("compare", {"test": "$c == $90 && $c > -$5"}), "f": call(fn, {"n": "$4"}, {"x": "$x"})}, "c.ok>d d.yes>f")
    assert w.run().code == "RUN_DONE" and w.memory == {"$c": 90.0, "$x": 1010.0} and w.r.seen == {fn: {"n": 4.0, "limit": 2.5, "x": 1010.0}}


class Several:
    """Two windows of the same kind of program beside each other, and one mouse."""

    def __init__(self, w):
        self.one, self.two, self.front = w.game, Game(), 1
        self.ignore, self.fetched = set(), []

    def windows(self):
        return [WindowInfo(n, title, n, "C:/x.exe", (x, 50, *SIZE), 96, g.minimized, self.front == n) for n, title, x, g in ((1, "Game", 100, self.one), (3, "Other", 900, self.two)) if g.game]

    def _of(self, x):
        return (self.two, 900) if x >= 900 else (self.one, 100)

    def grab(self, rect):
        return self._of(rect[0])[0].show()

    def window_at(self, x, _y):
        return 3 if x >= 900 else 1

    def where(self):
        return 0, 0

    def move(self, *_at):
        return True

    def click(self, x, y, hold=0):
        game, left = self._of(x)
        assert self.front == (3 if left == 900 else 1)  # only the window in front is pressed
        game.hit(x - left, y - 50)
        return True

    def busy(self):
        return False

    def fetch(self, hwnd):
        self.front, self.before = int(hwnd), self.front
        self.fetched.append(int(hwnd))

    def give_back(self):
        self.front = self.before
        return True


@pytest.fixture
def both(w):
    """The second window is taught with pictures of its own."""
    desk = Several(w)
    w.entries += [{**EMPTY, "key": "w3", "number": 3, "title": "Other"}]
    w.source = windows_of(lambda: w.entries, SystemClock(), desk, desk, desk, desk.grab)
    w.n = {}
    for name in ("city", "panel"):
        desk.two.at = name
        screen = w.p.add_screen(f"other {name}", desk.two.show(), "w3")
        for mark, kind, box in {"city": [("search", "button", SEARCH), ("food", "area", FOOD)], "panel": [("find", "button", FIND)]}[name]:
            w.n[mark] = w.p.add_mark(screen, mark, kind)
            w.p.draw(w.n[mark], desk.two.show(), roi(box))
    desk.two.at = "city"
    w.desk = desk
    return w


def test_one_function_works_in_two_windows(both):
    w, m, n = both, both.m, both.n
    w.desk.two.data["1001"]["food"] = "7.5M"
    fn = w.fn("Both", {"a": ("scan", {"image": m["food"], "into": "one"}), "b": ("scan", {"image": n["food"], "into": "two"}), "c": click(n["search"], expect=n["find"]), "d": click(m["search"], expect=m["find"])},
              "a.ok>b b.ok>c c.ok>d", outputs=["one", "two"])  # fmt: skip
    w.main({"a": call(fn, outs={"one": "$one", "two": "$two"})})
    assert w.run(behind=True).code == "RUN_DONE" and w.memory == {"$one": 5_200_000.0, "$two": 7_500_000.0}
    assert (w.desk.one.at, w.desk.two.at) == ("panel", "panel") and w.desk.fetched == [3] and w.desk.front == 1  # the other one came to the front only for the press


def test_several_pictures_in_several_windows_and_a_watch(both):
    w, m, n = both, both.m, both.n
    w.desk.two.at = "odd"
    fn = w.fn("Any", {"p": ("parallel", {"wait": 8, "cases": [{"id": "c1", "image": m["find"], "press": False, "leave": True}, {"id": "c2", "image": n["find"], "press": True, "leave": True}]})})
    popup = w.p.add_watch("Popup", m["ok"])
    w.main({"w": call(popup), "a": call(fn)}, "w.ok>a")

    def later(r):
        if w.time > 102 and not w.game.closed and w.game.popup <= 0:
            w.game.popup = 1  # in the first window, while the box waits for the second
        if w.game.closed:
            w.desk.two.at = "panel"

    assert w.run(behind=True, each=later).code == "RUN_DONE"
    assert w.game.closed == 1 and w.desk.two.at == "mine" and w.r.window == "w3"


def test_a_window_that_is_closed_or_minimized_stops_only_what_needs_it(both):
    w, m, n = both, both.m, both.n
    one, two = w.fn("One", {"a": ("see", {"images": [m["city"]], "wait": 2})}), w.fn("Two", {"a": ("see", {"images": [n["search"]], "wait": 2})})
    w.main({"a": call(one)})
    w.desk.two.minimized = True
    assert w.run(behind=True).code == "RUN_DONE"  # the other window does not matter
    w.p.main["nodes"][w.boxes["a"]]["function"] = two

    def open_it(r):
        if w.time > start + 5:
            assert r.phase in ("minimized", "look", "delay", "act")
            w.desk.two.minimized = False

    start = w.time
    assert w.run(behind=True, each=open_it).code == "RUN_DONE" and w.time > start + 5
    w.desk.two.game = False
    end = w.run(behind=True)
    assert end.code == "RUN_ERROR" and w.p.unknown[-1]["window"] == "game"  # there is still a picture to look at


def test_a_picture_without_a_window_is_looked_for_in_all(both):
    w, m = both, both.m
    w.p.screens[w.p.marks[m["find"]]["screen"]]["window"] = ""
    w.desk.two.at = "panel"
    fn = w.fn("Find", {"a": click(m["find"], tries=0)})
    w.main({"a": call(fn)})
    assert w.run(behind=True).code == "RUN_DONE" and w.desk.two.at == "mine" and w.desk.one.at == "city"
    assert w.p.places("w3") and len(w.p.places("w3")) < len(w.p.places())


def test_what_is_wrong_with_windows_is_said_before_a_run(both):
    w, m, n = both, both.m, both.n
    fn = w.fn("F", {"a": click(m["search"]), "b": click(n["search"]), "o": ("open", {"window": "w3"})}, "a.ok>b b.ok>o")
    w.main({"a": call(fn)})
    assert w.p.problems(windows={"launcher": True, "game": True, "w3": True}) == [] == w.p.problems()
    assert [c for c, _ in w.p.problems(windows={"game": False, "w3": False})] == ["WINDOW_NOT_SELECTED", "WINDOW_NOT_SELECTED"]
    assert [c for c, _ in w.p.problems(windows={"game": True})] == ["WINDOW_GONE", "WINDOW_GONE"]
    assert w.p.windows_used()["w3"] == ["other city", "other panel", "F"]
    assert w.source.open("w3") == "ICON_MISSING" and w.source.open() == "ICON_MISSING" and w.source.part("x") is None and w.source.open("x") == "ICON_MISSING"


def test_why_a_picture_is_not_recognized_and_what_helps(w):
    m, seen = w.m, []
    fn = w.fn("F", {"a": click(m["search"], wait=5, delay=0)})
    w.main({"a": call(fn)})
    noisy(w.game, SEARCH, 40)
    end = w.run(each=lambda r: seen.append(r.sights()))
    [sight] = seen[2]
    assert sight.mark == m["search"] and sight.why == "near" and 0.55 < sight.now.score < 0.92 and sight.other.score < sight.now.score - 0.2
    assert sight.seen.shape == (50, 60, 3) and not sight.scaled and not sight.risky and sight.lower == int(sight.now.score * 100 + 1e-6) - 1
    assert end.code == "RUN_ERROR" and [s.mark for s in end.sights] == [m["search"]] and end.sights[0].best is not None  # kept for the notice
    # asking for less is enough, and only this mark is changed
    adjust(w.p, sight, "lower")
    assert w.p.marks[m["search"]]["match"] == sight.lower and all("match" not in v or v["match"] is None for k, v in w.p.marks.items() if k != m["search"])
    assert w.run().code == "RUN_DONE" and w.game.at == "panel"
    # or one more view of it
    w.game.at, w.p.marks[m["search"]]["match"] = "city", None
    adjust(w.p, sight, "learn")
    assert len(w.p.marks[m["search"]]["looks"][0]["pictures"]) == 2 and w.run().code == "RUN_DONE"


def test_a_picture_in_another_place_and_one_that_is_not_there(w):
    m, seen = w.m, []
    look = w.p.marks[m["search"]]["looks"][0]
    look["box"] = [0.5, 0.4, *look["box"][2:]]  # taught somewhere else
    fn = w.fn("F", {"a": click(m["search"], wait=3, delay=0)})
    w.main({"a": call(fn)})
    w.run(each=lambda r: seen.append(r.sights()))
    [sight] = seen[1]
    assert sight.why == "moved" and sight.advice == "anywhere" and sight.other.ok
    adjust(w.p, sight, "anywhere")
    assert w.run().code == "RUN_DONE" and w.game.at == "panel"
    assert w.run(each=lambda r: seen.append(r.sights())).code == "RUN_ERROR"
    assert seen[-1][0].why == "far" and seen[-1][0].advice == "" and seen[-1][0].lower is None


def test_several_pictures_readings_and_closed_windows_are_explained(both):
    w, m, n, seen = both, both.m, both.n, []
    w.desk.one.unread = True
    fn = w.fn("F", {"p": ("see", {"images": [m["find"], m["avatar"], n["find"]], "delay": 0, "wait": 2}), "s": ("scan", {"image": m["food"], "into": "x", "delay": 0, "wait": 2})}, "p.yes>s")
    w.main({"a": call(fn)})
    w.desk.two.game = False
    end = w.run(behind=True, each=lambda r: seen.append((r.top.at if r.top else "", r.sights())))
    first = next(s for at, s in seen if len(s) == 3)
    assert [s.mark for s in first] == [m["avatar"], m["find"], n["find"]] and [s.why for s in first][0] in ("again", "ok") and first[2].why == "closed" and first[2].now is None
    reading = next(s for _at, s in seen if s and s[0].mark == m["food"])[0]
    assert reading.why in ("read", "unread") and reading.seen is not None and end is not None
    w.desk.two.game = w.desk.two.minimized = True
    box = w.p.main["nodes"][w.boxes["a"]]
    box["function"] = w.fn("G", {"p": ("see", {"images": [n["find"]], "delay": 0, "wait": 2})})
    seen.clear()
    w.run(seconds=4, behind=True, each=lambda r: seen.append(r.sights()))
    assert seen[0][0].why == "minimized" and w.r.look_again() is None


def test_the_advice_is_careful_when_something_else_is_similar():
    def at(now, other, needed=0.92, less=0.0):
        found = Match(now, needed, (0, 0), (0, 0, 1, 1))
        return Sight("m", "near", found, None, Match(other, needed, (0, 0), (0, 0, 1, 1)), image=np.zeros((2, 2, 3)), less=less)

    assert (at(0.89, 0.6).advice, at(0.89, 0.6).lower, at(0.89, 0.6).risky) == ("lower", 88, False)
    assert (at(0.89, 0.85).advice, at(0.89, 0.85).risky) == ("learn", True)
    assert at(0.80, 0.3).advice == "learn" and at(0.5, 0.3).advice == "" and at(0.5, 0.3).lower is None
    assert at(0.85, 0.3, needed=0.86, less=0.06).lower == 90 and at(0.95, 0.3).lower is None
    assert reason(None, None, False) == "nothing" and reason(at(0.7, 0.68).now, at(0.7, 0.68).other, False) == "far"


def test_after_a_press_it_is_right_that_the_picture_is_gone(w):
    m, seen = w.m, []
    fn = w.fn("F", {"a": click(m["search"], delay=0, tries=1, expect_s=2)})
    w.main({"a": call(fn)})
    assert w.run(each=lambda r: seen.extend(r.sights())).code == "RUN_DONE"
    assert seen[-1].why == "gone" and seen[-1].lower is None and seen[-1].advice == ""
    w.game.at, w.game.lost = "city", 5  # the presses have no effect
    end = w.run()
    assert end.code == "RUN_ERROR" and [s.why for s in end.sights] == ["still"]


def test_how_long_a_box_still_waits(w):
    m, seen = w.m, []
    fn = w.fn("F", {"a": see(m["find"], delay=4, wait=6), "b": click(m["search"], delay=0, tries=1, expect_s=2), "p": ("wait", {"seconds": "3"})}, "a.no>p p.ok>b")
    w.main({"a": call(fn)})
    w.game.lost = 5  # the presses have no effect
    end = w.run(each=lambda r: seen.append((r.phase, r.left())))
    assert end.code == "RUN_ERROR"
    for phase, most in (("delay", 4), ("look", 6), ("wait", 3), ("check", 2)):
        left = [x for p, x in seen if p == phase]
        assert left and None not in left and most - 1 <= left[0] <= most and min(left) < 0.5, (phase, left)
        assert all(b < a or b >= most - 0.5 for a, b in zip(left, left[1:], strict=False)), (phase, left)  # it goes down, and starts again with the next attempt
    assert w.r.left() is None or w.r.left() >= 0
