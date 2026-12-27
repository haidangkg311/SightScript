# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The details of one box: only the fields it has. A page owns the panel and is told when the drawing has to change."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QVBoxLayout, QWidget

from ..domain.errors import DomainError
from ..training import formula
from ..training.program import AFTER_WATCH, BOXES, DEFAULTS, ENDS, EXPRESSIONS, FIELDS, LOOPS, MAIN, TYPES, in_order, link, link_of
from .chooser import Chooser, function_options
from .programpage import ProgramPage, Variables
from .widgets import Card, Choice, button, default_box, label, row, spin, tone

RANGES = {"times": (1, 999), "most": (1, 9999), "skip_s": (1, 3600)}
MORE = ("tries", "expect_s", "hold", "pause", "expect")  # what most boxes leave as it is
SPECIAL = ("images", "cases", "args", "outs", "row", "ports", "all", "input", "output", "type", "aims", "test", "window")  # fields with rows of their own


class Panel(Card):
    """Fields that are made anew for every choice. The one before is taken away only when its signals are done."""

    changed = Signal()  # the drawing shows something else now

    def __init__(self, page: ProgramPage) -> None:
        super().__init__()
        self.page, self.ctx, self.t = page, page.ctx, page.t
        self.key = ""
        self.fields: dict[str, Any] = {}
        self.actions_: dict[str, Any] = {}
        self.holder: QWidget | None = None
        self.box.addStretch(1)

    @property
    def program(self) -> Any:
        return self.page.program

    @property
    def fn(self) -> dict[str, Any]:
        """Always looked up anew: a refused change puts older data back."""
        return self.program.functions[self.key]  # type: ignore[no-any-return]

    def fresh(self) -> QVBoxLayout:
        if self.holder is not None:
            self.holder.hide()
            self.box.removeWidget(self.holder)
            self.holder.deleteLater()
        self.holder, self.fields, self.actions_ = QWidget(), {}, {}
        inside = QVBoxLayout(self.holder)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(7)
        self.box.insertWidget(0, self.holder)
        return inside

    def act(self, name: str, text: str, slot: Callable[[], Any], tip: str = "", small: bool = False) -> Any:
        self.actions_[name] = b = button(text, slot, tip=tip)
        b.setAccessibleName(tip or text)
        if small:
            b.setObjectName("small")
            b.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        return b

    def edit(self, name: str, text: str, value: str, done: Callable[[str], bool], hint: str = "") -> QLineEdit:
        """A refused text goes back to what it was."""
        box, last = QLineEdit(value), [value]
        box.setAccessibleName(text)
        box.setPlaceholderText(hint)

        def finished() -> None:
            now = box.text().strip()
            if now == last[0]:
                return
            if done(now):
                last[0] = formula.tidy(now) if self.key == MAIN and name in ("into", "row_key", "test", "delay", *EXPRESSIONS) or name.startswith(("arg_", "out_", "wait_")) else now
                box.setText(last[0])
            else:
                box.setText(last[0])

        box.editingFinished.connect(finished)
        self.fields[name] = box
        return box

    def thumb(self, ref: str, wide: int = 72) -> QLabel:
        out, pixmap = QLabel(), self.page.pixmap(ref) if ref else None
        out.setFixedSize(wide, 40)
        out.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if pixmap is not None:
            out.setPixmap(pixmap.scaled(wide, 40, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        return out

    def redo(self, fn: Callable[[], Any]) -> bool:
        raise NotImplementedError

    def input_entry(self, inside: QVBoxLayout, i: int, entry: dict[str, str], drop: bool = False) -> None:
        """Name, type and usual value of an input of the function."""
        t, name, usual = self.t, entry["name"], entry["default"]

        def write(**new: str) -> str:
            now = self.fn["inputs"][i]
            return str(self.program.set_input(self.key, now["name"], new.get("name", now["name"]), new.get("type", now["type"]), new.get("default", now["default"] if "type" not in new else "")))

        kind = Choice([(k, t(f"fn.type_{k}")) for k in TYPES], entry["type"])
        kind.setAccessibleName(t("fn.type"))
        kind.currentIndexChanged.connect(lambda _i: self.redo(lambda: write(type=kind.value())))
        self.fields[f"type{i}"] = kind
        line = QHBoxLayout()
        line.addWidget(self.edit(f"input{i}", t("fn.input_name"), name, lambda v: self.quiet(lambda: write(name=v))), 1)
        line.addWidget(kind)
        if drop:
            line.addWidget(self.act(f"drop_input{i}", "✕", lambda: self.redo(lambda: self.program.drop_input(self.key, self.fn["inputs"][i]["name"])), t("action.delete"), small=True))
        inside.addLayout(line)
        if entry["type"] != "image":
            inside.addWidget(self.edit(f"default{i}", t("fn.default"), usual, lambda v: self.quiet(lambda: write(default=v)), t("fn.default")))
            return
        line = QHBoxLayout()
        line.addWidget(self.thumb(usual))
        line.addWidget(label(self.program.title(usual) or t("fn.default"), "" if usual else "muted"), 1)

        def choose() -> None:
            ref = self.pick("any")
            if ref:
                self.redo(lambda: write(default=ref))

        line.addWidget(self.act(f"pick{i}", "✎", choose, t("pic.choose"), small=True))
        inside.addLayout(line)

    def quiet(self, fn: Callable[[], Any]) -> bool:
        """The fields stay: only the drawing may show another name now."""
        good = self.page.change(fn)
        if good:
            self.changed.emit()
        return good

    def pick(self, box: str) -> str:
        """Let the owner choose a picture that fits a kind of box."""
        entries = [(ref, self.program.title(ref), self.page.pixmap(ref)) for ref in self.program.fits(box)]
        return str(self.ctx.choose_picture(self.t("pic.choose"), entries) or "")


class BoxPanel(Panel):
    only = Signal(str)  # run this one box of main

    def __init__(self, page: ProgramPage) -> None:
        super().__init__(page)
        self.node = ""
        self.note = label("")

    @property
    def data(self) -> dict[str, Any]:
        return self.program.drawing(self.key)["nodes"][self.node]  # type: ignore[no-any-return]

    def show_box(self, key: str, node: str) -> None:
        self.key, self.node = key, node
        t, box, inside = self.t, self.data, self.fresh()
        kind = box["kind"]
        inside.addWidget(label(t(f"box.{kind}"), "cardTitle"))
        inside.addWidget(label(t(f"box.{kind}_help"), "muted"))
        self.line(inside, t("panel.name"), self.edit("name", t("panel.name"), box["name"], lambda v: self.put("name", v[:60]), self.program.box_name(key, {**box, "name": ""})))
        if kind == "see":
            self._images(inside, box)
        if kind == "parallel":
            self._cases(inside, box)
        self._special(inside, box)
        has = [f for f in BOXES[kind][0] if f not in SPECIAL and not (kind in ("input", "output") and (key != MAIN or f != "into")) and not (f == "what" and key == MAIN)]
        if kind == "loop":
            self._loop(inside, box)
            has = []
        if kind == "compare" and box["test"]:
            has = []  # the one line counts instead
        first, later = [f for f in has if f not in MORE], [f for f in has if f in MORE]
        for name in first:
            self._field(inside, name, box)
        if kind == "compare":
            self._test(inside, box, "panel.tests")
        if kind == "call":
            self._call(inside, box)
        if kind == "open":
            choice = Choice([("", t("panel.window_first")), *((e["key"], self.ctx.window_title(e["key"])) for e in self.ctx.windows.all())], box["window"])
            choice.setAccessibleName(t("panel.window"))
            choice.currentIndexChanged.connect(lambda _i: self.put("window", choice.value() or ""))
            self.fields["window"] = choice
            self.line(inside, t("panel.window"), choice)
        if later:
            self._more(inside, later, box)
        self.note = label("")
        inside.addWidget(self.note)
        self.preview()
        self._ways(inside, box)
        tools = [self.act("first", t("panel.first"), self.make_first), self.act("copy", t("action.copy"), self.copy), self.act("delete", t("action.delete"), self.remove)]
        self.actions_["first"].setEnabled(self.program.drawing(key)["start"] != node)
        self.actions_["first"].setVisible(kind not in ENDS)
        if key == MAIN and kind == "call":
            inside.addLayout(row(self.act("only", t("run.only"), lambda: self.only.emit(self.node), t("run.only_tip"))))
        inside.addLayout(row(tools[0]))
        inside.addLayout(row(*tools[1:]))

    # -- changes ------------------------------------------------------------------------------------------------
    def put(self, name: str, value: Any) -> bool:
        if self.data.get(name) == value:
            return True
        good = self.page.change(lambda: self.data.update({name: value}))
        if good:
            self.preview()
            self.changed.emit()
        return good

    def redo(self, fn: Callable[[], Any]) -> bool:
        """A change after which the box has other fields."""
        good = self.page.change(fn)
        self.show_box(self.key, self.node)
        if good:
            self.changed.emit()
        return good

    def line(self, inside: QVBoxLayout, text: str, *parts: Any) -> None:
        around = QVBoxLayout()
        around.setSpacing(3)
        around.addWidget(label(text, "muted"))
        line = QHBoxLayout()
        line.setSpacing(6)
        for i, part in enumerate(parts):
            line.addWidget(part, int(i == 0 and isinstance(part, QLineEdit | Choice)))
        if not isinstance(parts[0], QLineEdit | Choice):
            line.addStretch(1)
        around.addLayout(line)
        inside.addLayout(around)

    def _field(self, inside: QVBoxLayout, name: str, box: dict[str, Any]) -> None:
        t, text = self.t, self.t(f"panel.{name}")
        if name in ("image", "expect"):
            self._picture(inside, text, name, name, "see" if name == "expect" else box["kind"], may_be_empty=name == "expect")
        elif name == "delay":
            self._delay(inside, text, box)
        elif name in DEFAULTS:
            usual = default_box(name, self.program.value(box, name))
            usual.setAccessibleName(text)
            usual.setToolTip(t(f"panel.{name}_tip"))
            back = self.act(f"own_{name}", "↺", lambda: self.redo(lambda: self.data.update({name: None})), t("panel.follow"), small=True)
            back.setVisible(box[name] is not None)
            usual.valueChanged.connect(lambda n: self.put(name, n) and back.setVisible(True))
            self.fields[name] = usual
            self.line(inside, text, usual, back)
        elif name in RANGES:
            widget = spin(*RANGES[name], box[name])
            widget.setAccessibleName(text)
            widget.valueChanged.connect(lambda n: self.put(name, n))
            self.fields[name] = widget
            self.line(inside, text, widget)
        elif name == "function":
            self._which_function(inside, text, box)
        elif name in ("op", "reads", "good", "after", "what"):
            self._choice(inside, name, text, box)
        elif name in EXPRESSIONS and link_of(box[name]):
            self._over_wire(inside, text, name, name)
        else:
            hint = t(f"panel.{name}_hint_{'main' if self.key == MAIN else 'fn'}") if name in ("left", "right", "value", "into") else ""
            entry = self.edit(name, text, box[name], lambda v: self._typed(name, v), hint)
            parts: list[Any] = [entry]
            if self.key != MAIN and name in EXPRESSIONS:
                parts.append(self._tick(name, name, box[name]))
            self.line(inside, text, *parts)

    def _delay(self, inside: QVBoxLayout, text: str, box: dict[str, Any]) -> None:
        """Seconds, a name or a calculation; empty means the value of the settings."""
        t, own = self.t, box["delay"]
        usual = t("panel.delay_usual", seconds=formula.plain(float(self.program.data["defaults"]["delay"])))
        entry = self.edit("delay", text, "" if own is None else own if isinstance(own, str) else formula.plain(float(own)), lambda v: self._timed(v), usual)
        entry.setToolTip(t("panel.delay_tip"))
        back = self.act("own_delay", "↺", lambda: self.redo(lambda: self.data.update({"delay": None})), t("panel.follow"), small=True)
        back.setVisible(own is not None)
        entry.editingFinished.connect(lambda: back.setVisible(self.data["delay"] is not None))
        self.line(inside, text, entry, back)

    def _timed(self, text: str, port: str = "") -> bool:
        good = self.page.change(lambda: self.program.set_wait(self.key, self.node, text, port))
        if good:
            self.preview()
            self.changed.emit()
        return good

    def _over_wire(self, inside: QVBoxLayout, text: str, tag: str, slot: str) -> None:
        """A field whose value comes over a wire."""
        now = self.program.slot(self.data, slot)
        source = label("⇠ " + self.program.shown(self.key, now))
        tone(source, "data")
        self.fields[f"from_{tag}"] = source
        if text:
            inside.addWidget(label(text, "muted"))
        line = QHBoxLayout()
        line.addWidget(source, 1)
        line.addWidget(self.act(f"unplug_{tag}", "✕", lambda: self.redo(lambda: self.program.unplug(self.key, self.node, slot)), self.t("panel.unplug"), small=True))
        inside.addLayout(line)
        if self.program.is_input(self.key, now):
            inside.addLayout(row(12, self._tick(tag, slot, now)))

    # -- boxes with ports, the ends of a function, and skipping ----------------------------------------------------------
    def _special(self, inside: QVBoxLayout, box: dict[str, Any]) -> None:
        t, kind = self.t, box["kind"]
        if kind in ("gather", "spread"):
            self._ports(inside, box)
        elif kind == "input" and self.key != MAIN:
            i = next(i for i, entry in enumerate(self.fn["inputs"]) if entry["name"] == box["input"])
            self.input_entry(inside, i, dict(self.fn["inputs"][i]))
        elif kind == "input":
            choice = Choice([(k, t(f"panel.type_{k}")) for k in ("value", "image")], box["type"]).compact(12)
            choice.setAccessibleName(t("fn.type"))
            choice.currentIndexChanged.connect(lambda _i: self.redo(lambda: self.data.update(type=choice.value())))
            self.fields["type"] = choice
            self.line(inside, t("fn.type"), choice)
            if box["type"] == "image":
                self._picture(inside, t("panel.image"), "image", "image", "any")
            else:
                self.line(inside, t("panel.value"), self.edit("value", t("panel.value"), box["value"], lambda v: self._typed("value", v), t("panel.left_hint_main")))
        elif kind == "output":
            if self.key != MAIN:
                self.line(inside, t("fn.output_name"), self.edit("output", t("fn.output_name"), box["output"], lambda v: self.quiet(lambda: self.program.set_output(self.key, self.data["output"], v))))
            if self.key == MAIN and not box["value"]:
                empty = label(t("panel.not_linked"))
                tone(empty, "warn")
                inside.addWidget(empty)
            elif link_of(box["value"]):
                self._over_wire(inside, t("panel.value"), "value", "value")
            else:
                self.line(inside, t("panel.value"), self.edit("value", t("panel.value"), box["value"], lambda v: self._typed("value", v), t("panel.value_hint_fn")))
        elif kind == "skip":
            self._aims(inside, box)

    def _ports(self, inside: QVBoxLayout, box: dict[str, Any]) -> None:
        t = self.t
        inside.addWidget(label(t("panel.ports"), "muted"))
        for port in in_order(box["ports"]):
            key = port["id"]
            line = QHBoxLayout()
            line.addWidget(self.edit(f"port_{key}", t("panel.port_name"), port["name"], lambda v, key=key: self._again(lambda: self.program.name_port(self.key, self.node, key, v))), 1)
            if box["kind"] == "gather":
                wait = self.edit(f"wait_{key}", t("panel.port_wait"), port.get("wait", ""), lambda v, key=key: self._timed(v, key), t("panel.port_wait"))
                wait.setToolTip(t("panel.port_wait_tip"))
                line.addWidget(wait, 1)
            line.addWidget(self.act(f"drop_{key}", "✕", lambda key=key: self.redo(lambda: self.program.drop_port(self.key, self.node, key)), t("action.delete"), small=True))
            inside.addLayout(line)
            if link_of(port.get("value")):
                self._over_wire(inside, "", key, f"ports.{key}")
        inside.addLayout(row(self.act("add_port", t("panel.add_port"), lambda: self.redo(lambda: self.program.add_port(self.key, self.node)))))
        if box["kind"] == "gather":
            tick = QCheckBox(t("panel.all"))
            tick.setToolTip(t("panel.all_tip"))
            tick.setChecked(box["all"])
            tick.clicked.connect(lambda on: self.redo(lambda: self._all(on)))
            self.actions_["all"] = tick
            inside.addWidget(tick)

    def _all(self, on: bool) -> None:
        self.data["all"] = on
        self.program.prune()  # it has other dots now

    def _again(self, fn: Callable[[], Any]) -> bool:
        """Like ``quiet``; the rows are put into their new order when the typing is done."""
        good = self.quiet(fn)
        if good:
            QTimer.singleShot(0, self.holder, lambda: self.show_box(self.key, self.node))
        return good

    def _aims(self, inside: QVBoxLayout, box: dict[str, Any]) -> None:
        inside.addWidget(label(self.t("panel.aims"), "muted"))
        for key, node in self.program.drawing(self.key)["nodes"].items():
            if node["kind"] not in (("call",) if self.key == MAIN else ("see", "click", "drag", "scan", "parallel", "call")):
                continue
            tick = QCheckBox(f"{self.t(f'box.{node["kind"]}')}: {self.program.box_name(self.key, node)}"[:34])
            tick.setChecked(key in box["aims"])
            tick.clicked.connect(lambda on, key=key: self.redo(lambda: self.program.aim(self.key, self.node, key, on)))
            self.actions_[f"aim_{key}"] = tick
            inside.addWidget(tick)

    def slot_name(self, box: dict[str, Any], slot: str) -> str:
        """The word at a dot on the left. A picture that has a line on the right already needs none."""
        field, _, more = slot.partition(".")
        if field == "cases":
            return ""
        if field == "images":
            return (self.program.shown(self.key, box["images"][int(more)]) or self.t("panel.image"))[:32]
        if field == "ports":
            return next(str(p["name"]) + (f"  ⏱ {p['wait']}" if p.get("wait") else "") for p in box["ports"] if p["id"] == more)[:32]
        return more or self.t(f"slot.{field}")

    def give_name(self, box: dict[str, Any], port: str) -> str:
        if box["kind"] == "call":
            return port
        return next((str(p["name"]) for p in box.get("ports", []) if p["id"] == port), "") or box.get("into") or self.t("slot.value")

    def _typed(self, name: str, text: str) -> bool:
        def go() -> None:
            value = text
            if name == "into":
                value = (self.program.target(text) if self.key == MAIN else formula.local_name(text)) if text else ""
            elif name in EXPRESSIONS:
                formula.check(text, self.key != MAIN)
                value = formula.tidy(text) if self.key == MAIN else text
            self.data[name] = value[:300]

        good = self.page.change(go)
        if good:
            self.preview()
            self.changed.emit()
        return good

    def _choice(self, inside: QVBoxLayout, name: str, text: str, box: dict[str, Any]) -> None:
        t = self.t
        watch = self.key != MAIN and self.program.functions[self.key]["kind"] == "watch"
        if name == "after" and self.key != MAIN and not watch:
            return
        options: dict[str, list[tuple[Any, str]]] = {
            "op": [(o, o) for o in formula.OPS], "reads": [(k, t(f"panel.reads_{k}")) for k in ("auto", "number", "text")], "good": [(True, t("panel.good_yes")), (False, t("panel.good_no"))],
            "after": [(k, t(f"panel.after_{k}" if watch else f"panel.main_{k}")) for k in (AFTER_WATCH if watch else ("resume", "stop"))],
            "what": [(k, t(f"panel.what_{k}")) for k in ("function", "box")],
        }  # fmt: skip
        widget = Choice(options[name], box[name]).compact(12)
        widget.setAccessibleName(text)
        widget.currentIndexChanged.connect(lambda _i: self.put(name, widget.value()))
        self.fields[name] = widget
        self.line(inside, text, widget)

    def _which_function(self, inside: QVBoxLayout, text: str, box: dict[str, Any]) -> None:
        """Of a call or of a box that switches a watch off."""
        call = box["kind"] == "call"
        choice = Chooser(self.ctx, text, lambda: function_options(self.page, lambda k, f: k != self.key and (call or f["kind"] == "watch")), "functions")
        choice.set_value(box["function"])

        def chosen(key: str) -> None:
            self.ctx.used("functions", key)
            self.redo(lambda: self._function(key))

        choice.chosen.connect(chosen)
        self.fields["function"] = choice
        self.line(inside, text, choice)

    def _function(self, key: str) -> None:
        self.data["function"] = key
        for name in ("args", "outs"):
            if name in self.data:
                self.data[name] = {}
        self.program.prune()  # the dots of the other function are gone

    # -- conditions and loops ------------------------------------------------------------------------------------
    def _test(self, inside: QVBoxLayout, box: dict[str, Any], text: str) -> QLineEdit:
        """One line with one or more comparisons."""

        def done(now: str) -> bool:
            def go() -> None:
                if now:
                    formula.check_condition(now, self.key != MAIN)
                self.data["test"] = (formula.tidy(now) if self.key == MAIN else now)[:300]

            other = bool(now) != bool(self.data["test"]) and self.data["kind"] == "compare"
            good = self.page.change(go)
            if good:
                self.preview()
                self.changed.emit()
                if other:  # the fields for a single comparison come or go
                    QTimer.singleShot(0, self.holder, lambda key=self.key, node=self.node: self._again_if(key, node))
            return good

        field = self.edit("test", self.t(text), box["test"], done, "$a > $b && $a < $c" if self.key == MAIN else "a > b && a < c")
        field.setToolTip(self.t("panel.test_tip"))
        self.line(inside, self.t(text), field)
        return field

    def _loop(self, inside: QVBoxLayout, box: dict[str, Any]) -> None:
        t = self.t
        mode = Choice([(m, t(f"loop.{m}")) for m in LOOPS if m != "rows" or self.key == MAIN or box["mode"] == m], box["mode"]).compact(12)
        mode.setAccessibleName(t("loop.mode"))
        mode.currentIndexChanged.connect(lambda _i: self.redo(lambda: self._mode(str(mode.value()))))
        self.fields["mode"] = mode
        self.line(inside, t("loop.mode"), mode)
        idle: list[Any] = []  # what an endless loop leaves alone; it stays written there
        if box["mode"] == "count":
            for name in ("into", "begin", "last", "step"):
                self._field(inside, name, box)
            idle.append(self.fields.get("last") or self.fields.get("from_last"))
        elif box["mode"] == "rows":
            arrays = sorted(self.program.component_names() | ({box["array"]} if box["array"] else set()))
            array = Choice([("", "…"), *((a, a) for a in arrays)], box["array"]).compact(12)
            array.setAccessibleName(t("panel.array"))
            array.currentIndexChanged.connect(lambda _i: self.put("array", array.value() or ""))
            self.fields["array"] = array
            self.line(inside, t("panel.array"), array)
            self._field(inside, "into", box)
        idle.append(self._test(inside, box, "loop.test" if box["mode"] == "while" else "loop.test_more"))
        if box["mode"] == "while":
            self._field(inside, "laps", box)
            idle.append(self.fields["laps"])
        for name in ("once", "go_on", "endless"):
            tick = QCheckBox(t(f"loop.{name}"))
            tick.setToolTip(t(f"loop.{name}_tip"))
            tick.setChecked(box[name])
            tick.clicked.connect(lambda on, name=name: self.redo(lambda: self.data.update({name: on})))
            self.actions_[name] = tick
            inside.addWidget(tick)
        idle.append(self.actions_["once"])
        for widget in idle:
            widget.setEnabled(not box["endless"])
        if box["endless"]:
            note = label(t("loop.endless_after" if box["to"].get("ok") else "loop.endless_note"))
            tone(note, "warn" if box["to"].get("ok") else "muted")
            inside.addWidget(note)

    def _mode(self, mode: str) -> None:
        self.data["mode"] = mode
        self.program.prune()  # it gives a value or not

    def _more(self, inside: QVBoxLayout, names: list[str], box: dict[str, Any]) -> None:
        """Rarely needed fields are folded, unless one of them is used."""
        fold, part = QCheckBox(self.t("panel.more")), QWidget()
        around = QVBoxLayout(part)
        around.setContentsMargins(10, 0, 0, 0)
        for name in names:
            self._field(around, name, box)
        fold.setChecked(any(box[n] != FIELDS[n] for n in names))
        part.setVisible(fold.isChecked())
        fold.toggled.connect(part.setVisible)
        self.actions_["more"] = fold
        inside.addWidget(fold)
        inside.addWidget(part)

    # -- pictures ---------------------------------------------------------------------------------------------------
    def _tick(self, tag: str, slot: str, text: str) -> QCheckBox:
        """ "May be changed by the call": the value becomes an input of the function."""
        tick = QCheckBox(self.t("panel.input"))
        tick.setToolTip(self.t("panel.input_tip"))
        tick.setChecked(self.program.is_input(self.key, text))
        tick.clicked.connect(lambda on: self._input(on, slot))
        self.actions_[f"input_{tag}"] = tick
        return tick

    def _input(self, on: bool, slot: str) -> None:
        if not on:
            self.redo(lambda: self.program.fix_input(self.key, self.node, slot))
            return
        name = self.ctx.ask_text(self.t("panel.input_name"), "")
        self.redo((lambda: self.program.make_input(self.key, self.node, slot, name)) if name is not None else lambda: None)

    def _picture(self, inside: QVBoxLayout, text: str, tag: str, slot: str, fits: str, may_be_empty: bool = False, extra: tuple[Any, ...] = ()) -> None:
        t, ref, many = self.t, self.program.slot(self.data, slot), slot.startswith(("images", "cases"))
        linked = link_of(ref)
        if text:
            inside.addWidget(label(text, "muted"))
        title = label(("⇠ " if linked else "") + self.program.shown(self.key, ref) or (t("panel.no_expect") if may_be_empty else t("panel.no_picture")))
        if linked or not ref and not may_be_empty:
            tone(title, "data" if linked else "warn")
        self.fields[f"title_{tag}"] = title
        line = QHBoxLayout()
        line.setSpacing(6)
        line.addWidget(self.thumb("" if linked else ref))
        line.addWidget(title, 1)
        line.addWidget(self.act(f"pick_{tag}", "✎", lambda: self._chosen(slot, fits), t("pic.choose"), small=True))
        if (may_be_empty or linked) and ref or many:
            line.addWidget(self.act(f"drop_{tag}", "✕", lambda: self._dropped(slot), t("action.delete"), small=True))
        inside.addLayout(line)
        if extra:
            inside.addLayout(row(12, *extra))
        if self.key != MAIN and ref and (not linked or self.program.is_input(self.key, ref)):
            inside.addLayout(row(12, self._tick(tag, slot, ref)))

    def _chosen(self, slot: str, fits: str) -> None:
        ref = self.pick(fits)
        if ref:
            self.redo(lambda: self.program.set_slot(self.data, slot, ref))

    def _dropped(self, slot: str) -> None:
        field, _, more = slot.partition(".")

        def go() -> None:
            if field == "images":
                self.data["images"].pop(int(more))
            elif field == "cases":
                self.program.drop_case(self.key, self.node, more)
            else:
                self.program.unplug(self.key, self.node, slot)

        self.redo(go)

    def _images(self, inside: QVBoxLayout, box: dict[str, Any]) -> None:
        for i in range(len(box["images"])):
            self._picture(inside, "", f"images{i}", f"images.{i}", "see")
        inside.addLayout(row(self.act("add_image", self.t("panel.add_image"), self.add_image)))

    def add_image(self) -> None:
        ref = self.pick("see")
        if ref:
            self.redo(lambda: self.data["images"].append(ref))

    def _cases(self, inside: QVBoxLayout, box: dict[str, Any]) -> None:
        for i, case in enumerate(box["cases"]):
            ticks = []
            for name in ("press", "leave"):
                tick = QCheckBox(self.t(f"panel.case_{name}"))
                tick.setToolTip(self.t(f"panel.case_{name}_tip"))
                tick.setChecked(case[name])
                tick.clicked.connect(lambda on, i=i, name=name: self.redo(lambda: self.data["cases"][i].update({name: on})))
                self.actions_[f"{name}{i}"] = tick
                ticks.append(tick)
            self._picture(inside, "", f"cases{i}", f"cases.{case['id']}", "click" if case["press"] else "see", extra=tuple(ticks))
        inside.addLayout(row(self.act("add_image", self.t("panel.add_image"), self.add_case)))

    def add_case(self) -> None:
        ref = self.pick("see")

        def go() -> None:
            before = self.data["cases"][-1:]
            self.program.add_case(self.key, self.node, ref)
            self.data["cases"][-1]["leave"] = bool(before and all(c["leave"] for c in self.data["cases"][:-1]))  # like the ones above it

        if ref:
            self.redo(go)

    # -- calls --------------------------------------------------------------------------------------------------------------
    def _call(self, inside: QVBoxLayout, box: dict[str, Any]) -> None:
        t, fn = self.t, self.program.functions.get(box["function"])
        if fn is None:
            return
        for entry in fn["inputs"]:
            name, usual, given = entry["name"], entry["default"], box["args"].get(entry["name"], "")
            text = f"{name} ({t(f'fn.type_{entry["type"]}')})"
            if link_of(given):
                self._over_wire(inside, text, f"arg_{name}", f"args.{name}")
            elif entry["type"] == "image":
                self._argument(inside, text, name, given, usual)
            else:
                hint = usual or t("panel.args_needed")
                self.line(inside, text, self.edit(f"arg_{name}", text, given, lambda v, name=name: self._given("args", name, v), hint))
        if fn["outputs"]:
            inside.addWidget(label(t("panel.outs_main" if self.key == MAIN else "panel.outs_fn"), "muted"))
        places = self._row(inside, box) if fn["outputs"] and self.key == MAIN else {}
        for name in fn["outputs"]:
            hint = places.get(name) or ("$…, @B2" if self.key == MAIN else t("panel.into_hint_fn"))
            self.line(inside, f"{name} →", self.edit(f"out_{name}", name, box["outs"].get(name, ""), lambda v, name=name: self._given("outs", name, v), hint))
            if not box["outs"].get(name) and name not in places and not self.program.taken(self.key, self.node, name):
                inside.addWidget(label(t("panel.out_unused"), "muted"))

    def _row(self, inside: QVBoxLayout, box: dict[str, Any]) -> dict[str, str]:
        """One place for all outputs: an entry of a component. Below, every output shows the field it goes to."""
        t, now = self.t, box.get("row", "")
        name = formula.entry_of(now)

        def done(component: str, wanted: str) -> bool:
            good = self.page.change(lambda: self.data.update(row=formula.entry_target(f"{component}[{wanted or '$id'}]") if component else ""))
            if good:  # after the field has finished: it is made anew with the others
                QTimer.singleShot(0, lambda key=self.key, node=self.node: self._again_if(key, node))
                self.changed.emit()
            return good

        names = sorted(self.program.component_names() | ({name} if name else set()))
        if not names:
            return {}
        choice = Choice([("", t("panel.row_none")), *((n, n[1:]) for n in names)], name).compact(9)
        choice.setAccessibleName(t("panel.row"))
        choice.setToolTip(t("panel.row_tip"))
        wanted = self.edit("row_key", t("panel.row_key"), now[now.index("[") + 1 : now.rindex("]")] if name else "", lambda v: done(name, v), "$id")
        wanted.setEnabled(bool(name))
        choice.currentIndexChanged.connect(lambda _i: done(str(choice.value() or ""), wanted.text().strip()))
        self.fields["row"] = choice
        self.line(inside, t("panel.row"), choice, wanted)
        if not name:
            return {}
        try:
            return self.program.row_places(box)  # type: ignore[no-any-return]
        except DomainError as exc:
            note = label(t.error(exc))
            tone(note, "warn")
            inside.addWidget(note)
            return {}

    def _again_if(self, key: str, node: str) -> None:
        if (self.key, self.node) == (key, node) and node in self.program.drawing(key)["nodes"]:
            self.show_box(key, node)

    def _argument(self, inside: QVBoxLayout, text: str, name: str, given: str, usual: str) -> None:
        inside.addWidget(label(text, "muted"))
        ref = given or usual
        title = label((self.program.title(ref) + ("" if given else f"  ({self.t('panel.usual')})")) if ref else self.t("panel.args_needed"))
        self.fields[f"arg_{name}"] = title
        line = QHBoxLayout()
        line.addWidget(self.thumb(ref))
        line.addWidget(title, 1)
        line.addWidget(self.act(f"pick_arg_{name}", "✎", lambda: self._pick_argument(name), self.t("pic.choose"), small=True))
        if given:
            line.addWidget(self.act(f"drop_arg_{name}", "✕", lambda: self.redo(lambda: self.data["args"].pop(name)), self.t("action.delete"), small=True))
        inside.addLayout(line)

    def _pick_argument(self, name: str) -> None:
        own = [link(k, "value") for k, n in self.program.drawing(self.key)["nodes"].items() if n["kind"] == "input" and self.program.give_type(self.key, k, "value") == "image"]
        entries = [(ref, self.program.shown(self.key, ref), None if link_of(ref) else self.page.pixmap(ref)) for ref in (*own, *self.program.fits("any"))]
        ref = self.ctx.choose_picture(self.t("pic.choose"), entries)
        if ref:
            self.redo(lambda: self.data["args"].update({name: ref}))

    def _given(self, field: str, name: str, text: str) -> bool:
        def go() -> None:
            value = text
            if not value:
                self.data[field].pop(name, None)
                return
            if field == "outs":
                value = self.program.target(value) if self.key == MAIN else formula.local_name(value)
            else:
                formula.check(value, self.key != MAIN)
                value = formula.tidy(value) if self.key == MAIN else value
            self.data[field][name] = value

        good = self.page.change(go)
        if good:
            self.preview()
            self.changed.emit()
        return good

    # -- where it leads, and what it gives now -------------------------------------------------------------------------------
    def _ways(self, inside: QVBoxLayout, box: dict[str, Any]) -> None:
        """The wires as lists, for those who do not want to draw them."""
        t, nodes = self.t, self.program.drawing(self.key)["nodes"]
        for port in self.program.outputs(box):
            end = t("port.end_error" if port == "error" or port == "no" and box["kind"] == "see" else "port.end_main" if self.key == MAIN else "port.end")
            if port == "skip":
                end = t("port.end_skip")
            if port == "each" and box["kind"] == "loop":
                end = "…"
            options = [("", end)]
            for k, n in nodes.items():
                if k != self.node and n["kind"] not in ENDS:
                    name = f"{t(f'box.{n['kind']}')}: {self.program.box_name(self.key, n)}"[:60]
                    options += [(k, name), *((f"{k}.{p['id']}", f"{name} → {p['name']}") for p in in_order(n["ports"]) if n["kind"] == "gather")] if "ports" in n else [(k, name)]
            choice = Choice(options, box["to"].get(port, "")).compact(12)
            choice.setAccessibleName(self.port_name(box, port))
            choice.currentIndexChanged.connect(lambda _i, port=port, choice=choice: self._lead(port, choice.value()))
            self.fields[f"to_{port}"] = choice
            self.line(inside, f"{self.port_name(box, port)} →", choice)

    def port_name(self, box: dict[str, Any], port: str) -> str:
        case = next((c for c in [*box.get("cases", []), *box.get("ports", [])] if c["id"] == port), None)
        if case is None:
            own = f"{box['kind']}_all" if port == "ok" and box.get("all") else f"{box['kind']}_{port}"
            return self.t(f"port.{own}" if box["kind"] in ("see", "compare", "parallel", "gather", "spread", "loop") else f"port.{port}")
        return str(case["name"]) if "name" in case else ("⏏ " if case["leave"] else "") + (self.program.shown(self.key, case["image"]) or "…")

    def _lead(self, port: str, to: str) -> None:
        if self.page.change(lambda: self.program.wire(self.key, self.node, port, to)):
            self.changed.emit()

    def preview(self) -> None:
        """What the formulas give with the values of now; inside a function only its names are known."""
        t, box, lines, bad = self.t, self.data, [], False
        if box["kind"] in ("compare", "loop", "assign", "wait", "call", "input", "output") and self.key == MAIN:
            book = self.program.book(Variables(self.page.store))
            try:
                if box.get("test"):
                    if not box.get("endless"):
                        holds, shown = book.test(box["test"])
                        lines.append(t("panel.now", value=f"{shown} → {t('port.compare_yes' if holds else 'port.compare_no')}"))
                elif box["kind"] == "compare" and box["left"] and box["right"] and not (link_of(box["left"]) or link_of(box["right"])):
                    holds, shown = book.holds(box["left"], box["op"], box["right"])
                    lines.append(t("panel.now", value=f"{shown} → {t('port.compare_yes' if holds else 'port.compare_no')}"))
                elif box["kind"] in ("assign", "input") and box["value"] and not link_of(box["value"]):
                    value = book.value(box["value"])
                    lines.append(t("panel.now", value=self.page.shown(value) if value is not None else t.code("FORMULA_EMPTY")))
            except DomainError as exc:
                lines.append(t.error(exc))
                bad = True
            lines.append(t("panel.globals", names=" ".join(sorted(self.program.variables().keys() | set(book.variables) | book.defined.keys())) or "–"))
        elif self.key != MAIN and box["kind"] in ("compare", "loop", "assign", "scan", "call", "wait", "output"):
            lines.append(t("panel.locals", names=" ".join(self.program.known(self.key)) or "–"))
        self.note.setText("\n".join(lines))
        self.note.setVisible(bool(lines))
        tone(self.note, "warn" if bad else "muted")

    # -- the box itself ----------------------------------------------------------------------------------------------------------
    def make_first(self) -> None:
        self.redo(lambda: self.program.drawing(self.key).update(start=self.node))

    def copy(self) -> None:
        made: list[str] = []
        box = {k: v for k, v in self.data.items() if k not in ("x", "y", "to", "kind")}

        def go() -> None:
            made.append(self.program.add_box(self.key, self.data["kind"], self.data["x"] + 30, self.data["y"] + 150, **copy.deepcopy(box)))

        if self.page.change(go):
            self.node = made[0]
            self.show_box(self.key, self.node)
            self.changed.emit()

    def remove(self) -> None:
        if self.page.change(lambda: self.program.delete_box(self.key, self.node)):
            self.node = ""
            self.changed.emit()
