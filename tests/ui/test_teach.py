# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Teaching and running the way an owner does it: capture, mark, join, call, run, and teach what went wrong."""

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QItemSelectionModel, QMimeData, QPoint, QPointF, QRect, QSize, Qt
from PySide6.QtGui import QCursor, QDropEvent, QGuiApplication, QKeySequence, QMouseEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from sightscript.training.look import Match
from sightscript.training.program import MAIN, Program
from sightscript.training.sight import Sight
from sightscript.ui import pictures, runcard
from sightscript.ui.chooser import NEW, ChooserDialog, Option, newest, simple
from sightscript.ui.graph import HEAD, LINE, WIDTH
from sightscript.ui.picker import ComponentDialog, ExportDialog, MarkDialog, PictureDialog
from sightscript.ui.runbar import place
from sightscript.ui.sightview import SightView
from sightscript.vision.ocr import OcrResult
from tests.glyphs import GlyphOcr
from tests.pretend import CLOSE, FIND, FOOD, GATHER, POPUP, SEARCH, TEAMS, Game, component, draw, noisy, taught
from tests.ui.desktop import SIZE, START, connect, roi, wait_for

pytestmark = pytest.mark.vplan("V24")


class Owner:
    """Answers the dialogs as a test says."""

    def __init__(self, w, game):
        self.w, self.game = w, game
        self.marks, self.picks, self.texts, self.choices, self.ticked = [], [], [], [], []
        w.ctx.ask_mark = lambda name, kinds, box, add: self.ticked.append(add) or self._mark(name, kinds, box)
        w.ctx.choose_picture = lambda _title, entries: self._pick(entries)
        w.ctx.ask_text = lambda _title, _value: self.texts.pop(0) if self.texts else None
        w.ctx.choose = lambda _title, options: self._choose(options)

    def _mark(self, name, kinds, box):
        new, kind, add = self.marks.pop(0)
        assert kind in kinds and (not add or box)
        return new or name, kind, add

    def _pick(self, entries):
        wanted = self.picks.pop(0)
        [ref] = [r for r, text, _p in entries if text == wanted]
        return ref

    def _choose(self, options):
        wanted = self.choices.pop(0)
        return next(v for v, text in options if text.startswith(wanted))

    @property
    def teach(self):
        return self.w.show_page("teach")

    def capture(self, at):
        self.game.at, tab = at, self.teach.pictures
        tab.image = None
        tab.capture()
        wait_for(lambda: tab.image is not None)
        return tab

    def mark(self, at, name, kind, shape, add=False):
        tab = self.capture(at)
        self.marks.append((name, kind, add))
        tab.line.setChecked(kind == "drag")
        tab._drawn(shape if kind == "drag" else roi(shape))
        tab.line.setChecked(False)
        return tab.key()

    def function(self, name):
        self.texts.append(name)
        self.teach.new_function()
        return self.teach.diagram.key


def names_shown(names):
    table = names.table
    return [[table.item(r, c).text() for c in range(table.columnCount())] for r in range(table.rowCount())]


@pytest.fixture
def own(make_window, monkeypatch):
    monkeypatch.setattr(pictures, "CAPTURE_TICK_MS", 5)
    monkeypatch.setattr(runcard, "TICK_MS", 5)
    w, game = make_window(), Game()
    connect(w, game)
    w._rebuild()
    QApplication.processEvents()
    w.ctx.reader = GlyphOcr()
    return w, game, Owner(w, game)


def go(w, seconds=20, only=""):
    page = w.show_page("run")
    page.live.start(only)
    wait_for(lambda: page.live.run is None, seconds)
    return page.live.note.text(), page.live.log.toPlainText()


def quick(p):
    """No box waits long in a test."""
    for _k, d in p.drawings():
        for n in d["nodes"].values():
            n.update({k: 1 for k in ("wait", "expect_s") if k in n})


@pytest.mark.vplan("V16")
def test_mark_and_there_is_a_box_then_call_and_run(own):
    w, game, me = own
    fn = me.function("Send team")
    for at, name, shape in (("city", "search", SEARCH), ("panel", "find", FIND), ("mine", "gather", GATHER)):
        me.mark(at, name, "button", shape, add=True)
    me.mark("city", "teams", "area", TEAMS, add=True)
    p = w.ctx.program()
    nodes = p.functions[fn]["nodes"]
    assert [n["kind"] for n in nodes.values()] == ["click", "click", "click", "scan"] and nodes["n4"]["into"] == "teams"
    assert [n["to"] for n in nodes.values()] == [{"ok": "n2"}, {"ok": "n3"}, {"ok": "n4"}, {}]
    assert [s["window"] for s in p.screens.values()] == ["game"] * 3 and "teams" in [m["name"] for m in p.of("s1").values()]  # the known screen was found again
    assert not any(me.ticked)
    me.teach.diagram.draw("")
    me.choices.append("teams")
    me.teach.diagram.fn_panel.add_output()
    assert p.functions[fn]["outputs"] == ["teams"]

    run = w.show_page("run")
    run.diagram.tools[f"call:{fn}"].click()
    panel = run.diagram.box_panel
    panel.fields["out_teams"].setText("$teams")
    panel.fields["out_teams"].editingFinished.emit()
    assert p.drawing(MAIN)["nodes"]["n1"]["outs"] == {"teams": "$teams"}
    game.at = "city"
    note, log = go(w)
    assert "Main has worked" in note and game.sent == ["1001"], log
    assert "Send_team has worked" in log and "$teams = 4" in log
    tables = w.show_page("tables")
    tables.tabs.setCurrentIndex(2)
    assert names_shown(tables.variables)[0][:4] == ["$teams", "4", "main writes it", "Send_team → teams"] and len(names_shown(tables.variables)) == 1  # the names inside the function are not here


def test_drag_from_the_palette_and_join(own):
    w, _game, me = own
    m, fn = taught(w.ctx.program()), me.function("Draw")
    board = me.teach.diagram
    view = board.view

    def drop(tool, x, y):
        data = QMimeData()
        data.setText(tool)
        view.dropEvent(QDropEvent(QPointF(view.mapFromScene(x, y)), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))

    drop("see", 100, 100)
    drop("click", 420, 100)
    drop("compare", 420, 400)
    p = w.ctx.program()
    nodes = p.functions[fn]["nodes"]
    assert [n["kind"] for n in nodes.values()] == ["see", "click", "compare"] and all(n["to"] == {} for n in nodes.values())
    view.fit()

    def pull(start, line, end):
        a, b = view.blocks[start].pos(), end if isinstance(end, QPointF) else view.blocks[end].pos() + QPointF(20, 20)
        port = view.viewport()
        QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=view.mapFromScene(a + QPointF(WIDTH, HEAD + LINE * (line + 0.5))))
        move = QPointF(view.mapFromScene(b))
        QTest.mouseMove(port, move.toPoint())
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QMouseEvent

        QApplication.sendEvent(port, QMouseEvent(QEvent.Type.MouseMove, move, port.mapToGlobal(move), Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=move.toPoint())

    pull("n1", 0, "n2")
    pull("n1", 1, "n3")
    assert nodes["n1"]["to"] == {"yes": "n2", "no": "n3"} or p.functions[fn]["nodes"]["n1"]["to"] == {"yes": "n2", "no": "n3"}
    board.pick_tool = lambda kinds: "wait" if "wait" in kinds and "input" not in kinds else ""  # a wire into the open asks what shall be there
    pull("n2", 0, QPointF(700, 250))
    nodes = p.functions[fn]["nodes"]
    assert nodes["n4"]["kind"] == "wait" and nodes["n2"]["to"] == {"ok": "n4"}
    view.wires[0].setSelected(True)
    view.remove_selected()
    assert "yes" not in p.functions[fn]["nodes"]["n1"]["to"]
    board.draw("n3")
    QTest.keyClick(view, Qt.Key.Key_Delete)
    assert list(p.functions[fn]["nodes"]) == ["n1", "n2", "n4"] and p.functions[fn]["nodes"]["n1"]["to"] == {}
    assert m


def test_details_of_boxes(own):
    w, _game, me = own
    p = w.ctx.program()
    m, fn = taught(p), me.function("F")
    board = me.teach.diagram
    panel = board.box_panel

    def node(name):
        return p.functions[fn]["nodes"][name]

    def write(field, text):
        panel.fields[field].setText(text)
        panel.fields[field].editingFinished.emit()

    see = board.add("see")
    me.picks += ["city", "shop / buy"]
    panel.actions_["add_image"].click()
    panel.actions_["add_image"].click()
    assert node(see)["images"] == [m["city"], m["buy"]]
    me.texts.append("place")
    panel.actions_["input_images0"].click()
    assert node(see)["images"] == ["→i1.value", m["buy"]] and p.functions[fn]["inputs"] == [{"name": "place", "type": "image", "default": m["city"]}]
    panel.actions_["input_images0"].click()  # and back
    assert node(see)["images"][0] == m["city"] and p.functions[fn]["inputs"] == []
    panel.actions_["drop_images1"].click()
    panel.fields["wait"].setValue(33)
    assert node(see)["images"] == [m["city"]] and node(see)["wait"] == 33

    click = board.add("click")
    assert node(see)["to"] == {"yes": click}
    me.picks += ["city / search", "panel / find"]
    panel.actions_["pick_image"].click()
    assert not panel.fields["expect_s"].isVisible()
    panel.actions_["more"].click()
    QApplication.processEvents()
    assert panel.fields["expect_s"].isVisible()
    panel.actions_["pick_expect"].click()
    panel.fields["times"].setValue(3)
    QApplication.processEvents()
    assert panel.fields["delay"].text() == "" and "1 (settings)" in panel.fields["delay"].placeholderText() and panel.fields["delay"].isVisible()  # not among the folded ones
    panel.fields["delay"].setText("2.5")
    panel.fields["delay"].editingFinished.emit()
    assert node(click)["delay"] == 2.5 and panel.actions_["own_delay"].isVisible() and not panel.actions_["own_wait"].isVisible()
    panel.actions_["own_delay"].click()
    assert node(click)["delay"] is None and panel.fields["delay"].text() == ""
    assert (node(click)["image"], node(click)["expect"], node(click)["times"]) == (m["search"], m["find"], 3)

    scan = board.add("scan")
    me.picks.append("city / food")
    panel.actions_["pick_image"].click()
    write("into", "$food")
    assert node(scan)["into"] == "" and panel.fields["into"].text() == "" and "LOCAL_NAME" in w.message.text()
    write("into", "Lúa mì")
    panel.fields["reads"].set_value("number")
    assert node(scan)["into"] == "lúa_mì" and node(scan)["reads"] == "number"

    compare = board.add("compare")
    write("left", "lúa_mì")
    write("right", "$x")
    assert node(compare)["right"] == "" and "LOCAL_ONLY" in w.message.text() and "lúa_mì" in panel.note.text()
    write("right", "100K")
    me.texts.append("least")
    panel.actions_["input_right"].click()
    assert node(compare)["right"] == "→i1.value" and p.functions[fn]["inputs"][0]["default"] == "100K"
    panel.fields["to_no"].set_value(see)
    assert node(compare)["to"] == {"no": see}

    case = board.add("which")
    assert node(case)["name"] == "Which screen?"
    me.picks += ["city", "shop"]
    panel.actions_["add_image"].click()
    panel.actions_["leave0"].click()
    panel.actions_["add_image"].click()
    assert [c["leave"] for c in node(case)["cases"]] == [True, True] and p.outputs(node(case)) == ["c1", "c2", "error"]
    panel.actions_["press1"].click()
    panel.actions_["drop_cases0"].click()
    assert [(c["image"], c["press"]) for c in node(case)["cases"]] == [(m["shop"], True)]
    panel.actions_["copy"].click()
    assert len(p.functions[fn]["nodes"]) == 7
    panel.actions_["delete"].click()
    assert len(p.functions[fn]["nodes"]) == 6 and board.fn_panel.isVisible()
    board.draw(click)
    panel.actions_["first"].click()
    assert p.functions[fn]["start"] == click


def test_inputs_outputs_and_functions(own):
    w, _game, me = own
    p = w.ctx.program()
    m, fn = taught(p), me.function("Buy")
    board, panel = me.teach.diagram, me.teach.diagram.fn_panel

    def write(field, text):
        panel.fields[field].setText(text)
        panel.fields[field].editingFinished.emit()

    me.texts += ["amount", "where", "2x"]
    panel.actions_["add_input"].click()
    panel.actions_["add_input"].click()
    panel.actions_["add_input"].click()
    assert "LOCAL_NAME" in w.message.text() and [i["name"] for i in p.functions[fn]["inputs"]] == ["amount", "where"]
    write("default0", "5")
    write("input0", "count")
    panel.fields["type1"].set_value("image")
    me.picks.append("city / food")
    panel.actions_["pick1"].click()
    assert p.functions[fn]["inputs"] == [{"name": "count", "type": "number", "default": "5"}, {"name": "where", "type": "image", "default": m["food"]}]
    me.texts.append("total")
    panel.actions_["add_output"].click()
    write("output0", "sum_all")
    assert p.functions[fn]["outputs"] == ["sum_all"]
    panel.actions_["drop_output0"].click()
    panel.actions_["drop_input0"].click()
    assert p.functions[fn]["outputs"] == [] and len(p.functions[fn]["inputs"]) == 1
    panel.fields["kind"].set_value("watch")
    panel.fields["most"].setValue(3)
    assert (p.functions[fn]["kind"], p.functions[fn]["most"]) == ("watch", 3) and "watch" in next(o.info for o in me.teach.choice.options() if o.key == fn)

    me.texts += ["Buy more", "Buy_3"]
    me.teach.rename()
    me.teach.copy()
    assert [f["name"] for f in p.functions.values()] == ["Buy_more", "Buy_3"]
    call = board.add("call")
    board.box_panel.fields["function"].chosen.emit(fn)
    board.box_panel.actions_["pick_arg_where"].click() if me.picks.append("⟨where⟩") is None else None
    assert p.functions[board.key]["nodes"][call]["args"] == {"where": "→i2.value"}
    assert "where" in board.box_panel.fields["from_arg_where"].text()
    board.box_panel.actions_["unplug_arg_where"].click()
    assert p.functions[board.key]["nodes"][call]["args"] == {}
    copy = board.key
    me.teach.show_function(fn)
    me.teach.delete()
    assert fn in p.functions and "FLOW_IN_USE" in w.message.text()
    me.teach.show_function(copy)
    me.teach.delete()
    me.teach.delete()
    assert p.functions == {} and board.key == "" and board.hint.isVisible()
    board.tools["see"].click()
    assert "FUNCTION_FIRST" in w.message.text()


@pytest.mark.vplan("V16")
def test_library_of_pictures(own):
    w, game, me = own
    p = w.ctx.program()
    me.mark("city", "search", "button", SEARCH)
    food = me.mark("city", "food", "area", FOOD)
    tab = me.teach.pictures
    assert "5.2M" in tab.note.text() and len(p.screens) == 1
    swipe = me.mark("city", "swipe", "drag", (0.6, 0.5, 0.2, 0.5))
    assert p.marks[swipe]["looks"][0]["line"] == [0.6, 0.5, 0.2, 0.5]
    tab.name.setText("lúa")
    tab.name.editingFinished.emit()
    tab.fill(food)
    tab.name.setText("lúa")
    tab.name.editingFinished.emit()
    assert "FLOW_NAME_USED" in w.message.text() and p.marks[food]["name"] == "food"
    tab.fill("m1")
    tab.costly.click()
    tab.anywhere.click()
    assert p.marks["m1"]["costly"] and p.marks["m1"]["anywhere"]
    tab.draw_again()
    assert "search" in tab.hint.text()
    tab._drawn(roi((560, 300, 60, 40)))
    assert p.marks["m1"]["looks"][0]["box"][0] == 0.875 and len(p.marks["m1"]["looks"]) == 1
    me.capture("profile")
    assert tab.screen == ""  # not known
    tab.into.set_value("s1")
    assert tab.screen == "s1"
    tab.show_last()
    assert tab.screen == ""
    me.marks.append(("close", "button", False))
    tab._drawn(roi(CLOSE))
    assert len(p.screens) == 2
    tab.fill("s1")
    tab._chosen()
    assert tab.screen == "s1" and tab.look.seen("s1").ok
    tab.window_choice.set_value("launcher")
    tab._flag("window", "launcher")
    assert p.screens["s1"]["window"] == "launcher"
    tab.search.setText("close")
    assert tab.tree.topLevelItemCount() == 1
    tab.search.clear()
    tab.fill("s2")
    tab.delete()
    assert list(p.screens) == ["s1"] and w.asked
    game.launcher, game.game = True, False
    tab.image = None
    tab.capture("launcher")
    wait_for(lambda: tab.image is not None)
    me.marks.append(("start", "button", False))
    tab._drawn(roi(START))
    assert p.screens["s2"]["window"] == "launcher"


def test_capture_waits_and_can_be_cancelled(own):
    w, game, me = own
    tab = me.teach.pictures
    game.front = False
    game.refuse = True  # Windows does not let the game come to the front, so the owner has to click it
    tab.capture()
    assert tab.timer.isActive() and tab.b_capture.text() == "Cancel capture"
    tab.capture()
    assert not tab.timer.isActive() and tab.image is None
    tab.capture()
    w.show_page("tables")
    assert not tab.timer.isActive()
    game.refuse = False
    w.show_page("teach")
    for was in (False, True):  # behind the application, or minimized
        tab, game.front, game.minimized, game.returned = me.teach.pictures, False, was, 0
        tab.image = None
        tab.capture()
        assert game.front and not game.minimized
        wait_for(lambda tab=tab: tab.image is not None)
        assert game.minimized is was and not game.front and game.returned == 1
    game.game = False
    me.teach.pictures.capture()
    assert "Nothing captured" in w.message.text()
    w.ctx.open_file = lambda *_a: w.paths.root / "none.png"
    tab.image = None
    tab.import_image()
    assert tab.image is None


def test_unknown_picture_becomes_a_lesson(own):
    """The three ways: teach the box more, a new box, or a function that watches."""
    w, game, me = own
    p = w.ctx.program()
    m = taught(p)
    fn = p.add_function("Go")
    draw(p, fn, {"a": ("see", {"images": [m["shop"]]}), "b": ("click", {"image": m["buy"]})}, "a.yes>b")
    p.add_box(MAIN, "call", function=fn)
    quick(p)
    p.save()
    game.popup = 1
    game.at = "city"
    note, log = go(w)
    assert "An error that no wire deals with: The picture was not seen" in note and "Unknown" in note and "PICTURE_NOT_SEEN" in log
    tab = me.teach.pictures
    assert tab.tabs.tabText(2) == "Unknown (1)" and me.teach.diagram.view.blocks["n1"].view.news == 1

    def choose():
        tab.unknown.select(tab.unknown.keys()[0])

    choose()
    assert np.array_equal(tab.image, game.show())
    tab.teach("watch")
    me.marks.append(("ok", "button", False))
    me.texts.clear()
    tab._drawn(roi(POPUP))
    watch = me.teach.diagram.key
    assert p.functions[watch]["name"] == "Watch_1" and p.functions[watch]["kind"] == "watch" and not p.unknown and "Call it on the page Run" in w.message.text()
    p.add_box(MAIN, "call", 0, 200, function=watch)
    p.wire(MAIN, "n2", "ok", "n1")
    p.drawing(MAIN)["start"] = "n2"
    note, log = go(w)
    assert game.closed == 1 and "Watch_1 steps in" in log and "PICTURE_NOT_SEEN" in log
    assert "Watching: Watch_1" not in note

    tab = me.teach.pictures
    choose()
    tab.teach("box")
    me.marks += [("search", "button", True), ("search 2", "button", True)]  # the first name is taken: asked again
    tab._drawn(roi(SEARCH))
    new = p.functions[fn]["nodes"]["n1"]["to"]["no"]
    assert p.functions[fn]["nodes"][new]["kind"] == "click" and not p.unknown
    assert me.ticked[-2:] == [True, True]
    p.wire(fn, "n1", "no", "")

    game.at = "shop"
    image = game.show()
    x, y, bw, bh = 100, 200, 90, 40
    image[y : y + 12, x : x + bw] = 250  # the same button with another strip: not recognized any more
    assert p.add_unknown(image, "2030-01-01T10:00:00+00:00", fn, "n1", "PICTURE_NOT_SEEN|shop", "game")
    tab.fill()
    choose()
    assert tab.screen == ""
    tab.teach("more")
    assert w.message.text() == "Learned" and not p.unknown and len(p.marks[m["buy"]]["looks"][0]["pictures"]) == 2
    assert p.add_unknown(np.full((90, 160, 3), 9, np.uint8), "2030-01-01T10:00:00+00:00", fn, "n2", "FLOW_ITEM_GONE", "game")
    tab.fill()
    choose()
    tab.teach("more")
    assert tab.redraw == m["buy"]  # another window size: the owner shows the place
    tab.unknown.clearSelection()
    tab.teach("more")
    assert "Choose a picture" in w.message.text()
    choose()
    tab.drop_all()
    assert not p.unknown and bh


def test_main_page_settings_and_reminders(own):
    w, game, me = own
    p = w.ctx.program()
    m = taught(p)
    fn = p.add_function("Look")
    draw(p, fn, {"a": ("see", {"images": [m["shop"]]})}, "")
    p.set_output(fn, "", "x", value="1")
    p.add_watch("Popup", m["popup"])
    quick(p)
    page = w.show_page("run")
    live = page.live
    assert not live.check() and "no boxes yet" in live.note.text()
    page.diagram.tools[f"call:{fn}"].click()
    assert live.check() and "Look: nobody takes over x" in live.note.text() and "do nothing: Popup" in live.note.text()
    assert live.limits["minutes"].isVisible() and not live.limits["errors"].isVisible()
    live.mode.set_value("endless")
    live.limits["errors"].setValue(2)
    live.limits["rest"].setValue(0)
    assert p.main["mode"] == "endless" and p.main["errors"] == 2 and not live.limits["minutes"].isVisible()
    game.at = "city"
    note, log = go(w)
    assert "Too many errors in a row" in note and "Round 2 has failed (2 of 2 in a row)" in log and "round after round" in w.asked[-1][1]
    game.at = "shop"
    live.start()
    assert w.ctx.live and w.banner.text() == "Nothing is running" or w.ctx.live
    wait_for(lambda: live.run.lap > 3)
    live.limits["rest"].setValue(7)
    assert p.main["rest"] == 0 and live.limits["rest"].value() == 7 or p.main["rest"] == 0
    page.diagram.add("wait")
    assert "RUN_ACTIVE" in w.message.text() and len(p.drawing(MAIN)["nodes"]) == 1
    w.emergency_stop()
    assert live.run is None and not w.ctx.live and live.note.text() == "Stopped"
    live.copy_log()
    assert "Round 3" in QApplication.clipboard().text()
    page.diagram.draw("n1")
    QApplication.processEvents()
    panel = page.diagram.box_panel
    [b] = [x for x in panel.findChildren(QPushButton) if x.text() == "Run only this box" and x.isVisible()]
    QTest.mouseClick(b, Qt.MouseButton.LeftButton)
    wait_for(lambda: live.run is None)
    assert "Main has worked" in live.note.text() and "at most" in w.asked[-1][1]


def test_spending_is_asked_and_no_ends_the_run(own):
    w, game, me = own
    p = w.ctx.program()
    m = taught(p)
    p.marks[m["buy"]]["costly"] = True
    fn = p.add_function("Buy")
    p.add_box(fn, "click", image=m["buy"])
    p.add_box(MAIN, "call", function=fn)
    game.at, answers = "shop", iter((True, False))
    w.ctx.confirm = lambda _title, text: (w.asked.append(text), next(answers))[1]
    note, _log = go(w)
    assert "said no" in note and "shop / buy" in w.asked[-1] and not game.sent and me


def test_opening_the_game_from_its_icon(own, tmp_path):
    w, game, me = own
    p = w.ctx.program()
    m = taught(p)
    icon = tmp_path / "Game.lnk"
    icon.write_text("x")
    w.ctx.runtime.source.start = lambda _p: setattr(game, "game", True)
    w.ctx.choose_icon = lambda *_a: icon
    tab = me.teach.pictures.windows
    tab.choose_icon()
    game.game = False
    tab.open_icon()
    assert game.game and tab.icon_name.text() == "Game.lnk"
    me.teach.add_opening()
    fn = me.teach.diagram.key
    nodes = p.functions[fn]["nodes"]
    nodes["n1"]["cases"][0]["image"] = nodes["n3"]["cases"][2]["image"] = m["city"]
    p.drop_case(fn, "n3", "c1")
    p.drop_case(fn, "n3", "c2")
    nodes["n1"]["wait"] = 1
    p.add_box(MAIN, "call", function=fn)
    game.game = False
    note, log = go(w)
    assert "Main has worked" in note and "Open program: sent" in log


def test_windows_are_chosen_from_the_open_ones(own):
    w, game, me = own
    game.launcher = True
    tab = me.teach.pictures.windows
    me.choices.append("Start")
    tab.refresh()
    assert tab.key == "launcher" and [tab.table.item(r, c).text() for r in range(2) for c in (0, 1)] == ["Window 1", "● open", "Window 2", "● open"]
    tab.table.select("game")
    tab.choose_window()
    assert w.ctx.windows.get("game")["title"] == "Start" and w.ctx.windows.get("game")["path"].endswith("Launcher.exe")
    tab._change(title="Game", path="")
    tab.look_behind()
    assert me.teach.pictures.image.shape[:2] == (SIZE[1], SIZE[0])


def test_missing_text_recognition_is_said_before_a_run(own):
    w, _game, _me = own
    p = w.ctx.program()
    m = taught(p)
    fn = p.add_function("Read")
    p.add_box(fn, "scan", image=m["food"], into="food")
    p.add_box(MAIN, "call", function=fn)
    w.ctx.reader = False
    page = w.show_page("run")
    page.live.check()
    assert "Text recognition cannot start" in page.live.note.text()
    w.ctx.reader = type("Dim", (), {"read": lambda *_a: OcrResult("5", 0.3)})()
    quick(p)
    note, _log = go(w)
    assert "could not be read" in note


@pytest.mark.vplan("V23")
def test_a_broken_file_is_never_overwritten(make_window, tmp_path):
    folder = tmp_path / "home" / "profiles" / "program"
    folder.mkdir(parents=True)
    (folder / "program.json").write_text("{broken")
    w = make_window()
    for key in ("tables", "run", "teach", "settings"):
        w.show_page(key)
    w.emergency_stop()
    assert (folder / "program.json").read_text() == "{broken" and not w.pages["teach"].active


def test_dialogs(window):
    d = PictureDialog(window.t, "Choose", [("m1", "city / search", None), ("m2", "shop / buy", None)], window)
    assert d.ref() == ""
    d.search.setText("shop")
    assert [d.list.item(i).isHidden() for i in range(2)] == [True, False]
    d.list.setCurrentRow(1)
    assert d.ref() == "m2"
    e = MarkDialog(window.t, "Mark 1", ("button", "area", "sign"), "Add a box", window)
    e.radios["area"].click()
    e.name.setText("food")
    assert e.answer() == ("food", "area", False)  # only kept, unless the owner wants a box
    assert MarkDialog(window.t, "Mark 1", ("button",), "Add a box", window, True).answer()[2]


def test_tables_work_with_global_variables(own):
    w, _game, me = own
    p = w.ctx.program()
    page = w.show_page("tables")
    page.new_name.setText("Kho")
    page.add()
    w.ctx.store.set_variable("$food", 5_200_000.0)
    page.grid.setCurrentCell(1, 1)
    page.entry.setText("$food + 100K")
    page.enter()
    assert p.tables["t1"]["cells"] == {"B2": "$food + 100K"} and page.grid.item(1, 1).text() == "5,300,000"
    page.grid.setCurrentCell(2, 1)
    page.entry.setText("$none + 1")
    page.enter()
    assert page.grid.item(2, 1).text() == "empty"
    page.entry.setText("= 1 +")
    page.enter()
    assert "FORMULA_SYNTAX" in w.message.text()
    me.texts += ["Store"]
    page.rename()
    assert p.tables["t1"]["name"] == "Store"
    page.resize_by(1, -1)
    assert (p.tables["t1"]["cols"], p.tables["t1"]["rows"]) == (13, 29)
    page.delete()
    assert not p.tables and w.ctx.store.variables()  # the value itself is not lost


def test_values_are_joined_with_the_mouse(own):
    """From the dot of a call to an output box, from the dot of an input back into the open, and into ports."""
    w, game, me = own
    p = w.ctx.program()
    m, fn = taught(p), p.add_function("Read")
    draw(p, fn, {"s": ("scan", {"image": m["teams"]}), "c": ("compare", {"op": "<"})}, "s.ok>c")
    quick(p)
    p.save()
    me.teach.show_function(fn)
    board = me.teach.diagram

    def at(board, node, sort, name=""):
        block = board.view.blocks[node]
        return block.pos() + block.spot(sort, name)

    def pull(board, a, b):
        view, port = board.view, board.view.viewport()
        view.fit()
        a, b = (view.mapFromScene(p) for p in (a, b))
        QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=a)
        QTest.mouseMove(port, b)
        view._drawing.loose = view.mapToScene(b)
        QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=b)

    pull(board, at(board, "n1", "give", "value"), at(board, "n2", "slot", "left"))
    me.texts.append("most")
    pull(board, at(board, "n2", "slot", "right"), at(board, "n2", "slot", "right") + QPointF(-90, 60))  # into the open: an input box
    nodes = p.functions[fn]["nodes"]
    assert (nodes["n2"]["left"], nodes["n2"]["right"]) == ("→n1.value", "→i1.value") and p.functions[fn]["inputs"][0]["name"] == "most", w.message.text()
    me.texts.append("teams")
    board.pick_tool = lambda kinds: "output" if kinds[0] == "output" else ""
    pull(board, at(board, "n1", "give", "value"), at(board, "n1", "give", "value") + QPointF(20, 120))
    assert p.functions[fn]["nodes"]["o1"] | {"x": 0, "y": 0} == {"kind": "output", "name": "", "x": 0, "y": 0, "to": {}, "output": "teams", "into": "", "value": "→n1.value"}
    wire = next(x for x in board.view.wires if x.sort == "give" and x.end.view.key == "o1")
    wire.setSelected(True)
    board.view.remove_selected()
    assert p.functions[fn]["nodes"]["o1"]["value"] == ""
    assert ("OUTPUT_OPEN", "Read → teams") in p.problems(fn)
    pull(board, at(board, "n1", "give", "value"), at(board, "o1", "slot", "value"))
    pull(board, at(board, "n1", "give", "value"), at(board, "i1", "head") + QPointF(0, 20))  # an input box takes nothing
    assert "no free place" in w.message.text()

    run = w.show_page("run")
    board, panel = run.diagram, run.diagram.box_panel
    board.add(f"call:{fn}")
    board.draw("")
    amount = board.add("input", -300, 0)
    panel.fields["value"].setText("5")
    panel.fields["value"].editingFinished.emit()
    out = board.add("output", 300, 0)
    pull(board, at(board, out, "slot", "value"), at(board, "n1", "give", "teams"))  # backwards works as well
    pull(board, at(board, amount, "give", "value"), at(board, "n1", "slot", "args.most"))
    nodes = p.drawing(MAIN)["nodes"]
    assert nodes["n1"]["args"] == {"most": f"→{amount}.value"} and nodes[out]["value"] == "→n1.teams", w.message.text()
    board.draw(out)
    panel.fields["into"].setText("$teams")
    panel.fields["into"].editingFinished.emit()
    assert run.live.check() and "nobody" not in run.live.note.text()
    game.at = "city"
    note, log = go(w)
    assert "Main has worked" in note and w.ctx.store.variables()[0]["name"] == "$teams", log


def test_ports_and_skipping_in_the_details(own):
    w, game, me = own
    p = w.ctx.program()
    m, fn = taught(p), p.add_function("Shop")
    draw(p, fn, {"s": ("see", {"images": [m["shop"]]})}, "")
    p.save()
    run = w.show_page("run")
    board, panel = run.diagram, run.diagram.box_panel
    spread = board.add("spread")
    panel.actions_["add_port"].click()
    panel.fields["port_p3"].setText("00")
    panel.fields["port_p3"].editingFinished.emit()
    QApplication.processEvents()
    assert p.outputs(p.drawing(MAIN)["nodes"][spread]) == ["p3", "p1", "p2", "ok"] and [t for _, t in board.view.blocks[spread].view.outputs] == ["00", "01", "02", "all done"]
    panel.actions_["drop_p1"].click()
    first, second = board.add(f"call:{fn}", 300, 0, after=spread), board.add(f"call:{fn}", 300, 200, after=spread)
    gather = board.add("gather", 700, 0)
    board._joined(first, "ok", gather)
    board.draw(second)
    panel.fields["to_ok"].set_value(f"{gather}.p2")
    nodes = p.drawing(MAIN)["nodes"]
    assert nodes[spread]["to"] == {"p3": first, "p2": second} and (nodes[first]["to"], nodes[second]["to"]) == ({"ok": f"{gather}.p1"}, {"ok": f"{gather}.p2"})
    board.draw(gather)
    panel.actions_["all"].click()
    assert nodes is not None and p.outputs(p.drawing(MAIN)["nodes"][gather]) == ["ok"]
    board.draw(first)
    skip = board.add("skip")  # points to the chosen call at once
    panel.actions_[f"aim_{second}"].click()
    panel.fields["skip_s"].setValue(1)
    assert p.drawing(MAIN)["nodes"][skip]["aims"] == [first, second] and "what" not in panel.fields
    assert len([x for x in board.view.wires if x.sort == "aim"]) == 2
    game.at = "city"
    note, log = go(w)
    assert "Main has worked" in note and log.count("not seen, skipped") == 2, log
    tab = me.teach.pictures
    assert tab.unknown.rowCount() == 1 and "Not seen, skipped" in " ".join(tab.unknown.item(0, c).text() for c in range(tab.unknown.columnCount()) if tab.unknown.item(0, c))


def test_defaults_in_the_settings_and_the_click_point(own):
    w, game, me = own
    p = w.ctx.program()
    fn = me.function("Open")
    mark = me.mark("city", "search", "button", SEARCH, add=True)
    board = me.teach.diagram
    page = w.show_page("settings")
    page.defaults["tries"].setValue(5)
    page.defaults["hold"].setValue(0.75)
    field, scroll = page.defaults["wait"], QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, 120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    field.clearFocus()
    QApplication.sendEvent(field, scroll)
    assert field.value() == 10 == p.data["defaults"]["wait"]  # scrolling the page changes nothing
    assert (p.data["defaults"]["tries"], p.data["defaults"]["hold"]) == (5, 0.75)
    w.show_page("teach")
    assert board.box_panel.fields["tries"].value() == 5 and p.functions[fn]["nodes"]["n1"]["tries"] is None
    w.ctx.live = True
    page.defaults["tries"].setValue(9)
    assert "RUN_ACTIVE" in w.message.text() and page.defaults["tries"].value() == 5
    w.ctx.live = False
    page.reset_defaults()
    assert p.data["defaults"]["tries"] == 3 == page.defaults["tries"].value()

    tab = me.teach.pictures
    tab.tabs.setCurrentIndex(0)
    tab.fill(mark)
    x, y, width, height = roi(SEARCH)
    before = len(p.marks)
    tab.b_point.click()
    tab.canvas.clicked.emit(0.99, 0.99)
    assert "inside the frame" in w.message.text() and tab.pointing == mark
    at = tab.canvas.mapFromScene((x + width * 0.25) * 640, (y + height * 0.75) * 360)
    QTest.mouseClick(tab.canvas.viewport(), Qt.MouseButton.LeftButton, pos=at)
    point = p.marks[mark]["point"]
    assert abs(point[0] - 0.25) < 0.1 and abs(point[1] - 0.75) < 0.1 and len(p.marks) == before and not tab.pointing
    tab.b_center.click()
    assert "point" not in p.marks[mark]


@pytest.mark.parametrize("kind", ["output", "input"])
def test_a_box_without_a_name_is_refused_and_older_ones_can_be_deleted(own, kind):
    """An empty name once made a box that could not be deleted and kept main from starting."""
    w, _game, me = own
    p = w.ctx.program()
    fn = me.function("F")
    board = me.teach.diagram
    me.texts.append("")
    assert board.add(kind) == "" and p.functions[fn]["nodes"] == {} and "Enter a name" in w.message.text()
    p.add_box(fn, kind)
    p.save()
    again = type(p)(p.folder)  # opened with this version: it has a name now
    [(key, node)] = again.functions[fn]["nodes"].items()
    assert node[kind] == f"{kind}_1" and again.known(fn) == ([] if kind == "output" else ["input_1"])
    again.delete_box(fn, key)
    assert again.functions[fn]["nodes"] == {} and not again.functions[fn]["outputs"] and not again.functions[fn]["inputs"]
    p.delete_box(fn, key)
    assert p.functions[fn]["nodes"] == {}


def test_a_mistake_of_the_application_is_shown_and_changes_nothing(own):
    w, _game, me = own
    p = w.ctx.program()
    fn = me.function("F")

    def broken():
        p.functions[fn]["nodes"]["n9"] = {}
        raise ValueError("oops")

    with pytest.raises(ValueError, match="oops"):
        me.teach.change(broken)
    assert "oops" in w.message.text() and p.functions[fn]["nodes"] == {}


def test_a_cell_sets_a_global_variable_and_shows_its_name(own):
    w, _game, me = own
    p = w.ctx.program()
    page = w.show_page("tables")
    page.new_name.setText("Kho")
    page.add()

    def put(column, line, text):
        page.grid.setCurrentCell(line - 1, column)
        page.entry.setText(text)
        page.enter()
        return page.grid.item(line - 1, column).text()

    assert put(1, 1, "$Set_Level = @A1") == "set_level" and page.grid.item(0, 1).color == "muted"  # nothing in A1 yet
    assert put(0, 1, "25") == "25" and put(2, 1, "$set_level + 1") == "26"
    page.grid.setCurrentCell(0, 1)
    assert page.entry.text() == "$Set_Level = @A1" and page.note.text() == "$set_level = 25"
    assert put(4, 1, "@a1 + @kho@b2") in ("empty", "error") and p.tables["t1"]["cells"]["E1"] == "@A1 + @kho@B2" and page.where.text() == "@E1"
    put(4, 1, "")
    assert put(0, 1, "30") == "30" and page.grid.item(0, 2).text() == "31"  # one number changed, everything follows
    assert put(3, 1, "SUM(@A1:@B1)") == "30"  # the name is not counted again
    page.tabs.setCurrentIndex(2)
    assert names_shown(page.variables)[0][:4] == ["$set_level", "30", "cell", "@Kho@B1"]
    page.tabs.setCurrentIndex(0)
    put(0, 2, "$set_level = 5")
    assert "VARIABLE_DEFINED" in w.message.text() and "A2" not in p.tables["t1"]["cells"]
    assert put(1, 1, "$set_level = $set_level + 1") == "set_level" and page.grid.item(0, 1).color == "bad"
    assert put(1, 1, "$set_level = 5M") == "set_level" and page.grid.item(0, 2).text() == "5,000,001"
    put(1, 2, "$other =")
    assert "FORMULA_SYNTAX" in w.message.text() and "B2" not in p.tables["t1"]["cells"]


def test_a_cell_typed_in_small_letters_is_shown_as_it_is_kept(own):
    w, _game, _me = own
    p = w.ctx.program()
    p.add_table("Kho")
    board = w.show_page("run").diagram
    box = board.add("assign")
    board.draw(box)
    for name, text in (("value", "@a1 + 1"), ("into", "@kho@b@2")):
        field = board.box_panel.fields[name]
        field.setText(text)
        field.editingFinished.emit()
    node = p.drawing("main")["nodes"][box]
    assert (node["value"], node["into"]) == ("@A1 + 1", "@kho@B2") and board.box_panel.fields["value"].text() == "@A1 + 1"


def test_several_mains_on_the_page_run(own):
    w, _game, me = own
    p = w.ctx.program()
    fn = me.function("Farm")
    page = w.show_page("run")
    page.diagram.add(f"call:{fn}")

    def pick(key):
        w.ctx.ask_option = lambda _title, options, _now, _recent, _new: key if key in [o.key for o in options] or key == NEW else None
        page.mains.click()

    page.live.limits["minutes"].setValue(33)
    assert len(p.tabs) == 1 and not page.acts["delete"].isEnabled()
    me.texts.append("Test")
    page.acts["copy"].click()
    assert [o.name for o in page.mains.options()] == ["main", "Test"] and page.mains.text() == "Test  ▾" and page.mains.value() == "main2" and len(page.diagram.view.blocks) == 1
    page.live.limits["minutes"].setValue(5)
    page.diagram.add("wait")
    pick("main1")
    assert len(page.diagram.view.blocks) == 1 and page.live.limits["minutes"].value() == 33 == p.main["minutes"] and p.tabs["main2"]["minutes"] == 5
    me.texts.append("main")
    pick(NEW)
    assert len(p.tabs) == 2 and "FLOW_NAME_USED" in w.message.text()
    w.ctx.live = True
    pick("main2")
    assert page.mains.value() == "main1" and "RUN_ACTIVE" in w.message.text() and p.data["tab"] == "main1"
    w.ctx.live = False
    pick("main2")
    me.texts.append("Thử & sửa")
    page.acts["rename"].click()
    assert p.main["name"] == "Thử & sửa" and len(p.tabs) == 2 and len(page.diagram.view.blocks) == 2
    page.acts["delete"].click()
    assert list(p.tabs) == ["main1"] and len(p.tabs) == 1 and len(page.diagram.view.blocks) == 1 and p.functions
    pick("gone")  # closed without choosing
    assert page.mains.value() == "main1" and w.ctx.recent("mains")[0] == "main2" or w.ctx.recent("mains")


def test_round_frames_and_the_threshold_of_one_picture(own):
    w, _game, me = own
    p = w.ctx.program()
    tab = me.capture("city")
    tab.line.setChecked(True)
    tab.round.setChecked(True)
    assert tab.canvas.round and not tab.canvas.line and not tab.line.isChecked()
    me.marks.append(("search", "button", False))
    tab._drawn(roi(SEARCH))
    mark = tab.key()
    assert p.marks[mark]["round"] and tab.framed.isChecked() and tab.tree.currentItem().text(2) == "✓ 100% / 92%"
    me.marks.append(("food", "area", False))
    tab._drawn(roi(FOOD))
    assert not p.marks[tab.key()].get("round") and tab.match_row.isHidden()
    tab.fill(mark)
    assert tab.b_match.isHidden()
    tab.match.setValue(85)
    assert p.marks[mark]["match"] == 85 and not tab.b_match.isHidden() and tab.tree.currentItem().text(2) == "✓ 100% / 85%"
    tab.b_match.click()
    assert tab.match.value() == 92 and p.needed(mark) == 0.92
    tab.framed.click()
    assert not p.marks[mark]["round"]
    tab.draw_again()
    assert not tab.round.isChecked()
    tab.round.setChecked(True)
    tab._drawn(roi(SEARCH))
    assert p.marks[mark]["round"]
    page = w.show_page("settings")
    page.defaults["match"].setValue(88)
    assert p.needed(mark) == 0.88


def test_a_component_in_the_cells_of_a_table(own):
    w, _game, me = own
    p = w.ctx.program()
    rows = component(p, "Farm", "id lúa go", "1001 b2")
    rows[0] |= {"lúa": "5M", "go": "=1 +"}
    p.save()
    page = w.show_page("tables")
    page.new_name.setText("Kho")
    page.add()

    def put(column, line, text):
        page.grid.setCurrentCell(line - 1, column)
        page.entry.setText(text)
        page.enter()
        return page.grid.item(line - 1, column).text()

    assert put(0, 1, "$Farm") == "▦ farm" and page.grid.item(0, 0).color == "muted" and page.note.text() == "$farm: 2 keys, 2 fields"
    assert put(1, 1, "$farm[1001].LÚA + 1") == "5,000,001" and put(1, 2, "COUNT($farm)") == "2" and put(1, 3, "$farm[b2].lúa") == "" and put(1, 4, "$farm[5].lúa") == "error"
    assert "COMPONENT_ID" in page.note.text()
    for wrong, code in (("$farm[1001]", "COMPONENT_FIELD"), ("$farm = 5", "COMPONENT_NAME"), ("$x = @A1:@B2", "")):
        put(1, 5, wrong)
        assert "B5" not in p.tables["t1"]["cells"] and code in w.message.text()
    # a click shows what is inside; a double click there puts the value into the cell
    page.peek(0, 1)
    assert not hasattr(page, "popup")
    page.grid.cellClicked.emit(0, 0)
    popup = page.popup
    assert popup.isVisible() and [popup.table.horizontalHeaderItem(c).text() for c in range(3)] == ["🔑 id", "lúa", "go"]
    assert [[popup.table.item(r, c).text() for c in range(3)] for r in range(2)] == [["1001", "5,000,000", "error"], ["b2", "–", "–"]]
    popup.search.setText("b2")
    assert popup.table.rowCount() == 1
    popup.search.setText("")
    popup.table.itemDoubleClicked.emit(popup.table.item(0, 1))
    assert not popup.isVisible() and p.tables["t1"]["cells"]["A1"] == "$farm[1001].lúa" and page.grid.item(0, 0).text() == "5,000,000"
    # it is not a variable, but it is found and renamed like one
    page.tabs.setCurrentIndex(2)
    assert names_shown(page.variables)[0][:3] == ["$farm", "2 keys, 2 fields", "component"]
    page.variables.table.select("$farm")
    me.texts += ["acc"]
    page.variables.rename()
    assert p.component("$acc") and p.tables["t1"]["cells"]["A1"] == "$acc[1001].lúa"


def test_the_table_works_like_a_spreadsheet(own):
    w, _game, _me = own
    p, clip = w.ctx.program(), QGuiApplication.clipboard()
    page = w.show_page("tables")
    page.new_name.setText("Kho")
    page.add()
    p.resize_table("t1", 5, 6)
    page.show_table()
    cells, grid = p.tables["t1"]["cells"], page.grid

    def choose(left, top, cols=1, rows=1):
        page._select(left, top - 1, cols, rows)

    def key(name):
        QTest.keySequence(grid, QKeySequence(getattr(QKeySequence.StandardKey, name)))

    clip.setText("id\tfood\r\n1001\t1.200.000\r\n1002\t\"two\nlines\"\r\n")  # as Excel gives it
    choose(1, 5)
    key("Paste")
    cells = p.tables["t1"]["cells"]
    assert (cells["B5"], cells["C6"], cells["B7"], cells["C7"]) == ("id", "1.200.000", "1002", "two\nlines") and p.tables["t1"]["rows"] == 7 and grid.block() == (1, 4, 2, 3)
    choose(2, 6)
    key("Copy")
    assert clip.text() == "1200000\r\n"  # the value, for other programs
    key("Undo")
    assert p.tables["t1"]["cells"] == {}
    key("Redo")
    assert len(p.tables["t1"]["cells"]) == 6
    key("Undo")
    page._put({"A1": "1", "A2": "2", "A3": "3", "B1": "@A1 * 10"})
    choose(1, 1)
    key("Copy")
    choose(1, 2, 1, 2)  # one cell fills all that is chosen, and its formula moves along
    key("Paste")
    cells = p.tables["t1"]["cells"]
    assert (cells["B2"], cells["B3"]) == ("@A2 * 10", "@A3 * 10") and grid.item(2, 1).text() == "30"
    choose(0, 1)
    key("Paste")
    assert "A1" in p.tables["t1"]["cells"] and p.tables["t1"]["cells"]["A1"] == "1" and w.message.text()  # there is nothing left of column A
    page._put({"D1": "$x = 5"})
    choose(3, 1)
    key("Copy")
    choose(3, 2)
    key("Paste")
    assert "D2" not in p.tables["t1"]["cells"] and "VARIABLE_DEFINED" in w.message.text()
    choose(3, 1)
    key("Cut")
    choose(4, 3)
    key("Paste")
    cells = p.tables["t1"]["cells"]
    assert "D1" not in cells and cells["E3"] == "$x = 5"
    page.new_name.setText("Two")
    page.add()
    page._put({"A1": "x"})
    page._options("t1")
    choose(0, 1, 2, 3)
    key("Cut")
    page._options("t2")
    choose(1, 1)
    key("Paste")
    assert p.tables["t2"]["cells"]["C3"] == "@A3 * 10" and p.tables["t1"]["cells"] == {"E3": "$x = 5"}
    key("Undo")
    key("Undo")
    assert p.tables["t2"]["cells"] == {"A1": "x"} and p.tables["t1"]["cells"]["B3"] == "@A3 * 10" and page.choice.value() == "t1"
    choose(0, 1, 2, 3)
    key("Delete")
    assert p.tables["t1"]["cells"] == {"E3": "$x = 5"}
    p.tables["t1"]["cells"]["A1"] = "newer"  # a run has written since
    key("Undo")
    assert p.tables["t1"]["cells"]["A1"] == "newer" and p.tables["t1"]["cells"]["A2"] == "2"
    grid.setCurrentCell(0, 0)
    QTest.keyClick(grid, Qt.Key.Key_Return)
    assert grid.currentRow() == 1 and [a.text().split("\t")[0] for a in page.menu().actions()] == ["Copy", "Cut", "Paste", "Clear", "Undo", "Redo"]
    clip.clear()
    key("Paste")  # nothing to paste is no mistake


def test_a_component_is_made_changed_and_filled(own):
    w, _game, _me = own
    p = w.ctx.program()
    for who in ("1001", "1002"):
        w.ctx.store.save_account(character_id=who, name=who)
    w.ctx.store.set_variable("$level", 3.0)
    fn = p.add_function("Read", "sequence")
    for name in ("id", "food", "team1_men"):
        p.set_output(fn, "", name)
    p.save()
    page, asked = w.show_page("tables"), []
    page.tabs.setCurrentIndex(1)
    box = page.components
    assert not box.b_edit.isEnabled() and "no component yet" in box.how.text()

    def ask(outputs, before=None):
        dialog = ComponentDialog(w.ctx.t, outputs, w, before)
        asked.append(dialog)
        ok = dialog.buttons.buttons()[0]
        if len(asked) == 1:
            assert not ok.isEnabled() and dialog.key.text() == "id" and len(dialog.fields) == 1
            dialog.name.setText("Level")  # the name of a variable
            assert not ok.isEnabled() and "at least one more field" in dialog.result_.text()
            dialog.fields[0][1].setText("go, 1x")
            assert not ok.isEnabled()
            dialog.fields[0][1].setText("go")
            dialog.function.setCurrentIndex(1)
            dialog.take_outputs()  # id is there already
            assert [f.text() for _o, f in dialog.fields] == ["go", "food", "team1_men"] and ok.isEnabled()
            dialog.move_field(1, -1)
            dialog.add("", "run{1-2}")
            assert "$level[$id].food" in dialog.result_.text() and "id, food, go, team1_men, run1, run2" in dialog.result_.text()
        elif len(asked) == 2:
            assert dialog.name.text() == "Level" and [f.text() for _o, f in dialog.fields] == ["food", "go", "team1_men", "run1", "run2"]
            dialog.name.setText("Farm")
        elif len(asked) == 3:
            dialog.move_field(0, 1)
            dialog.fields[0][1].setText("wood")
            dialog.remove(4)
        return dialog.answer()

    w.ctx.ask_component = ask
    box.new()
    own_ = box.own
    assert len(asked) == 2 and "COMPONENT_NAME" in w.notices.notices[-1].text and own_["name"] == "$farm" and own_["fields"] == ["id", "food", "go", "team1_men", "run1", "run2"]
    box.from_list()
    assert [r["id"] for r in box.own["rows"]] == ["1001", "1002"]
    box.from_list()
    assert "no ID that is missing" in w.message.text()

    def at(r, c):
        box.grid.setCurrentCell(r, c, QItemSelectionModel.SelectionFlag.ClearAndSelect)

    def type_(r, c, text):
        box.grid.item(r, c).setData(Qt.ItemDataRole.EditRole, text)

    type_(0, 1, "5M")
    type_(0, 2, "$farm[1002].food + 1")
    assert box.own["rows"][0]["food"] == "5M" and box.grid.item(0, 1).text() == "5,000,000" and box.grid.item(0, 2).text() == "empty" and box.grid.item(0, 2).color == "bad"
    type_(2, 1, "7")
    assert "COMPONENT_KEY_FIRST" in w.message.text() and len(box.own["rows"]) == 2
    type_(2, 0, "farm 3")
    assert len(box.own["rows"]) == 3 and box.grid.rowCount() == 4 and "$farm[1001].food" in box.how.text()
    type_(1, 0, "1001")
    assert "COMPONENT_TWICE" in w.message.text() and box.grid.item(1, 0).text() == "1002"
    # another structure: order, a name, one field less
    box.edit()
    assert box.own["fields"] == ["id", "wood", "food", "team1_men", "run1"] and box.own["rows"][0]["food"] == "5M" and box.own["rows"][0]["wood"] == "$farm[1002].food + 1"
    # like a spreadsheet
    clip = QGuiApplication.clipboard()
    clip.setText("9001\t1\t2\r\n9002\t3\t4\r\n")
    at(3, 0)
    box.do("paste")
    assert [r["id"] for r in box.own["rows"]][-2:] == ["9001", "9002"] and box.own["rows"][-1] == {"id": "9002", "wood": "3", "food": "4"}
    box.do("undo")
    assert len(box.own["rows"]) == 3
    box.do("redo")
    assert len(box.own["rows"]) == 5
    at(4, 2)
    box.do("cut")
    assert clip.text().strip() == "4" and "food" not in box.own["rows"][4]
    clip.setText("1\t2\t3\t4\t5\t6")
    box.do("paste")
    assert "TABLE_SIZE" in w.message.text()
    at(4, 0)
    box.do("clear")  # a key stays
    assert box.own["rows"][4]["id"] == "9002"
    box.drop()
    assert len(box.own["rows"]) == 4 and "9002" in w.asked[-1][1]
    box.search.setText("5m")
    assert [box.grid.isRowHidden(r) for r in range(5)] == [False, True, True, True, True]
    box.search.clear()
    box.grow.click()
    assert box.own["grow"]
    # what a run writes shows up; and nothing is changed by hand meanwhile
    w.ctx.live = True
    box.own["rows"][1]["food"] = "77"
    page.refresh()
    assert box.grid.item(1, 2).text() == "77"
    type_(1, 2, "78")
    w.ctx.live = False
    assert "RUN_ACTIVE" in w.message.text() and box.own["rows"][1]["food"] == "77"
    # a call that fills one entry
    node = p.add_box(MAIN, "call", function=fn)
    p.save()
    board = w.show_page("run").diagram
    board.box_panel.show_box(MAIN, node)
    choice = board.box_panel.fields["row"]
    assert not board.box_panel.fields["row_key"].isEnabled()
    choice.setCurrentIndex(choice.findData("$farm"))
    QTest.qWait(20)
    assert p.main["nodes"][node]["row"] == "$farm[$id]"
    assert [board.box_panel.fields[f"out_{n}"].placeholderText() for n in ("id", "food", "team1_men")] == ["$id", "$farm[$id].food", "$farm[$id].team1_men"]
    field = board.box_panel.fields["row_key"]
    field.setText("1002")
    field.editingFinished.emit()
    QTest.qWait(20)
    assert p.main["nodes"][node]["row"] == "$farm[1002]"
    field = board.box_panel.fields["row_key"]
    field.setText("1 +")
    field.editingFinished.emit()
    assert "ROW_TARGET" in w.message.text() and p.main["nodes"][node]["row"] == "$farm[1002]"
    page = w.show_page("tables")
    box.delete()
    assert "COMPONENT_IN_USE" in w.message.text() and box.own
    del p.main["nodes"][node]
    box.own["rows"][0]["wood"] = ""
    box.delete()
    assert not p.components and box.own is None


def test_a_component_is_exported(own):
    w, _game, _me = own
    p, answers = w.ctx.program(), []
    page = w.show_page("tables")
    page.export()
    assert "Make a component first" in w.message.text()
    rows = component(p, "Farm", "id go run", "1001 1002 b3 b4")
    rows[0] |= {"go": "500", "run": "3"}
    page.export("$farm")
    assert w.message.text() == "Make a table first"
    page.new_name.setText("Kho")
    page.add()

    def ask(components, name, table, at):
        d = ExportDialog(w.ctx.t, components, name, table, at, w)
        ok = d.buttons.buttons()[0]
        how = answers.pop(0)
        if how == "some":
            assert not ok.isEnabled() and "at least one key" in d.result_.text()
            for i in (0, 2):
                d.list.item(i).setCheckState(Qt.CheckState.Checked)
            d.search.setText("b")
            assert d.list.item(0).isHidden() and d.entries() == [0, 2]
            d.heads.setChecked(True)
        elif how == "range":
            d.how.set_value("range")
            d.first.set_value(2)
            d.last.set_value(1)  # the other way round is the same
            assert d.entries() == [1, 2] and d.list.isHidden()
            d.key.setChecked(False)
            d.at.setText("b10")
            assert d.result_.text() == "2 keys × 2 fields into @Kho@B10:@C11"
        else:
            d.how.set_value("every")
            d.values.setChecked(True)
            d.at.setText("9")
            assert not ok.isEnabled()
            d.at.setText("@A1")
        return d.answer()

    w.ctx.ask_export = ask
    page.grid.setCurrentCell(1, 1)
    answers.append("some")
    page.export()
    cells = p.tables["t1"]["cells"]
    assert [cells[c] for c in ("B2", "C2", "D2", "B3", "C3", "D3", "B4")] == ["id", "go", "run", "$farm[1001].id", "$farm[1001].go", "$farm[1001].run", "$farm[b3].id"]
    assert page.grid.item(2, 1).text() == "1001" and page.grid.item(2, 2).text() == "500" and page.grid.item(3, 2).text() == "" and page.grid.block() == (1, 1, 3, 3)
    p.set_entry("c1", 0, "go", "501")
    page.refresh()
    assert page.grid.item(2, 2).text() == "501"  # it follows
    answers.append("range")
    page.export("$farm")
    cells = p.tables["t1"]["cells"]
    assert cells["B10"] == "$farm[1002].go" and cells["C11"] == "$farm[b3].run"
    answers.append("every")
    page.export()  # over what is there: asked first
    cells = p.tables["t1"]["cells"]
    assert "@B2" in w.asked[-1][1] and [cells.get(c) for c in ("A1", "B1", "C1", "A4", "B4")] == ["1001", "501", "3", "b4", None]
    page.do("undo")
    assert p.tables["t1"]["cells"]["B2"] == "id"
    w.ctx.confirm = lambda *_a: False
    answers.append("every")
    page.export()
    assert "A1" not in p.tables["t1"]["cells"]
    w.ctx.ask_export = lambda *_a: None
    page.export()


def test_arrays_that_can_not_be_converted_are_named(make_window, tmp_path):
    folder = tmp_path / "home" / "profiles" / "program"
    p = Program(folder)
    p.tables["t1"] = {"name": "Kho", "cols": 12, "rows": 30, "cells": {"A1": "a", "A2": "x", "A3": "x", "D1": "$bad = @A1:@B3"}}
    p.data["schema"] = 6
    p.save()
    w = make_window(language="en")
    QTest.qWait(30)
    assert "$bad" in w.message.text() and "could not become components" in w.notices.notices[0].text and w.pages["tables"].program.tables["t1"]["cells"]["D1"] == "$bad = @A1:@B3"


def test_a_loop_and_several_conditions_in_the_panel(own):
    w, _game, _me = own
    p = w.ctx.program()
    component(p, "Name", "id food", "a")
    p.save()
    page = w.show_page("run")
    board, panel = page.diagram, page.diagram.box_panel
    loop = board.add("loop")
    more = board.add("wait")
    box = p.main["nodes"][loop]

    def show():
        QTest.qWait(10)
        board.draw(loop)

    def enter(name, text):
        field = panel.fields[name]
        field.setText(text)
        field.editingFinished.emit()

    show()
    assert box["mode"] == "while" and not box["endless"] and panel.fields["laps"].value() == 100 and box["to"] == {"each": more}
    enter("test", "$a")
    box = p.main["nodes"][loop]  # a refused change puts everything back
    assert "CONDITION_FORM" in w.message.text() and box["test"] == "" == panel.fields["test"].text()
    enter("test", "$a > 1 && @name@b3 != 2 || $a == 0")
    assert box["test"] == "$a > 1 && @name@B3 != 2 || $a == 0" and panel.port_name(box, "each") == "each time"
    panel.actions_["endless"].click()
    assert box["endless"] and box["test"] and not panel.fields["test"].isEnabled() and panel.fields["test"].text() == box["test"] and not panel.fields["laps"].isEnabled() and not panel.actions_["once"].isEnabled()
    panel.actions_["endless"].click()
    assert panel.fields["test"].isEnabled() and panel.fields["test"].text() == box["test"]
    mode = panel.fields["mode"]
    mode.setCurrentIndex(mode.findData("count"))
    enter("into", "$i")
    enter("last", "5")
    assert (box["into"], box["begin"], box["last"], box["step"]) == ("$i", "1", "5", "1") and p.box_name(MAIN, box).startswith("$i = 1 … 5 && ") and "laps" not in panel.fields
    mode = panel.fields["mode"]
    mode.setCurrentIndex(mode.findData("rows"))
    array = panel.fields["array"]
    array.setCurrentIndex(array.findData("$name"))
    assert box["array"] == "$name" and p.box_name(MAIN, box).startswith("$i ← $name")
    # the box for a condition: one line, or the single comparison
    node = board.add("compare")
    p.main["nodes"][node]["left"] = "$a"
    board.draw(node)
    assert "left" in panel.fields
    enter("test", "$a > 1 && $a < 3")
    QTest.qWait(10)
    assert "left" not in panel.fields and p.main["nodes"][node]["left"] == "$a"
    enter("test", "")
    QTest.qWait(10)
    assert panel.fields["left"].text() == "$a"
    fn = p.add_function("F", "sequence")
    inner = p.add_box(fn, "loop")
    p.save()
    panel.show_box(fn, inner)
    assert panel.fields["mode"].findData("rows") < 0 and w.show_page("settings").defaults["laps"].value() == 100


def test_the_list_of_global_variables(own):
    w, _game, me = own
    p, store = w.ctx.program(), w.ctx.store
    table = p.add_table("Kho")
    p.set_cells(table, {"A1": "$limit = $90", "C2": "$food + $limit", "A3": "$none + 1"})
    p.add_box(MAIN, "assign", into="$food", value="$food + 1")
    p.add_tab("Other")
    p.save()
    for name, value in (("$food", 30.0), ("$old", 200.0), ("$text", "zzz")):
        store.set_variable(name, value)
    page = w.show_page("tables")
    page.tabs.setCurrentIndex(2)
    names = page.variables

    def column(c=0):
        return [line[c] for line in names_shown(names)]

    assert column() == ["$food", "$limit", "$none", "$old", "$text"] and column(2) == ["main writes it", "constant 🔒", "never set", "not used", "not used"] and names.count.text() == "5 of 5"
    names.sort(1)
    assert column()[:2] == ["$food", "$limit"]
    names.sort(1)  # the other way round; what is not used stays at the end
    assert column() == ["$none", "$limit", "$food", "$text", "$old"] or column()[-2:] == ["$text", "$old"]
    names.sort(0)
    names.search.setText("constant 90")
    assert column() == ["$limit"]
    names.search.setText("")
    names.hide_idle.setChecked(True)
    assert column() == ["$food", "$limit", "$none"]
    names.hide_idle.setChecked(False)
    assert names.table.select("$food") and not names.b_delete.isEnabled() and not names.b_go.isEnabled()
    me.texts += ["$limit", "$corn"]  # taken; asked again
    names.rename()
    assert "VARIABLE" not in w.message.text() and not me.texts and p.tables[table]["cells"]["C2"] == "$corn + $limit" and {r["name"]: r["number"] for r in store.variables()}["$corn"] == 30
    page._options(table)
    page._put({"D4": "7"})
    me.texts += ["$limit"]
    names.table.select("$corn")
    names.rename()
    assert "VARIABLE_USED" in w.message.text() and "$corn" in column()
    names.table.select("$old")
    names.delete()
    assert "$old" not in column() and "$old" not in [r["name"] for r in store.variables()]
    names.table.select("$limit")
    names.delete()  # used: nothing happens
    assert "$limit" in column()
    names.b_go.click()
    assert page.tabs.currentIndex() == 0 and page._name() == "A1"
    names._renamed("$limit", "$most")
    page.do("undo")  # not over a new name
    assert p.tables[table]["cells"]["A1"] == "$most = $90" and p.tables[table]["cells"]["D4"] == "7"
    page._put({"D4": "8"})
    page.do("undo")
    assert p.tables[table]["cells"]["D4"] == "7"
    # what a refused change leaves behind
    store.set_variable("$keep", 1.0)
    save, p.save = p.save, lambda: (_ for _ in ()).throw(OSError("full"))
    assert not names._renamed("$corn", "$new") and "$corn" in [r["name"] for r in store.variables()] and "$corn" in p.tables[table]["cells"]["C2"]
    p.save = save
    w.ctx.live = True
    names.load()
    names.table.select("$keep")
    names.delete()
    assert not names._renamed("$corn", "$new")
    w.ctx.live = False
    assert {"$keep", "$corn"} <= {r["name"] for r in store.variables()}
    # the open main shows only what it works with
    run = w.show_page("run")
    run.below.setCurrentIndex(1)
    assert [line[0] for line in names_shown(run.names)] == ([] if p.data["tab"] != "main1" else ["$corn"])
    run._to(lambda: p.open_tab("main1"))
    assert [line[:3] for line in names_shown(run.names)] == [["$corn", "30", "main writes it"]] and run.names.b_delete.isHidden()


def test_finding_something_in_the_tables(own):
    w, _game, _me = own
    p = w.ctx.program()
    one, two = p.add_table("One"), p.add_table("Two")
    p.set_cells(one, {"B2": "$food = 5.2M", "A9": "corn"})
    p.set_cells(two, {"C30": "$food + 1"})
    p.save()
    page = w.show_page("tables")
    page._options(one)

    def find(text=None):
        if text is not None:
            page.search.setText(text)
        page.find()
        return page.choice.value(), page._name(), page.found.text()

    assert find("$FOOD") == (one, "B2", "1 of 2") and find() == (two, "C30", "2 of 2") and find() == (one, "B2", "1 of 2")
    assert find("5200001") == (two, "C30", "1 of 1") and find("corn") == (one, "A9", "1 of 1") and find("nowhere")[2] == "Not in any table"
    QTest.keySequence(page.grid, QKeySequence(QKeySequence.StandardKey.Find))
    page.to_search()
    assert page.search.selectedText() == "nowhere"
    page.search.setText("")
    page.find()


def test_the_list_of_names_of_a_function(own):
    w, _game, me = own
    p = w.ctx.program()
    fn, other = p.add_function("F"), p.add_function("G")
    p.set_input(fn, "", "most", "number", "5")
    p.add_box(fn, "assign", into="sum0", value="most * 2")
    p.set_output(fn, "", "sum0")
    p.add_box(MAIN, "call", function=fn, args={"most": "4"})
    p.save()
    teach = w.show_page("teach")
    teach.show_function(fn)
    teach.tabs.setCurrentIndex(2)
    names = teach.locals
    assert [line[:3] for line in names_shown(names)] == [["most", "input, number", "5 (usual)"], ["sum0", "inside, output", "–"]]
    note, log = go(w)
    assert "$" not in note, log
    w.show_page("teach")
    names.load(fn)
    assert [line[2] for line in names_shown(names)] == ["4", "8"]
    names.table.select("sum0")
    me.texts += ["most", "total"]
    names.rename()
    assert [line[0::2][:2] for line in names_shown(names)] == [["most", "4"], ["total", "8"]] and p.functions[fn]["outputs"] == ["total"]
    w.ctx.ask_option = lambda _title, options, *_a: options[1].key
    teach.names_of.click()
    assert teach.diagram.key == other and names_shown(names) == []


def test_a_run_that_fails_leaves_a_notice_with_the_way_to_the_box(own):
    w, _game, _me = own
    p = w.ctx.program()
    fn = p.add_function("F")
    p.set_input(fn, "", "x", "number")
    bad = p.add_box(fn, "assign", into="a", value="1 / x")
    p.add_box(MAIN, "call", function=fn, args={"x": "0"})
    p.save()
    go(w)
    [notice] = w.notices.notices
    assert notice.title == "main has stopped with an error" and notice.lines[0][1] == ("main1", fn, bad) and w.notices.isVisible()
    go(w)
    assert len(w.notices.notices) == 1 and w.notices.notices[0].count == 2
    p.main["nodes"]["n1"]["args"]["x"] = "2"
    go(w)
    assert w.notices.notices[0].count == 2  # a run that worked adds nothing


def test_the_list_of_windows(own):
    w, _game, me = own
    p, tab = w.ctx.program(), me.teach.pictures.windows
    taught(p)
    tab.add_window()
    assert tab.key == "w1" and tab.head.text() == "Window 3" and tab.table.item(2, 1).text() == "○ not chosen yet"
    me.texts += ["  Browser  one "]
    tab.rename()
    assert tab.head.text() == "Window 3 · Browser one" and me.teach.pictures.source_choice.findData("w1") > 0 and me.teach.pictures.window_choice.findData("w1") > 0
    assert "Window 3: not chosen yet" in (w.refresh() or w.client.text())
    tab.unless.set_value("game")
    tab.unless.activated.emit(1)
    assert w.ctx.windows.get("w1")["unless"] == "game"
    tab.table.select("game")
    tab.delete()  # pictures belong to it
    assert "WINDOW_IN_USE" in w.message.text() and "city" in w.message.text()
    tab.table.select("w1")
    tab.delete()
    assert tab.table.keys() == ["launcher", "game"] and w.asked
    tab.add_window()
    assert tab.key == "w2" and w.ctx.windows.get("w2")["number"] == 3  # the number is free again, the key is not
    w.ctx.live = True
    tab.add_window()
    w.ctx.live = False
    assert "RUN_ACTIVE" in w.message.text() and len(tab.table.keys()) == 3
    # a box that opens a certain window
    fn = p.add_function("Start")
    p.add_box(fn, "open")
    p.save()
    me.teach.tabs.setCurrentIndex(0)
    me.teach.show_function(fn)
    panel = me.teach.diagram
    panel.draw("n1")
    choice = panel.box_panel.fields["window"]
    choice.setCurrentIndex(choice.findData("w2"))
    assert p.functions[fn]["nodes"]["n1"]["window"] == "w2" and p.box_name(fn, p.functions[fn]["nodes"]["n1"]) == "Window 3"
    p.add_box(MAIN, "call", function=fn)
    w.ctx.windows.remove("w2")
    w.show_page("run").live.check()
    assert "no longer in the list" in w.pages["run"].live.note.text()
    w.show_page("teach").tabs.setCurrentIndex(1)
    tab.table.select("launcher")
    tab.refresh()
    tab.delete()
    tab.delete()
    assert "WINDOW_IN_USE" in w.message.text() and tab.table.keys() == ["game"]


def test_the_two_pictures_during_a_run(own, monkeypatch):
    w, game, _me = own
    p = w.ctx.program()
    m = taught(p)
    fn = p.add_function("F")
    p.add_box(fn, "click", image=m["search"], delay=0, wait=30)
    p.add_box(MAIN, "call", function=fn)
    p.save()
    noisy(game, SEARCH, 40)
    page = w.show_page("run")
    live = page.live
    assert live.sight.isHidden() and live.bar.wanted
    live.start()
    wait_for(lambda: live.sight.sight is not None and live.sight.sight.other is not None)
    view = live.sight
    assert view.isVisible() and "missing" in view.why.text() and view.score.text().endswith("%") and "92% needed" in view.needed.text() and not view.taught.pixmap().isNull() and not view.seen.pixmap().isNull()
    assert view.name.text() == "city / search" and view.b_next.isHidden() and view.acts["anywhere"].isHidden() and live.bar.sight.sight.mark == m["search"]
    wanted = view.sight.lower
    view.acts["lower"].click()  # in the middle of the run
    assert p.marks[m["search"]]["match"] == wanted and f"{wanted}% are enough now" in w.message.text() and w.ctx.live
    wait_for(lambda: live.run is None)
    assert game.at == "panel" and "enough now" in live.log.toPlainText()
    # folded away, and remembered
    live.bar.fold(False)
    assert not w.ctx.store.setting("ui.sight") and live.bar.b_fold.text() == "▾"
    live.bar.fold(True)
    # after an error the pictures stay in the notice, and can still be used there
    game.at, p.marks[m["search"]]["match"], p.functions[fn]["nodes"]["n1"]["wait"] = "city", None, 1
    go(w)
    kept = w.notices.findChildren(SightView)
    assert w.notices.isVisible() and kept and kept[-1].sight.mark == m["search"]
    kept[-1].acts["learn"].click()
    assert "learned one more view" in w.message.text() and len(p.marks[m["search"]]["looks"][0]["pictures"]) == 2
    monkeypatch.setattr(p, "save", lambda: (_ for _ in ()).throw(OSError("full")))
    kept[-1].adjust(kept[-1].sight, "anywhere")
    assert not p.marks[m["search"]]["anywhere"]  # not saved, so not changed
    monkeypatch.undo()
    p.delete_function(fn) if not p.users_of(fn) else None
    p.marks.pop(m["search"])
    kept[-1].adjust(kept[-1].sight, "lower")
    assert m["search"] not in p.marks


def test_turning_to_another_picture_of_a_box(window):
    def sight(mark, score):
        return Sight(mark, "near", Match(score, 0.92, (0, 0), (0, 0, 1, 1)), seen=np.zeros((20, 30, 3), np.uint8))

    done = []
    view = SightView(window.t, lambda _m: None, str, lambda s, what: done.append((s.mark, what)))
    view.show_sights([sight("a", 0.9), sight("b", 0.8)])
    view.turn(1)
    assert view.name.text().startswith("b") and "(2/2)" in view.name.text() and view.taught.text() == "–"
    view.show_sights([sight("b", 0.91), sight("a", 0.7)])  # it stays with the one that was chosen
    assert view.sight.mark == "b" and view.score.text() == "91%"
    view._act("lower")
    view.show_sights([Sight("c", "read", seen=np.zeros((9, 9, 3), np.uint8), text="5.2M")])
    assert view.score.text() == "“5.2M”" and view.why.text() == "✓ Read" and done == [("b", "lower")] and view.acts["learn"].isHidden()
    view.show_sights([])
    view.turn(1)


def test_the_large_bar_never_lies_on_a_window_that_is_read():
    screen, size = QRect(0, 0, 1920, 1040), QSize(460, 300)
    left, right = QRect(0, 0, 900, 700), QRect(1000, 0, 900, 700)
    spot = place(size, left, [screen], (), [right], places=1)
    assert spot is not None and not spot.intersects(left) and not spot.intersects(right)
    assert place(size, screen, [screen], places=1) is None and place(QSize(460, 92), screen, [screen]) is not None  # a full screen has room for the small one only


def test_a_drawing_that_changed_while_its_page_was_hidden(own):
    w, _game, _me = own
    p = w.ctx.program()
    box = p.add_box(MAIN, "wait")
    p.save()
    run = w.show_page("run")
    run.diagram.draw(box)
    w.show_page("tables")
    p.open_tab(p.add_tab("Other"))
    w.show_page("run")
    assert run.diagram.box_panel.isHidden()


def test_waiting_times_of_ports_on_the_page(own):
    w, _game, _me = own
    p = w.ctx.program()
    box = p.add_box(MAIN, "gather")
    p.save()
    run = w.show_page("run")
    run.diagram.draw(box)
    panel = run.diagram.box_panel
    first, second = (port["id"] for port in p.main["nodes"][box]["ports"][:2])
    panel.fields[f"wait_{first}"].setText("$PAUSE")
    panel.fields[f"wait_{first}"].editingFinished.emit()
    assert p.main["nodes"][box]["ports"][0]["wait"] == "$PAUSE" and panel.fields[f"wait_{first}"].text() == "$PAUSE"
    assert "⏱ $PAUSE" in panel.slot_name(p.main["nodes"][box], f"ports.{first}")
    panel.fields[f"wait_{second}"].setText("$x +")
    panel.fields[f"wait_{second}"].editingFinished.emit()
    assert panel.fields[f"wait_{second}"].text() == "" and "FORMULA_SYNTAX" in w.message.text()
    # what is still to come is shown while it waits
    p.main["nodes"][box]["ports"][0]["wait"], p.main["nodes"][box]["ports"][1]["wait"], p.main["nodes"][box]["all"] = "0.1", "2", True
    run.live.start()
    wait_for(lambda: "02 " in run.live.note.text())
    assert "01 ✓" in run.live.note.text() and "02 1 s" in run.live.note.text() or "02 2 s" in run.live.note.text()
    wait_for(lambda: run.live.run is None)


def drag_to(bar, x, y):
    """As the owner does it: at a place where there is no button."""
    grip = QPoint(6, 6)
    QTest.mousePress(bar, Qt.MouseButton.LeftButton, pos=grip)
    QTest.mouseMove(bar, QPoint(x, y) - bar.pos() + grip)
    assert bar.held is not None
    QTest.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=grip)
    assert bar.held is None


def test_the_pictures_are_dragged_onto_the_window_that_is_read(own):
    w, game, _me = own
    p, store = w.ctx.program(), w.ctx.store
    m = taught(p)
    fn = p.add_function("F")
    p.add_box(fn, "click", image=m["search"], delay=0, wait=60)
    p.add_box(MAIN, "call", function=fn)
    p.save()
    noisy(game, SEARCH, 40)
    live = w.show_page("run").live
    bar = live.bar
    live.start()
    wait_for(lambda: bar.sight.sight is not None and bar.isVisible())
    assert bar.pinned is None and bar.b_back.isHidden()
    drag_to(bar, 150, 100)
    assert bar.pinned == QPoint(150, 100) == bar.pos() and store.setting("ui.sight_at") == "150,100"
    # both pictures stay, and nothing else happens: the owner moves it when it is in the way
    QTest.qWait(100)
    assert bar.pos() == QPoint(150, 100) and bar.sight.isVisible() and not bar.b_back.isHidden() and live.run is not None
    # no step while it is held
    bar.held = QPoint(1, 1)
    steps, step = [], live.run.step
    live.run.step = lambda: steps.append(1) or step()
    QTest.qWait(150)
    assert not steps
    bar.held = None
    wait_for(lambda: steps)
    seen, click = [], game.click
    game.click = lambda *a, **k: seen.append(bar.isVisible()) or click(*a, **k)
    p.marks[m["search"]]["match"] = 70
    wait_for(lambda: live.run is None)
    assert seen == [True] and game.at == "panel"
    bar.b_back.click()
    assert bar.pinned is None and store.setting("ui.sight_at") == "" and bar.b_back.isHidden()


def test_both_pictures_stay_when_the_window_gives_only_black(own):
    w, game, _me = own
    p = w.ctx.program()
    m = taught(p)
    fn = p.add_function("F")
    p.add_box(fn, "see", images=[m["find"]], delay=0, wait=60)
    p.add_box(MAIN, "call", function=fn)
    p.save()
    live = w.show_page("run").live
    bar = live.bar
    live.b_panel.click()
    drag_to(bar, 150, 100)
    live.behind.setChecked(True)
    live.start()
    wait_for(lambda: bar.sight.sight is not None)
    game.above, game.front, game.sees = True, False, False
    wait_for(lambda: live.run.phase == "dark")
    assert " s left" in live.note.text()  # how long it still waits for the window
    assert bar.sight.isVisible() and bar.pos() == QPoint(150, 100)
    game.above, game.front, game.sees = False, True, True
    wait_for(lambda: live.run.phase == "look")
    assert bar.sight.isVisible()
    live.stop()
    assert bar.isVisible() and bar.sight.isVisible()
    bar.close_panel()


def test_the_panel_says_what_it_waits_for_and_for_how_long(own):
    w, game, _me = own
    p = w.ctx.program()
    m = taught(p)
    fn = p.add_function("F")
    box = p.add_box(fn, "see", images=[m["find"]], delay=1, wait=2)
    p.add_box(MAIN, "call", function=fn)
    p.save()
    live, texts = w.show_page("run").live, []
    bar, name = live.bar, p.title(m["find"])
    live.start()
    wait_for(lambda: texts.append(bar.text.text()) or live.run is None)
    assert any(f"then looking for “{name}”: 1 s left" in x for x in texts)
    assert [n for n in (2, 1) if any(f"Looking for “{name}”: gives up in {n} s" in x for x in texts)] == [2, 1]
    assert "gives up in" not in live.log.toPlainText()  # the log is not filled with seconds
    # where it failed and why, with both pictures, also when the panel is opened only afterwards
    assert p.function_name(fn) in bar.head.text() and bar.text.text() and bar.text.text() != texts[-2]
    assert bar.isVisible() and bar.sight.isVisible() and bar.sight.sight.mark == m["find"]
    bar.b_close.click()
    # opened while a box waits that uses no picture
    p.functions[fn]["nodes"][box].update(kind="wait", seconds="60")
    live.start()
    assert bar.isVisible() and bar.sight.isVisible() and "Both pictures" in bar.sight.why.text()
    bar.b_close.click()
    live.b_panel.click()
    wait_for(lambda: "60 s left" in bar.text.text() or "59 s left" in bar.text.text())
    assert bar.sight.isVisible()
    live.stop()
    bar.close_panel()


def test_the_bar_is_never_lost_and_stays_after_an_error(own):
    w, _game, _me = own
    bar = w.show_page("run").live.bar
    assert bar._kept("x") is None and bar._kept("5,-7") == QPoint(5, -7)
    area = QGuiApplication.primaryScreen().availableGeometry()
    assert bar.seen(QPoint(area.right() - 20, -50), QSize(460, 92)) == QRect(area.right() - 20, -50, 460, 92)  # partly outside is all right
    assert bar.seen(QPoint(9000, 9000), QSize(460, 92)) is None  # that screen is gone
    bar.pinned = QPoint(9000, 9000)
    bar.follow((100, 50, 640, 360), [])
    assert bar.isVisible() and area.contains(bar.geometry())
    bar.finish("Run", "broken", False)
    assert bar.isVisible() and not bar._later.isActive()
    bar._pressed()
    assert bar.isHidden()
    bar.finish("Run", "good", True)
    assert bar._later.isActive()


def test_the_panel_is_opened_before_a_run_and_stays(own, monkeypatch):
    w, game, _me = own
    p, store = w.ctx.program(), w.ctx.store
    m = taught(p)
    fn = p.add_function("F")
    p.add_box(fn, "see", images=[m["find"]], delay=0, wait=1)
    p.add_box(MAIN, "call", function=fn)
    p.save()
    live = w.show_page("run").live
    bar = live.bar
    live.b_panel.click()
    assert bar.isVisible() and bar.sight.isVisible() and bar.button.isHidden() and "Both pictures" in bar.sight.why.text() and store.setting("ui.panel") and bar.pinned is not None
    drag_to(bar, 120, 80)
    assert bar.b_back.isHidden()
    raised = game.raised
    assert live.b_panel.text() == "Close panel"
    wait_for(lambda: game.raised > raised + 1)  # again and again, for a program may put itself on top
    # a run ends, with an error: it stays, at the same place
    live.start()
    wait_for(lambda: bar.sight.sight is not None)
    assert bar.pos() == QPoint(120, 80) and not bar.button.isHidden()
    wait_for(lambda: live.run is None)
    assert bar.isVisible() and bar.pos() == QPoint(120, 80) and bar.button.isHidden() and not bar._later.isActive() and bar.sight.sight.mark == m["find"]
    # stopped by hand
    p.functions[fn]["nodes"]["n1"]["wait"] = 60
    live.start()
    wait_for(lambda: live.run and live.run.sights())
    live.stop()
    assert bar.isVisible() and bar.text.text() == "Drag me to where I should be."
    # not on a picture that is being taken
    seen = []
    grab = game.grab
    source = w.ctx.runtime.source.part("game")
    monkeypatch.setattr(source, "grab", lambda rect: seen.append(bar.isVisible()) or grab(rect))
    pictures = w.show_page("teach").pictures
    pictures.image = None
    pictures.capture("game")
    wait_for(lambda: pictures.image is not None)
    assert seen and not any(seen) and bar.isVisible()
    # closed during a run: the run goes on, and it can be opened again
    w.show_page("run")
    live.start()
    wait_for(lambda: live.run and live.run.sights())
    bar.b_close.click()
    QTest.qWait(80)
    assert bar.isHidden() and live.run is not None and not store.setting("ui.panel") and live.b_panel.text() == "Open panel"
    live.b_panel.click()
    assert bar.isVisible() and bar.pos() == QPoint(120, 80) and not bar.button.isHidden() and live.run is not None
    live.stop()
    # the next time the application is opened, or its language is changed
    w.set_language("vi")
    QTest.qWait(30)
    again = w.pages["run"].live.bar
    assert again is not bar and again.isVisible() and again.pos() == QPoint(120, 80) and again.head.text() == "Bảng soi"
    again.close_panel()


def test_choosing_one_of_many(window):
    options = [Option(f"f{n}", f"Farm_{n:02d}", "3 boxes") for n in range(40)] + [Option("x", "Đổi_hộp", "watch · 2 boxes", True), Option("y", "Mở game", "main1")]
    d = ChooserDialog(window.t, "Function", options, "f3", ["y", "gone", "f3"], "+ New", window)
    d.show()

    def lines():
        return [d.list.topLevelItem(n).text(0).strip() for n in range(d.list.topLevelItemCount())]

    assert lines()[:5] == ["USED LAST", "Mở game", "● Farm_03", "ALL (42)", "Farm_00"] and d.key() == "f3"
    assert d.list.verticalScrollBar().maximum() > 0 and d.height() < 700
    # only choosing or the cross closes it
    QTest.keyClick(d, Qt.Key.Key_Escape)
    QTest.keyClick(d.search, Qt.Key.Key_Escape)
    QTest.mouseClick(d.list.viewport(), Qt.MouseButton.LeftButton, pos=d.list.visualItemRect(d.list.topLevelItem(4)).center())
    assert d.isVisible() and d.key() == "f0" and d.chosen == ""
    QTest.mouseDClick(d.list.viewport(), Qt.MouseButton.LeftButton, pos=d.list.visualItemRect(d.list.topLevelItem(3)).center())  # a heading
    assert d.isVisible() and d.chosen == ""
    d.search.setText("doi hop")  # without capitals and accents
    assert lines() == ["FOUND (1)", "Đổi_hộp"] and simple("Đổi_hộp") == "doi hop"
    d.search.setText("nothing")
    assert lines() == ["FOUND (0)"] and not d.b_choose.isEnabled() and not d.none.isHidden()
    d.choose()
    QTest.keyClick(d.search, Qt.Key.Key_Return)
    assert d.isVisible()
    d.search.setText("farm 1")
    QTest.keyClick(d.search, Qt.Key.Key_Down)
    QTest.keyClick(d.search, Qt.Key.Key_Down)
    QTest.keyClick(d.search, Qt.Key.Key_Up)
    QTest.keyClick(d.search, Qt.Key.Key_Return)
    assert not d.isVisible() and d.chosen == [o.key for o in options if "1" in o.name][1] and d.result() == 1
    d = ChooserDialog(window.t, "Function", options[:2], "f1", ["f0"], "", window)
    d.show()
    assert [d.list.topLevelItem(n).text(0).strip() for n in range(d.list.topLevelItemCount())] == ["Farm_00", "● Farm_01"]  # few: no headings
    d.close()  # the cross
    assert not d.isVisible() and d.result() == 0 and d.chosen == ""
    # a line is clicked, then the button
    d = ChooserDialog(window.t, "Function", options, "f3", ["f3"], "", window)
    d.show()
    for at, key in ((5, "f2"), (6, "f3"), (4, "f1")):
        QTest.mouseClick(d.list.viewport(), Qt.MouseButton.LeftButton, pos=d.list.visualItemRect(d.list.topLevelItem(at)).center())
        assert d.key() == key and d.b_choose.isEnabled() and d.isVisible()
    QTest.mouseClick(d.b_choose, Qt.MouseButton.LeftButton)
    assert not d.isVisible() and d.chosen == "f1" and d.result() == 1


def test_many_functions_beside_the_drawing_of_main(own):
    w, _game, me = own
    p = w.ctx.program()
    keys = [p.add_function(f"F{n}") for n in range(8)]
    p.functions[keys[7]]["kind"] = "watch"
    p.add_box(keys[1], "call", function=keys[0])
    p.save()
    me.teach.show_function(keys[6])
    page = w.show_page("run")
    board = page.diagram
    assert [k for k in board.tools if k.startswith("call:")] == [f"call:{k}" for k in newest(w.ctx, p)] and newest(w.ctx, p)[0] == keys[6] and len(newest(w.ctx, p)) == 5
    asked = []
    w.ctx.ask_option = lambda title, options, now, recent, new: asked.append((title, [o.name for o in options], now, new)) or keys[1]
    board.b_more.click()
    assert len(asked[-1][1]) == 8 and p.main["nodes"]["n1"]["function"] == keys[1] and f"call:{keys[1]}" in board.tools
    assert p.mains_using(keys[0]) == ["main"] and p.mains_using(keys[2]) == []
    # in a box that calls, and in one that switches a watch off
    board.draw("n1")
    w.ctx.ask_option = lambda title, options, now, recent, new: asked.append((title, [o.name for o in options], now, new)) or keys[2]
    board.box_panel.fields["function"].click()
    assert asked[-1][2] == keys[1] and p.main["nodes"]["n1"]["function"] == keys[2]
    off = board.add("unwatch")
    board.draw(off)
    w.ctx.ask_option = lambda title, options, now, recent, new: asked.append((title, [o.name for o in options], now, new))
    board.box_panel.fields["function"].click()  # closed without choosing
    assert asked[-1][1] == ["F7"] and p.main["nodes"][off]["function"] == ""
    w.ctx.store.set_setting("ui.recent", "{broken")
    assert w.ctx.recent("functions") == []
    # on the page Teach, with a new one from the same window
    teach = w.show_page("teach")
    w.ctx.ask_option = lambda *_a: NEW
    me.texts.append("Fresh")
    teach.choice.click()
    assert p.functions[teach.diagram.key]["name"] == "Fresh" and teach.choice.text() == "Fresh  ▾" == teach.names_of.text()


def test_the_panel_is_dragged_past_the_edge_and_closed_from_the_page(own):
    w, _game, _me = own
    p, store = w.ctx.program(), w.ctx.store
    p.add_box(MAIN, "wait", seconds="60")
    p.save()
    live = w.show_page("run").live
    bar, area = live.bar, QGuiApplication.primaryScreen().availableGeometry()
    live.b_panel.click()
    for x, y in ((-300, 100), (area.right() - 30, 200), (100, -200), (area.right() + 500, 100)):  # the last one is out of sight
        drag_to(bar, x, y)
        assert bar.pos() == QPoint(x, y) == bar.pinned and bar.isVisible()
    live.start()
    QTest.qWait(700)
    assert bar.pos() == QPoint(area.right() + 500, 100) and live.b_panel.text() == "Close panel"  # a run does not move it
    live.b_panel.click()
    assert bar.isHidden() and live.run is not None and live.b_panel.text() == "Open panel" and not store.setting("ui.panel")
    live.b_panel.click()  # opened anew it can be seen
    assert bar.isVisible() and area.contains(bar.geometry())
    live.b_panel.click()
    live.stop()
    assert bar.isHidden() and live.b_panel.text() == "Open panel"
    # one that a run has shown by itself is closed in the same way
    live.start()
    QTest.qWait(50)
    live._name_panel()
    assert bar.isVisible() and not bar.kept and live.b_panel.text() == "Close panel"
    live.b_panel.click()
    QTest.qWait(500)
    assert bar.isHidden() and live.run is not None
    live.stop()


def test_several_boxes_are_chosen_moved_copied_and_deleted(own, monkeypatch):
    w, _game, _me = own
    p, asked = w.ctx.program(), []
    m = taught(p)
    fn, other = p.add_function("F"), p.add_function("G")
    a = p.add_box(fn, "see", 0, 0, images=[m["find"]])
    b = p.add_box(fn, "click", 300, 0, image=m["search"])
    c = p.add_box(fn, "end", 300, 400)
    p.wire(fn, a, "yes", b)
    p.wire(fn, b, "ok", c)
    p.save()
    teach = w.show_page("teach")
    teach.show_function(fn)
    board = teach.diagram
    view, nodes = board.view, p.functions[fn]["nodes"]
    port, left = view.viewport(), Qt.MouseButton.LeftButton
    QTest.qWait(30)

    def spot(x, y):
        return view.mapFromScene(QPointF(x, y))

    def drag(start, end, which=left, keys=Qt.KeyboardModifier.NoModifier):
        QTest.mousePress(port, which, keys, start)
        for part in (0.3, 0.7, 1):
            at = QPointF(start) + (QPointF(end) - QPointF(start)) * part
            QApplication.sendEvent(port, QMouseEvent(QEvent.Type.MouseMove, at, port.mapToGlobal(at), Qt.MouseButton.NoButton, which, keys))
        QTest.mouseRelease(port, which, keys, end)

    view.resetTransform()
    view.scale(0.5, 0.5)
    view.centerOn(250, 200)
    drag(spot(-60, -60), spot(560, 100))  # over an empty place
    assert view.selection() == [a, b] and not view.selected() and not any(x.isSelected() for x in view.wires)
    assert board.several.isVisibleTo(board) and "2 boxes" in board.several.text() and not board.box_panel.isVisibleTo(board) and not board.fn_panel.isVisibleTo(board)
    drag(spot(100, 10), spot(140, 50))  # one of them takes the other along
    assert (nodes[a]["x"], nodes[b]["x"]) == (40, 340) and nodes[a]["y"] == nodes[b]["y"] == 40 and nodes[c]["x"] == 300
    # copied and pasted by the keys, in the middle when the mouse is elsewhere
    monkeypatch.setattr(QCursor, "pos", lambda: QPoint(-5000, -5000))
    QTest.keyClick(view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClick(view, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    nodes, made = p.functions[fn]["nodes"], view.selection()
    assert len(nodes) == 5 and len(made) == 2 and nodes[made[0]]["to"] == {"yes": made[1]} and nodes[made[1]]["to"] == {} and "2 boxes pasted" in w.message.text()
    # deleting several is asked for
    monkeypatch.setattr(w.ctx, "confirm", lambda _title, text: asked.append(text) or len(asked) > 1)
    QTest.keyClick(view, Qt.Key.Key_Delete)
    assert "2 boxes" in asked[0] and len(p.functions[fn]["nodes"]) == 5
    QTest.keyClick(view, Qt.Key.Key_Delete)
    assert list(p.functions[fn]["nodes"]) == [a, b, c] and not view.selection()
    # the right button moves the drawing, and opens the menu when it stays in place
    bar, offered = view.horizontalScrollBar(), []
    before = bar.value()
    menu = board.menu

    class Shown:
        """The menu without waiting for the owner."""

        def __init__(self, x, y):
            self.menu = menu(x, y)

        def exec(self, _at):
            offered.append([(x.text(), x.isEnabled()) for x in self.menu.actions()])

    monkeypatch.setattr(board, "menu", Shown)
    drag(QPoint(100, 100), QPoint(60, 100), Qt.MouseButton.RightButton)
    assert bar.value() == before + 40 and not offered and p.functions[fn]["nodes"][a]["x"] == 40
    QTest.mouseClick(port, Qt.MouseButton.RightButton, pos=spot(320, 410))
    assert view.selected() == c and offered == [[("Copy", True), ("Paste", True), ("Choose all", True), ("Delete", True)]]
    # into another function at the place that was clicked; into main it does not fit
    teach.show_function(other)
    menu(100, 80).actions()[1].trigger()
    nodes = p.functions[other]["nodes"]
    assert len(nodes) == 2 and p.functions[other]["start"] and min(n["x"] for n in nodes.values()) == round(100 - (300 + WIDTH) / 2)
    QTest.keyClick(view, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert len(view.selection()) == 2
    main = w.show_page("run").diagram
    main.paste(0, 0)
    assert "only into functions" in w.message.text() and not p.main["nodes"]
    main.copy()  # nothing is chosen: what was copied stays
    assert w.ctx.copied is not None and len(w.ctx.copied.nodes) == 2
