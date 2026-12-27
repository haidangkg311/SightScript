# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Choosing one of the owner's pictures, and saying what a new mark is for."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..domain.errors import DomainError
from ..i18n import Translator
from ..training.formula import column, column_index, expand, key_name, local_name
from .widgets import Choice, button, label, row, tone

Entry = tuple[str, str, QPixmap | None]


class PictureDialog(QDialog):
    def __init__(self, t: Translator, title: str, entries: Sequence[Entry], parent: QWidget | None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(720, 520)
        self.search, self.list = QLineEdit(), QListWidget()
        self.search.setPlaceholderText(t("pic.search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setIconSize(QSize(130, 80))
        self.list.setGridSize(QSize(158, 124))
        self.list.setWordWrap(True)
        self.list.setAccessibleName(title)
        for ref, text, pixmap in entries:
            entry = QListWidgetItem(QIcon(pixmap) if pixmap else QIcon(), text)
            entry.setData(Qt.ItemDataRole.UserRole, ref)
            entry.setToolTip(text)
            self.list.addItem(entry)
        self.list.itemDoubleClicked.connect(lambda _i: self.accept())
        self.buttons = _buttons(t, self)
        box = QVBoxLayout(self)
        box.addWidget(self.search)
        if not entries:
            box.addWidget(label(t("pic.none_fits"), "muted"))
        box.addWidget(self.list, 1)
        box.addWidget(self.buttons)

    def _filter(self, text: str) -> None:
        words = text.casefold().split()
        for i in range(self.list.count()):
            entry = self.list.item(i)
            entry.setHidden(not all(w in entry.text().casefold() for w in words))

    def ref(self) -> str:
        entry = self.list.currentItem()
        return str(entry.data(Qt.ItemDataRole.UserRole)) if entry and not entry.isHidden() else ""


class MarkDialog(QDialog):
    """What was just marked: its name, its use, and whether a box is wanted for it."""

    def __init__(self, t: Translator, name: str, kinds: Sequence[str], box_text: str, parent: QWidget | None, add: bool = False) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("pic.what_for"))
        self.name = QLineEdit(name)
        self.name.setAccessibleName(t("pic.name"))
        self.name.selectAll()
        self.kinds = QButtonGroup(self)
        box = QVBoxLayout(self)
        box.addWidget(label(t("pic.name"), "muted"))
        box.addWidget(self.name)
        self.radios: dict[str, QRadioButton] = {}
        for kind in kinds:
            radio = self.radios[kind] = QRadioButton(t(f"pic.use_{kind}"))
            self.kinds.addButton(radio)
            box.addWidget(radio)
        self.radios[kinds[0]].setChecked(True)
        self.add = QCheckBox(box_text)
        self.add.setChecked(add and bool(box_text))
        self.add.setVisible(bool(box_text))
        box.addWidget(self.add)
        box.addWidget(_buttons(t, self))

    def answer(self) -> tuple[str, str, bool]:
        return self.name.text(), next(k for k, r in self.radios.items() if r.isChecked()), self.add.isChecked()


class ComponentDialog(QDialog):
    """Name, key field and further fields of a component, in the order in which they are put into a table."""

    def __init__(self, t: Translator, outputs: Sequence[tuple[str, list[str]]], parent: QWidget | None, before: tuple[str, list[tuple[str, str]], bool] | None = None) -> None:
        super().__init__(parent)
        self.t = t
        self.setWindowTitle(t("component.new" if before is None else "component.edit"))
        self.setMinimumWidth(460)
        name, fields, grow = before or ("", [("", "id"), ("", "")], False)
        self.name = QLineEdit(name)
        self.name.setAccessibleName(t("component.name"))
        self.name.setPlaceholderText("farm")
        self.fields: list[tuple[str, QLineEdit]] = []  # (its name until now, the field to type in), the key first
        self.key = QLineEdit(fields[0][1])
        self.key.setAccessibleName(t("component.key"))
        self.old_key = fields[0][0]
        self.outputs = dict(outputs)
        self.function = Choice([("", t("component.outputs")), *((n, n) for n in self.outputs)])
        self.function.setAccessibleName(t("component.outputs"))
        self.function.activated.connect(lambda _i: self.take_outputs())
        self.function.setVisible(bool(outputs))
        self.grow = QCheckBox(t("component.grow"))
        self.grow.setToolTip(t("component.grow_tip"))
        self.grow.setChecked(grow)
        self.result_ = label("", "muted")
        self.holder, self.lines = QWidget(), QVBoxLayout()
        self.holder.setLayout(self.lines)
        self.lines.setContentsMargins(0, 0, 0, 0)
        around = QScrollArea()
        around.setWidgetResizable(True)
        around.setWidget(self.holder)
        around.setMinimumHeight(190)
        self.buttons = _buttons(t, self)
        box = QVBoxLayout(self)
        for text, field in (("component.name", self.name), ("component.key", self.key)):
            box.addWidget(label(t(text), "muted"))
            box.addWidget(field)
            field.textChanged.connect(lambda _s: self.show_result())
        box.addWidget(label(t("component.fields"), "muted"))
        box.addWidget(around, 1)
        box.addLayout(row(button(t("component.add_field"), lambda: self.add("", "")), self.function))
        box.addWidget(self.grow)
        box.addWidget(self.result_)
        box.addWidget(self.buttons)
        for old, now in fields[1:]:
            self.add(old, now)
        self.name.setFocus()

    def add(self, old: str, name: str) -> None:
        field = QLineEdit(name)
        field.setPlaceholderText(self.t("component.field_hint"))
        field.setAccessibleName(self.t("component.fields"))
        field.textChanged.connect(lambda _s: self.show_result())
        self.fields.append((old, field))
        self._lay()
        field.setFocus()

    def _lay(self) -> None:
        """The rows anew, in the order of now."""
        while (item := self.lines.takeAt(0)) is not None:
            holder = item.widget()
            if holder is not None:
                for field in holder.findChildren(QLineEdit):
                    field.setParent(self)
                holder.hide()
                holder.deleteLater()
        for n, (_old, field) in enumerate(self.fields):
            holder = QWidget()
            up, down = button("▲", lambda n=n: self.move_field(n, -1), "small", self.t("component.up")), button("▼", lambda n=n: self.move_field(n, 1), "small", self.t("component.down"))
            up.setEnabled(n > 0)
            down.setEnabled(n < len(self.fields) - 1)
            line = row(label(f"{n + 1}.", "muted", wrap=False), field, up, down, button("✕", lambda n=n: self.remove(n), "small", self.t("action.delete")), stretch=False)
            line.setContentsMargins(0, 0, 0, 0)
            holder.setLayout(line)
            field.show()
            self.lines.addWidget(holder)
        self.lines.addStretch(1)
        self.show_result()

    def move_field(self, n: int, by: int) -> None:
        self.fields.insert(n + by, self.fields.pop(n))
        self._lay()

    def remove(self, n: int) -> None:
        _old, field = self.fields.pop(n)
        field.hide()
        field.deleteLater()
        self._lay()

    def take_outputs(self) -> None:
        """The outputs of a function that are no fields yet; empty rows are used first."""
        there = {f.text().strip().casefold() for _o, f in self.fields} | {self.key.text().strip().casefold()}
        for name in self.outputs.get(self.function.value() or "", []):
            if name.casefold() not in there:
                empty = next((f for _o, f in self.fields if not f.text().strip()), None)
                if empty is not None:
                    empty.setText(name)
                else:
                    self.add("", name)

    def typed(self) -> list[tuple[str, str]]:
        """Key and fields. One row may name several: ``go, run`` or ``team{1-3}``."""
        out = [(self.old_key, self.key.text())]
        for old, field in self.fields:
            names = expand(field.text())
            out += [(old if not i else "", n) for i, n in enumerate(names)]
        return out

    def show_result(self) -> None:
        ok = self.buttons.buttons()[0]
        try:
            fields = [local_name(n) for _o, n in self.typed()]
            name = key_name("_".join(self.name.text().split())) if self.name.text().strip() else ""
            good = bool(name) and len(fields) > 1
            text = self.t("component.preview", example=f"{name or '$…'}[$id].{fields[1]}", names=", ".join(fields)) if len(fields) > 1 else self.t.code("COMPONENT_LEAST")
            tone(self.result_, "muted")
        except DomainError as exc:
            good, text = False, self.t.error(exc)
            tone(self.result_, "warn")
        self.result_.setText(text)
        ok.setEnabled(good)

    def answer(self) -> tuple[str, list[tuple[str, str]], bool]:
        return self.name.text(), self.typed(), self.grow.isChecked()


class ExportDialog(QDialog):
    """Which entries of a component go into a table, and how."""

    def __init__(self, t: Translator, components: Sequence[tuple[str, dict[str, Any]]], name: str, table: str, at: str, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.t, self.components = t, dict(components)
        self.setWindowTitle(t("component.export"))
        self.setMinimumWidth(440)
        self.component = Choice([(k, c["name"][1:]) for k, c in components], next((k for k, c in components if c["name"] == name), None))
        self.component.setAccessibleName(t("component.name"))
        self.component.currentIndexChanged.connect(lambda _i: self._entries())
        self.table, self.at = table, QLineEdit(at)
        self.at.setAccessibleName(t("component.at"))
        self.at.setMaximumWidth(90)
        self.at.textChanged.connect(lambda _s: self.show_result())
        self.how = Choice([(k, t(f"component.{k}")) for k in ("some", "range", "every")])
        self.how.setAccessibleName(t("component.which"))
        self.how.currentIndexChanged.connect(lambda _i: self._which())
        self.search, self.list = QLineEdit(), QListWidget()
        self.search.setPlaceholderText(t("component.search"))
        self.search.setAccessibleName(t("component.search"))
        self.search.textChanged.connect(lambda _s: self._filter())
        self.list.setAccessibleName(t("component.some"))
        self.list.setMinimumHeight(150)
        self.list.itemChanged.connect(lambda _i: self.show_result())
        self.first, self.last = Choice().compact(12), Choice().compact(12)
        for choice, text in ((self.first, "component.from"), (self.last, "component.to")):
            choice.setAccessibleName(t(text))
            choice.currentIndexChanged.connect(lambda _i: self.show_result())
        self.span = QWidget()
        self.span.setLayout(row(label(t("component.from"), wrap=False), self.first, label(t("component.to"), wrap=False), self.last))
        self.key, self.heads, self.values = (QCheckBox(t(f"component.{k}")) for k in ("with_key", "heads", "values"))
        self.key.setChecked(True)
        self.values.setToolTip(t("component.values_tip"))
        self.result_ = label("", "muted")
        self.buttons = _buttons(t, self)
        box = QVBoxLayout(self)
        box.addLayout(row(label(t("component.name"), wrap=False), self.component, label(t("component.at"), wrap=False), self.at))
        box.addLayout(row(label(t("component.which"), wrap=False), self.how))
        box.addWidget(self.search)
        box.addWidget(self.list, 1)
        box.addWidget(self.span)
        for tick in (self.key, self.heads, self.values):
            tick.toggled.connect(lambda _on: self.show_result())
            box.addWidget(tick)
        box.addWidget(self.result_)
        box.addWidget(self.buttons)
        self._entries()
        self._which()

    @property
    def own(self) -> dict[str, Any]:
        return self.components[self.component.value()]

    def _entries(self) -> None:
        names = [r[self.own["fields"][0]] for r in self.own["rows"]]
        self.list.blockSignals(True)
        self.list.clear()
        for name in names:
            entry = QListWidgetItem(name)
            entry.setFlags(entry.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            entry.setCheckState(Qt.CheckState.Unchecked)
            self.list.addItem(entry)
        self.list.blockSignals(False)
        for choice, usual in ((self.first, 0), (self.last, len(names) - 1)):
            choice.set_options(list(enumerate(names)), usual)
        self._filter()
        self.show_result()

    def _filter(self) -> None:
        words = self.search.text().casefold().split()
        for i in range(self.list.count()):
            self.list.item(i).setHidden(not all(w in self.list.item(i).text().casefold() for w in words))

    def _which(self) -> None:
        self.search.setVisible(self.how.value() == "some")
        self.list.setVisible(self.how.value() == "some")
        self.span.setVisible(self.how.value() == "range")
        self.show_result()

    def entries(self) -> list[int]:
        """In the order of the component."""
        count = len(self.own["rows"])
        if self.how.value() == "some":
            return [i for i in range(self.list.count()) if self.list.item(i).checkState() == Qt.CheckState.Checked]
        if self.how.value() == "range" and count:
            a, b = sorted((self.first.value() or 0, self.last.value() or 0))
            return list(range(a, b + 1))
        return list(range(count))

    def show_result(self) -> None:
        chosen, m = self.entries(), re.fullmatch(r"\s*@?([A-Za-z]{1,2})(\d{1,3})\s*", self.at.text())
        wide, high = len(self.own["fields"]) - (not self.key.isChecked()), len(chosen) + self.heads.isChecked()
        good = bool(chosen and m)
        if good and m:
            left, top = column_index(m[1]), int(m[2])
            text = self.t("component.result", keys=len(chosen), fields=wide, area=f"@{self.table}@{column(left)}{top}:@{column(left + wide - 1)}{top + high - 1}")
        else:
            text = self.t("component.choose_some" if m else "component.at_wrong")
        self.result_.setText(text)
        self.buttons.buttons()[0].setEnabled(good)

    def answer(self) -> dict[str, Any]:
        return {"component": self.component.value(), "at": self.at.text().strip().lstrip("@").upper(), "entries": self.entries(), "key": self.key.isChecked(), "heads": self.heads.isChecked(), "values": self.values.isChecked()}


def _buttons(t: Translator, dialog: QDialog) -> Any:
    buttons = QDialogButtonBox()
    buttons.addButton(t("action.confirm"), QDialogButtonBox.ButtonRole.AcceptRole)
    buttons.addButton(t("action.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    return buttons
