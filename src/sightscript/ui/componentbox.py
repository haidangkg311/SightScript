# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Components on the page Tables: the tab where they are made and filled, and what opens at a cell that names one."""

from __future__ import annotations

import copy
import csv
import io
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QCheckBox, QFrame, QLineEdit, QVBoxLayout, QWidget

from ..domain.errors import DomainError
from ..training import formula
from .grid import UNDO_MOST, Cell, Grid
from .programpage import ProgramPage, Variables
from .widgets import Choice, Table, button, label, row, tone


def shown_value(page: ProgramPage, book: formula.Book, own: dict[str, Any], at: int, field: str) -> tuple[str, str]:
    """(what a field shows, what is wrong with it)"""
    raw = own["rows"][at].get(field, "")
    if field == own["fields"][0]:
        return raw, ""
    try:
        value = book.item_value(own["name"], formula.number(raw_key) if formula.number(raw_key := own["rows"][at][own["fields"][0]]) is not None else raw_key, field)
        return "" if value is None else page.shown(value), ""
    except DomainError as exc:
        return page.t("table.no_value" if exc.code == "FORMULA_EMPTY" else "table.wrong"), page.t.error(exc)


class ComponentBox(QWidget):
    def __init__(self, page: Any, changed: Callable[[], Any], export: Callable[[str], Any]) -> None:
        super().__init__()
        self.page, self.ctx, self.t, self.changed, self.export = page, page.ctx, page.t, changed, export
        t = self.t
        self.filling, self.state = False, None
        self.done: list[tuple[str, list[dict[str, str]]]] = []
        self.undone: list[tuple[str, list[dict[str, str]]]] = []
        self.choice = Choice().compact(16)
        self.choice.setAccessibleName(t("component.name"))
        self.choice.currentIndexChanged.connect(lambda _i: self.show_one())
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("component.search"))
        self.search.setAccessibleName(t("component.search"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(200)
        self.search.textChanged.connect(lambda _s: self._filter())
        self.how = label("", "muted")
        self.grid = Grid()
        self.grid.setAccessibleName(t("table.tab_components"))
        self.grid.setMinimumHeight(260)
        self.grid.setTabKeyNavigation(False)
        self.grid.itemChanged.connect(self._edited)
        self.grid.asked.connect(self.do)
        self.grid.currentCellChanged.connect(lambda *_a: self._chosen())
        self.note = label("")
        self.grow = QCheckBox(t("component.grow"))
        self.grow.setToolTip(t("component.grow_tip"))
        self.grow.clicked.connect(self._grow)
        self.b_new, self.b_edit, self.b_delete = button(t("component.new"), self.new, "primary"), button(t("component.edit"), self.edit, tip=t("component.edit_tip")), button(t("action.delete"), self.delete)
        self.b_export = button(t("component.export"), lambda: self.export(self.own["name"] if self.own else ""), tip=t("component.export_tip"))
        self.b_drop, self.b_list = button(t("component.drop"), self.drop), button(t("component.from_list"), self.from_list, tip=t("component.from_list_tip"))
        inside = QVBoxLayout(self)
        inside.setContentsMargins(0, 6, 0, 0)
        inside.addWidget(label(t("component.help"), "muted"))
        inside.addLayout(row(label(t("component.name"), wrap=False), self.choice, self.b_new))
        inside.addLayout(row(self.b_edit, self.b_export, self.b_delete))
        inside.addLayout(row(self.search))
        inside.addWidget(self.how)
        inside.addWidget(self.grid, 1)
        inside.addWidget(self.note)
        inside.addWidget(self.grow)
        inside.addLayout(row(self.b_drop, self.b_list))
        self.load()

    # -- which one -----------------------------------------------------------------------------------------------
    @property
    def key(self) -> str:
        return str(self.choice.value() or "")

    @property
    def own(self) -> dict[str, Any] | None:
        return self.page.program.components.get(self.key)  # type: ignore[no-any-return]

    def load(self, select: str = "") -> None:
        """What a run has written shows up here as well."""
        components = self.page.program.components
        wanted = select or self.key
        self.choice.blockSignals(True)
        self.choice.set_options([(k, c["name"][1:]) for k, c in components.items()], wanted if wanted in components else next(iter(components), None))
        self.choice.blockSignals(False)
        state = (self.key, copy.deepcopy(self.own), self.ctx.live)
        if state != self.state:
            self.show_one()

    def show_component(self, name: str) -> None:
        self.load(next((k for k, c in self.page.program.components.items() if c["name"] == name), ""))

    def show_one(self) -> None:
        own, t = self.own, self.t
        self.state = (self.key, copy.deepcopy(own), self.ctx.live)
        self.filling = True
        for part in (self.grid, self.b_edit, self.b_delete, self.b_export, self.b_drop, self.b_list, self.grow, self.search):
            part.setEnabled(own is not None)
        fields = own["fields"] if own else []
        self.grid.setColumnCount(len(fields))
        self.grid.setRowCount(len(own["rows"]) + 1 if own else 0)
        self.grid.setHorizontalHeaderLabels([f"🔑 {f}" if not i else f for i, f in enumerate(fields)])
        self.grid.setVerticalHeaderLabels([*(str(i + 1) for i in range(len(own["rows"]))), "+"] if own else [])
        book = self.page.program.book(Variables(self.page.store))
        for r in range(self.grid.rowCount()):
            for c, field in enumerate(fields):
                there = own is not None and r < len(own["rows"])
                raw = own["rows"][r].get(field, "") if there and own else ""
                shown, wrong = shown_value(self.page, book, own, r, field) if there and own else (t("component.new_key") if not c else "", "")
                cell = self.grid.item(r, c)
                if not isinstance(cell, Cell):
                    cell = Cell(raw, shown)
                    self.grid.setItem(r, c, cell)
                cell.put(raw, shown, wrong, "bad" if wrong else "" if there else "muted", bool(c) and formula.number(shown.replace(",", "")) is not None)
        self.filling = False
        self.grow.setChecked(bool(own and own["grow"]))
        if own:
            example = formula.key_text(own["rows"][0][fields[0]]) if own["rows"] else "$id"
            self.how.setText(t("component.how", example=f"{own['name']}[{example}].{fields[1]}"))
        else:
            self.how.setText(t("component.none"))
        self._filter()
        self._chosen()

    def _filter(self) -> None:
        words, own = self.search.text().casefold().split(), self.own
        for r in range(self.grid.rowCount()):
            text = " ".join(own["rows"][r].values()).casefold() if own and r < len(own["rows"]) else ""
            self.grid.setRowHidden(r, bool(words) and not all(w in text for w in words))

    def _chosen(self) -> None:
        cell = self.grid.currentItem()
        wrong = isinstance(cell, Cell) and cell.color == "bad"
        self.note.setText(cell.toolTip() if wrong and cell else "")
        tone(self.note, "warn")

    # -- the component itself ------------------------------------------------------------------------------------
    def _ask(self, key: str, before: Any) -> None:
        program, made = self.page.program, list[str]()
        outputs = [(f["name"], f["outputs"]) for f in program.functions.values() if f["outputs"]]
        stored = [r["name"] for r in self.page.store.variables()]
        while (asked := self.ctx.ask_component(outputs, before)) is not None:
            name, fields, grow = asked
            if self.page.change(lambda name=name, fields=fields, grow=grow: made.append(program.set_component(key, name, fields, grow, stored)), "message.saved"):
                self.done.clear()  # the entries had other fields
                self.undone.clear()
                self.load(made[-1])
                self.changed()
                return
            before = asked  # what was typed is not lost

    def new(self) -> None:
        self._ask("", None)

    def edit(self) -> None:
        own = self.own
        if own:
            self._ask(self.key, (own["name"][1:], [(f, f) for f in own["fields"]], own["grow"]))

    def delete(self) -> None:
        own, key = self.own, self.key
        if own and self.ctx.confirm(self.t("action.delete"), self.t("component.delete", name=own["name"], count=len(own["rows"]))):
            if self.page.change(lambda: self.page.program.delete_component(key), "message.deleted"):
                self.load()
                self.changed()

    def _grow(self, on: bool) -> None:
        own = self.own
        if own:
            self.page.change(lambda: self.page.program.components[self.key].update(grow=on), "message.saved")
        self.show_one()

    # -- entries ---------------------------------------------------------------------------------------------------
    def _change(self, fn: Callable[[], Any], keys: bool = False) -> bool:
        """``keys``: a key was given another name, and other places follow it; that can not be undone here."""
        own, key = self.own, self.key
        before = copy.deepcopy(own["rows"]) if own else []
        good = bool(self.page.change(fn))
        if good and keys:
            self.done.clear()
            self.undone.clear()
            self.changed()
        elif good:
            self.done = [*self.done, (key, before)][-UNDO_MOST:]
            self.undone.clear()
        self.show_one()
        return good

    def _edited(self, cell: Any) -> None:
        own = self.own
        if self.filling or own is None or not isinstance(cell, Cell):
            return
        at, field, text = cell.row(), own["fields"][cell.column()], cell.raw.strip()
        if at < len(own["rows"]) and text == own["rows"][at].get(field, "") or at == len(own["rows"]) and not text:
            self.show_one()
            return
        self._change(lambda: self._type(at, {field: text}), keys=at < len(own["rows"]) and field == own["fields"][0])

    def _type(self, at: int, texts: dict[str, str]) -> None:
        """Into one entry, or into a new one below the last."""
        program = self.page.program
        own = program.components[self.key]
        first = own["fields"][0]
        if at >= len(own["rows"]):
            if not texts.get(first, "").strip():
                raise DomainError("COMPONENT_KEY_FIRST")
            program.add_entries(self.key, [texts.pop(first)])
            at = len(own["rows"]) - 1
        for field, text in texts.items():
            if field != first:
                formula.check(text)
            program.set_entry(self.key, at, field, text)

    def from_list(self) -> None:
        """The IDs of the page List that are not here yet."""
        own = self.own
        there = own["rows"] if own else []
        new = [i for a in self.page.store.accounts() if (i := str(a["character_id"])) and not any(formula.same_key(r[own["fields"][0]], i) for r in there)] if own else []
        if not new:
            self.ctx.notify(self.t("component.list_none"), False)
            return
        self._change(lambda: self.page.program.add_entries(self.key, new))

    def _lines(self) -> list[int]:
        """The chosen entries that can be seen."""
        _left, top, _cols, count = self.grid.block()
        own = self.own
        return [r for r in range(top, top + count) if own and r < len(own["rows"]) and not self.grid.isRowHidden(r)]

    def drop(self) -> None:
        own, lines = self.own, self._lines()
        if own and lines:
            names = ", ".join(own["rows"][r][own["fields"][0]] for r in lines[:8]) + (" …" if len(lines) > 8 else "")
            if self.ctx.confirm(self.t("component.drop"), self.t("component.drop_ask", count=len(lines), names=names)):
                self._change(lambda: self.page.program.drop_entries(self.key, lines))

    def do(self, what: str) -> None:
        """The usual keys: copy, cut, paste, clear, undo, redo."""
        if self.own:
            {"copy": self.copy, "cut": lambda: (self.copy(), self.clear()), "paste": self.paste, "clear": self.clear, "undo": lambda: self._back(self.done, self.undone), "redo": lambda: self._back(self.undone, self.done)}[what]()

    def copy(self) -> None:
        own, out = self.own, io.StringIO()
        assert own is not None
        left, _top, cols, _count = self.grid.block()
        for r in self._lines():
            csv.writer(out, delimiter="\t", lineterminator="\r\n").writerow([own["rows"][r].get(f, "") for f in own["fields"][left : left + cols]])
        QGuiApplication.clipboard().setText(out.getvalue())

    def clear(self) -> None:
        """The fields; a key goes away only with its entry."""
        own, lines = self.own, self._lines()
        assert own is not None
        left, _top, cols, _count = self.grid.block()
        fields = [f for f in own["fields"][left : left + cols] if f != own["fields"][0]]
        if fields and lines:
            self._change(lambda: [self.page.program.set_entry(self.key, r, f, "") for r in lines for f in fields])

    def paste(self) -> None:
        """At the chosen cell; lines below the last entry become new ones when they bring their key."""
        own = self.own
        assert own is not None
        left, top, _cols, _count = self.grid.block()
        lines = [line for line in csv.reader(io.StringIO(QGuiApplication.clipboard().text(), newline=""), delimiter="\t") if any(x.strip() for x in line)]
        fields, first = own["fields"][left:], own["fields"][0]
        if not lines:
            return

        def go() -> None:
            if max(map(len, lines)) > len(fields):
                raise DomainError("TABLE_SIZE", f"{max(map(len, lines))} > {len(fields)}")
            for n, line in enumerate(lines):
                self._type(top + n, dict(zip(fields, line, strict=False)))

        self._change(go, keys=not left and top < len(own["rows"]) and any(line[0].strip() != own["rows"][top + n][first] for n, line in enumerate(lines) if top + n < len(own["rows"])))

    def _back(self, take: list[Any], give: list[Any]) -> None:
        program = self.page.program
        while take:
            key, rows = take.pop()
            if key not in program.components:
                continue
            now = copy.deepcopy(program.components[key]["rows"])
            if self.page.change(lambda key=key, rows=rows: program.components[key].update(rows=copy.deepcopy(rows))):
                give.append((key, now))
                self.load(key)
            else:
                take.append((key, rows))
            return


class ComponentPeek(QFrame):
    """What is in a component, beside the cell that names it. A click elsewhere closes it, for it only shows something."""

    def __init__(self, page: Any, own: dict[str, Any], picked: Callable[[int, str], Any], export: Callable[[], Any], more: Callable[[], Any]) -> None:
        super().__init__(page, Qt.WindowType.Popup)
        self.setObjectName("card")
        t, fields = page.t, own["fields"]
        self.own, self.picked = own, picked
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("component.search"))
        self.search.setAccessibleName(t("component.search"))
        self.search.textChanged.connect(lambda _s: self._fill())
        self.table = Table([f"🔑 {fields[0]}", *fields[1:]], 210, own["name"])
        self.table.itemDoubleClicked.connect(lambda i: self._pick(i.row(), i.column()))
        book = page.program.book(Variables(page.store))
        self.lines = [(at, [shown_value(page, book, own, at, f)[0] or "–" for f in fields]) for at in range(len(own["rows"]))]
        inside = QVBoxLayout(self)
        inside.addWidget(label(page.size_of(own), "cardTitle"))
        inside.addWidget(self.search)
        inside.addWidget(self.table)
        inside.addWidget(label(t("component.peek_help"), "muted"))
        inside.addLayout(row(button(t("component.export"), lambda: self._leave(export)), button(t("component.open"), lambda: self._leave(more))))
        self.setFixedWidth(430)
        self._fill()

    def _fill(self) -> None:
        words = self.search.text().casefold().split()
        self.table.fill([line for line in self.lines if all(w in " ".join(line[1]).casefold() for w in words)])

    def show_at(self, place: QPoint) -> None:
        self.adjustSize()
        screen = (QGuiApplication.screenAt(place) or QGuiApplication.primaryScreen()).availableGeometry()
        self.move(min(place.x(), screen.right() - self.width()), min(place.y(), screen.bottom() - self.height()))
        self.show()
        self.search.setFocus()

    def _leave(self, then: Callable[[], Any]) -> None:
        self.close()
        then()

    def _pick(self, line: int, column: int) -> None:
        at = self.table.keys()[line]
        self._leave(lambda: self.picked(at, self.own["fields"][column]))
