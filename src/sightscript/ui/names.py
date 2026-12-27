# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Lists of names: the global variables, those of one main, and those inside a function. Found, sorted and renamed here; values are set elsewhere."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QLineEdit, QVBoxLayout, QWidget

from ..domain.errors import DomainError
from ..training import formula
from ..training.program import MAIN
from .programpage import ProgramPage, Variables
from .widgets import Table, button, label, row


@dataclass
class Name:
    key: str
    cells: list[Any]  # as ``Table`` shows them
    order: list[Any]  # what the columns are sorted by
    idle: bool = False  # nobody uses it: at the end, and pale


class NameList(QWidget):
    """A table with a field to search in it. A click on a heading sorts, a double click on a line renames."""

    def __init__(self, page: ProgramPage, headers: Sequence[str], title: str, rename: Callable[[str, str], bool], idle: bool = True) -> None:
        super().__init__()
        self.page, self.t, self.rename_, self.names = page, page.t, rename, list[Name]()
        t = self.t
        self.by, self.down = 0, False
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("names.search"))
        self.search.setAccessibleName(t("names.search"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(240)
        self.search.textChanged.connect(lambda _s: self.show_names())
        self.hide_idle = QCheckBox(t("names.hide_idle"))
        self.hide_idle.setVisible(idle)
        self.hide_idle.toggled.connect(lambda _on: self.show_names())
        self.table = Table(headers, 200, title)
        self.table.refit = True
        self.table.setMinimumHeight(140)
        self.table.setMaximumHeight(16_777_215)
        self.table.chosen.connect(lambda _k: self.choose())
        self.table.itemDoubleClicked.connect(lambda _i: self.rename())
        head = self.table.horizontalHeader()
        head.setSectionsClickable(True)
        head.setSortIndicatorShown(True)
        head.setSortIndicator(0, Qt.SortOrder.AscendingOrder)
        head.sectionClicked.connect(self.sort)
        self.count = label("", "muted")
        self.b_rename = button(t("action.rename"), self.rename)
        self.tools = row(self.b_rename)
        inside = QVBoxLayout(self)
        inside.setContentsMargins(0, 6, 0, 0)
        inside.addLayout(row(self.search, self.hide_idle))
        inside.addWidget(self.table, 1)
        inside.addWidget(self.count)
        inside.addLayout(self.tools)
        self.choose()

    def sort(self, column: int) -> None:
        self.down = column == self.by and not self.down
        self.by = column
        self.table.horizontalHeader().setSortIndicator(column, Qt.SortOrder.DescendingOrder if self.down else Qt.SortOrder.AscendingOrder)
        self.show_names()

    def fill(self, names: Sequence[Name]) -> None:
        self.names = list(names)
        self.show_names()

    def show_names(self) -> None:
        words = self.search.text().casefold().split()

        def fits(n: Name) -> bool:
            text = " ".join([*(c[0] if isinstance(c, tuple) else c for c in n.cells), *(str(o) for o in n.order)]).casefold()
            return all(w in text for w in words) and not (n.idle and self.hide_idle.isChecked())

        shown = sorted((n for n in self.names if fits(n)), key=lambda n: n.key)
        shown.sort(key=lambda n: (isinstance(n.order[self.by], str), n.order[self.by]), reverse=self.down)
        shown.sort(key=lambda n: n.idle)  # always at the end
        self.table.fill([(n.key, [(c[0] if isinstance(c, tuple) else c, "muted") for c in n.cells] if n.idle else n.cells) for n in shown])
        self.count.setText(self.t("names.count", shown=len(shown), all=len(self.names)))
        self.choose()

    def chosen(self) -> Name | None:
        key = self.table.key()
        return next((n for n in self.names if n.key == key), None)

    def choose(self) -> None:
        self.b_rename.setEnabled(self.chosen() is not None)

    def rename(self) -> None:
        """Asked again with the same text when the name is taken, so that nothing has to be typed twice."""
        name = self.chosen()
        given = self.page.ctx.ask_text(self.t("names.rename", name=name.key), name.key) if name else None
        while name and given is not None and given.strip() != name.key and not self.rename_(name.key, given):
            given = self.page.ctx.ask_text(self.t("names.rename", name=name.key), given)


class GlobalNames(NameList):
    """The $variables: all of them, or (``own``) those that the open main works with."""

    def __init__(self, page: ProgramPage, renamed: Callable[[], Any], own: bool = False, go: Callable[[str], Any] | None = None) -> None:
        t = page.t
        self.own, self.renamed, self.go = own, renamed, go
        self.b_delete, self.b_go = button(t("names.delete"), self.delete, tip=t("names.delete_tip")), button(t("names.go"), self.to_cell, tip=t("names.go_tip"))
        heads = [t(f"names.{k}") for k in ("variable", "value", "kind", "source", "used", "written")]
        super().__init__(page, heads, t("table.variables"), self._renamed, idle=not own)
        self.tools.insertWidget(1, self.b_go)
        self.tools.insertWidget(2, self.b_delete)
        self.b_delete.setVisible(not own)
        self.b_go.setVisible(go is not None)
        self.load()

    def load(self) -> None:
        page, p, t = self.page, self.page.program, self.t
        stored = {r["name"]: r for r in page.store.variables()}
        book, writes, cells = p.book(Variables(page.store)), p.variables(own=self.own), p.defined()
        used = p.globals_read(self.own)
        out = []
        for name in sorted(writes.keys() | used.keys() | (set() if self.own else stored.keys() | cells.keys())):
            kind, r = p.global_kind(name), stored.get(name)
            shown, order = self._value(book, name)
            where = used.get(name, [])
            source = cells.get(name) or writes.get(name) or ("" if not self.own else p.variables().get(name, ""))
            written = r["written_at"] if r and name not in cells else ""
            words = [name, shown, (t(f"names.kind_{kind}"), {"unset": "warn", "constant": "info", "component": "info"}.get(kind, "")), source or "–", self._places(where), t.when(written) if written else "–"]
            out.append(Name(name, words, [name, order, t(f"names.kind_{kind}"), source, len(where), written], kind == "idle"))
        self.fill(out)

    def _places(self, where: Sequence[str]) -> str:
        return "; ".join(where[:4]) + (f" … (+{len(where) - 4})" if len(where) > 4 else "") or "–"

    def _value(self, book: formula.Book, name: str) -> tuple[Any, Any]:
        t = self.t
        try:
            if own := self.page.program.component(name):
                return t("component.count", keys=len(own["rows"]), fields=len(own["fields"]) - 1), ""
            value = book.variable(name)
        except DomainError as exc:
            empty = exc.code == "FORMULA_EMPTY"
            return (t("table.no_value" if empty else "table.wrong"), "muted" if empty else "bad"), ""
        return ((t("table.no_value"), "muted"), "") if value is None else (self.page.shown(value), value)

    def choose(self) -> None:
        super().choose()
        name = self.chosen()
        self.b_delete.setEnabled(bool(name and name.idle))
        self.b_go.setEnabled(bool(name and name.key in self.page.program.defined()))

    def _renamed(self, old: str, new: str) -> bool:
        page, made = self.page, list[str]()

        def go() -> None:
            p, stored = page.program, [r["name"] for r in page.store.variables()]
            made.append(p.rename_component(old, new, stored) if p.component(old) else p.rename_variable(old, new, stored))
            page.store.rename_variable(old, made[0])

        good = page.change(go, "message.saved")
        if made and not good:  # the program could not be saved, so the value keeps its name as well
            page.store.rename_variable(made[0], old)
        if good:
            page.ctx.renamed += 1
            self.load()
            self.renamed()
        return good

    def delete(self) -> None:
        """Only what nothing works with any more."""
        name, page = self.chosen(), self.page
        if not (name and name.idle and page.ctx.confirm(self.t("names.delete"), self.t("names.delete_ask", name=name.key))):
            return

        def go() -> None:
            if page.program.global_kind(name.key) != "idle":
                raise DomainError("VARIABLE_USED", name.key)
            page.store.delete_variable(name.key)

        if page.change(go, "message.deleted"):
            self.load()

    def to_cell(self) -> None:
        name = self.chosen()
        if name and self.go:
            self.go(self.page.program.defined().get(name.key, ""))


class LocalNames(NameList):
    """What exists only inside one function. The values are those of its last run since the application was opened."""

    def __init__(self, page: ProgramPage, renamed: Callable[[], Any]) -> None:
        self.function, self.renamed = "", renamed
        super().__init__(page, [page.t(f"names.{k}") for k in ("name", "kind", "last", "written_by", "used")], page.t("teach.tab_names"), self._renamed, idle=False)

    def load(self, function: str) -> None:
        self.function = function
        p, t = self.page.program, self.t
        values = self.page.ctx.seen.get(function, {})
        out = []
        for entry in p.locals_of(function) if function in p.functions and function != MAIN else ():
            name, value = entry["name"], values.get(entry["name"])
            kinds = ", ".join(t(f"names.kind_{k}") for k in entry["kinds"])
            shown: Any = self.page.shown(value) if value is not None else (t("names.usual", value=p.title(entry["default"]) or entry["default"]), "muted") if entry["default"] else "–"
            idle = not entry["used"] and "output" not in entry["kinds"]
            out.append(Name(name, [name, kinds, shown, ", ".join(entry["written"]) or "–", ", ".join(entry["used"]) or "–"],
                            [name, kinds, "" if value is None else value, len(entry["written"]), len(entry["used"])], idle))  # fmt: skip
        self.fill(out)

    def _renamed(self, old: str, new: str) -> bool:
        made: list[str] = []
        good = self.page.change(lambda: made.append(self.page.program.rename_name(self.function, old, new)), "message.saved")
        if good:
            values = self.page.ctx.seen.get(self.function, {})
            if old in values:
                values[made[0]] = values.pop(old)
            self.load(self.function)
            self.renamed()
        return good
