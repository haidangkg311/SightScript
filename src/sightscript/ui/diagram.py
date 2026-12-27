# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The drawing board: tools on the left, the diagram in the middle, the details of the chosen box on the right."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import suppress
from typing import Any

from PySide6.QtCore import QMimeData, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QDrag, QKeySequence
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMenu, QPushButton, QScrollArea, QSplitter, QVBoxLayout, QWidget

from ..domain.errors import DomainError
from ..training.copying import copy_boxes, paste_boxes
from ..training.program import ENDS, IN_FUNCTION, IN_MAIN, MAIN, link_of
from .boxpanel import BoxPanel, Panel
from .chooser import function_options, newest
from .graph import HEAD, WIDTH, BlockView, GraphView
from .programpage import ProgramPage
from .widgets import Choice, button, label, row, spin

ICONS = {"see": "👁", "click": "👆", "drag": "↔", "scan": "🔢", "which": "🧭", "parallel": "⏩", "compare": "❓", "loop": "🔁", "assign": "✎", "call": "ƒ", "unwatch": "⏹", "wait": "⏱", "open": "🚀", "ask": "💬", "end": "🏁",
         "spread": "⇶", "gather": "⇥", "input": "📥", "output": "📤", "skip": "⏭"}  # fmt: skip


class Tool(QPushButton):
    """Click adds the box behind the chosen one; dragging puts it where it is dropped."""

    def __init__(self, tool: str, text: str, tip: str, use: Callable[[str], Any]) -> None:
        super().__init__(text)
        self.tool, self._from = tool, None
        self.setToolTip(tip)
        self.setStyleSheet("text-align: left; padding: 5px 8px;")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.clicked.connect(lambda: use(tool))

    def mousePressEvent(self, event: Any) -> None:
        self._from = event.position()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:
        if self._from is None or (event.position() - self._from).manhattanLength() < QApplication.startDragDistance():
            return
        self._from = None
        self.setDown(False)
        self.carry()

    def carry(self) -> None:
        drag, data = QDrag(self), QMimeData()
        data.setText(self.tool)
        drag.setMimeData(data)
        drag.setPixmap(self.grab())
        drag.exec(Qt.DropAction.CopyAction)


class FunctionPanel(Panel):
    """What belongs to the function as a whole; shown while no box is chosen."""

    def show_function(self, key: str) -> None:
        self.key = key
        t, inside, fn = self.t, self.fresh(), self.program.functions[key]
        inside.addWidget(label(f"{fn['name']}( )", "cardTitle"))
        inside.addWidget(label(t("fn.help"), "muted"))
        kind = Choice([(k, t(f"fn.kind_{k}")) for k in ("sequence", "watch")], fn["kind"]).compact(12)
        kind.setAccessibleName(t("fn.kind"))
        kind.currentIndexChanged.connect(lambda _i: self.redo(lambda: self.fn.update(kind=kind.value())))
        self.fields["kind"] = kind
        inside.addWidget(label(t("fn.kind"), "muted"))
        inside.addWidget(kind)
        if fn["kind"] == "watch":
            inside.addWidget(label(t("fn.watch_help"), "muted"))
            most = spin(1, 9999, fn["most"])
            most.setAccessibleName(t("fn.most"))
            most.valueChanged.connect(lambda n: self.page.change(lambda: self.fn.update(most=n)))
            self.fields["most"] = most
            inside.addWidget(label(t("fn.most"), "muted"))
            inside.addLayout(row(most))
        inside.addWidget(label(t("fn.inputs"), "cardTitle"))
        inside.addWidget(label(t("fn.inputs_help"), "muted"))
        for i, entry in enumerate(fn["inputs"]):
            self.input_entry(inside, i, dict(entry), drop=True)
        inside.addLayout(row(self.act("add_input", t("fn.add_input"), self.add_input)))
        inside.addWidget(label(t("fn.outputs"), "cardTitle"))
        inside.addWidget(label(t("fn.outputs_help"), "muted"))
        for i, name in enumerate(fn["outputs"]):
            line = QHBoxLayout()
            line.addWidget(self.edit(f"output{i}", t("fn.outputs"), name, lambda v, i=i: self.quiet(lambda: self.program.set_output(self.key, self.fn["outputs"][i], v))), 1)
            line.addWidget(self.act(f"drop_output{i}", "✕", lambda i=i: self.redo(lambda: self.program.drop_output(self.key, self.fn["outputs"][i])), t("action.delete"), small=True))
            inside.addLayout(line)
        inside.addLayout(row(self.act("add_output", t("fn.add_output"), self.add_output)))

    def redo(self, fn: Callable[[], Any]) -> bool:
        good = self.page.change(fn)
        self.show_function(self.key)
        self.changed.emit()
        return good

    def add_input(self) -> None:
        name = self.ctx.ask_text(self.t("fn.input_name"), "")
        if name is not None:
            self.redo(lambda: self.program.set_input(self.key, "", name, "number"))

    def add_output(self) -> None:
        """A name that a box of the function writes, or one that gets its value over a wire."""
        fn = self.fn
        free = [n for n in self.program.known(self.key) if n not in fn["outputs"] and n not in [i["name"] for i in fn["inputs"]]]
        name = self.ctx.choose(self.t("fn.add_output"), [(n, n) for n in free] + [("", self.t("fn.other_name"))]) if free else ""
        if name == "":
            name = self.ctx.ask_text(self.t("fn.output_name"), "")
        if name is not None:
            self.redo(lambda: self.program.set_output(self.key, "", name))


class Diagram(QSplitter):
    """``key`` is the function that is shown, or main."""

    only = Signal(str)

    def __init__(self, page: ProgramPage, key: str = "", hint: str = "") -> None:
        super().__init__(Qt.Orientation.Horizontal)
        self.page, self.ctx, self.t, self.key = page, page.ctx, page.t, key
        t = self.t
        self.tools: dict[str, Tool] = {}
        self.more, self.b_more = False, None  # whether there are more functions than have a button of their own
        self.tool_box = QVBoxLayout()
        self.tool_box.setContentsMargins(0, 0, 6, 0)
        self.tool_box.setSpacing(4)
        holder = QWidget()
        holder.setLayout(self.tool_box)
        self.view = GraphView()
        self.view.setAccessibleName(t("dia.drawing"))
        self.view.chosen.connect(lambda _k: self.details())
        self.view.joined.connect(self._joined)
        self.view.linked.connect(self._linked)
        self.view.aimed.connect(lambda k, to, on: self._change(lambda: self.program.aim(self.key, k, to, on)))
        self.view.moved.connect(self._moved)
        self.view.removed.connect(self._remove)
        self.view.dropped.connect(self.add)
        self.view.loose.connect(self._loose)
        self.view.asked.connect(self._asked)
        middle = QWidget()
        inside = QVBoxLayout(middle)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(self.view, 1)
        inside.addLayout(row(button("+", lambda: self.view.zoom(1.2), "small", t("dia.zoom_in")), button("−", lambda: self.view.zoom(1 / 1.2), "small", t("dia.zoom_out")),
                             button(t("dia.fit"), lambda: self.view.fit(), "compact"), button(t("dia.remove"), self.view.remove_selected, "compact")))  # fmt: skip
        self.box_panel, self.fn_panel, self.hint = BoxPanel(page), FunctionPanel(page), label(hint, "muted")
        self.several = label("", "muted")
        for panel in (self.box_panel, self.fn_panel):
            panel.changed.connect(self._panel_changed)
        self.box_panel.only.connect(self.only.emit)
        right = QWidget()
        stack = QVBoxLayout(right)
        stack.setContentsMargins(6, 0, 0, 0)
        for part in (self.box_panel, self.fn_panel, self.several, self.hint):
            stack.addWidget(part)
        stack.addStretch(1)
        for part, least in ((holder, 164), (middle, 250), (right, 292)):
            if part is middle:
                self.addWidget(part)
                continue
            around = QScrollArea()
            around.setWidgetResizable(True)
            around.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            around.setWidget(part)
            around.setMinimumWidth(least)
            self.addWidget(around)
        self.setChildrenCollapsible(False)
        for i, stretch in enumerate((0, 1, 0)):
            self.setStretchFactor(i, stretch)
        self.setSizes([180, 600, 350])
        self.setMinimumHeight(560)
        self._shown = False
        self._first = QTimer(self, singleShot=True, interval=0)  # its own timer: it goes away together with the drawing
        self._first.timeout.connect(self.view.first_fit)
        self.fill_tools()

    @property
    def program(self) -> Any:
        return self.page.program

    @property
    def nodes(self) -> dict[str, Any]:
        return self.program.drawing(self.key)["nodes"] if self.key else {}

    # -- tools ----------------------------------------------------------------------------------------------------
    def kinds(self) -> list[str]:
        """ "which" is a parallel box whose pictures all lead away."""
        kinds = IN_MAIN if self.key == MAIN else IN_FUNCTION
        return [k for k in ICONS if k in kinds or (k == "which" and "parallel" in kinds)]

    def fill_tools(self) -> None:
        functions = self.program.functions
        own = [(f"call:{k}", functions[k]["name"]) for k in newest(self.ctx, self.program)] if self.key == MAIN else []
        self.more = self.key == MAIN and len(functions) > len(own)
        entries = [(f"call:{k}", f"{ICONS['call']}  {name}", name) for (k, name) in ((o[0].removeprefix("call:"), o[1]) for o in own)]
        entries += [(k, f"{ICONS[k]}  {self.t(f'box.{k}')}", self.t(f"box.{k}_help")) for k in self.kinds() if self.key != MAIN or k != "call"]
        if [(k, text) for k, text, _tip in entries] == [(k, b.text()) for k, b in self.tools.items()] and self.more == (self.b_more is not None):
            return
        while self.tool_box.count():
            part = self.tool_box.takeAt(0).widget()
            if part is not None:
                part.deleteLater()
        self.tools, self.b_more = {}, None
        self.tool_box.addWidget(label(self.t("dia.functions" if self.key == MAIN else "dia.tools"), "cardTitle"))
        if self.key == MAIN and not own:
            self.tool_box.addWidget(label(self.t("dia.no_functions"), "muted"))
        for k, text, tip in entries:
            if self.key == MAIN and k == "compare":
                if self.more:
                    self.b_more = button(self.t("dia.more_functions"), self.add_other, tip=self.t("dia.more_functions_tip"))
                    self.tool_box.addWidget(self.b_more)
                self.tool_box.addWidget(label(self.t("dia.tools"), "cardTitle"))
            self.tools[k] = Tool(k, text, tip, self.add)
            self.tool_box.addWidget(self.tools[k])
        self.tool_box.addWidget(label(self.t("dia.hint"), "muted"))
        self.tool_box.addStretch(1)

    def other_function(self) -> str:
        """One of all functions; empty when none was chosen."""
        key = self.ctx.ask_option(self.t("fn.function"), function_options(self.page), "", self.ctx.recent("functions"), "")
        if key:
            self.ctx.used("functions", key)
        return f"call:{key}" if key else ""

    def add_other(self) -> None:
        tool = self.other_function()
        if tool:
            self.add(tool)
            self.fill_tools()

    def add(self, tool: str, x: float | None = None, y: float | None = None, after: str | None = None, port: str = "", **fields: Any) -> str:
        """Add a box. Without a place it follows the chosen one and is joined to it."""
        kind, _, function = tool.partition(":")
        name = ""
        if kind == "which":
            kind, name = "parallel", self.t("box.which")
        joined = after if after is not None else self.view.selected() if x is None else ""
        end = kind in ("input", "output") and self.key not in ("", MAIN)
        given = self.ctx.ask_text(self.t(f"fn.{kind}_name"), "") if end else ""
        if given is None:
            return ""
        made: list[str] = []

        def go() -> None:
            if not self.key:
                raise DomainError("FUNCTION_FIRST")
            if function:
                fields["function"] = function
            place = (x, y) if x is not None and y is not None else self._free_place(joined, -1 if kind == "input" else 1)
            if end:  # an empty name is refused like any other bad one
                before = set(self.nodes)
                (self.program.set_input(self.key, "", given, "number", at=place) if kind == "input" else self.program.set_output(self.key, "", given, at=place))
                made.extend(set(self.nodes) - before)
            else:
                made.append(self.program.add_box(self.key, kind, *place, **({"name": name} if name else {}), **fields))
            if joined in self.nodes:
                self._attach(joined, made[0], port)

        if not self.page.change(go):
            return ""
        self.draw(made[0])
        self.view.centerOn(self.view.blocks[made[0]])
        return made[0]

    def _attach(self, old: str, new: str, port: str) -> None:
        """Join a new box to the chosen one in the way both can be joined; never in place of something that is there."""
        p, box, kind = self.program, self.nodes[old], self.nodes[new]["kind"]
        if kind == "skip":
            if box["kind"] not in ENDS and (self.key != MAIN or box["kind"] == "call"):
                with suppress(DomainError):
                    p.aim(self.key, new, old, True)
        elif kind == "output":
            if p.gives(box) and not p.slot(self.nodes[new], "value"):
                with suppress(DomainError):
                    p.connect(self.key, old, "", new)
        elif kind == "input":
            if any(not p.slot(box, s) for s in p.slots(box) if s != "expect"):
                with suppress(DomainError):
                    p.connect(self.key, new, "", old)
        else:
            out = port or next((o for o in p.outputs(box) if o not in box["to"] and o not in ("error", "skip")), "")
            if out:
                p.wire(self.key, old, out, new)

    def _free_place(self, after: str, side: int = 1) -> tuple[float, float]:
        boxes = [n for n in self.nodes.values() if n["kind"] not in ENDS] or list(self.nodes.values())
        node = self.nodes.get(after) or (max(boxes, key=lambda n: n["x"]) if boxes else None)
        if node is None:
            return 0, 0
        x, y = node["x"] + side * (WIDTH + 80), node["y"]
        if side > 0 and x > 3 * (WIDTH + 80):  # like the lines of a text, so that a long drawing stays readable
            x, y = min(n["x"] for n in self.nodes.values()), y + HEAD + 120
        while any(abs(n["x"] - x) < WIDTH + 10 and abs(n["y"] - y) < HEAD + 90 for n in self.nodes.values()):
            y += HEAD + 120
        return x, y

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        if not self._shown:  # its size is known only now
            self._shown = True
            self._first.start()
        elif self.view.selected():  # the settings may have changed meanwhile
            self.details()

    # -- the drawing ------------------------------------------------------------------------------------------------
    def show_drawing(self, key: str) -> None:
        self.key = key
        self.fill_tools()
        self.draw("")
        self.view.fit(0.65)

    def show_box(self, node: str) -> None:
        self.draw(node)
        if node in self.view.blocks:
            self.view.centerOn(self.view.blocks[node])

    def _title(self, node: dict[str, Any]) -> str:
        name = self.program.box_name(self.key, node) or ("…" if self.program.unfinished(node) else "")
        outs = [v for v in node.get("outs", {}).values() if v]
        return f"{name} → {', '.join(outs)}" if outs else str(name)

    def draw(self, select: str | Sequence[str] | None = None, details: bool = True) -> None:
        t, program = self.t, self.program
        select = self.view.selection() if select is None else [select] if isinstance(select, str) else select
        news = [u["node"] for u in program.unknown if u["function"] == self.key]
        start = program.drawing(self.key)["start"] if self.key else ""
        blocks = []
        for k, n in self.nodes.items():
            pictures = program.pictures_of(self.key, n)
            ports = [(o, self.box_panel.port_name(n, o)[:32]) for o in program.outputs(n)]
            word = "watch" if n["kind"] == "call" and program.functions.get(n["function"], {}).get("kind") == "watch" else n["kind"]
            links = {s: found for s in program.slots(n) if (found := link_of(program.slot(n, s)))}
            slots = [(s, self.box_panel.slot_name(n, s)) for s in program.slots(n) if s != "expect" or s in links]
            blocks.append(BlockView(k, self._title(n), f"{ICONS[n['kind']]} {t(f'box.{word}')}", n["x"], n["y"], ports, self.page.pixmap(pictures[0]) if pictures else None, start == k, news.count(k), n["to"],
                                    entry=n["kind"] not in ENDS, slots=slots, gives=[(g, self.box_panel.give_name(n, g)) for g in program.gives(n)], links=links, aims=n.get("aims")))  # fmt: skip
        self.view.show_blocks(blocks, select)
        if details:
            self.details()

    def details(self) -> None:
        """Show the chosen box, or the function as a whole."""
        node = self.view.selected()
        node = node if node in self.nodes else ""  # another tab was opened while this page was hidden
        in_function, many = bool(self.key) and self.key != MAIN, len(self.view.selection())
        self.box_panel.setVisible(bool(node))
        self.several.setVisible(many > 1)
        self.fn_panel.setVisible(many == 0 and in_function)
        self.hint.setVisible(many == 0 and not in_function)
        if many > 1:
            self.several.setText(self.t("dia.several", count=many))
            return
        if node:
            self.box_panel.show_box(self.key, node)
        elif in_function:
            self.fn_panel.show_function(self.key)

    def _panel_changed(self) -> None:
        """The panel shows the change already; it is not built again under the owner's hands."""
        if self.box_panel.isVisibleTo(self):
            node = self.box_panel.node
            self.draw(node, details=not node)
        else:
            self.draw("", details=False)

    def _change(self, fn: Callable[[], Any]) -> None:
        if self.page.change(fn):
            self.draw()

    def _joined(self, start: str, output: str, end: str) -> None:
        self._change(lambda: self.program.wire(self.key, start, output, end))

    def _linked(self, start: str, port: str, end: str, slot: str) -> None:
        self._change((lambda: self.program.connect(self.key, start, port, end, slot)) if start else lambda: self.program.unplug(self.key, end, slot))

    def _moved(self, places: dict[str, tuple[float, float]]) -> None:
        def go() -> None:
            for key, (x, y) in places.items():
                self.nodes[key].update(x=round(x), y=round(y))

        if not self.page.change(go):
            self.draw()

    def _remove(self, chosen: list[str]) -> None:
        if len(chosen) > 1 and not self.ctx.confirm(self.t("action.delete"), self.t("dia.remove_ask", count=len(chosen))):
            return

        def go() -> None:
            for node in sorted(chosen, key=lambda k: self.nodes[k]["kind"] in ENDS):  # an input goes last: the others may still work with it
                if node in self.nodes:
                    self.program.delete_box(self.key, node)

        if self.page.change(go, "message.deleted"):
            self.draw("")

    # -- copy and paste ---------------------------------------------------------------------------------------------
    def _asked(self, what: str, x: float, y: float) -> None:
        if what == "copy":
            self.copy()
        elif what == "paste":
            self.paste(x, y)
        else:
            self.menu(x, y).exec(QCursor.pos())

    def menu(self, x: float, y: float) -> QMenu:
        """What the right button offers. Pasting happens at the place that was clicked."""
        menu, chosen, key = QMenu(self), self.view.selection(), QKeySequence.StandardKey
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for name, fn, on, keys in (("copy", self.copy, bool(chosen), key.Copy), ("paste", lambda: self.paste(x, y), self.ctx.copied is not None and bool(self.key), key.Paste),
                                   ("all", self.view.choose_all, bool(self.nodes), key.SelectAll), ("remove", self.view.remove_selected, bool(self.view.scene().selectedItems()), key.Delete)):  # fmt: skip
            entry = menu.addAction(self.t(f"dia.{name}"), fn)
            entry.setShortcut(keys)
            entry.setEnabled(on)
        return menu

    def copy(self) -> None:
        """Kept until something else is copied, so that it can be pasted into other functions or mains as well."""
        chosen = self.view.selection()
        if chosen:
            self.ctx.copied = copy_boxes(self.program, self.key, chosen)
            self.ctx.notify(self.t("dia.copied", count=len(chosen)), False)

    def paste(self, x: float, y: float) -> None:
        """With its middle at this place. What was pasted is chosen, so that it can be dragged on at once."""
        copied, made = self.ctx.copied, list[str]()
        if copied is None:
            return
        xs, ys = [n["x"] for n in copied.nodes.values()], [n["y"] for n in copied.nodes.values()]
        left, top = x - (max(xs) - min(xs) + WIDTH) / 2, y - (max(ys) - min(ys) + 2 * HEAD) / 2

        def go() -> None:
            if not self.key:
                raise DomainError("FUNCTION_FIRST")
            made.extend(paste_boxes(self.program, copied, self.key, left, top))

        if self.page.change(go):
            self.draw(made)
            self.ctx.notify(self.t("dia.pasted", count=len(made)), False)

    def _loose(self, sort: str, start: str, name: str, x: float, y: float) -> None:
        """A wire that ends in the open: which box shall be there? What a box needs comes from an input box."""
        if sort == "slot":
            made = self.add("input", x - WIDTH, y, after="")
            if made:
                self._linked(made, "", start, name)
            return
        kinds = [k for k in self.tools if k not in ENDS]
        if sort == "give":
            image = self.program.give_type(self.key, start, name) == "image"
            fits = ("see", "click", "drag", "scan", "parallel") if image else ("output", "compare", "assign", "wait")
            kinds = [k for k in (*fits, "gather", "spread", *(k for k in self.tools if k.startswith("call"))) if k in self.tools]
        tool = self.pick_tool(kinds)
        if tool and sort == "to":
            self.add(tool, x, y, after=start, port=name)
        elif tool:
            made = self.add(tool, x, y, after="")
            if made:
                self._linked(start, name, made, "")

    def pick_tool(self, kinds: Sequence[str]) -> str:
        menu = QMenu(self)
        for key in kinds:
            menu.addAction(self.tools[key].text()).setData(key)
        if self.more and any(k.startswith("call:") for k in kinds):
            menu.addAction(self.t("dia.more_functions")).setData("more")
        chosen = menu.exec(QCursor.pos())
        found = str(chosen.data()) if chosen else ""
        return self.other_function() if found == "more" else found

    def mark(self, node: str, wires: Sequence[tuple[str, str]]) -> None:
        self.view.mark(node, wires)


