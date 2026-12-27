# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Tables: the owner's own overview. Cells hold numbers, texts, $variables and formulas. See ``training/formula.py``."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from PySide6.QtCore import QItemSelectionModel, QMimeData, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QLineEdit,
    QMenu,
    QTableWidget,
    QTableWidgetSelectionRange,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...domain.errors import DomainError
from ...training import formula
from ..componentbox import ComponentBox, ComponentPeek
from ..grid import CELLS, KEYS, UNDO_MOST, Cell, Grid
from ..names import GlobalNames
from ..programpage import ProgramPage, Variables
from ..widgets import Choice, button, label, row, tone


class TablesPage(ProgramPage):
    key = "tables"

    def build_active(self) -> None:
        t = self.t
        self.filling = False
        self.state: Any = None
        self.renamed = self.ctx.renamed
        self.choice, self.new_name = Choice(), QLineEdit()
        self.choice.setAccessibleName(t("table.table"))
        self.choice.currentIndexChanged.connect(lambda _i: self.show_table())
        self.new_name.setPlaceholderText(t("table.name"))
        self.new_name.setAccessibleName(t("table.name"))
        self.new_name.setMaximumWidth(220)
        self.where, self.entry = label("", wrap=False), QLineEdit()
        self.where.setMinimumWidth(60)
        self.entry.setPlaceholderText(t("table.entry_hint"))
        self.entry.setAccessibleName(t("table.entry"))
        self.entry.returnPressed.connect(self.enter)
        self.grid = Grid()
        self.grid.asked.connect(self.do)
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(lambda at: self.menu().exec(self.grid.viewport().mapToGlobal(at)))
        self.done: list[tuple[str, dict[str, tuple[str, str]]]] = []  # for undo: table, and every cell before and after
        self.undone: list[tuple[str, dict[str, tuple[str, str]]]] = []
        self.grid.setAccessibleName(t("nav.tables"))
        self.grid.setMinimumHeight(300)
        self.grid.setTabKeyNavigation(False)
        self.grid.itemChanged.connect(self._edited)
        self.grid.currentCellChanged.connect(lambda *_a: self._cell_chosen())
        self.note = label("")
        self.search, self.found = QLineEdit(), label("", "muted", wrap=False)
        self.search.setPlaceholderText(t("table.search"))
        self.search.setToolTip(t("table.search_tip"))
        self.search.setAccessibleName(t("table.search"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(240)
        self.search.textChanged.connect(lambda _s: self.found.setText(""))
        self.search.returnPressed.connect(self.find)
        board = QWidget()
        inside = QVBoxLayout(board)
        inside.setContentsMargins(0, 6, 0, 0)
        inside.addWidget(label(t("table.help"), "muted"))
        inside.addLayout(row(label(t("table.table"), wrap=False), self.choice, button(t("action.rename"), self.rename), button(t("action.delete"), self.delete)))
        inside.addLayout(row(self.new_name, button(t("table.add"), self.add, "primary"), button(t("component.export"), lambda: self.export(), tip=t("component.export_tip"))))
        inside.addLayout(row(self.search, button(t("table.find_next"), self.find), self.found))
        inside.addLayout(row(self.where, self.entry, button(t("table.enter"), self.enter), stretch=False))
        inside.addWidget(self.grid, 1)
        inside.addWidget(self.note)
        inside.addLayout(row(button(t("table.row_add"), lambda: self.resize_by(0, 1)), button(t("table.row_drop"), lambda: self.resize_by(0, -1)),
                             button(t("table.col_add"), lambda: self.resize_by(1, 0)), button(t("table.col_drop"), lambda: self.resize_by(-1, 0))))  # fmt: skip
        self.variables = GlobalNames(self, self.show_table, go=self.to_cell)
        names = QWidget()
        around = QVBoxLayout(names)
        around.setContentsMargins(0, 6, 0, 0)
        around.addWidget(label(t("table.variables_help"), "muted"))
        around.addWidget(self.variables, 1)
        self.components = ComponentBox(self, self._components_changed, self.export)
        self.tabs = QTabWidget()
        self.tabs.addTab(board, t("table.tab_cells"))
        self.tabs.addTab(self.components, t("table.tab_components"))
        self.tabs.addTab(names, t("table.tab_variables"))
        self.tabs.currentChanged.connect(lambda _i: self._tab_shown())
        self.grid.cellClicked.connect(self.peek)
        if self.program.left_over:
            lost, self.program.left_over = self.program.left_over, []
            QTimer.singleShot(0, self, lambda: self.ctx.notify(f"{t.code('ARRAY_LEFT')}: {', '.join(lost)}", True))
        self.box.addWidget(self.tabs, 1000)  # the table takes all the room there is
        QShortcut(QKeySequence(QKeySequence.StandardKey.Find), self, self.to_search, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._options()

    @property
    def table(self) -> dict[str, Any] | None:
        return self.program.tables.get(self.choice.value() or "")

    # -- tables ------------------------------------------------------------------------------------------
    def _options(self, select: str | None = None) -> None:
        options = [(k, v["name"]) for k, v in self.program.tables.items()]
        chosen = select or self.choice.value()
        self.choice.blockSignals(True)
        self.choice.set_options(options, chosen if chosen in self.program.tables else options[0][0] if options else None)
        self.choice.blockSignals(False)
        self.show_table()

    def add(self) -> None:
        made: list[str] = []
        if self.change(lambda: made.append(self.program.add_table(self.new_name.text())), "message.saved"):
            self.new_name.clear()
            self._options(made[0])

    def rename(self) -> None:
        key = self.choice.value()
        name = self.ctx.ask_text(self.t("action.rename"), self.program.tables[key]["name"]) if key else None
        if name is not None and self.change(lambda: self.program.rename_table(key, name), "message.saved"):
            self._options()

    def delete(self) -> None:
        key = self.choice.value()
        if key and self.ctx.confirm(self.t("action.delete"), self.t("table.delete", table=self.program.tables[key]["name"])):
            if self.change(lambda: self.program.tables.pop(key), "message.deleted"):
                self._options()

    def resize_by(self, cols: int, rows: int) -> None:
        table = self.table
        if table and self.change(lambda: self.program.resize_table(self.choice.value(), table["cols"] + cols, table["rows"] + rows)):
            self.show_table()

    # -- cells ---------------------------------------------------------------------------------------------
    def show_table(self) -> None:
        """Work out every cell with the values of now."""
        table = self.table
        self.filling = True
        self.grid.setEnabled(table is not None)
        cols, rows = (table["cols"], table["rows"]) if table else (0, 0)
        new = (self.grid.columnCount(), self.grid.rowCount()) != (cols, rows)
        self.grid.setColumnCount(cols)
        self.grid.setRowCount(rows)
        if new:
            self.grid.setHorizontalHeaderLabels([formula.column(c) for c in range(cols)])
            self.grid.setVerticalHeaderLabels([str(r + 1) for r in range(rows)])
        book = self.program.book(Variables(self.store))
        for r in range(rows):
            for c in range(cols):
                name = f"{formula.column(c)}{r + 1}"
                raw = table["cells"].get(name, "") if table else ""
                shown, tip, color, number = self._result(book, table["name"].lower(), name, raw) if table and raw else ("", "", "", False)
                cell = self.grid.item(r, c)
                if not isinstance(cell, Cell):
                    cell = Cell(raw, shown)
                    self.grid.setItem(r, c, cell)
                cell.put(raw, shown, tip, color, number)
        self.filling = False
        self.grid.viewport().update()
        self.state = self._state()
        self._cell_chosen()

    def _result(self, book: formula.Book, table: str, name: str, raw: str) -> tuple[str, str, str, bool]:
        """What a cell shows, its note, its colour, and whether it is a number."""
        t, named = self.t, formula.definition(raw)
        try:
            if own := self.program.component(raw.strip()):
                return f"▦ {own['name'][1:]}", self.size_of(own), "muted", False
            value = book.variable(named[0]) if named else book.cell(table, name)
            if value is None:
                raise formula.FormulaError("FORMULA_EMPTY")
            if named:  # the cell shows only the name; what it stands for is in the note
                return named[0][1:], f"{named[0]} = {self.shown(value)}", "info", False
            own = self.program.component(formula.item_of(raw))
            if own and raw.rpartition(".")[2].strip().lower() == own["fields"][0]:
                return formula.plain(value), "", "", False  # a key is no amount: 1001, not 1,001
            return self.shown(value), "", "", isinstance(value, float)
        except DomainError as exc:
            empty = exc.code == "FORMULA_EMPTY"
            if empty and formula.item_of(raw):  # a field that has nothing yet
                return "", f"{raw}: {t('table.no_value')}", "muted", False
            tip = f"{named[0]}: {t.error(exc)}" if named else t.error(exc)
            return named[0][1:] if named else t("table.no_value" if empty else "table.wrong"), tip, "muted" if empty else "bad", False

    def _name(self) -> str:
        r, c = self.grid.currentRow(), self.grid.currentColumn()
        return f"{formula.column(c)}{r + 1}" if self.table and r >= 0 and c >= 0 else ""

    def _cell_chosen(self) -> None:
        if self.filling:
            return
        name, table = self._name(), self.table
        cell = self.grid.currentItem()
        self.where.setText(f"@{name}" if name else "")
        self.entry.setEnabled(bool(name))
        self.entry.setText(table["cells"].get(name, "") if table and name else "")
        wrong = isinstance(cell, Cell) and bool(name) and cell.toolTip() != cell.raw
        self.note.setText(cell.toolTip() if wrong and cell else "")
        tone(self.note, "info" if isinstance(cell, Cell) and (cell.color == "info" or self.program.component(cell.raw.strip())) else "warn")

    # -- components ------------------------------------------------------------------------------------------
    def size_of(self, own: dict[str, Any]) -> str:
        return self.t("component.size", name=own["name"], keys=len(own["rows"]), fields=len(own["fields"]) - 1)

    def _tab_shown(self) -> None:
        self.variables.load()
        self.components.load()
        if not self.tabs.currentIndex():
            self.show_table()

    def _components_changed(self) -> None:
        self.ctx.renamed += 1  # cells may name something else now, so steps before can not be undone
        self.show_table()

    def peek(self, r: int, c: int) -> None:
        """A click on a cell with nothing but a component shows what is in it."""
        table, name = self.table, f"{formula.column(c)}{r + 1}"
        own = self.program.component(table["cells"].get(name, "").strip()) if table else None
        if own is None:
            return
        self.popup = ComponentPeek(self, own, lambda at, field: self._put({name: f"{own['name']}[{formula.key_text(own['rows'][at][own['fields'][0]])}].{field}"}),
                                   lambda: self.export(own["name"]), lambda: self.open_component(own["name"]))  # fmt: skip
        self.popup.show_at(self.grid.viewport().mapToGlobal(self.grid.visualItemRect(self.grid.item(r, c)).bottomLeft()))

    def open_component(self, name: str) -> None:
        self.tabs.setCurrentIndex(1)
        self.components.show_component(name)

    def export(self, name: str = "") -> None:
        """Put entries of a component into the table, from the chosen cell on."""
        if not self.program.components:
            self.ctx.notify(self.t.code("COMPONENT_FIRST"), True)
            return
        if not self.table:
            self.ctx.notify(self.t.code("TABLE_FIRST"), True)
            return
        asked = self.ctx.ask_export(list(self.program.components.items()), name, self.table["name"], self._name() or "A1")
        if asked is None:
            return
        cells: dict[str, str] = {}

        def work_out() -> None:
            book = self.program.book(Variables(self.store)) if asked["values"] else None
            cells.update(self.program.export_cells(asked["component"], asked["at"], asked["entries"], asked["key"], asked["heads"], book))

        if not self.ctx.run(work_out):
            return
        busy = [c for c in cells if self.table["cells"].get(c)]
        if busy and not self.ctx.confirm(self.t("component.export"), self.t("component.busy", count=len(busy), cells=", ".join(f"@{c}" for c in busy[:6]) + (" …" if len(busy) > 6 else ""))):
            return
        if self._put(cells):
            self.tabs.setCurrentIndex(0)
            (left, top), (right, bottom) = formula.split(next(iter(cells))), formula.split(list(cells)[-1])
            self._select(left, top - 1, right - left + 1, bottom - top + 1)

    # -- like other spreadsheets -----------------------------------------------------------------------------
    def menu(self) -> QMenu:
        menu = QMenu(self)
        for name, key in KEYS:
            menu.addAction(f"{self.t(f'table.{name}')}\t{QKeySequence(key).toString()}", lambda name=name: self.do(name))
        return menu

    def do(self, what: str) -> None:
        if self.table:
            {"copy": self.copy, "cut": lambda: self.copy(True), "paste": self.paste, "clear": self.clear, "undo": lambda: self._back(self.done, self.undone, 0), "redo": lambda: self._back(self.undone, self.done, 1)}[what]()

    def _put(self, new: dict[str, str], strict: bool = False) -> bool:
        """Write cells and remember what was there. ``strict``: refuse what is not written as a formula should be."""
        key, table = self.choice.value(), self.table
        assert table is not None
        before = dict(table["cells"])

        def go() -> None:
            for text in new.values() if strict else ():
                named = formula.definition(text)
                if not self.program.component(text.strip()):
                    formula.check(named[1] if named else text)
            self.program.set_cells(key, new)

        good = self.change(go)
        if good:
            after = self.program.tables[key]["cells"]
            step = {n: (before.get(n, ""), after.get(n, "")) for n in before.keys() | after.keys() if before.get(n) != after.get(n)}
            if step:
                if self.renamed != self.ctx.renamed:
                    self.done = []
                self.renamed = self.ctx.renamed
                self.done = [*self.done, (key, step)][-UNDO_MOST:]
                self.undone.clear()
        self.show_table()
        return good

    def _back(self, take: list[Any], give: list[Any], to: int) -> None:
        """Undo or redo one step. A cell that a run has written since keeps its newer value."""
        if self.renamed != self.ctx.renamed:  # the steps before know a variable by its old name
            self.done.clear()
            self.undone.clear()
        self.renamed = self.ctx.renamed
        while take:
            key, step = take.pop()
            cells = self.program.tables.get(key, {}).get("cells")
            new = {n: pair[to] for n, pair in step.items() if cells.get(n, "") == pair[1 - to]} if cells is not None else {}
            if not new:
                continue
            if self.change(lambda key=key, new=new: self.program.set_cells(key, new)):  # type: ignore[misc]
                give.append((key, {n: step[n] for n in new}))
                self._options(key)
            else:
                take.append((key, step))
            return

    def copy(self, cut: bool = False) -> None:
        """The values for other programs, and for this one what was typed."""
        table = self.table
        assert table is not None
        left, top, cols, rows = self.grid.block()
        book, raw, shown = self.program.book(Variables(self.store)), [], io.StringIO()
        for r in range(top, top + rows):
            names = [f"{formula.column(c)}{r + 1}" for c in range(left, left + cols)]
            raw.append([table["cells"].get(n, "") for n in names])
            csv.writer(shown, delimiter="\t", lineterminator="\r\n").writerow([self._value(book, table["name"].lower(), n) for n in names])
        data = QMimeData()
        data.setText(shown.getvalue())
        data.setData(CELLS, json.dumps({"table": self.choice.value(), "left": left, "top": top, "cells": raw, "cut": cut}).encode())
        QGuiApplication.clipboard().setMimeData(data)
        self.ctx.notify(self.t("table.copied", count=cols * rows), False)

    @staticmethod
    def _value(book: formula.Book, table: str, name: str) -> str:
        try:
            value = book.cell(table, name)
        except DomainError:
            return ""
        return "" if value is None else formula.plain(value)

    def paste(self) -> None:
        """At the first chosen cell. A block that fits several times into what is chosen fills all of it."""
        data = QGuiApplication.clipboard().mimeData()
        own = json.loads(bytes(data.data(CELLS).data())) if data is not None and data.hasFormat(CELLS) else None
        text = data.text() if data is not None else ""
        cells = own["cells"] if own else [list(line) for line in csv.reader(io.StringIO(text, newline=""), delimiter="\t")]
        wide = max((len(line) for line in cells), default=0)
        if not wide:
            return
        cells = [line + [""] * (wide - len(line)) for line in cells]
        cut = bool(own and own["cut"])
        left, top, cols, rows = self.grid.block()
        if cut or cols % wide or rows % len(cells):
            cols, rows = wide, len(cells)
        new: dict[str, str] = {}

        def fill() -> None:
            if left + cols > 60 or top + rows > 500:
                raise DomainError("TABLE_SIZE", f"{cols} × {rows}")
            for r in range(rows):
                for c in range(cols):
                    raw = cells[r % len(cells)][c % wide]
                    if own and not cut:
                        raw = formula.shift(raw, left + c - own["left"] - c % wide, top + r - own["top"] - r % len(cells))
                    new[f"{formula.column(left + c)}{top + r + 1}"] = raw

        if not self.ctx.run(fill):
            return
        moved = {f"{formula.column(own['left'] + c)}{own['top'] + r + 1}": raw for r, line in enumerate(cells) for c, raw in enumerate(line)} if own and cut else {}
        source = self.program.tables.get(own["table"], {}).get("cells", {}) if own else {}
        if own and moved and all(source.get(n, "") == raw for n, raw in moved.items()):  # only while it is still there
            away = dict.fromkeys(moved, "")
            good = self._put(away | new) if own["table"] == self.choice.value() else self._move(own["table"], away, new)
        else:
            good = self._put(new)
        if good:
            if cut:
                QGuiApplication.clipboard().clear()
            self._select(left, top, cols, rows)

    def _move(self, source: str, away: dict[str, str], new: dict[str, str]) -> bool:
        """What was cut out of another table."""
        key = self.choice.value()

        def go() -> None:
            self.program.set_cells(source, away)
            self.program.set_cells(key, new)

        before = {k: dict(self.program.tables[k]["cells"]) for k in (source, key)}
        good = self.change(go)
        for k in (source, key) if good else ():
            after = self.program.tables[k]["cells"]
            self.done.append((k, {n: (before[k].get(n, ""), after.get(n, "")) for n in before[k].keys() | after.keys() if before[k].get(n) != after.get(n)}))
        self.undone.clear()
        self.show_table()
        return good

    def _select(self, left: int, top: int, cols: int, rows: int) -> None:
        self.grid.setCurrentCell(top, left, QItemSelectionModel.SelectionFlag.ClearAndSelect)  # also while Ctrl is still held down
        self.grid.setRangeSelected(QTableWidgetSelectionRange(top, left, top + rows - 1, left + cols - 1), True)

    def clear(self) -> None:
        left, top, cols, rows = self.grid.block()
        self._put({f"{formula.column(c)}{r + 1}": "" for c in range(left, left + cols) for r in range(top, top + rows)})

    def _write_cell(self, name: str, text: str) -> None:
        table = self.table
        if table and table["cells"].get(name, "") == text.strip():
            self.show_table()  # nothing new
        else:
            self._put({name: text}, strict=True)

    def _edited(self, cell: Any) -> None:
        if not self.filling and self.table:
            self._write_cell(f"{formula.column(cell.column())}{cell.row() + 1}", cell.raw)

    def enter(self) -> None:
        name = self._name()
        if name:
            self._write_cell(name, self.entry.text())

    # -- finding ---------------------------------------------------------------------------------------------------
    def to_search(self) -> None:
        """Ctrl+F: in the list of variables or in the tables, whichever is shown."""
        field = [self.search, self.components.search, self.variables.search][self.tabs.currentIndex()]
        field.setFocus()
        field.selectAll()

    def find(self) -> None:
        """The next cell, in any table, whose text or value has these words. After the last one it begins again."""
        words = self.search.text().casefold().split()
        if not words or not self.program.tables:
            return
        book, places = self.program.book(Variables(self.store)), []
        for key, table in self.program.tables.items():
            for name in sorted(table["cells"], key=lambda n: (formula.split(n)[1], formula.split(n)[0])):
                raw = table["cells"][name]
                shown = self._result(book, table["name"].lower(), name, raw)
                text = " ".join([raw, shown[0], shown[1], self._value(book, table["name"].lower(), name)]).casefold()
                if all(w in text for w in words):
                    places.append((key, name))
        if not places:
            self.found.setText(self.t("table.found_none"))
            return
        tables, here = list(self.program.tables), (self.choice.value() or "", self._name() or "A1")

        def order(place: tuple[str, str]) -> tuple[int, int, int]:
            c, line = formula.split(place[1])
            return tables.index(place[0]), line, c

        after = next((p for p in places if order(p) > order(here)), places[0]) if here[0] in tables and self.found.text() else next((p for p in places if order(p) >= order(here)), places[0])
        self._show_cell(*after)
        self.found.setText(self.t("table.found", at=places.index(after) + 1, all=len(places)))

    def _show_cell(self, key: str, name: str) -> None:
        if key != self.choice.value():
            self._options(key)
        c, line = formula.split(name)
        self._select(c, line - 1, 1, 1)
        self.grid.scrollToItem(self.grid.item(line - 1, c))

    def to_cell(self, place: str) -> None:
        """``@store@B2``, from the list of variables."""
        m = formula.CELL.fullmatch(place)
        key = next((k for k, v in self.program.tables.items() if m and v["name"].lower() == (m[1] or "").lower()), "")
        if m and key:
            self.tabs.setCurrentIndex(0)
            self._show_cell(key, f"{m[2].upper()}{m[3]}")
            self.grid.setFocus()

    def _state(self) -> Any:
        return str(self.program.tables), str(self.program.components), [tuple(r) for r in self.store.variables()]

    def refresh(self) -> None:
        """Values change while a run is going on. A cell that is being edited is left alone."""
        if not self.active:
            return
        if self.tabs.currentIndex() == 1:
            self.components.load()
        elif self.tabs.currentIndex():
            self.variables.load()
        if self.grid.state() != QTableWidget.State.EditingState and self._state() != self.state:
            typing = self.entry.text() if self.entry.hasFocus() else None
            self.show_table()
            if typing is not None:
                self.entry.setText(typing)
